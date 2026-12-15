import { useCallback, useEffect, useRef, useState } from 'react';
import { Autocomplete, Box, Button, Chip, IconButton, Link, Stack, TextField, Tooltip, Typography } from '@mui/material';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import {
  teamApi, type TeamMemberTraining, type TeamTrainingCourse, type TeamTrainingList, type TeamTrainingRecord,
} from '../../services/api';
import { localDate, memberError } from '../../utils/teams';
import { courseName, courseRef, groupByLevel, levelProgressText, notRecorded, recordDetail } from '../../utils/teamTraining';
import MemberDialog from './MemberDialog';
import { MemberDateField, recordDate } from './MemberFields';
import TeamError from './TeamError';

type Dialog =
  | { kind: 'add' }
  | { kind: 'edit'; record: TeamTrainingRecord }
  | { kind: 'remove'; record: TeamTrainingRecord };

interface Draft { course: TeamTrainingCourse | null; completed_on: string; certificate_number: string; note: string }

// ========== COURSE NAME ==========
// The course's short name, linked to its page when it has one.
function CourseName({ course }: { course?: TeamTrainingCourse | null }) {
  const name = courseName(course);
  return course?.url
    ? <Link href={course.url} target="_blank" rel="noopener noreferrer">{name}</Link>
    : <>{name}</>;
}

// ========== ADD OR EDIT DIALOG ==========
// A course from the team's list or the catalog (on add only), the date it was completed (blank when
// not known), the certificate number, and for staff the note.
function RecordDialog({ record, courses, staff, busy, error, onSubmit, onClose, onReload }: {
  record?: TeamTrainingRecord; courses: TeamTrainingCourse[]; staff: boolean; busy: boolean; error: string;
  onSubmit: (draft: Draft) => void; onClose: () => void; onReload: () => void;
}) {
  const current = record ? courses.find((course) => courseRef(course) === courseRef(record)) ?? null : null;
  const [draft, setDraft] = useState<Draft>({
    course: current, completed_on: record?.completed_on ?? '', certificate_number: record?.certificate_number ?? '',
    note: record?.note ?? '',
  });
  const future = draft.completed_on > localDate();
  return <MemberDialog title={record ? `Edit ${courseName(current)}` : 'Add training'} action={record ? 'Save' : 'Add'}
    busy={busy} error={error} onReload={onReload} disabled={!draft.course || future} onClose={onClose} onSubmit={() => onSubmit(draft)}>
    {!record && <Autocomplete options={courses} value={draft.course} disabled={busy}
      getOptionLabel={(course) => (course.code ? `${course.code} ${course.title}` : course.title)}
      isOptionEqualToValue={(a, b) => courseRef(a) === courseRef(b)}
      onChange={(_event, course) => setDraft({ ...draft, course })}
      renderInput={(params) => <TextField {...params} required label="Course" />} />}
    <MemberDateField label="Date completed" value={draft.completed_on} disabled={busy} error={future}
      helperText={future ? 'The date can’t be in the future.' : 'Leave blank if you don’t know.'}
      onChange={(event) => setDraft({ ...draft, completed_on: event.target.value })} />
    <TextField label="Certificate number" fullWidth value={draft.certificate_number} disabled={busy} inputProps={{ maxLength: 60 }}
      onChange={(event) => setDraft({ ...draft, certificate_number: event.target.value })} />
    {staff && <TextField label="Note" fullWidth multiline minRows={2} value={draft.note} disabled={busy} inputProps={{ maxLength: 500 }}
      helperText="Only team staff can read this." onChange={(event) => setDraft({ ...draft, note: event.target.value })} />}
  </MemberDialog>;
}

// ========== TRAINING SECTION ==========
// A member's training: progress per level, each record, and the required courses with no record.
// Staff over the record and the member on their own record read it; nothing shows for a team that
// never chose its training and holds no records. Each change is its own request at the record's
// version, like issued items.
export default function MemberTraining({ teamId, memberId, heading = 'h2', onChanged }: {
  teamId: number; memberId: number; heading?: 'h2' | 'h3'; onChanged?: () => void;
}) {
  const [data, setData] = useState<TeamMemberTraining>();
  const [list, setList] = useState<TeamTrainingList | null>(null);
  const [loadError, setLoadError] = useState('');
  const [revision, setRevision] = useState(0);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);

  useEffect(() => {
    let active = true;
    teamApi.memberTraining(teamId, memberId).then(({ data: result }) => { if (active) { setData(result); setLoadError(''); } })
      .catch((err) => { if (active) setLoadError(memberError(err, 'Could not load training.').message); });
    // The list gives the Not recorded lines and the course picker. A viewer who can't read it
    // (a former member on their own record) still sees their records.
    teamApi.training(teamId).then(({ data: result }) => { if (active) setList(result); }).catch(() => { if (active) setList(null); });
    return () => { active = false; };
  }, [teamId, memberId, revision]);
  const reload = useCallback(() => { setError(''); setDialog(null); setRevision((value) => value + 1); }, []);

  if (loadError) return <TeamError message={loadError} onReload={reload} />;
  if (!data || (!data.start && !data.records.length)) return null;

  const staff = data.may_check;
  const known = new Map<string, TeamTrainingCourse>();
  for (const course of [...data.courses, ...(list?.courses ?? []), ...(list?.requirements ?? []).map((row) => row.course)]) {
    if (course && !known.has(courseRef(course))) known.set(courseRef(course), course);
  }
  const courseFor = (item: { course_key?: string | null; course_id?: number | null }) => known.get(courseRef(item));
  // The picker: the team's list first, then the rest of the catalog and the team's open courses.
  const listed = (list?.requirements ?? []).map((row) => row.course).filter((course): course is TeamTrainingCourse => Boolean(course));
  const ownOpen = (list?.own_courses ?? []).filter((course) => !course.archived).map((course): TeamTrainingCourse => ({
    id: course.id, title: course.name, description: course.description, url: course.url, programs: [], retired: false,
  }));
  const pickable = [...new Map([...listed, ...(list?.courses ?? []), ...ownOpen].map((course) => [courseRef(course), course])).values()];
  const reported = data.records.some((record) => record.status === 'reported');
  const levels = groupByLevel(list?.requirements ?? []);

  const submit = async (call: () => Promise<unknown>, fallback: string) => {
    if (working.current) return;
    working.current = true;
    setBusy(true); setError('');
    try {
      await call();
      setDialog(null);
      setRevision((value) => value + 1);
      onChanged?.();
    } catch (err) {
      setError(memberError(err, fallback).message);
    } finally {
      working.current = false;
      setBusy(false);
    }
  };
  const fields = (draft: Draft) => ({
    completed_on: draft.completed_on || null, certificate_number: draft.certificate_number.trim() || null,
    ...(staff ? { note: draft.note.trim() || null } : {}),
  });
  const open = (next: Dialog) => { setError(''); setDialog(next); };
  const close = () => { if (!busy) { setError(''); setDialog(null); } };
  const dialogProps = { busy, error, onClose: close, onReload: reload };
  const iconAction = (record: TeamTrainingRecord, label: string, icon: JSX.Element, onClick: () => void, color?: 'error' | 'success') =>
    <Tooltip title={label}><span><IconButton aria-label={`${label}: ${courseName(courseFor(record))}`} color={color} disabled={busy}
      onClick={onClick} sx={{ minWidth: 44, minHeight: 44 }}>{icon}</IconButton></span></Tooltip>;

  return <Stack spacing={1} component="section" aria-label="Training" sx={{ minWidth: 0 }}>
    <Typography variant="subtitle1" component={heading}>Training</Typography>

    {/* ========== PROGRESS PER LEVEL ========== */}
    {data.levels.length > 0 && <Box>
      {data.levels.map((level) => <Typography key={`${level.level_order}-${level.level ?? ''}`}>{levelProgressText(level)}</Typography>)}
    </Box>}

    {/* ========== RECORDS ========== */}
    {data.records.length ? data.records.map((record) => <Stack key={record.id} direction="row" alignItems="center"
      justifyContent="space-between" spacing={1}>
      <Box sx={{ overflowWrap: 'anywhere', minWidth: 0 }}>
        <Typography color={record.current ? undefined : 'text.secondary'}>
          <CourseName course={courseFor(record)} /> · {recordDetail(record, recordDate)}
          {record.status === 'reported' && <Chip size="small" variant="outlined" label="Reported" sx={{ ml: 1 }} />}
          {record.current && record.due_soon && <Chip size="small" color="warning" variant="outlined" label="Due soon" sx={{ ml: 1 }} />}
        </Typography>
        {record.certificate_number && <Typography variant="body2" color="text.secondary">Certificate {record.certificate_number}</Typography>}
        {record.note && <Typography variant="body2" color="text.secondary">{record.note}</Typography>}
      </Box>
      <Stack direction="row" flexShrink={0}>
        {staff && record.status === 'reported' && iconAction(record, 'Mark checked', <CheckCircleOutlineIcon />,
          () => void submit(() => teamApi.checkTrainingRecord(teamId, memberId, record.id, data.version), 'Could not mark it checked.'), 'success')}
        {record.may_change && iconAction(record, 'Edit', <EditOutlinedIcon />, () => open({ kind: 'edit', record }))}
        {record.may_change && iconAction(record, 'Remove', <DeleteOutlineIcon />, () => open({ kind: 'remove', record }), 'error')}
      </Stack>
    </Stack>) : <Typography color="text.secondary">No training recorded.</Typography>}

    {/* ========== REQUIRED COURSES WITH NO RECORD ========== */}
    {levels.map((group) => notRecorded(group.rows, data.records).map((row) => <Box key={row.id} sx={{ overflowWrap: 'anywhere' }}>
      <Typography><CourseName course={row.course} /> · Not recorded{group.level ? ` (${group.level})` : ''}</Typography>
      {row.course?.description && <Typography variant="body2" color="text.secondary">{row.course.description}</Typography>}
    </Box>))}

    {/* ========== ACTIONS ========== */}
    {(data.may_add || (staff && reported)) && <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
      {data.may_add && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }} onClick={() => open({ kind: 'add' })}>Add training</Button>}
      {staff && reported && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }}
        onClick={() => void submit(() => teamApi.checkAllTraining(teamId, memberId, data.version), 'Could not mark them checked.')}>Mark all checked</Button>}
    </Stack>}
    {error && !dialog && <TeamError message={error} onReload={reload} />}

    {dialog?.kind === 'add' && <RecordDialog courses={pickable} staff={staff} {...dialogProps}
      onSubmit={(draft) => void submit(() => teamApi.addTrainingRecord(teamId, memberId, {
        version: data.version, ...(draft.course?.key ? { course_key: draft.course.key } : { course_id: draft.course?.id ?? undefined }),
        ...fields(draft),
      }), 'Could not add the training.')} />}
    {dialog?.kind === 'edit' && <RecordDialog record={dialog.record} courses={[...known.values()]} staff={staff} {...dialogProps}
      onSubmit={(draft) => void submit(() => teamApi.updateTrainingRecord(teamId, memberId, dialog.record.id, {
        version: data.version, ...fields(draft),
      }), 'Could not save the training.')} />}
    {dialog?.kind === 'remove' && <MemberDialog title="Remove this record?" action="Remove" color="error" {...dialogProps}
      onSubmit={() => void submit(() => teamApi.removeTrainingRecord(teamId, memberId, dialog.record.id, data.version), 'Could not remove the record.')}>
      <Typography>{courseName(courseFor(dialog.record))} · {recordDetail(dialog.record, recordDate)}</Typography>
      <Typography variant="body2" color="text.secondary">Remove a record entered by mistake. A course taken again gets a new record.</Typography>
    </MemberDialog>}
  </Stack>;
}
