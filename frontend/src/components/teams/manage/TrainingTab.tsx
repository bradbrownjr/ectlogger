import { useState } from 'react';
import {
  Box, Button, Card, CardActions, CardContent, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, IconButton, MenuItem, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import PlaylistAddCheckIcon from '@mui/icons-material/PlaylistAddCheck';
import AdminFilterBar from '../../admin/AdminFilterBar';
import CardActionButton from '../../CardActionButton';
import FoldingFormSection from '../../forms/FoldingFormSection';
import {
  teamApi, type TeamTrainingCourse, type TeamTrainingList, type TeamTrainingRequirement, type TeamTrainingStart,
} from '../../../services/api';
import {
  courseName, courseRef, groupByLevel, sourceChipLabel, matchesCourseSearch, matchesPickerFilter, PICKER_FILTERS,
  pickerFilterFor, sortPickerCourses, type PickerFilter,
} from '../../../utils/teamTraining';
import MemberDialog from '../MemberDialog';
import TeamError from '../TeamError';
import { ManagementButton, ManagementFeedback, managementRow } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';

async function loadTraining(id: number) {
  return (await teamApi.training(id)).data;
}

// The team's own courses as the picker lists them, beside the built-in ones.
const ownAsCourses = (data: TeamTrainingList): TeamTrainingCourse[] => data.own_courses.map((course) => ({
  id: course.id, title: course.name, description: course.description, url: course.url, programs: [],
  renewal_months: course.renewal_months, retired: course.archived,
}));

// ========== COURSE LINK ==========
// The course's own page, in a new tab. Shown disabled when the course has no page.
function CourseLink({ course }: { course?: TeamTrainingCourse | null }) {
  const label = `Open the course page: ${courseName(course)}`;
  if (!course?.url) {
    return <Tooltip title="No course page"><span><IconButton aria-label={`${courseName(course)} has no course page`} disabled
      sx={{ minWidth: 44, minHeight: 44 }}><OpenInNewIcon /></IconButton></span></Tooltip>;
  }
  return <Tooltip title="Course page"><IconButton aria-label={label} component="a" href={course.url} target="_blank"
    rel="noopener noreferrer" sx={{ minWidth: 44, minHeight: 44 }}><OpenInNewIcon /></IconButton></Tooltip>;
}

// ========== STARTING POINTS ==========
// Four cards (DESIGN.md "Card Grids"): each names a starting point, its one line and its source.
function StartingPoints({ data, busy, onChoose, onCancel }: {
  data: TeamTrainingList; busy: boolean; onChoose: (start: TeamTrainingStart) => void; onCancel?: () => void;
}) {
  return <Stack spacing={2}>
    <Typography color="text.secondary">
      Choose where your list starts. You can tick or untick Required on any course, add others, and remove any
      your team does not ask for.
    </Typography>
    {data.start && <Typography color="text.secondary">Choosing a starting point replaces the current list. Members&apos;
      training records stay.</Typography>}
    <Box sx={{ display: 'grid', gap: { xs: 2, sm: 3 },
      gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(max(300px, calc(100% / 6 - 20px)), 1fr))' } }}>
      {data.starting_points.map((point) => <Box key={point.key} sx={{ display: 'flex' }}>
        <Card variant="outlined" sx={{ display: 'flex', flexDirection: 'column', width: '100%' }}>
          <CardContent sx={{ flexGrow: 1, overflowWrap: 'anywhere' }}>
            <Typography variant="h6" component="h3">{point.name}</Typography>
            <Typography sx={{ mt: 1 }}>{point.description}</Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>{point.source}</Typography>
          </CardContent>
          <CardActions disableSpacing sx={{ justifyContent: 'flex-end' }}>
            <CardActionButton icon={<PlaylistAddCheckIcon />} label="Choose" color="primary" disabled={busy}
              tooltip={`Start from ${point.name}`} onClick={() => onChoose(point.key)} />
          </CardActions>
        </Card>
      </Box>)}
    </Box>
    {onCancel && <Box><Button variant="text" onClick={onCancel} disabled={busy} sx={{ minHeight: 44 }}>Keep the current list</Button></Box>}
  </Stack>;
}

// ========== ADD COURSE DIALOG ==========
// Search and one row of program chips (DESIGN.md "Filter Rows"), then a row per course with its own
// Add button. A team's own course is made in the folding section below the list and added at once.
function AddCourseDialog({ teamId, data, onClose, onAdded }: {
  teamId: number; data: TeamTrainingList; onClose: () => void; onAdded: () => void;
}) {
  const levels = groupByLevel(data.requirements).map((group) => group.level).filter((level): level is string => level != null);
  const [level, setLevel] = useState<string>(levels[0] ?? '');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<PickerFilter>(pickerFilterFor(data.start));
  const [ownOpen, setOwnOpen] = useState(false);
  const [own, setOwn] = useState({ name: '', description: '', url: '', renewal: '' });
  const [added, setAdded] = useState<string[]>([]);
  const { busy, error, run } = useManagementMutation();

  const chosenLevel = level || null;
  const listed = new Set(data.requirements.filter((row) => (row.level ?? null) === chosenLevel).map(courseRef));
  const courses = sortPickerCourses([...data.courses, ...ownAsCourses(data).filter((course) => !course.retired)]);
  const shown = courses.filter((course) => matchesPickerFilter(course, filter) && matchesCourseSearch(course, query));
  const renewal = own.renewal.trim() ? Number(own.renewal) : null;
  const renewalBad = renewal != null && (!Number.isInteger(renewal) || renewal < 1 || renewal > 120);
  const urlBad = own.url.trim() !== '' && !/^https?:\/\/\S+$/i.test(own.url.trim());

  const add = (course: TeamTrainingCourse) => void run(courseRef(course), 'Could not add the course.', async () => {
    await teamApi.addTrainingRequirement(teamId, { ...(course.key ? { course_key: course.key } : { course_id: course.id ?? undefined }),
      level: chosenLevel });
    setAdded((current) => [...current, `${chosenLevel}|${courseRef(course)}`]);
  });
  const addOwn = () => void run('own', 'Could not add your course.', async () => {
    const { data: made } = await teamApi.addTrainingCourse(teamId, {
      name: own.name.trim(), description: own.description.trim() || null, url: own.url.trim() || null, renewal_months: renewal,
    });
    await teamApi.addTrainingRequirement(teamId, { course_id: made.id, level: chosenLevel });
    setOwn({ name: '', description: '', url: '', renewal: '' });
    setOwnOpen(false);
    onAdded();
  });
  const close = () => { if (!busy) { if (added.length) onAdded(); onClose(); } };

  return <Dialog open fullWidth maxWidth="md" onClose={close} aria-labelledby="add-course-title">
    <DialogTitle id="add-course-title">Add course</DialogTitle>
    <DialogContent>
      <Stack spacing={2} sx={{ pt: 1 }}>
        {error && <TeamError message={error} />}
        {levels.length > 0 && <TextField select size="small" label="Add to level" value={level} disabled={Boolean(busy)}
          onChange={(event) => setLevel(event.target.value)} sx={{ maxWidth: 260 }}>
          {levels.map((name) => <MenuItem key={name} value={name}>{name}</MenuItem>)}
        </TextField>}
        <Box>
          <AdminFilterBar value={query} onChange={setQuery} placeholder="Search courses…" />
          {/* Quick filters: one row of small chips that scrolls sideways on a phone. */}
          <Stack direction="row" spacing={1} aria-label="Course filters" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5 }}>
            {PICKER_FILTERS.map((item) => <Chip key={item.id} size="small" clickable label={item.label} sx={{ flexShrink: 0 }}
              color={filter === item.id ? 'primary' : 'default'} variant={filter === item.id ? 'filled' : 'outlined'}
              onClick={() => setFilter(item.id)} />)}
          </Stack>
        </Box>
        {shown.length ? <Stack component="ul" spacing={1.5} sx={{ listStyle: 'none', p: 0, m: 0 }}>
          {shown.map((course) => {
            const ref = courseRef(course);
            const onList = listed.has(ref) || added.includes(`${chosenLevel}|${ref}`);
            return <Box component="li" key={ref} sx={managementRow}>
              <Box sx={{ flex: '1 1 240px', minWidth: 0 }}>
                <Typography>
                  {course.code ? <><strong>{course.code}</strong> {course.title}</> : <strong>{course.title}</strong>}
                  {course.retired && <Chip size="small" label="Retired" sx={{ ml: 1 }} />}
                </Typography>
                {course.issuer && <Typography variant="body2" color="text.secondary">{course.issuer}</Typography>}
                {course.description && <Typography variant="body2" color="text.secondary">{course.description}</Typography>}
              </Box>
              <Stack direction="row" alignItems="center" spacing={1} flexShrink={0}>
                <CourseLink course={course} />
                <ManagementButton variant="outlined" busy={busy === ref} disabled={Boolean(busy) || onList}
                  aria-label={onList ? `${courseName(course)} is on the list` : `Add ${courseName(course)}`}
                  onClick={() => add(course)}>{onList ? 'On the list' : 'Add'}</ManagementButton>
              </Stack>
            </Box>;
          })}
        </Stack> : <Typography color="text.secondary">No courses match.</Typography>}

        {/* ========== THE TEAM'S OWN COURSE ========== */}
        <FoldingFormSection id="own-course" title="Add your own course" caption="A course that is not in the list above."
          optionCount={4} chips={[]} expanded={ownOpen} onExpandedChange={setOwnOpen}>
          <Stack spacing={2}>
            <TextField label="Name" required value={own.name} disabled={Boolean(busy)} inputProps={{ maxLength: 120 }}
              onChange={(event) => setOwn({ ...own, name: event.target.value })} />
            <TextField label="Description" multiline minRows={2} value={own.description} disabled={Boolean(busy)}
              inputProps={{ maxLength: 300 }} onChange={(event) => setOwn({ ...own, description: event.target.value })} />
            <TextField label="Link" value={own.url} disabled={Boolean(busy)} inputProps={{ maxLength: 500 }} error={urlBad}
              helperText={urlBad ? 'The link must start with http:// or https://' : 'The course page, if it has one.'}
              onChange={(event) => setOwn({ ...own, url: event.target.value })} />
            <TextField label="Renews every (months)" value={own.renewal} disabled={Boolean(busy)} error={renewalBad}
              inputProps={{ inputMode: 'numeric', maxLength: 3 }}
              helperText={renewalBad ? 'Enter a number of months from 1 to 120.' : 'Leave blank if it never expires.'}
              onChange={(event) => setOwn({ ...own, renewal: event.target.value })} />
            <Box><ManagementButton variant="contained" busy={busy === 'own'}
              disabled={Boolean(busy) || !own.name.trim() || renewalBad || urlBad} onClick={addOwn}>Add your course</ManagementButton></Box>
          </Stack>
        </FoldingFormSection>
      </Stack>
    </DialogContent>
    <DialogActions>
      <Button variant="contained" onClick={close} disabled={Boolean(busy)} sx={{ minHeight: 44 }}>Done</Button>
    </DialogActions>
  </Dialog>;
}

// ========== MANAGE > TRAINING ==========
type ListDialog = { kind: 'add' } | { kind: 'remove'; row: TeamTrainingRequirement } | { kind: 'startOver' };

export default function TrainingTab({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadTraining, 'Could not load the training list.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [dialog, setDialog] = useState<ListDialog>();
  const [choosing, setChoosing] = useState(false);
  if (!data) return <ManagementFeedback error={loadError} label="Loading the training list" />;

  const close = () => { setDialog(undefined); clearError(); };
  const choose = (start: TeamTrainingStart) => void run('start', 'Could not apply the starting point.', async () => {
    await teamApi.chooseTrainingStart(teamId, { version: data.start_version ?? 1, start });
    setChoosing(false);
    reload();
  });

  // Not chosen yet, or Start over confirmed: the four starting points.
  if (!data.start || choosing) {
    return <Stack spacing={2}>
      {error && <TeamError message={error} onReload={() => { clearError(); reload(); }} />}
      <StartingPoints data={data} busy={Boolean(busy)} onChoose={choose} onCancel={choosing ? () => setChoosing(false) : undefined} />
    </Stack>;
  }

  const point = data.starting_points.find((item) => item.key === data.start);
  const setRequired = (row: TeamTrainingRequirement, required: boolean) =>
    void run(`row-${row.id}`, 'Could not change the course.', async () => {
      await teamApi.updateTrainingRequirement(teamId, row.id, { version: row.version, required });
      reload();
    });
  const remove = (row: TeamTrainingRequirement) => void run(`row-${row.id}`, 'Could not remove the course.', async () => {
    await teamApi.removeTrainingRequirement(teamId, row.id, row.version);
    close();
    reload();
  });

  return <Stack spacing={2}>
    {/* ========== STARTING POINT AND ACTIONS ========== */}
    <Box sx={{ overflowWrap: 'anywhere' }}>
      <Typography>Started from {point?.name ?? 'a starting point'}.</Typography>
      {data.task_book_edition && <Typography variant="body2" color="text.secondary">{data.task_book_edition}</Typography>}
      {point?.note && <Typography variant="body2" color="text.secondary">{point.note}</Typography>}
    </Box>
    {!dialog && error && <TeamError message={error} onReload={() => { clearError(); reload(); }} />}
    <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
      <ManagementButton variant="contained" disabled={Boolean(busy)} onClick={() => { clearError(); setDialog({ kind: 'add' }); }}>Add course</ManagementButton>
      <ManagementButton variant="text" disabled={Boolean(busy)} onClick={() => { clearError(); setDialog({ kind: 'startOver' }); }}>Start over</ManagementButton>
    </Stack>

    {/* ========== THE LIST, BY LEVEL ========== */}
    {data.requirements.length === 0 && <Typography color="text.secondary">No courses yet. Add the ones your team asks for.</Typography>}
    {groupByLevel(data.requirements).map((group) => <Stack key={group.level ?? '-'} spacing={1} component="section"
      aria-label={group.level ?? 'Courses'}>
      {group.level && <Typography variant="subtitle1" component="h3">{group.level}</Typography>}
      <Stack component="ul" spacing={1} sx={{ listStyle: 'none', p: 0, m: 0 }}>
        {group.rows.map((row) => {
          const name = courseName(row.course);
          return <Box component="li" key={row.id} sx={managementRow}>
            <Box sx={{ flex: '1 1 220px', minWidth: 0 }}>
              <Typography>
                {row.course?.code ? <><strong>{row.course.code}</strong> {row.course.title}</> : <strong>{row.course?.title ?? name}</strong>}
              </Typography>
              <Stack direction="row" spacing={0.5} useFlexGap flexWrap="wrap" sx={{ mt: 0.5 }}>
                {sourceChipLabel(data.start, row.source_designation) && <Chip size="small" variant="outlined" label={sourceChipLabel(data.start, row.source_designation)} />}
                {row.course?.retired && <Chip size="small" label="Retired" />}
              </Stack>
            </Box>
            <Stack direction="row" alignItems="center" spacing={0.5} flexShrink={0}>
              <FormControlLabel label="Required" sx={{ mr: 0.5, minHeight: 44 }} control={<Checkbox checked={row.required}
                disabled={Boolean(busy)} inputProps={{ 'aria-label': `Required: ${name}` }}
                onChange={(event) => setRequired(row, event.target.checked)} />} />
              <CourseLink course={row.course} />
              <Tooltip title="Remove from the list"><span><IconButton aria-label={`Remove ${name} from the list`} color="error"
                disabled={Boolean(busy)} sx={{ minWidth: 44, minHeight: 44 }}
                onClick={() => { clearError(); setDialog({ kind: 'remove', row }); }}><DeleteOutlineIcon /></IconButton></span></Tooltip>
            </Stack>
          </Box>;
        })}
      </Stack>
    </Stack>)}

    {/* ========== DIALOGS ========== */}
    {dialog?.kind === 'add' && <AddCourseDialog teamId={teamId} data={data} onClose={close} onAdded={reload} />}
    {dialog?.kind === 'remove' && <MemberDialog title="Remove from the list" action="Remove" color="error" busy={Boolean(busy)}
      error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={() => remove(dialog.row)}>
      <Typography>Remove {courseName(dialog.row.course)}{dialog.row.level ? ` from ${dialog.row.level}` : ''}? Members&apos;
        records of it stay.</Typography>
    </MemberDialog>}
    {dialog?.kind === 'startOver' && <MemberDialog title="Start over" action="Choose a starting point" color="warning"
      busy={Boolean(busy)} onClose={close} onSubmit={() => { close(); setChoosing(true); }}>
      <Typography>The starting point you choose next replaces this list, including any courses you added or ticked.
        Members&apos; training records stay.</Typography>
    </MemberDialog>}
  </Stack>;
}
