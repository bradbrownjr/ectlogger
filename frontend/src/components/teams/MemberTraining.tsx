import { useCallback, useEffect, useRef, useState, type ReactElement } from 'react';
import {
  Autocomplete, Box, Button, Chip, FormControlLabel, IconButton, Radio, RadioGroup, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import AttachFileIcon from '@mui/icons-material/AttachFile';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutlineOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import {
  teamApi, type TeamMemberTraining, type TeamTrainingCertificate, type TeamTrainingCourse, type TeamTrainingLevelOutcome,
  type TeamTrainingLevelRecord, type TeamTrainingList, type TeamTrainingRecord, type TeamTrainingRequirement,
} from '../../services/api';
import { activityPath } from '../../utils/activities';
import { blobErrorMessage, saveBlob } from '../../utils/teamExport';
import { formatFileSize, libraryDownloadName } from '../../utils/teamLibrary';
import { localDate, memberError } from '../../utils/teams';
import {
  CERTIFICATE_ACCEPT, CERTIFICATE_HINT, certificateProblem, checkedText, courseName, courseRef, groupByLevel, isTask,
  LEVEL_OUTCOME_LABELS, levelProgressSummary, levelProgressText, memberOpenLevels, recordDetail, requiredDoneText, rowRefs,
  TASK_BOOK_LEVELS,
} from '../../utils/teamTraining';
import FoldingFormSection from '../forms/FoldingFormSection';
import TitleLink from '../shared/TitleLink';
import FilePicker from './library/FilePicker';
import { stripedRows } from './manage/ManagementControls';
import MemberDialog from './MemberDialog';
import { MemberDateField, recordDate } from './MemberFields';
import TeamError from './TeamError';

type Dialog =
  | { kind: 'add' }
  | { kind: 'edit'; record: TeamTrainingRecord }
  | { kind: 'remove'; record: TeamTrainingRecord }
  | { kind: 'task'; row: TeamTrainingRequirement }
  | { kind: 'level'; level: string; record?: TeamTrainingLevelRecord }
  | { kind: 'removeLevel'; record: TeamTrainingLevelRecord };

interface Draft {
  course: TeamTrainingCourse | null; completed_on: string; certificate_number: string; note: string;
  /** A certificate file to attach (or to replace the one there) when the dialog is saved. */
  file: File | null;
  /** Take the record's certificate off when the dialog is saved. */
  removeCertificate: boolean;
}

// ========== COURSE NAME ==========
// The course's short name, linked to its page when it has one.
function CourseName({ course }: { course?: TeamTrainingCourse | null }) {
  return <TitleLink href={course?.url ?? undefined}>{courseName(course)}</TitleLink>;
}

// The record's fields saved but its certificate file did not: the message is shown as written.
class CertificateNotSaved extends Error {}

// ========== CERTIFICATE FILE ==========
// In the add and edit dialogs: attach a certificate (a PDF or a photo of a paper one), or replace or
// remove the one there. Nothing is sent until the dialog is saved. The library's file picker, with
// the certificate's types (backend app/teams/library.py CERTIFICATE_TYPES).
function CertificateField({ current, file, remove, busy, onPick, onRemove, onKeep }: {
  current?: TeamTrainingCertificate | null; file: File | null; remove: boolean; busy: boolean;
  onPick: (file: File | null) => void; onRemove: () => void; onKeep: () => void;
}) {
  return <Stack spacing={1} component="section" aria-label="Certificate file">
    <Typography variant="subtitle2" component="h3">Certificate file</Typography>
    {/* Shows when Remove certificate was clicked: undone by Keep it, or by choosing a file. */}
    {remove ? <>
      <Typography>{current?.file_name} will be removed when you save.</Typography>
      <Box><Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }} onClick={onKeep}>Keep it</Button></Box>
    </> : <>
      <FilePicker file={file} current={current} problem={certificateProblem(file)} busy={busy} progress={null} onPick={onPick}
        accept={CERTIFICATE_ACCEPT} hint={CERTIFICATE_HINT} chooseLabel={current ? 'Replace' : 'Attach certificate'} />
      {current && !file && <Box><Button variant="outlined" color="error" disabled={busy} sx={{ minHeight: 44 }}
        onClick={onRemove}>Remove certificate</Button></Box>}
    </>}
  </Stack>;
}

// ========== ADD OR EDIT DIALOG ==========
// A course from the team's list or the catalog (on add only), the date it was completed (blank when
// not known), the certificate number, for staff the note, and the certificate file.
function RecordDialog({ record, courses, staff, busy, error, onSubmit, onClose, onReload }: {
  record?: TeamTrainingRecord; courses: TeamTrainingCourse[]; staff: boolean; busy: boolean; error: string;
  onSubmit: (draft: Draft) => void; onClose: () => void; onReload: () => void;
}) {
  const current = record ? courses.find((course) => courseRef(course) === courseRef(record)) ?? null : null;
  const [draft, setDraft] = useState<Draft>({
    course: current, completed_on: record?.completed_on ?? '', certificate_number: record?.certificate_number ?? '',
    note: record?.note ?? '', file: null, removeCertificate: false,
  });
  const future = draft.completed_on > localDate();
  const badFile = Boolean(certificateProblem(draft.file));
  return (
    <MemberDialog title={record ? `Edit ${current?.title && isTask(current) ? current.title : courseName(current)}` : 'Add training'} action={record ? 'Save' : 'Add'}
      busy={busy} error={error} onReload={onReload} disabled={!draft.course || future || badFile} onClose={onClose} onSubmit={() => onSubmit(draft)}>
      {!record && <Autocomplete options={courses} value={draft.course} disabled={busy}
        getOptionLabel={(course) => (course.code ? `${course.code} ${course.title}` : course.title)}
        isOptionEqualToValue={(a, b) => courseRef(a) === courseRef(b)}
        onChange={(_event, course) => setDraft({ ...draft, course })}
        renderInput={(params) => <TextField {...params} required label="Course" />} />}
      <MemberDateField label={isTask(draft.course) ? 'Date done' : 'Date completed'} value={draft.completed_on} disabled={busy} error={future}
        helperText={future ? 'The date can’t be in the future.' : 'Leave blank if you don’t know.'}
        onChange={(event) => setDraft({ ...draft, completed_on: event.target.value })} />
      {/* A task has no certificate. */}
      {!isTask(draft.course) && <TextField label="Certificate number" fullWidth value={draft.certificate_number} disabled={busy}
        onChange={(event) => setDraft({ ...draft, certificate_number: event.target.value })} slotProps={{
        htmlInput: { maxLength: 60 }
      }} />}
      {staff && <TextField label="Note" fullWidth multiline minRows={2} value={draft.note} disabled={busy} helperText="Only team staff can read this."
        onChange={(event) => setDraft({ ...draft, note: event.target.value })} slotProps={{
        htmlInput: { maxLength: 500 }
      }} />}
      <CertificateField current={record?.certificate} file={draft.file} remove={draft.removeCertificate} busy={busy}
        onPick={(file) => setDraft({ ...draft, file, removeCertificate: false })}
        onRemove={() => setDraft({ ...draft, file: null, removeCertificate: true })}
        onKeep={() => setDraft({ ...draft, removeCertificate: false })} />
    </MemberDialog>
  );
}

// ========== TASK DIALOG ==========
// Staff sign a task off (as checked); the member says they have done it (as reported). The date
// starts at today and can be changed; staff may add a note.
function TaskDialog({ task, staff, busy, error, onSubmit, onClose, onReload }: {
  task: string; staff: boolean; busy: boolean; error: string;
  onSubmit: (draft: { completed_on: string; note: string }) => void; onClose: () => void; onReload: () => void;
}) {
  const [draft, setDraft] = useState({ completed_on: localDate(), note: '' });
  const future = draft.completed_on > localDate();
  return (
    <MemberDialog title={staff ? `Sign off ${task}` : task} action={staff ? 'Sign off' : 'I’ve done this'} busy={busy}
      error={error} onReload={onReload} disabled={future} onClose={onClose} onSubmit={() => onSubmit(draft)}>
      {!staff && <Typography>Team staff sign it off once they have checked.</Typography>}
      <MemberDateField label="Date done" value={draft.completed_on} disabled={busy} error={future}
        helperText={future ? 'The date can’t be in the future.' : 'Leave blank if you don’t know.'}
        onChange={(event) => setDraft({ ...draft, completed_on: event.target.value })} />
      {staff && <TextField label="Note" fullWidth multiline minRows={2} value={draft.note} disabled={busy} helperText="Only team staff can read this."
        onChange={(event) => setDraft({ ...draft, note: event.target.value })} slotProps={{
        htmlInput: { maxLength: 500 }
      }} />}
    </MemberDialog>
  );
}

// ========== LEVEL SIGN-OFF DIALOG ==========
// The Task Book's level completion record (pp. 8, 12, 14): the date, the outcome in the book's words,
// and comments the member can read. Signing is allowed whatever the list shows.
interface LevelDraft { signed_on: string; outcome: TeamTrainingLevelOutcome; comments: string }

function LevelDialog({ level, record, progress, own, busy, error, onSubmit, onClose, onReload }: {
  level: string; record?: TeamTrainingLevelRecord; progress: string; own: boolean; busy: boolean; error: string;
  onSubmit: (draft: LevelDraft) => void; onClose: () => void; onReload: () => void;
}) {
  const [draft, setDraft] = useState<LevelDraft>({
    signed_on: record?.signed_on ?? localDate(), outcome: record?.outcome ?? 'recommended', comments: record?.comments ?? '',
  });
  const future = draft.signed_on > localDate();
  return (
    <MemberDialog title={record ? `Edit the ${level} sign-off` : `Sign off ${level}`} action={record ? 'Save' : 'Sign off'}
      busy={busy} error={error} onReload={onReload} disabled={!draft.signed_on || future} maxWidth="sm"
      onClose={onClose} onSubmit={() => onSubmit(draft)}>
      {progress && <Typography>{level}: {progress}.</Typography>}
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        The Task Book: &ldquo;the approving EC should meet/exceed the qualifications for each level they are signing off on.&rdquo;
      </Typography>
      {/* A hint only, on the signer's own record: it never blocks the sign-off (5.20). */}
      {own && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        The ARES Plan (p. 7) says an EC&rsquo;s own training is verified by the SEC or the SEC&rsquo;s designee.
      </Typography>}
      <MemberDateField label="Date" required value={draft.signed_on} disabled={busy} error={future}
        helperText={future ? 'The date can’t be in the future.' : undefined}
        onChange={(event) => setDraft({ ...draft, signed_on: event.target.value })} />
      <RadioGroup value={draft.outcome} aria-label="Outcome"
        onChange={(event) => setDraft({ ...draft, outcome: event.target.value as TeamTrainingLevelOutcome })}>
        {(Object.keys(LEVEL_OUTCOME_LABELS) as TeamTrainingLevelOutcome[]).map((key) => <FormControlLabel key={key} value={key}
          control={<Radio disabled={busy} />} label={LEVEL_OUTCOME_LABELS[key]} sx={{ minHeight: 44 }} />)}
      </RadioGroup>
      <TextField label="Comments" fullWidth multiline minRows={2} value={draft.comments} disabled={busy} helperText="The member can read these."
        onChange={(event) => setDraft({ ...draft, comments: event.target.value })} slotProps={{
        htmlInput: { maxLength: 500 }
      }} />
    </MemberDialog>
  );
}

// ========== TRAINING SECTION ==========
// A member's training: their Task Book level, progress per level, level sign-offs, each course record,
// the required courses with no record, and the list's tasks under their level.
// Staff over the record and the member on their own record read it; nothing shows for a team that
// never chose its training and holds no records. Each change is its own request at the record's
// version, like issued items.
export default function MemberTraining({ teamId, memberId, own = false, heading = 'h2', onChanged }: {
  teamId: number; memberId: number;
  /** The viewer's own record: the level sign-off dialog adds the ARES Plan's note on verifying an EC's training. */
  own?: boolean;
  heading?: 'h2' | 'h3'; onChanged?: () => void;
}) {
  const [data, setData] = useState<TeamMemberTraining>();
  // undefined while loading; null when this viewer can't read the list.
  const [list, setList] = useState<TeamTrainingList | null>();
  // Which levels are open: decided once when both reads arrive (memberOpenLevels), then the user's.
  const [openLevels, setOpenLevels] = useState<Set<string> | null>(null);
  const [loadError, setLoadError] = useState('');
  const [revision, setRevision] = useState(0);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const working = useRef(false);
  // The record whose certificate is downloading, so its paperclip waits.
  const [downloading, setDownloading] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    teamApi.memberTraining(teamId, memberId).then(({ data: result }) => { if (active) { setData(result); setLoadError(''); } })
      .catch((err) => { if (active) setLoadError(memberError(err, 'Could not load training.').message); });
    // The list gives the Not recorded lines and the course picker. A viewer who can't read it
    // (a former member on their own record) still sees their records.
    teamApi.training(teamId).then(({ data: result }) => { if (active) setList(result); }).catch(() => { if (active) setList(null); });
    return () => { active = false; };
  }, [teamId, memberId, revision]);
  useEffect(() => {
    if (openLevels || !data || list === undefined) return;
    setOpenLevels(memberOpenLevels(groupByLevel(list?.requirements ?? []).map((group) => group.level), {
      taskBook: data.start === 'ares_task_book', progress: data.levels, signed: data.level_records ?? [],
    }));
  }, [openLevels, data, list]);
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
  const levelRecords = data.level_records ?? [];
  const unsigned = data.may_sign_levels ? TASK_BOOK_LEVELS.filter((level) => !levelRecords.some((r) => r.level === level)) : [];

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
      setError(err instanceof CertificateNotSaved ? err.message : memberError(err, fallback).message);
    } finally {
      working.current = false;
      setBusy(false);
    }
  };
  // Save the dialog's certificate change after the record's own fields. The fields are already saved
  // if this fails, so the message says so and the page reloads for the record's new version; the
  // dialog stays open to try again.
  const certificateStep = async (recordId: number, draft: Draft, version: number) => {
    if (!draft.file && !draft.removeCertificate) return;
    try {
      if (draft.file) await teamApi.putTrainingCertificate(teamId, memberId, recordId, draft.file, version);
      else await teamApi.removeTrainingCertificate(teamId, memberId, recordId, version);
    } catch (err) {
      setRevision((value) => value + 1);
      throw new CertificateNotSaved(`The training was saved, but not the certificate file. ${memberError(err, 'Could not save the file.').message}`);
    }
  };
  const downloadCertificate = async (record: TeamTrainingRecord) => {
    if (downloading !== null || !record.certificate) return;
    setDownloading(record.id); setError('');
    try {
      const response = await teamApi.downloadTrainingCertificate(teamId, memberId, record.id);
      saveBlob(response.data, libraryDownloadName(record.certificate.file_name));
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the certificate.'));
    } finally {
      setDownloading(null);
    }
  };
  const fields = (draft: Draft) => ({
    completed_on: draft.completed_on || null, certificate_number: draft.certificate_number.trim() || null,
    ...(staff ? { note: draft.note.trim() || null } : {}),
  });
  const open = (next: Dialog) => { setError(''); setDialog(next); };
  const close = () => { if (!busy) { setError(''); setDialog(null); } };
  const dialogProps = { busy, error, onClose: close, onReload: reload };
  const iconAction = (record: TeamTrainingRecord, label: string, icon: ReactElement, onClick: () => void, color?: 'error' | 'success') =>
    <Tooltip title={label}><span><IconButton aria-label={`${label}: ${courseName(courseFor(record))}`} color={color} disabled={busy}
      onClick={onClick} sx={{ minWidth: 44, minHeight: 44 }}>{icon}</IconButton></span></Tooltip>;
  // Shows only on a record with a certificate: downloads the file, named as uploaded.
  const certificateAction = (record: TeamTrainingRecord) => record.certificate
    && <Tooltip title={`Certificate: ${record.certificate.file_name} (${formatFileSize(record.certificate.size)})`}><span>
      <IconButton aria-label={`Download certificate: ${courseName(courseFor(record))}`} disabled={busy || downloading !== null}
        onClick={() => void downloadCertificate(record)} sx={{ minWidth: 44, minHeight: 44 }}><AttachFileIcon /></IconButton>
    </span></Tooltip>;

  const progressFor = (level: string) => requiredDoneText(data.levels.find((item) => item.level === level));
  const levelIcon = (record: TeamTrainingLevelRecord, label: string, icon: ReactElement, onClick: () => void, color?: 'error') =>
    <Tooltip title={label}><span><IconButton aria-label={`${label}: ${record.level} sign-off`} color={color} disabled={busy}
      onClick={onClick} sx={{ minWidth: 44, minHeight: 44 }}>{icon}</IconButton></span></Tooltip>;

  const named = levels.map((group) => group.level).filter((level): level is string => level != null);
  // A row's record: the newest of its own item or an accepted one (the API lists newest first).
  const rowRecord = (row: TeamTrainingRequirement) => {
    const refs = new Set(rowRefs(row));
    return data.records.find((record) => refs.has(courseRef(record)));
  };
  const listedRefs = new Set((list?.requirements ?? []).flatMap(rowRefs));
  const displayed = new Set((list?.requirements ?? []).map(row => rowRecord(row)?.id));
  const otherRecords = data.records.filter(record => !listedRefs.has(courseRef(record)));
  const pastCredits = data.records.filter(record => record.session && listedRefs.has(courseRef(record)) && !displayed.has(record.id));
  const strayLevelRecords = levelRecords.filter((record) => !named.includes(record.level));

  // ---------- One course record ----------
  const recordRow = (record: TeamTrainingRecord, key: string) => <Stack
    key={key}
    direction="row"
    spacing={1}
    sx={{
      alignItems: "center",
      justifyContent: "space-between"
    }}>
    <Box sx={{ overflowWrap: 'anywhere', minWidth: 0 }}>
      <Typography color={record.current ? undefined : 'textSecondary'}>
        <CourseName course={courseFor(record)} /> · {recordDetail(record, recordDate, courseFor(record)?.kind)}
        {record.status === 'reported' && <Chip size="small" variant="outlined" label="Reported" sx={{ ml: 1 }} />}
        {record.current && record.due_soon && <Chip size="small" color="warning" variant="outlined" label="Due soon" sx={{ ml: 1 }} />}
      </Typography>
      {/* Session credit carries its own date, even if staff edit the completion date later. */}
      {record.session && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        <TitleLink to={record.session.board_id ? activityPath(teamId, record.session.board_id) : undefined}>
          {record.session.taught ? 'Taught at' : 'From'} {record.session.name}, {recordDate(record.session.date)}
        </TitleLink>
      </Typography>}
      {record.certificate_number && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Certificate {record.certificate_number}</Typography>}
      {record.note && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{record.note}</Typography>}
    </Box>
    <Stack direction="row" sx={{
      flexShrink: 0
    }}>
      {certificateAction(record)}
      {staff && record.status === 'reported' && iconAction(record, 'Mark checked', <CheckCircleOutlineIcon />,
        () => void submit(() => teamApi.checkTrainingRecord(teamId, memberId, record.id, data.version), 'Could not mark it checked.'), 'success')}
      {record.may_change && iconAction(record, 'Edit', <EditOutlinedIcon />, () => open({ kind: 'edit', record }))}
      {record.may_change && iconAction(record, 'Remove', <DeleteOutlineIcon />, () => open({ kind: 'remove', record }), 'error')}
    </Stack>
  </Stack>;

  // ---------- A course on the list with no record ----------
  const notRecordedRow = (row: TeamTrainingRequirement) => <Box key={`row-${row.id}`} sx={{ overflowWrap: 'anywhere' }}>
    <Typography><CourseName course={row.course} /> · Not recorded{row.required ? ' (required)' : ''}</Typography>
    {row.required && row.course?.description && <Typography variant="body2" sx={{
      color: "text.secondary"
    }}>{row.course.description}</Typography>}
  </Box>;

  // ---------- One task: signed off, reported, or not done ----------
  const taskRow = (row: TeamTrainingRequirement) => {
    const record = rowRecord(row);
    const title = row.course?.title ?? courseName(row.course);
    // The text shrinks and wraps; the button stays beside it, so a phone row is two or three lines, not four.
    return (
      <Stack
        key={row.id}
        direction="row"
        spacing={1}
        sx={{
          alignItems: "center",
          justifyContent: "space-between"
        }}>
        <Box sx={{ overflowWrap: 'anywhere', minWidth: 0, flex: '1 1 auto' }}>
          <Typography>
            <TitleLink href={row.course?.url ?? undefined}>{title}</TitleLink>
            {record?.status === 'reported' && <Chip size="small" variant="outlined" label="Reported" sx={{ ml: 1 }} />}
          </Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {/* Status only: the category is on Manage > Training, and leaving it off keeps a phone row short. */}
            {record ? [record.completed_on ? recordDate(record.completed_on) : 'date unknown', checkedText(record, recordDate, 'task')]
              .filter(Boolean).join(' · ') : row.required ? 'Not done yet (required)' : 'Not done yet'}
          </Typography>
          {record?.note && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{record.note}</Typography>}
        </Box>
        <Stack
          direction="row"
          sx={{
            alignItems: "center",
            flexShrink: 0
          }}>
          {record && certificateAction(record)}
          {staff && record?.status === 'reported' && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }}
            aria-label={`Sign off ${title}`}
            onClick={() => void submit(() => teamApi.checkTrainingRecord(teamId, memberId, record.id, data.version),
              'Could not sign it off.')}>Sign off</Button>}
          {!record && staff && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }} aria-label={`Sign off ${title}`}
            onClick={() => open({ kind: 'task', row })}>Sign off</Button>}
          {!record && !staff && data.may_add && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }}
            aria-label={`I’ve done this: ${title}`} onClick={() => open({ kind: 'task', row })}>I&rsquo;ve done this</Button>}
          {record?.may_change && iconAction(record, 'Edit', <EditOutlinedIcon />, () => open({ kind: 'edit', record }))}
          {record?.may_change && iconAction(record, 'Remove', <DeleteOutlineIcon />, () => open({ kind: 'remove', record }), 'error')}
        </Stack>
      </Stack>
    );
  };

  // ---------- A level's sign-off line ----------
  const levelLine = (record: TeamTrainingLevelRecord) => <Stack
    key={`level-${record.id}`}
    direction="row"
    spacing={1}
    sx={{
      alignItems: "center",
      justifyContent: "space-between"
    }}>
    <Box sx={{ overflowWrap: 'anywhere', minWidth: 0 }}>
      <Typography><strong>{record.level}:</strong> {LEVEL_OUTCOME_LABELS[record.outcome]}</Typography>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Signed{record.signed_by ? ` by ${record.signed_by}` : ''}{record.signed_by ? ',' : ''} {recordDate(record.signed_on)}
      </Typography>
      {record.comments && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{record.comments}</Typography>}
    </Box>
    {record.may_change && <Stack direction="row" sx={{
      flexShrink: 0
    }}>
      {levelIcon(record, 'Edit', <EditOutlinedIcon />, () => open({ kind: 'level', level: record.level, record }))}
      {levelIcon(record, 'Remove', <DeleteOutlineIcon />, () => open({ kind: 'removeLevel', record }), 'error')}
    </Stack>}
  </Stack>;

  // ---------- Inside one level: sign-off, courses, tasks, Sign off <level> ----------
  const levelBody = (rows: TeamTrainingRequirement[], level: string | null) => {
    const courses = rows.filter((row) => !isTask(row.course));
    const tasks = rows.filter((row) => isTask(row.course));
    const signed = level ? levelRecords.find((record) => record.level === level) : undefined;
    return <Stack spacing={1}>
      {signed && levelLine(signed)}
      {courses.length > 0 && <Box sx={stripedRows}>
        {courses.map((row) => { const record = rowRecord(row); return record ? recordRow(record, `row-${row.id}`) : notRecordedRow(row); })}
      </Box>}
      {tasks.length > 0 && <Stack spacing={0.5} component="section" aria-label={level ? `${level} tasks` : 'Tasks'}>
        <Typography variant="subtitle2" component="h4">{level ? `${level} tasks` : 'Tasks'}</Typography>
        <Box sx={stripedRows}>{tasks.map(taskRow)}</Box>
      </Stack>}
      {level && unsigned.includes(level as typeof TASK_BOOK_LEVELS[number]) && <Box>
        <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }} onClick={() => open({ kind: 'level', level })}>Sign off {level}</Button>
      </Box>}
    </Stack>;
  };

  return (
    <Stack spacing={1} component="section" aria-label="Training" sx={{ minWidth: 0 }}>
      <Stack
        direction="row"
        spacing={1}
        useFlexGap
        sx={{
          alignItems: "center",
          flexWrap: "wrap"
        }}>
        <Typography variant="subtitle1" component={heading}>Training</Typography>
        {/* The member's Task Book level: the highest level signed "recommended". */}
        {data.task_book_level && <Chip size="small" color="primary" variant="outlined" label={`Task Book level: ${data.task_book_level}`} />}
      </Stack>

      {/* ========== PROGRESS (A LIST WITH NO LEVELS) ========== */}
      {!named.length && data.levels.length > 0 && <Box>
        {data.levels.map((level) => <Typography key={`${level.level_order}-${level.level ?? ''}`}>{levelProgressText(level)}</Typography>)}
      </Box>}

      {/* ========== ONE FOLD PER LEVEL ========== */}
      {/* Each level folds (DESIGN.md "Folding Form Sections"): its sign-off, its courses, its tasks and
          its Sign off button. Only the level the member is working on starts open. */}
      {levels.map((group) => {
        if (!group.level) return <Box key="-">{levelBody(group.rows, null)}</Box>;
        const level = group.level;
        const signed = levelRecords.find((record) => record.level === level);
        return (
          <FoldingFormSection captionVariant="body2" key={level} id={`member-training-${level.replace(/\W+/g, '-').toLowerCase()}`} title={level}
            summary={levelProgressSummary(data.levels.find((item) => item.level === level))} showLabel="Show"
            optionCount={group.rows.length} expanded={Boolean(openLevels?.has(level))}
            chips={signed ? [signed.outcome === 'recommended' ? 'Signed off' : 'Needs additional training'] : []}
            onExpandedChange={(isOpen) => setOpenLevels((current) => {
              const next = new Set(current ?? []);
              if (isOpen) next.add(level); else next.delete(level);
              return next;
            })}>{levelBody(group.rows, level)}</FoldingFormSection>
        );
      })}

      {/* ========== RECORDS NOT ON THE LIST ========== */}
      {strayLevelRecords.map(levelLine)}
      {/* Older session credits for courses whose latest record is shown above. */}
      {pastCredits.length > 0 && <Stack spacing={0.5}>
        <Typography variant="subtitle2" component="h4">Past session credit</Typography>
        <Box sx={stripedRows}>{pastCredits.map(record => recordRow(record, `session-${record.id}`))}</Box>
      </Stack>}
      {otherRecords.length > 0 && <Stack spacing={0.5}>
        {named.length > 0 && <Typography variant="subtitle2" component="h4">Other training</Typography>}
        <Box sx={stripedRows}>{otherRecords.map((record) => recordRow(record, `other-${record.id}`))}</Box>
      </Stack>}
      {!data.records.length && !levels.length && <Typography sx={{
        color: "text.secondary"
      }}>No courses recorded.</Typography>}

      {/* ========== ACTIONS ========== */}
      {/* Sign off <level>: staff on a list from the ARES Task Book, for each level not yet signed. */}
      {(data.may_add || (staff && reported) || unsigned.length > 0) && <Stack direction="row" spacing={1} useFlexGap sx={{
        flexWrap: "wrap"
      }}>
        {data.may_add && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }} onClick={() => open({ kind: 'add' })}>Add training</Button>}
        {staff && reported && <Button variant="outlined" disabled={busy} sx={{ minHeight: 44 }}
          onClick={() => void submit(() => teamApi.checkAllTraining(teamId, memberId, data.version), 'Could not mark them checked.')}>Mark all checked</Button>}
        {unsigned.filter((level) => !named.includes(level)).map((level) => <Button key={level} variant="outlined" disabled={busy} sx={{ minHeight: 44 }}
          onClick={() => open({ kind: 'level', level })}>Sign off {level}</Button>)}
      </Stack>}
      {error && !dialog && <TeamError message={error} onReload={reload} />}

      {/* With a file, the record and its certificate go in one request: a refused file adds no record. */}
      {dialog?.kind === 'add' && <RecordDialog courses={pickable} staff={staff} {...dialogProps}
        onSubmit={(draft) => {
          const body = {
            version: data.version, ...(draft.course?.key ? { course_key: draft.course.key } : { course_id: draft.course?.id ?? undefined }),
            ...fields(draft),
          };
          void submit(() => (draft.file ? teamApi.addTrainingRecordWithCertificate(teamId, memberId, draft.file, body)
            : teamApi.addTrainingRecord(teamId, memberId, body)), 'Could not add the training.');
        }} />}
      {dialog?.kind === 'edit' && <RecordDialog record={dialog.record} courses={[...known.values()]} staff={staff} {...dialogProps}
        onSubmit={(draft) => void submit(async () => {
          const saved = await teamApi.updateTrainingRecord(teamId, memberId, dialog.record.id, { version: data.version, ...fields(draft) });
          await certificateStep(dialog.record.id, draft, saved.data.version);
        }, 'Could not save the training.')} />}
      {dialog?.kind === 'task' && <TaskDialog task={dialog.row.course?.title ?? courseName(dialog.row.course)} staff={staff} {...dialogProps}
        onSubmit={(draft) => void submit(() => teamApi.addTrainingRecord(teamId, memberId, {
          version: data.version, ...(dialog.row.course_key ? { course_key: dialog.row.course_key } : { course_id: dialog.row.course_id ?? undefined }),
          completed_on: draft.completed_on || null, ...(staff && draft.note.trim() ? { note: draft.note.trim() } : {}),
        }), staff ? 'Could not sign it off.' : 'Could not save.')} />}
      {dialog?.kind === 'level' && <LevelDialog level={dialog.level} record={dialog.record} progress={progressFor(dialog.level)} own={own}
        {...dialogProps} onSubmit={(draft) => void submit(() => (dialog.record
          ? teamApi.updateTrainingLevel(teamId, memberId, dialog.record.id, {
            version: data.version, signed_on: draft.signed_on, outcome: draft.outcome, comments: draft.comments.trim() || null })
          : teamApi.signTrainingLevel(teamId, memberId, {
            version: data.version, level: dialog.level, signed_on: draft.signed_on, outcome: draft.outcome,
            comments: draft.comments.trim() || null })), 'Could not save the sign-off.')} />}
      {dialog?.kind === 'removeLevel' && <MemberDialog title={`Remove the ${dialog.record.level} sign-off?`} action="Remove" color="error"
        {...dialogProps} onSubmit={() => void submit(() => teamApi.removeTrainingLevel(teamId, memberId, dialog.record.id, data.version),
          'Could not remove the sign-off.')}>
        <Typography>Remove a sign-off entered by mistake.</Typography>
      </MemberDialog>}
      {dialog?.kind === 'remove' && <MemberDialog title="Remove this record?" action="Remove" color="error" {...dialogProps}
        onSubmit={() => void submit(() => teamApi.removeTrainingRecord(teamId, memberId, dialog.record.id, data.version), 'Could not remove the record.')}>
        <Typography>{courseName(courseFor(dialog.record))} · {recordDetail(dialog.record, recordDate, courseFor(dialog.record)?.kind)}</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Remove a record entered by mistake. A course taken again gets a new record.</Typography>
      </MemberDialog>}
    </Stack>
  );
}
