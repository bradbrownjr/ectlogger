import { useState } from 'react';
import {
  Autocomplete, Box, Button, Card, CardActions, CardContent, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, IconButton, MenuItem, Radio, RadioGroup, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import PlaylistAddCheckIcon from '@mui/icons-material/PlaylistAddCheck';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import AdminFilterBar from '../../admin/AdminFilterBar';
import CardActionButton from '../../CardActionButton';
import FoldingFormSection from '../../forms/FoldingFormSection';
import TitleLink from '../../shared/TitleLink';
import {
  teamApi, type TeamTrainingCategory, type TeamTrainingCourse, type TeamTrainingKind, type TeamTrainingList,
  type TeamTrainingOwnCourse, type TeamTrainingRequirement, type TeamTrainingStart,
} from '../../../services/api';
import {
  acceptedText, CATEGORY_LABELS, categoryLabel, courseName, courseRef, groupByLevel, isTask, levelSummaryText, manageOpenLevels,
  sourceChipLabel,
  matchesCourseSearch, matchesPickerFilter, moveWithinLevel, PICKER_FILTERS, pickerFilterFor, sortPickerCourses,
  type PickerFilter,
} from '../../../utils/teamTraining';
import type { TeamHint } from '../../../services/teamSetup';
import { hintFor } from '../../../utils/teamSetup';
import HintNote, { ReasonField } from '../setup/HintNote';
import { useTeamHints } from '../setup/useTeamHints';
import MemberDialog from '../MemberDialog';
import TeamError from '../TeamError';
import { ManagementButton, ManagementFeedback, managementRow, stripedRows } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';

async function loadTraining(id: number) {
  return (await teamApi.training(id)).data;
}

// The team's own items as the picker lists them, beside the built-in ones.
const ownAsCourses = (data: TeamTrainingList): TeamTrainingCourse[] => data.own_courses.map((course) => ({
  id: course.id, kind: course.kind, category: course.category, title: course.name, description: course.description,
  url: course.url, programs: [], renewal_months: course.renewal_months, retired: course.archived,
}));

// ========== AN ITEM'S NAME AND KIND ==========
// The code in bold and the title, or the title in bold; a task gets a small "Task" chip and its category.
function ItemTitle({ course, fallback, onOpen }: { course?: TeamTrainingCourse | null; fallback?: string; onOpen?: () => void }) {
  return (
    <>
      <Typography>
        {/* The team's own item opens for editing; otherwise the name goes to the course's page. */}
        <TitleLink onClick={onOpen} href={onOpen ? undefined : course?.url ?? undefined}>
          {course?.code ? <><strong>{course.code}</strong> {course.title}</> : <strong>{course?.title ?? fallback}</strong>}
        </TitleLink>
        {isTask(course) && <Chip size="small" label="Task" sx={{ ml: 1 }} />}
      </Typography>
      {course?.category && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{categoryLabel(course.category)}</Typography>}
    </>
  );
}

// ========== OWN ITEM FIELDS ==========
// Course or task, then the name, description, link and (a course's only) renewal. Shared by Add your
// own and the Edit window.
interface OwnDraft { kind: TeamTrainingKind; category: TeamTrainingCategory | ''; name: string; description: string; url: string; renewal: string }
const emptyOwn: OwnDraft = { kind: 'course', category: '', name: '', description: '', url: '', renewal: '' };

function ownDraftFor(course: TeamTrainingOwnCourse): OwnDraft {
  return { kind: course.kind, category: course.category ?? '', name: course.name, description: course.description ?? '',
    url: course.url ?? '', renewal: course.renewal_months ? String(course.renewal_months) : '' };
}

function ownProblems(draft: OwnDraft) {
  const renewal = draft.kind === 'course' && draft.renewal.trim() ? Number(draft.renewal) : null;
  return {
    renewal,
    renewalBad: renewal != null && (!Number.isInteger(renewal) || renewal < 1 || renewal > 120),
    urlBad: draft.url.trim() !== '' && !/^https?:\/\/\S+$/i.test(draft.url.trim()),
  };
}

function ownPayload(draft: OwnDraft) {
  const task = draft.kind === 'task';
  return { kind: draft.kind, category: task && draft.category ? draft.category : null, name: draft.name.trim(),
    description: draft.description.trim() || null, url: draft.url.trim() || null,
    renewal_months: task ? null : ownProblems(draft).renewal };
}

function OwnItemFields({ draft, busy, onChange }: { draft: OwnDraft; busy: boolean; onChange: (draft: OwnDraft) => void }) {
  const { renewalBad, urlBad } = ownProblems(draft);
  return (
    <Stack spacing={2}>
      <RadioGroup row value={draft.kind} aria-label="Course or task"
        onChange={(event) => onChange({ ...draft, kind: event.target.value as TeamTrainingKind })}>
        <FormControlLabel value="course" control={<Radio disabled={busy} />} label="Course" sx={{ minHeight: 44 }} />
        <FormControlLabel value="task" control={<Radio disabled={busy} />} label="Task" sx={{ minHeight: 44 }} />
      </RadioGroup>
      <TextField label="Name" required value={draft.name} disabled={busy} helperText={draft.kind === 'task' ? 'Something a member does, such as "Run the Tuesday net".' : undefined}
        onChange={(event) => onChange({ ...draft, name: event.target.value })}
        slotProps={{
          htmlInput: { maxLength: 120 }
        }} />
      {draft.kind === 'task' && <TextField select label="Category" value={draft.category} disabled={busy}
        onChange={(event) => onChange({ ...draft, category: event.target.value as TeamTrainingCategory | '' })}>
        <MenuItem value="">None</MenuItem>
        {(Object.keys(CATEGORY_LABELS) as TeamTrainingCategory[]).map((key) => <MenuItem key={key} value={key}>{CATEGORY_LABELS[key]}</MenuItem>)}
      </TextField>}
      <TextField label="Description" multiline minRows={2} value={draft.description} disabled={busy}
        onChange={(event) => onChange({ ...draft, description: event.target.value })} slotProps={{
        htmlInput: { maxLength: 300 }
      }} />
      <TextField label="Link" value={draft.url} disabled={busy} error={urlBad} helperText={urlBad ? 'The link must start with http:// or https://' : 'A page about it, if it has one.'}
        onChange={(event) => onChange({ ...draft, url: event.target.value })}
        slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
      {draft.kind === 'course' && <TextField label="Renews every (months)" value={draft.renewal} disabled={busy} error={renewalBad}
        helperText={renewalBad ? 'Enter a number of months from 1 to 120.' : 'Leave blank if it never expires.'}
        onChange={(event) => onChange({ ...draft, renewal: event.target.value })}
        slotProps={{
          htmlInput: { inputMode: 'numeric', maxLength: 3 }
        }} />}
    </Stack>
  );
}

// ========== COURSE LINK ==========
// The item's own page, in a new tab. Shown disabled when it has no page (every built-in task), so
// the controls line up row to row.
function CourseLink({ course }: { course?: TeamTrainingCourse | null }) {
  const page = isTask(course) ? 'page' : 'course page';
  if (!course?.url) {
    return <Tooltip title={`No ${page}`}><span><IconButton aria-label={`${courseName(course)} has no ${page}`} disabled
      sx={{ minWidth: 44, minHeight: 44 }}><OpenInNewIcon /></IconButton></span></Tooltip>;
  }
  return <Tooltip title={isTask(course) ? 'Its page' : 'Course page'}><IconButton aria-label={`Open the ${page}: ${courseName(course)}`}
    component="a" href={course.url} target="_blank" rel="noopener noreferrer" sx={{ minWidth: 44, minHeight: 44 }}>
    <OpenInNewIcon /></IconButton></Tooltip>;
}

// ========== STARTING POINTS ==========
// Four cards (DESIGN.md "Card Grids"): each names a starting point, its one line and its source.
function StartingPoints({ data, busy, onChoose, onCancel, hint }: {
  data: TeamTrainingList; busy: boolean; onChoose: (start: TeamTrainingStart, reason: string) => void; onCancel?: () => void;
  /** What a source says about the choice, when the team's programs have a hint for it. */
  hint?: TeamHint;
}) {
  const [reason, setReason] = useState('');
  return (
    <Stack spacing={2}>
      <Typography sx={{
        color: "text.secondary"
      }}>
        Choose where your list starts. You can tick or untick Required on any course or task, add others, and remove
        any your team does not ask for.
      </Typography>
      {data.start && <Typography sx={{
        color: "text.secondary"
      }}>Choosing a starting point replaces the current list. Members&apos;
        training records stay.</Typography>}
      {hint && <><HintNote hint={hint} folded /><ReasonField value={reason} disabled={busy} onChange={setReason} /></>}
      <Box sx={{ display: 'grid', gap: { xs: 2, sm: 3 },
        gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(max(300px, calc(100% / 6 - 20px)), 1fr))' } }}>
        {data.starting_points.map((point) => <Box key={point.key} sx={{ display: 'flex' }}>
          <Card variant="outlined" sx={{ display: 'flex', flexDirection: 'column', width: '100%' }}>
            <CardContent sx={{ flexGrow: 1, overflowWrap: 'anywhere' }}>
              <Typography variant="h6" component="h3">{point.name}</Typography>
              <Typography sx={{ mt: 1 }}>{point.description}</Typography>
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mt: 1
                }}>{point.source}</Typography>
            </CardContent>
            <CardActions disableSpacing sx={{ justifyContent: 'flex-end' }}>
              <CardActionButton icon={<PlaylistAddCheckIcon />} label="Choose" color="primary" disabled={busy}
                tooltip={`Start from ${point.name}`} onClick={() => onChoose(point.key, reason)} />
            </CardActions>
          </Card>
        </Box>)}
      </Box>
      {onCancel && <Box><Button variant="text" onClick={onCancel} disabled={busy} sx={{ minHeight: 44 }}>Keep the current list</Button></Box>}
    </Stack>
  );
}

// ========== ADD DIALOG ==========
// Search and one row of chips (DESIGN.md "Filter Rows": the programs, Tasks and Our own), then a row
// per item with its own Add button. A team's own course or task is made in the folding section below
// the list and added at once.
function AddCourseDialog({ teamId, data, onClose, onAdded }: {
  teamId: number; data: TeamTrainingList; onClose: () => void; onAdded: (level?: string) => void;
}) {
  const levels = groupByLevel(data.requirements).map((group) => group.level).filter((level): level is string => level != null);
  const [level, setLevel] = useState<string>(levels[0] ?? '');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<PickerFilter>(pickerFilterFor(data.start));
  const [ownOpen, setOwnOpen] = useState(false);
  const [own, setOwn] = useState<OwnDraft>(emptyOwn);
  const [added, setAdded] = useState<string[]>([]);
  const { busy, error, run } = useManagementMutation();

  const chosenLevel = level || null;
  const listed = new Set(data.requirements.filter((row) => (row.level ?? null) === chosenLevel).map(courseRef));
  const courses = sortPickerCourses([...data.courses, ...ownAsCourses(data).filter((course) => !course.retired)]);
  const shown = courses.filter((course) => matchesPickerFilter(course, filter) && matchesCourseSearch(course, query));
  const { renewalBad, urlBad } = ownProblems(own);

  const add = (course: TeamTrainingCourse) => void run(courseRef(course), 'Could not add it.', async () => {
    await teamApi.addTrainingRequirement(teamId, { ...(course.key ? { course_key: course.key } : { course_id: course.id ?? undefined }),
      level: chosenLevel });
    setAdded((current) => [...current, `${chosenLevel}|${courseRef(course)}`]);
  });
  const addOwn = () => void run('own', `Could not add your ${own.kind}.`, async () => {
    const { data: made } = await teamApi.addTrainingCourse(teamId, ownPayload(own));
    await teamApi.addTrainingRequirement(teamId, { course_id: made.id, level: chosenLevel });
    setOwn(emptyOwn);
    setOwnOpen(false);
    onAdded(level || undefined);
  });
  const close = () => { if (!busy) { if (added.length) onAdded(level || undefined); onClose(); } };

  return (
    <Dialog open fullWidth maxWidth="md" onClose={close} aria-labelledby="add-course-title">
      <DialogTitle id="add-course-title">Add a course or task</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {error && <TeamError message={error} />}
          {levels.length > 0 && <TextField select size="small" label="Add to level" value={level} disabled={Boolean(busy)}
            onChange={(event) => setLevel(event.target.value)} sx={{ maxWidth: 260 }}>
            {levels.map((name) => <MenuItem key={name} value={name}>{name}</MenuItem>)}
          </TextField>}
          <Box>
            <AdminFilterBar value={query} onChange={setQuery} placeholder="Search courses and tasks…" />
            {/* Quick filters: one row of small chips that scrolls sideways on a phone. */}
            <Stack direction="row" spacing={1} aria-label="Course filters" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5 }}>
              {PICKER_FILTERS.map((item) => <Chip key={item.id} size="small" clickable label={item.label} sx={{ flexShrink: 0 }}
                color={filter === item.id ? 'primary' : 'default'} variant={filter === item.id ? 'filled' : 'outlined'}
                onClick={() => setFilter(item.id)} />)}
            </Stack>
          </Box>
          {shown.length ? <Stack component="ul" spacing={0.5} sx={stripedRows}>
            {shown.map((course) => {
              const ref = courseRef(course);
              const onList = listed.has(ref) || added.includes(`${chosenLevel}|${ref}`);
              return (
                <Box component="li" key={ref} sx={managementRow}>
                  <Box sx={{ flex: '1 1 240px', minWidth: 0 }}>
                    <ItemTitle course={course} />
                    {course.retired && <Chip size="small" label="Retired" />}
                    {course.issuer && <Typography variant="body2" sx={{
                      color: "text.secondary"
                    }}>{course.issuer}</Typography>}
                    {course.description && <Typography variant="body2" sx={{
                      color: "text.secondary"
                    }}>{course.description}</Typography>}
                  </Box>
                  <Stack
                    direction="row"
                    spacing={1}
                    sx={{
                      alignItems: "center",
                      flexShrink: 0
                    }}>
                    <CourseLink course={course} />
                    <ManagementButton variant="outlined" busy={busy === ref} disabled={Boolean(busy) || onList}
                      aria-label={onList ? `${courseName(course)} is on the list` : `Add ${courseName(course)}`}
                      onClick={() => add(course)}>{onList ? 'On the list' : 'Add'}</ManagementButton>
                  </Stack>
                </Box>
              );
            })}
          </Stack> : <Typography sx={{
            color: "text.secondary"
          }}>Nothing matches.</Typography>}

          {/* ========== THE TEAM'S OWN COURSE OR TASK ========== */}
          <FoldingFormSection captionVariant="body2" id="own-course" title="Add your own" caption="A course or task that is not in the list above."
            optionCount={5} chips={[]} expanded={ownOpen} onExpandedChange={setOwnOpen}>
            <Stack spacing={2}>
              <OwnItemFields draft={own} busy={Boolean(busy)} onChange={setOwn} />
              <Box><ManagementButton variant="contained" busy={busy === 'own'}
                disabled={Boolean(busy) || !own.name.trim() || renewalBad || urlBad} onClick={addOwn}>Add your {own.kind}</ManagementButton></Box>
            </Stack>
          </FoldingFormSection>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button variant="contained" onClick={close} disabled={Boolean(busy)} sx={{ minHeight: 44 }}>Done</Button>
      </DialogActions>
    </Dialog>
  );
}

// ========== ALSO ACCEPTED DIALOG ==========
// The items that count in a row's place (Multi-Select Menus: a checkbox on every option). None by
// default: ARRL keeps EC-001 and EC-016 certificates valid but does not say which new course each
// stands for, so the team decides.
function AcceptsDialog({ teamId, data, row, onClose, onSaved }: {
  teamId: number; data: TeamTrainingList; row: TeamTrainingRequirement; onClose: () => void; onSaved: () => void;
}) {
  const own = ownAsCourses(data);
  const options = sortPickerCourses([...data.courses, ...own.filter((course) => !course.retired)])
    .filter((course) => courseRef(course) !== courseRef(row));
  const current = (row.accepts ?? []).map((item) => [...data.courses, ...own].find((course) => courseRef(course) === courseRef(item)))
    .filter((course): course is TeamTrainingCourse => Boolean(course));
  const [chosen, setChosen] = useState<TeamTrainingCourse[]>(current);
  const { busy, error, run } = useManagementMutation();
  const name = courseName(row.course);
  const save = () => void run('accepts', 'Could not save.', async () => {
    await teamApi.updateTrainingRequirement(teamId, row.id, { version: row.version, accepts: chosen.map((course) =>
      (course.key ? { course_key: course.key } : { course_id: course.id ?? undefined })) });
    onSaved();
  });
  return <MemberDialog title={`Also accepted for ${name}`} action="Save" busy={Boolean(busy)} error={error} maxWidth="sm"
    onClose={onClose} onSubmit={save}>
    <Typography>A member who has done any of these counts as having done {name}.</Typography>
    <Autocomplete multiple disableCloseOnSelect options={[...new Map([...current, ...options].map((c) => [courseRef(c), c])).values()]}
      value={chosen} disabled={Boolean(busy)} onChange={(_event, value) => setChosen(value)}
      getOptionLabel={(course) => (course.code ? `${course.code} ${course.title}` : course.title)}
      isOptionEqualToValue={(a, b) => courseRef(a) === courseRef(b)}
      renderOption={(props, course, { selected }) => <li {...props} key={courseRef(course)}>
        <Checkbox size="small" checked={selected} sx={{ mr: 1 }} />
        {course.code ? `${course.code} ${course.title}` : course.title}
      </li>}
      renderInput={(params) => <TextField {...params} label="Also accepted" />} />
  </MemberDialog>;
}

// ========== THE TEAM'S OWN ITEMS ==========
// Each of the team's own courses and tasks with Edit and Archive. Archive is refused while the item
// is on the list or accepted in place of a row on it, so the button says why instead.
function OwnItems({ data, busy, onEdit, onArchive }: {
  data: TeamTrainingList; busy: boolean;
  onEdit: (course: TeamTrainingOwnCourse) => void; onArchive: (course: TeamTrainingOwnCourse) => void;
}) {
  const open = data.own_courses.filter((course) => !course.archived);
  if (!open.length) return null;
  const usedOn = (course: TeamTrainingOwnCourse) => {
    if (data.requirements.some((row) => row.course_id === course.id)) return 'On the list. Remove it from the list to archive it.';
    if (data.requirements.some((row) => (row.accepts ?? []).some((item) => item.course_id === course.id))) {
      return 'Accepted in place of an item on the list. Take it off there to archive it.';
    }
    return '';
  };
  return (
    <Stack spacing={1} component="section" aria-label="Your own courses and tasks">
      <Typography variant="subtitle1" component="h3">Your own courses and tasks</Typography>
      <Stack component="ul" spacing={0.5} sx={stripedRows}>
        {open.map((course) => {
          const reason = usedOn(course);
          return (
            <Box component="li" key={course.id} sx={managementRow}>
              <Box sx={{ flex: '1 1 220px', minWidth: 0 }}>
                <ItemTitle course={ownAsCourses({ ...data, own_courses: [course] })[0]} onOpen={busy ? undefined : () => onEdit(course)} />
                {reason && <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>{reason}</Typography>}
              </Box>
              <Stack direction="row" spacing={1} sx={{
                flexShrink: 0
              }}>
                <ManagementButton variant="outlined" disabled={busy} aria-label={`Edit ${course.name}`} onClick={() => onEdit(course)}>Edit</ManagementButton>
                <ManagementButton variant="outlined" disabled={busy || Boolean(reason)} aria-label={`Archive ${course.name}`}
                  onClick={() => onArchive(course)}>Archive</ManagementButton>
              </Stack>
            </Box>
          );
        })}
      </Stack>
    </Stack>
  );
}

// ========== MANAGE > TRAINING ==========
type ListDialog = { kind: 'add' } | { kind: 'remove'; row: TeamTrainingRequirement } | { kind: 'startOver' }
  | { kind: 'accepts'; row: TeamTrainingRequirement } | { kind: 'editOwn'; course: TeamTrainingOwnCourse; draft: OwnDraft }
  | { kind: 'archiveOwn'; course: TeamTrainingOwnCourse };

export default function TrainingTab({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadTraining, 'Could not load the training list.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [dialog, setDialog] = useState<ListDialog>();
  const [choosing, setChoosing] = useState(false);
  const hints = useTeamHints(teamId);
  // Which levels are open. Null until the user opens or closes one: until then the first level is
  // open (manageOpenLevels). A level stays as the user left it across reloads, so moving or editing a
  // row never folds its level shut.
  const [openLevels, setOpenLevels] = useState<Set<string> | null>(null);
  if (!data) return <ManagementFeedback error={loadError} label="Loading the training list" />;

  const close = () => { setDialog(undefined); clearError(); };
  const choose = (start: TeamTrainingStart, reason: string) => void run('start', 'Could not apply the starting point.', async () => {
    await teamApi.chooseTrainingStart(teamId, {
      version: data.start_version ?? 1, start, ...(reason.trim() ? { reason: reason.trim() } : {}),
    });
    setChoosing(false);
    reload();
  });

  // Not chosen yet, or Start over confirmed: the four starting points.
  if (!data.start || choosing) {
    return <Stack spacing={2}>
      {error && <TeamError message={error} onReload={() => { clearError(); reload(); }} />}
      <StartingPoints data={data} busy={Boolean(busy)} hint={hintFor(hints, 'training.start')} onChoose={choose} onCancel={choosing ? () => setChoosing(false) : undefined} />
    </Stack>;
  }

  const point = data.starting_points.find((item) => item.key === data.start);
  const groups = groupByLevel(data.requirements);
  const opened = openLevels ?? manageOpenLevels(groups.map((group) => group.level));
  const setLevelOpen = (level: string, open: boolean) => {
    const next = new Set(opened);
    if (open) next.add(level); else next.delete(level);
    setOpenLevels(next);
  };
  const setRequired = (row: TeamTrainingRequirement, required: boolean) =>
    void run(`row-${row.id}`, 'Could not change the course.', async () => {
      await teamApi.updateTrainingRequirement(teamId, row.id, { version: row.version, required });
      reload();
    });
  const remove = (row: TeamTrainingRequirement) => void run(`row-${row.id}`, 'Could not remove it.', async () => {
    await teamApi.removeTrainingRequirement(teamId, row.id, row.version);
    close();
    reload();
  });
  const move = (row: TeamTrainingRequirement, step: -1 | 1) => {
    const ids = moveWithinLevel(data.requirements, row.id, step);
    if (ids) void run(`row-${row.id}`, 'Could not move it.', async () => { await teamApi.orderTrainingRequirements(teamId, ids); reload(); });
  };
  const addTasks = () => void run('tasks', "Could not add the Task Book's tasks.", async () => {
    await teamApi.addTaskBookTasks(teamId);
    reload();
  });
  const saveOwn = (course: TeamTrainingOwnCourse, draft: OwnDraft) => void run('own', 'Could not save.', async () => {
    await teamApi.updateTrainingCourse(teamId, course.id, { version: course.version, ...ownPayload(draft) });
    close();
    reload();
  });
  const archiveOwn = (course: TeamTrainingOwnCourse) => void run('own', 'Could not archive it.', async () => {
    await teamApi.archiveTrainingCourse(teamId, course.id, course.version);
    close();
    reload();
  });

  // One level's rows: name, chips, Required box, move, Also accepted, page link and remove.
  const LevelRows = ({ rows }: { rows: TeamTrainingRequirement[] }) => <>
      <Stack component="ul" spacing={0.5} sx={stripedRows}>
        {rows.map((row, index) => {
          const name = courseName(row.course);
          const accepted = acceptedText(row.accepts);
          return (
            <Box component="li" key={row.id} sx={managementRow}>
              <Box sx={{ flex: '1 1 220px', minWidth: 0 }}>
                <Typography>
                  <TitleLink href={row.course?.url ?? undefined}>
                    {row.course?.code ? <><strong>{row.course.code}</strong> {row.course.title}</> : <strong>{row.course?.title ?? name}</strong>}
                  </TitleLink>
                </Typography>
                {accepted && <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>{accepted}</Typography>}
                {/* One line of chips: Task, what the Task Book calls it, Retired, then a task's category. */}
                <Stack
                  direction="row"
                  spacing={0.5}
                  useFlexGap
                  sx={{
                    flexWrap: "wrap",
                    alignItems: "center",
                    mt: 0.5
                  }}>
                  {isTask(row.course) && <Chip size="small" label="Task" />}
                  {sourceChipLabel(data.start, row.source_designation) && <Chip size="small" variant="outlined" label={sourceChipLabel(data.start, row.source_designation)} />}
                  {row.course?.retired && <Chip size="small" label="Retired" />}
                  {row.course?.category && <Typography variant="body2" sx={{
                    color: "text.secondary"
                  }}>{categoryLabel(row.course.category)}</Typography>}
                </Stack>
              </Box>
              <Stack
                direction="row"
                spacing={0.5}
                useFlexGap
                sx={{
                  alignItems: "center",
                  flexWrap: "wrap"
                }}>
                <FormControlLabel label="Required" sx={{ mr: 0.5, minHeight: 44 }} control={<Checkbox checked={row.required}
                  disabled={Boolean(busy)} onChange={(event) => setRequired(row, event.target.checked)}
                  slotProps={{
                    input: { 'aria-label': `Required: ${name}` }
                  }} />} />
                {/* ---------- Order within the level ---------- */}
                <Tooltip title="Move up"><span><IconButton aria-label={`Move ${name} up`} disabled={Boolean(busy) || index === 0}
                  sx={{ minWidth: 44, minHeight: 44 }} onClick={() => move(row, -1)}><ArrowUpwardIcon /></IconButton></span></Tooltip>
                <Tooltip title="Move down"><span><IconButton aria-label={`Move ${name} down`}
                  disabled={Boolean(busy) || index === rows.length - 1}
                  sx={{ minWidth: 44, minHeight: 44 }} onClick={() => move(row, 1)}><ArrowDownwardIcon /></IconButton></span></Tooltip>
                <Tooltip title="Also accepted"><span><IconButton aria-label={`Also accepted for ${name}`} disabled={Boolean(busy)}
                  sx={{ minWidth: 44, minHeight: 44 }} onClick={() => { clearError(); setDialog({ kind: 'accepts', row }); }}>
                  <SwapHorizIcon /></IconButton></span></Tooltip>
                <CourseLink course={row.course} />
                <Tooltip title="Remove from the list"><span><IconButton aria-label={`Remove ${name} from the list`} color="error"
                  disabled={Boolean(busy)} sx={{ minWidth: 44, minHeight: 44 }}
                  onClick={() => { clearError(); setDialog({ kind: 'remove', row }); }}><DeleteOutlineIcon /></IconButton></span></Tooltip>
              </Stack>
            </Box>
          );
        })}
      </Stack>
  </>;

  return (
    <Stack spacing={2}>
      {/* ========== STARTING POINT AND ACTIONS ========== */}
      <Box sx={{ overflowWrap: 'anywhere' }}>
        <Typography>Started from {point?.name ?? 'a starting point'}.</Typography>
        {data.task_book_edition && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{data.task_book_edition}</Typography>}
        {point?.note && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{point.note}</Typography>}
      </Box>
      {!dialog && error && <TeamError message={error} onReload={() => { clearError(); reload(); }} />}
      {/* Shows once, for a list from the Task Book made before it had tasks. */}
      {data.task_book_tasks_offered && <Box sx={{ overflowWrap: 'anywhere' }}>
        <Typography>The Task Book also lists tasks at each level, such as Serve as Net Control. Add them to your list?</Typography>
        <ManagementButton variant="outlined" busy={busy === 'tasks'} disabled={Boolean(busy)} onClick={addTasks} sx={{ mt: 1 }}>
          Add the Task Book&apos;s tasks</ManagementButton>
      </Box>}
      <Stack direction="row" spacing={1} useFlexGap sx={{
        flexWrap: "wrap"
      }}>
        <ManagementButton variant="contained" disabled={Boolean(busy)} onClick={() => { clearError(); setDialog({ kind: 'add' }); }}>Add course or task</ManagementButton>
        <ManagementButton variant="text" disabled={Boolean(busy)} onClick={() => { clearError(); setDialog({ kind: 'startOver' }); }}>Start over</ManagementButton>
      </Stack>

      {/* ========== THE LIST, BY LEVEL ========== */}
      {data.requirements.length === 0 && <Typography sx={{
        color: "text.secondary"
      }}>Nothing on the list yet. Add what your team asks for.</Typography>}
      {/* Each level folds (DESIGN.md "Folding Form Sections"); a list with no levels shows its rows as they are. */}
      {groups.map((group) => {
        const rows = <LevelRows rows={group.rows} />;
        if (!group.level) return <Stack key="-" component="section" aria-label="Courses">{rows}</Stack>;
        const level = group.level;
        return (
          <FoldingFormSection captionVariant="body2" key={level} id={`training-level-${level.replace(/\W+/g, '-').toLowerCase()}`} title={level}
            summary={levelSummaryText(group.rows)} showLabel="Show" optionCount={group.rows.length} chips={[]}
            expanded={opened.has(level)} onExpandedChange={(open) => setLevelOpen(level, open)}>{rows}</FoldingFormSection>
        );
      })}

      <OwnItems data={data} busy={Boolean(busy)}
        onEdit={(course) => { clearError(); setDialog({ kind: 'editOwn', course, draft: ownDraftFor(course) }); }}
        onArchive={(course) => { clearError(); setDialog({ kind: 'archiveOwn', course }); }} />

      {/* ========== DIALOGS ========== */}
      {dialog?.kind === 'add' && <AddCourseDialog teamId={teamId} data={data} onClose={close}
        onAdded={(level) => { if (level) setLevelOpen(level, true); reload(); }} />}
      {dialog?.kind === 'accepts' && <AcceptsDialog teamId={teamId} data={data} row={dialog.row} onClose={close}
        onSaved={() => { close(); reload(); }} />}
      {dialog?.kind === 'editOwn' && <MemberDialog title={`Edit ${dialog.course.name}`} action="Save" busy={Boolean(busy)} error={error}
        maxWidth="sm" onReload={() => { close(); reload(); }} onClose={close}
        disabled={!dialog.draft.name.trim() || ownProblems(dialog.draft).renewalBad || ownProblems(dialog.draft).urlBad}
        onSubmit={() => saveOwn(dialog.course, dialog.draft)}>
        <OwnItemFields draft={dialog.draft} busy={Boolean(busy)} onChange={(draft) => setDialog({ ...dialog, draft })} />
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Members&apos; records of it stay as they are.</Typography>
      </MemberDialog>}
      {dialog?.kind === 'archiveOwn' && <MemberDialog title={`Archive ${dialog.course.name}?`} action="Archive" color="warning"
        busy={Boolean(busy)} error={error} onReload={() => { close(); reload(); }} onClose={close}
        onSubmit={() => archiveOwn(dialog.course)}>
        <Typography>It leaves the Add window. Members&apos; records of it stay.</Typography>
      </MemberDialog>}
      {dialog?.kind === 'remove' && <MemberDialog title="Remove from the list" action="Remove" color="error" busy={Boolean(busy)}
        error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={() => remove(dialog.row)}>
        <Typography>Remove {courseName(dialog.row.course)}{dialog.row.level ? ` from ${dialog.row.level}` : ''}? Members&apos;
          records of it stay.</Typography>
      </MemberDialog>}
      {dialog?.kind === 'startOver' && <MemberDialog title="Start over" action="Choose a starting point" color="warning"
        busy={Boolean(busy)} onClose={close} onSubmit={() => { close(); setChoosing(true); }}>
        <Typography>The starting point you choose next replaces this list, including anything you added or ticked.
          Members&apos; training records stay.</Typography>
      </MemberDialog>}
    </Stack>
  );
}
