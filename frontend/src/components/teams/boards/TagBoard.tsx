import { useEffect, useRef, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Box, Chip, CircularProgress, Collapse, IconButton, Link, Paper, Stack, Tooltip, Typography, useMediaQuery } from '@mui/material';
import type { Theme } from '@mui/material/styles';
import CampaignOutlinedIcon from '@mui/icons-material/CampaignOutlined';
import EditNoteIcon from '@mui/icons-material/EditNote';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import GroupAddOutlinedIcon from '@mui/icons-material/GroupAddOutlined';
import GroupsIcon from '@mui/icons-material/Groups';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import QrCode2Icon from '@mui/icons-material/QrCode2';
import StopCircleOutlinedIcon from '@mui/icons-material/StopCircleOutlined';
import TuneIcon from '@mui/icons-material/Tune';
import { ManagementButton as Button, stripedRows } from '../manage/ManagementControls';
import useLocalStorage from '../../../hooks/useLocalStorage';
import { useTagBoard } from '../../../hooks/useTagBoard';
import type { TeamIdentity } from '../../../services/api';
import { tagBoards, type AfterVoid, type Header, type Entry, type Person, type RecordSection, type Visit } from '../../../services/teamTagBoards';
import { playAlertTone, readyAlertTone } from '../../../utils/alertTone';
import { activityPath, kindLabel } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../../utils/teamExport';
import { usePageName } from '../../../utils/pageTitle';
import { STORAGE_KEYS } from '../../../utils/localStorageKeys';
import { afterVoidText, attendance, byPlace, heardSources, isOpen, isOverdue, isWaiting, newlyOverdue, personLabel, span, teamTime, zoneName } from '../../../utils/tagBoard';
import { purposeLabels } from '../../../utils/meeting';
import PageToolbar, { type ToolbarItem } from '../../shared/PageToolbar';
import BackArrow from '../BackArrow';
import ServiceRequestCard from '../callouts/ServiceRequest';
import { RecordDialog, RecordSectionCard } from './ActivityRecord';
import GiveTrainingCredit from './GiveTrainingCredit';
import { SessionDetails } from './SessionFields';
import BoardCode from './BoardCode';
import BoardDialog, { channels, type Command } from './BoardDialog';
import ChangeKindDialog from './ChangeKindDialog';
import ExerciseDialog from '../exercises/ExerciseDialog';
import MeetingDialog from './MeetingDialog';
import MeetingDetailsDialog from './MeetingFields';
import SheetDialog from './SheetDialog';
import { useTagMove } from './useTagMove';
import { HeardButtons, VisitButtons, VisitMoreButtons, type RowActions } from './VisitActions';

type Props = { team: number; locations: TeamIdentity[]; initial: Header };
const states = { in: 'In', out: 'Out', en_route: 'En route' };
const events: Record<string, string> = {
  ...states, moved: 'Moved', restored: 'Put back', edited: 'Edited', voided: 'Voided', expected_out_changed: 'Expected out changed',
  expected_in_changed: 'Expected arrival changed',
  heard: 'Heard from', confirmed: 'Confirmed', roll_call_unanswered: 'Roll call: no answer recorded',
};
const panel = { p: { xs: 2, sm: 3 } };
const wrap = { display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' };

// ========== ONE ACTIVITY, OPEN OR PAST ==========
export default function TagBoard({ team, locations, initial }: Props) {
  const { view, offline, error, refresh, saved, pickerDirty, guestAdded } = useTagBoard(team, initial);
  usePageName(view.name);
  const [command, setCommand] = useState<Command>();
  const [notice, setNotice] = useState('');
  const [acting, setActing] = useState(false);
  const [failure, setFailure] = useState('');
  const [creditOpen, setCreditOpen] = useState(false);
  const [sheet, setSheet] = useState(false);
  const [editing, setEditing] = useState<'kind' | 'details' | 'attendees' | 'exercise'>();
  const [writing, setWriting] = useState<RecordSection>();
  const [showCode, setShowCode] = useState(false);
  const wideEnough = useMediaQuery<Theme>(theme => theme.breakpoints.up('sm'));
  const [sound, setSound] = useLocalStorage(STORAGE_KEYS.TAG_BOARD_SOUND, true);
  const detail = 'tags' in view ? view : undefined;
  const actions = view.actions;
  // An "I was there" nobody has confirmed has its own section. A declined one is struck, with the voided visits.
  const waiting = detail?.tags.filter(isWaiting) ?? [];
  const departed = detail?.tags.filter(row => !isOpen(row) && !isWaiting(row)) ?? [];
  const late = detail?.tags.filter(isOverdue) ?? [];
  const unanswered = detail?.tags.filter(row => row.unanswered) ?? [];

  // ========== OVERDUE SOUND ==========
  // One tone when someone becomes overdue. Whoever was already overdue when the
  // board loaded is listed on the page and makes no sound.
  const seenLate = useRef<Set<number> | undefined>(undefined);
  const tags = detail?.tags;
  const closed = Boolean(view.closed_at);
  useEffect(() => {
    if (!tags) return;
    if (sound && !closed && newlyOverdue(seenLate.current, tags).length) playAlertTone();
    seenLate.current = new Set(tags.filter(isOverdue).map(row => row.id));
  }, [tags, closed, sound]);
  useEffect(() => sound && !closed ? readyAlertTone() : undefined, [sound, closed]);

  // Roll call and "I'm OK" need no form.
  const move = useTagMove();
  const act = async (send: () => Promise<{ data: Header | Visit } | void>) => {
    setActing(true);
    setFailure('');
    try {
      const result = await send();
      if (result) saved(result.data);
    } catch (err) {
      setFailure(getErrorMessage(err, 'Could not save the change.'));
      void refresh(false, true);
    } finally {
      setActing(false);
    }
  };
  const api = tagBoards(team);
  const exportCsv = async () => {
    setActing(true);
    setFailure('');
    try {
      const response = await api.exportCsv(view.id);
      const name = filenameFromDisposition(response.headers['content-disposition'], 'activity.csv');
      saveBlob(response.data, name);
      // The server names a repeat export a re-run.
      setNotice(/-re-run-\d+-of-export-1-/.test(name)
        ? 'Exported again. Rows with a Row ID already in the master sheet are repeats.'
        : 'Exported.');
    } catch (err) {
      setFailure(await blobErrorMessage(err, 'Could not export the attendance.'));
    } finally {
      setActing(false);
    }
  };
  const imOk = (row: Visit) => act(() => api.heard(view.id, row.id, { channel: 'self' }));
  const confirm = (row: Visit) => act(() => api.confirm(view.id, row.id, row.version));
  // At a meeting the place is already known, so arriving is one tap.
  const tagMeIn = () => view.is_meeting
    ? act(() => move.ask('in', undefined, async moving_from => saved((await api.change(view.id,
      { kind: 'in', channel: 'self', membership_id: view.my_membership_id, at: null, moving_from })).data)))
    : setCommand({ kind: 'in', self: true });
  const when = (value: string | null) => teamTime(value, view.timezone);
  const rowProps = { when, run: setCommand, acting, imOk, confirm, meeting: view.is_meeting, zone: view.timezone };
  const authority = [view.authorized_by_name, view.authorized_by_role, view.authorized_by_agency].filter(Boolean).join(' · ');
  const closeNoun = view.kind ? kindLabel(view.kind).toLowerCase() : 'activity';
  const dismiss = () => setCommand(undefined);
  const reload = () => {
    dismiss();
    setNotice('Something changed. Check the latest details before trying again.');
    void refresh(false, true);
  };
  const assist = async (kind: 'in' | 'en_route', person?: Person) => {
    if (pickerDirty.current) {
      await refresh(false);
      if (pickerDirty.current) return;
    }
    setCommand({ kind, person });
  };
  // ---------- What the buttons show ----------
  const running = Boolean(detail && actions.close);
  // Whoever runs a meeting is already there.
  const quietEnRoute = view.is_meeting && running;
  // ---------- Notes and after-action report ----------
  // Each has its own place once there is something in it, and on a past activity, where people look for it.
  // Until then it is in More. A meeting's report stays there: most have none.
  const sections = ([
    (view.has_notes || closed) && 'notes', (view.has_report || (closed && !view.is_meeting)) && 'after_action',
  ] as const).filter((item): item is RecordSection => Boolean(item));
  const record = sections.map(section => <RecordSectionCard key={section} team={team} board={view} section={section} edit={() => setWriting(section)} saved={saved} />);
  const code = { team, id: view.id, name: view.name, kind: kindLabel(view.kind), lines: view.place ? [view.place] : [] };
  // The code itself, for whoever is running an open activity on a screen people can walk up to.
  // On a phone, and for everyone else, it is on the toolbar.
  const codeOnPage = actions.code && running && wideEnough;
  // The viewer's own visit, while they are here or on the way.
  const mine = detail?.tags.find(row => row.membership_id === view.my_membership_id && isOpen(row));
  // ---------- The toolbar: what is used all evening first, then groups ----------
  const tools: (ToolbarItem | false | null | undefined)[] = [
    detail && actions.tag_others && { label: 'Tag someone in', icon: <PersonAddAltIcon />, keep: 4, onClick: () => void assist('in') },
    detail && actions.add_attendees && { label: 'Add attendees', icon: <GroupAddOutlinedIcon />, keep: 4, onClick: () => setEditing('attendees') },
    detail && actions.start_roll_call && !view.is_meeting && { label: 'Roll call', icon: <CampaignOutlinedIcon />, keep: 3, disabled: acting,
      onClick: () => void act(() => api.startRollCall(view.id)) },
    actions.code && !codeOnPage && { label: 'QR code', icon: <QrCode2Icon />, keep: 2, onClick: () => setShowCode(true) },
    detail && { label: 'People', icon: <GroupsIcon />, menu: [
      quietEnRoute && actions.en_route && { label: "I'm en route", onClick: () => setCommand({ kind: 'en_route', self: true }) },
      actions.assisted_en_route && { label: 'Tag someone en route', onClick: () => void assist('en_route') },
      actions.add_guest && { label: 'Add a guest', onClick: () => setCommand({ kind: 'guest' }) },
      actions.start_roll_call && view.is_meeting && { label: 'Start roll call', disabled: acting, onClick: () => void act(() => api.startRollCall(view.id)) },
      actions.everyone_out && !!view.in_count && { label: 'Tag everyone out', onClick: () => setCommand({ kind: 'everyone_out' }) },
    ] },
    actions.write_record && { label: 'Write up', icon: <EditNoteIcon />, menu: [
      !sections.includes('notes') && { label: 'Write notes', onClick: () => setWriting('notes') },
      !sections.includes('after_action') && { label: 'After-action report', onClick: () => setWriting('after_action') },
      { label: 'Exercise details', onClick: () => setEditing('exercise') },
    ] },
    detail && { label: 'Change', icon: <TuneIcon />, menu: [
      actions.edit_meeting && { label: 'Change purpose', onClick: () => setEditing('details') },
      actions.change_kind && { label: 'Change kind', onClick: () => setEditing('kind') },
      actions.handover && { label: 'Hand over', onClick: () => setCommand({ kind: 'handover' }) },
      !closed && { label: sound ? 'Turn overdue sound off' : 'Turn overdue sound on', onClick: () => { if (!sound) playAlertTone(); setSound(!sound); } },
    ] },
    detail && actions.export && { label: 'Download', icon: <FileDownloadOutlinedIcon />, menu: [
      { label: 'Sign-in sheet', onClick: () => setSheet(true) },
      { label: 'Attendance (CSV)', disabled: acting, onClick: () => void exportCsv() },
    ] },
    running && { label: `Close ${closeNoun}`, icon: <StopCircleOutlinedIcon />, danger: true, keep: 2, onClick: () => setCommand({ kind: 'close' }) },
  ];
  // Sent oldest first.
  const [newestHandover, ...earlierHandovers] = [...(detail?.handovers ?? [])].reverse();
  const handover = (item: Entry) => <Alert severity="info" key={item.id}>
    Handed over by {item.recorded_by} · {when(item.at)}<Typography sx={{ whiteSpace: 'pre-wrap' }}>{item.note}</Typography>
  </Alert>;

  return (
    <Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
      {/* ========== TITLE ROW: back to the activities ========== */}
      <Box sx={wrap}>
        {/* One unit, so on a phone a long name wraps beside the arrow and never below it. */}
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, minWidth: 0 }}>
          <BackArrow to={activityPath(team)} label="Back to activities" />{view.name}
        </Typography>
        {closed && <Chip size="small" label="Closed" />}
      </Box>
      {notice && <Alert onClose={() => setNotice('')} severity="info">{notice}</Alert>}
      {offline && <Alert severity="warning">Live updates paused. Reconnecting…</Alert>}
      {error && <Alert severity="error" action={<Button onClick={reload}>Retry</Button>}>{error}</Alert>}
      {failure && <Alert severity="error" onClose={() => setFailure('')}>{failure}</Alert>}
      {/* Shows when whoever ran it has left the team, or their account is gone. Hand over is in More for those who may. */}
      {!closed && !view.keeper && <Alert severity="warning">No one is running this activity.</Alert>}
      {/* Shows while anyone is overdue on an open board. */}
      {!closed && !!late.length && <Alert severity="warning">Overdue: {late.map(personLabel).join(', ')}</Alert>}
      {/* ========== THE VIEWER: in, on the way, or not here yet ========== */}
      {/* First, because it is what somebody who scanned the code came for. Scanning only opens this page: the
          button here is what tags them in, so it says plainly when they already are. */}
      {!closed && mine && <Alert severity={mine.state === 'in' ? 'success' : 'info'} sx={{ alignItems: 'center', '& .MuiButton-root': { whiteSpace: 'nowrap' } }}
        action={mine.actions.tag_out ? <Button color="inherit" variant="outlined" onClick={() => setCommand({ row: mine, kind: 'out', self: true })}>Tag me out</Button>
          : mine.actions.tag_in && <Button variant="contained" onClick={() => setCommand({ row: mine, kind: 'in', self: true })}>Tag me in</Button>}>
        {mine.state === 'in' ? "You're tagged in" : "You're en route"}{mine.place && ` ${mine.state === 'in' ? 'at' : 'to'} ${mine.place}`} since {when(mine.in_at ?? mine.en_route_at)}
      </Alert>}
      {(actions.tag_in || actions.claim || (actions.en_route && !quietEnRoute)) && <Box sx={wrap}>
        {actions.tag_in && <Button variant="contained" size="large" busy={acting} onClick={tagMeIn}>Tag me in</Button>}
        {actions.claim && <Button variant="contained" size="large" onClick={() => setCommand({ kind: 'claim' })}>I was there</Button>}
        {actions.en_route && !quietEnRoute && <Button variant="outlined" size="large" onClick={() => setCommand({ kind: 'en_route', self: true })}>I'm en route</Button>}
      </Box>}
      {/* ========== ROLL CALL ========== */}
      {/* Shows while a roll call is open, above everything else on the board. */}
      {detail && view.roll_call_started_at && <Paper component="section" aria-label="Roll call" sx={{ ...panel, border: 1, borderColor: 'warning.main' }}>
        <Box sx={{ ...wrap, justifyContent: 'space-between' }}>
          <Typography component="h2" variant="h6">Roll call · {unanswered.length} not answered</Typography>
          {/* Cancel is for one started by mistake. Ending writes to the history of whoever is still listed. */}
          {actions.end_roll_call && <Box sx={wrap}>
            <Button busy={acting} onClick={() => act(() => api.cancelRollCall(view.id))}>Cancel roll call</Button>
            <Button variant="outlined" busy={acting} onClick={() => act(() => api.endRollCall(view.id))}>End roll call</Button>
          </Box>}
        </Box>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Started {when(view.roll_call_started_at)}</Typography>
        {actions.end_roll_call && !!unanswered.length && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          Ending it adds "no answer recorded" to the history of everyone still listed. Cancelling adds nothing.
        </Typography>}
        {!unanswered.length && <Typography>Everyone has answered.</Typography>}
        <Stack component="ul" sx={stripedRows}>
          {unanswered.map(row => <Box component="li" key={row.id} sx={{ ...wrap, justifyContent: 'space-between' }}>
            <Box sx={{ minWidth: 0 }}>
              <Typography>{personLabel(row)}{row.place && ` · ${row.place}`}</Typography>
              <LastHeard row={row} when={when} />
            </Box>
            <HeardButtons row={row} acting={acting} imOk={imOk} run={setCommand} />
          </Box>)}
        </Stack>
      </Paper>}
      {/* ========== SIGN-IN TABLETS ========== */}
      {/* With several meetings open, shows for whoever may choose which one the tablets are for. */}
      {(view.tablets === 'choose' || view.tablets === 'elsewhere') && <Alert severity={view.tablets === 'choose' ? 'warning' : 'info'}
        action={<Button color="inherit" busy={acting} onClick={() => act(() => api.showOnTablets(view.id))}>Show this one</Button>}>
        {view.tablets === 'choose' ? 'More than one meeting is open, so the sign-in tablets are waiting for someone to choose one.'
          : 'The sign-in tablets show another meeting.'}
      </Alert>}
      {/* ========== "I WAS THERE" ========== */}
      {/* The viewer's own entry on a closed board, until it is confirmed. */}
      {view.my_claim && <Alert severity={view.my_claim.status === 'waiting' ? 'info' : 'warning'}>
        {view.my_claim.status === 'waiting' ? 'Waiting to be confirmed' : 'Your entry was declined'}: {span(view.my_claim.in_at, view.my_claim.out_at, view.timezone)}
      </Alert>}

      {/* ========== WHAT IT IS, AND WHAT TO DO ========== */}
      <Paper component="section" aria-label="About this activity" sx={panel}>
        {/* The code takes the card's full height on the right, with the toolbar beside it under the details. */}
        <Box sx={{ display: 'flex', gap: 3 }}>
          <Box sx={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 2 }}>
          <Stack spacing={0.5} sx={{ minWidth: 0 }}>
            <Typography>{[kindLabel(view.kind), view.place, view.keeper && `Run by ${view.keeper}`].filter(Boolean).join(' · ')}</Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {view.logged ? `Added by ${view.opened_by} · ${span(view.opened_at, view.closed_at, view.timezone)}`
                : `Started ${when(view.opened_at)}${view.opened_by && view.opened_by !== view.keeper ? ` by ${view.opened_by}` : ''}${view.closed_at ? ` · Closed ${when(view.closed_at)}` : ''}`} {zoneName(view.timezone)}
            </Typography>
            {/* For those who may see its people. */}
            {!!view.purposes?.length && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{view.purposes.map(item => purposeLabels[item]).join(', ')}</Typography>}
            {/* Limited headers omit operational details. */}
            {authority && <Typography variant="body2">Authorized by {authority}</Typography>}
            {view.incident_label && <Typography variant="body2">Reference {view.incident_label}</Typography>}
            {view.net_id && <Typography variant="body2"><Link component={RouterLink} to={`/nets/${view.net_id}`}>Net #{view.net_id}</Link></Typography>}
            {view.tablets === 'here' && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>The sign-in tablets show this meeting.</Typography>}
            {!closed && actions.see_people && !!view.check_minutes && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              Overdue after {view.check_minutes} min without contact
            </Typography>}
            {/* Written when it was planned. */}
            {view.agenda && <Typography sx={{ whiteSpace: 'pre-wrap', pt: 0.5 }}>{view.agenda}</Typography>}
          </Stack>
            <PageToolbar label="Activity actions" items={tools} />
          </Box>
          {codeOnPage && <Box sx={{ flexShrink: 0 }}><BoardCode {...code} onBoard /></Box>}
        </Box>
        {actions.code && !codeOnPage && <BoardCode {...code} onBoard={false} asked={showCode} onClose={() => setShowCode(false)} />}
      </Paper>

      {newestHandover && handover(newestHandover)}
      {!!earlierHandovers.length && <Box component="details">
        <Typography component="summary" variant="body2" sx={{ cursor: 'pointer', color: 'text.secondary', py: 1 }}>Earlier handovers ({earlierHandovers.length})</Typography>
        <Stack spacing={1}>{earlierHandovers.map(handover)}</Stack>
      </Box>}

      {/* ========== NOTES AND AFTER-ACTION REPORT: first on a past activity, below the people on an open one ========== */}
      {closed && record}
      {/* ========== TRAINING CREDIT ========== */}
      {(view.training_session || view.training_credit || actions.give_training_credit) &&
        <Paper component="section" aria-label="Training" sx={panel}>
          <Stack spacing={1} sx={{ overflowWrap: 'anywhere' }}>
            <Typography component="h2" variant="h6">Training</Typography>
            <SessionDetails session={view.training_session} />
            {view.training_credit && <Typography variant="body2">
              {view.training_credit.count} {view.training_credit.count === 1 ? 'person has' : 'people have'} training credit
              {view.training_credit.people.length > 0 && `: ${view.training_credit.people.map(personLabel).join(', ')}`}
            </Typography>}
            {actions.give_training_credit && <Box>
              <Button onClick={() => setCreditOpen(true)}>Give training credit</Button>
            </Box>}
          </Stack>
        </Paper>}
      {editing === 'exercise' && <ExerciseDialog team={team} kind="board" id={view.id} name={view.name}
        dismiss={() => setEditing(undefined)} done={() => { setEditing(undefined); setNotice('Exercise details saved.'); }} />}
      {creditOpen && <GiveTrainingCredit team={team} board={view.id} close={() => setCreditOpen(false)}
        done={() => { setCreditOpen(false); void refresh(false); }} />}
      {/* ========== WHO IS HERE ========== */}
      {actions.see_people && !detail && !error && <CircularProgress aria-label="Loading people" />}
      {!detail && attendance(view) && <Typography>{attendance(view)}</Typography>}
      {detail && <Paper component="section" aria-label="People" sx={panel}>
        <Box sx={{ ...wrap, mb: 1 }}>
          <Typography component="h2" variant="h6">People</Typography>
          {attendance(view) && <Chip size="small" label={attendance(view)} color="primary" />}
          {/* A meeting closed with someone still in says so beside its attendance. */}
          {closed && view.is_meeting && view.attended_count != null && !!view.in_count && <Chip size="small" label={`${view.in_count} still in`} color="warning" />}
          {!(closed && view.is_meeting) && <>
            {!!view.en_route_count && <Chip size="small" label={`${view.en_route_count} en route`} />}
            {!!view.overdue_count && <Chip size="small" label={`${view.overdue_count} overdue`} color="warning" />}
          </>}
        </Box>
        <Stack spacing={2}>
          {!detail.tags.length && <Typography sx={{
            color: "text.secondary"
          }}>{closed ? 'No one is listed.' : 'No one has tagged in yet.'}</Typography>}
          {/* Shows on a closed board to whoever may confirm these entries, and to their authors. */}
          {!!waiting.length && <Box component="section">
            <Typography component="h3" variant="subtitle1" sx={{
              fontWeight: "bold"
            }}>To confirm ({waiting.length})</Typography>
            <Stack component="ul" sx={stripedRows}>
              {waiting.map(row => <VisitRow key={row.id} {...rowProps} row={row} />)}
            </Stack>
          </Box>}
          {byPlace(detail.tags).map(([place, rows], _, places) => <Box component="section" key={place}>
            {/* A meeting has one place, already named above. */}
            {(!view.is_meeting || places.length > 1 || place !== view.place) && <Typography component="h3" variant="subtitle1" sx={{
              fontWeight: "bold"
            }}>{place} ({rows.length})</Typography>}
            <Stack component="ul" sx={stripedRows}>
              {rows.map(row => <VisitRow key={row.id} {...rowProps} row={row} />)}
            </Stack>
          </Box>)}
          {/* Shows once anyone has left or a visit was voided; open on a closed board, where it is the record. */}
          {!!departed.length && <Box component="details" open={closed}>
            <Typography component="summary" variant="subtitle1" sx={{ fontWeight: 'bold', cursor: 'pointer', py: 1 }}>{view.logged ? 'Attendees' : `Left (${departed.length})`}</Typography>
            <Stack component="ul" sx={stripedRows}>
              {departed.map(row => <VisitRow key={row.id} {...rowProps} row={row} showPlace />)}
            </Stack>
          </Box>}
        </Stack>
      </Paper>}
      {!closed && record}
      {/* ========== WHO ASKED FOR THE TEAM ========== */}
      {/* Shows on a drill or activation once it is recorded, and to whoever may record it. */}
      {detail && (detail.request || actions.record_request) && <ServiceRequestCard teamId={team} request={detail.request} zone={view.timezone} authority={authority} onReload={reload}
        save={actions.record_request ? async (data) => { await api.recordRequest(view.id, data); await refresh(false); } : undefined} />}
      {move.prompt}
      {sheet && <SheetDialog team={team} board={view} dismiss={() => setSheet(false)} />}
      {editing === 'kind' && <ChangeKindDialog team={team} board={view} locations={locations} dismiss={() => setEditing(undefined)}
        done={result => { setEditing(undefined); saved(result); void refresh(false); }} />}
      {editing === 'details' && <MeetingDetailsDialog team={team} board={view} dismiss={() => setEditing(undefined)}
        done={result => { setEditing(undefined); saved(result); }} />}
      {writing && <RecordDialog team={team} board={view} section={writing} dismiss={() => setWriting(undefined)}
        done={result => { setWriting(undefined); saved(result); }} />}
      {editing === 'attendees' && detail && <MeetingDialog team={team} mode="add" board={detail} locations={locations}
        dismiss={() => setEditing(undefined)}
        done={result => { setEditing(undefined); saved(result); void refresh(false); }} />}
      {command && <BoardDialog key={command.kind} team={team} board={view} locations={locations} command={command} dismiss={dismiss} reload={reload}
        tagIn={person => void assist('in', person)}
        done={result => {
          dismiss();
          if ('state' in result && 'after_void' in result) {
            const effect = result.after_void as AfterVoid;
            const position = afterVoidText(effect, personLabel(result), true);
            const credit = effect.training_credit && !effect.training_credit.may_remove
              ? 'Training credit stayed. Team staff who manage this member’s training records can remove it.' : '';
            const outcome = [position, credit].filter(Boolean).join(' ');
            if (outcome) setNotice(outcome);
          }
          if ('opened_at' in result || 'state' in result) {
            saved(result);
            // Many rows changed, and the socket may be down.
            if (command.kind === 'everyone_out' || command.kind === 'void') void refresh(false);
          }
          else {
            guestAdded();
            setNotice(`${personLabel(result)} added.${actions.tag_others ? ' Choose Tag someone in to record their arrival.' : ''}`);
          }
        }} />}
    </Stack>
  );
}

// ========== LAST HEARD ==========
function LastHeard({ row, when }: { row: Visit; when: (time: string | null) => string }) {
  if (!row.last_heard_at) return null;
  return (
    <Typography variant="body2" sx={{
      color: "text.secondary"
    }}>
      Last heard {when(row.last_heard_at)}{row.last_heard_source && ` · ${heardSources[row.last_heard_source]}`}
    </Typography>
  );
}

// ========== ONE PERSON'S VISIT ==========
// The row says who, since when, and the one thing usually done next. Everything else is behind its arrow:
// when they were last heard from, what they hold, the other actions and the history.
// A person never chooses Tablet, so it isn't among the channels BoardDialog offers.
const entryChannels = { ...channels, tablet: 'Tablet' };
function VisitRow({ row, when, run, acting, imOk, confirm, meeting, zone, showPlace }: RowActions & {
  when: (time: string | null) => string; confirm: (row: Visit) => void; meeting: boolean; zone: string; showPlace?: boolean;
}) {
  const [open, setOpen] = useState(false);
  // A finished visit to a meeting, or somebody's own entry, reads as the time they were there.
  const whole = (meeting || row.pending) && row.in_at && row.out_at;
  // The heading above already says who is in and who has left.
  const state = row.voided_at ? (row.pending ? 'Declined' : 'Void') : row.pending ? 'Not confirmed' : row.state === 'en_route' ? states.en_route : undefined;
  return (
    <Box component="li">
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <Box sx={{ ...wrap, flex: 1, minWidth: 0, justifyContent: 'space-between' }}>
          <Box sx={{ minWidth: 0 }}>
            <Box sx={wrap}>
              <Typography component="h4" variant="subtitle1" sx={{ textDecoration: row.voided_at ? 'line-through' : undefined }}>{personLabel(row)}</Typography>
              {state && <Chip size="small" color={isWaiting(row) ? 'warning' : 'default'} label={state} />}
              {isOverdue(row) && <Chip size="small" color="warning"
                label={row.past_arrival ? 'Overdue: past expected arrival' : row.not_heard ? 'Overdue: not heard from' : 'Overdue'} />}
              {row.unanswered && <Chip size="small" variant="outlined" color="warning" label="Not answered" />}
              {row.open_at_close && <Chip size="small" variant="outlined" label="Open at close" />}
            </Box>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {whole ? span(row.in_at!, row.out_at, zone) : `Since ${when(row.out_at ?? row.in_at ?? row.en_route_at)}`}{showPlace && row.place && ` · ${row.place}`}{row.task_label && ` · ${row.task_label}`}
              {row.expected_in_at && ` · Expected ${when(row.expected_in_at)}`}
              {row.expected_out_at && ` · Expected out ${when(row.expected_out_at)}`}
            </Typography>
          </Box>
          <VisitButtons row={row} acting={acting} imOk={imOk} run={run} confirm={confirm} />
        </Box>
        <Tooltip title={open ? 'Hide details' : 'Show details'}>
          <IconButton aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} details for ${personLabel(row)}`} onClick={() => setOpen(!open)}
            sx={{ minWidth: 44, minHeight: 44, flexShrink: 0, transform: open ? 'rotate(180deg)' : undefined }}><ExpandMoreIcon /></IconButton>
        </Tooltip>
      </Box>
      {/* The server supplies both the list and the warning independently. The warning is never folded away. */}
      {row.equipment_note && <Alert severity="warning" sx={{ my: 0.5 }}>{row.equipment_note}</Alert>}
      <Collapse in={open} unmountOnExit>
        <Stack spacing={1} sx={{ py: 1 }}>
          <LastHeard row={row} when={when} />
          {!!row.held_equipment.length && <Typography variant="body2">Holding {row.held_equipment.join(', ')}</Typography>}
          {row.travel_minutes != null && <Typography variant="body2">Round trip {row.travel_minutes} min</Typography>}
          <VisitMoreButtons row={row} run={run} />
          {!!row.events.length && <Box>
            <Typography component="h5" variant="body2" sx={{
              fontWeight: "bold"
            }}>History</Typography>
            {row.events.map(item => <Box key={item.id} sx={{ my: 0.75 }}>
              <Typography variant="body2">{events[item.kind]} · {when(item.at)}{item.channel !== 'board' && ` · ${entryChannels[item.channel]}`}</Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>Recorded {item.recorded_at_device ? 'at' : 'by'} {item.recorded_by} · {when(item.recorded_at)}</Typography>
              {item.note && <Typography sx={{ whiteSpace: 'pre-wrap' }}>{item.note}</Typography>}
            </Box>)}
          </Box>}
        </Stack>
      </Collapse>
    </Box>
  );
}
