import { useCallback, useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Link, Paper, Stack, Typography } from '@mui/material';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import PersonAddAltOutlinedIcon from '@mui/icons-material/PersonAddAltOutlined';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import MemberDialog from '../../components/teams/MemberDialog';
import AlsoText from '../../components/teams/callouts/AlsoText';
import { AddPeopleDialog, LinksDialog } from '../../components/teams/callouts/CalloutDialogs';
import CalloutNotice, { CalloutChips, ExerciseBanner } from '../../components/teams/callouts/CalloutNotice';
import { AnsweredList, StillToCall } from '../../components/teams/callouts/CallList';
import OwnAnswer from '../../components/teams/callouts/OwnAnswer';
import RecordDialog from '../../components/teams/callouts/RecordDialog';
import ServiceRequestCard from '../../components/teams/callouts/ServiceRequest';
import { ManagementButton, managementRow } from '../../components/teams/manage/ManagementControls';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamCalloutApi, type Callout, type CalloutListedPerson } from '../../services/teamCallouts';
import { activityPath } from '../../utils/activities';
import { usePageName } from '../../utils/pageTitle';
import { getErrorMessage } from '../../utils/apiErrors';
import { exportCallList } from '../../utils/calloutPdf';
import { audienceText, callsFirst, countItems, isExpired, peopleText, textAsk, wasTexted } from '../../utils/callouts';
import { personLabel, teamTime } from '../../utils/tagBoard';

const REFRESH_MS = 30_000;

// ========== ONE CALLOUT ==========
// For staff, a call list: who still needs a call comes first once the answer-by time has passed. For a member, what
// is asked and their own answer. The server decides which of these to send.
function CalloutPage({ teamId, calloutId }: { teamId: number; calloutId: number }) {
  const { reloadCallouts, readTeam } = useTeamWorkspace();
  const [callout, setCallout] = useState<Callout>();
  usePageName(callout?.revision.title);
  const [teamName, setTeamName] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [recording, setRecording] = useState<CalloutListedPerson>();
  const [dialog, setDialog] = useState<'people' | 'links' | 'close'>();
  const [printing, setPrinting] = useState(false);
  const [alsoText, setAlsoText] = useState(false);
  const action = useManagementMutation();

  // ---------- Loading, and again every half minute while it is open ----------
  const seen = useRef<number | undefined>(undefined);
  const request = useRef(0);
  // An answer still on its way when the page closes or something newer is shown is dropped.
  const dropPending = useCallback(() => { request.current++; }, []);
  const show = useCallback((next: Callout) => {
    dropPending();
    seen.current = next.revision.number;
    setCallout(next);
    setError('');
  }, [dropPending]);
  const load = useCallback((background = false) => {
    const mine = ++request.current;
    teamCalloutApi(teamId).get(calloutId, background).then(({ data }) => {
      if (request.current !== mine) return;
      if (background && seen.current !== undefined && data.revision.number > seen.current) setNotice('This deployment has changed. What it says now is below.');
      show(data);
    }).catch((err) => {
      if (request.current !== mine) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 404 ? 'This deployment is not available.' : status === 403 ? "Only this team's members can see its deployments." : getErrorMessage(err, 'Could not load the deployment.'));
    });
  }, [teamId, calloutId, show]);
  useEffect(() => {
    load();
    readTeam().then(({ data }) => setTeamName(data.name)).catch(() => undefined);
    return dropPending;
  }, [readTeam, load, dropPending]);
  const open = Boolean(callout && !callout.closed_at);
  useEffect(() => {
    if (!open) return undefined;
    const timer = window.setInterval(() => load(true), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [open, load]);

  // A saved answer or revision changes the alert on the dashboard.
  const saved = (data: Callout) => { show(data); reloadCallouts(); };
  const reload = () => { setRecording(undefined); setDialog(undefined); action.clearError(); load(); };
  const api = teamCalloutApi(teamId);

  const close = () => callout && void action.run('close', 'Could not close the deployment.', async () => {
    const { title, program, instructions, answer_by, valid_until, next_update_at, radio_plan } = callout.revision;
    saved((await api.revise(calloutId, { title, program, instructions, answer_by, valid_until, next_update_at, stage: 'closed',
      radio_plan_version_id: radio_plan?.version_id ?? null, version: callout.version, audience: null, also_text: alsoText })).data);
    setDialog(undefined);
  });
  const print = async () => {
    if (!callout || printing) return;
    setPrinting(true);
    try {
      // First the record that it was printed: no list leaves without one.
      await api.printed(calloutId);
      await exportCallList(teamName, callout);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not make the PDF.'));
    } finally {
      setPrinting(false);
    }
  };

  const heading = { typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 } as const;
  const title = <Typography variant="h4" component="h1" sx={heading}>
    <BackArrow to={callout?.section ? '/teams' : `/teams/${teamId}/deployments`} label={callout?.section ? 'Back to your teams' : 'Back to the deployments'} />{callout?.revision.title ?? 'Deployment'}
  </Typography>;
  if (!callout) return <Stack spacing={2}>{title}{error ? <Alert severity="error">{error}</Alert> : <CircularProgress aria-label="Loading the deployment" />}</Stack>;

  const { revision, timezone: zone, actions, counts, people, activity, net } = callout;
  const staff = people !== null;
  const replaced = revision.replaced_at !== null;
  const zoned = (time: string) => teamTime(time, zone);
  const section = { p: { xs: 2, sm: 3 } };

  // ========== PARTS ==========
  const ask = <Paper component="section" aria-label="What is asked" sx={section}>
    <CalloutNotice teamId={teamId} revision={revision} zone={zone} />
  </Paper>;
  const own = (callout.included || callout.my_answers.length > 0) && <OwnAnswer key={revision.number} teamId={teamId} callout={callout} onSaved={saved} onReload={reload} />;
  const calls = staff && <StillToCall callout={callout} onRecord={setRecording} />;

  return (
    <Stack spacing={2}>
      {title}
      {callout.exercise && <ExerciseBanner />}
      <Box>
        {callout.section && <Typography sx={{ mb: 1 }}>From {callout.section}</Typography>}
        <CalloutChips exercise={callout.exercise} stage={revision.stage} program={revision.program} />
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 1
          }}>
          Version {revision.number}, {zoned(revision.created_at)}{revision.created_by && ` by ${revision.created_by}`}
          {revision.number > 1 && ` · Opened ${zoned(callout.opened_at)}`}{callout.closed_at && ` · Closed ${zoned(callout.closed_at)}`}
        </Typography>
        {revision.audience && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>To: {audienceText(revision.audience)}</Typography>}
      </Box>
      {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}
      {notice && <Alert severity="info" onClose={() => setNotice('')}>{notice}</Alert>}
      {/* A member taken off it: what they read is the last version that named them. */}
      {replaced && <Alert severity="warning">This deployment no longer includes you. This version was replaced {zoned(revision.replaced_at!)}.</Alert>}
      {!callout.closed_at && !replaced && isExpired(revision) && <Alert severity="warning">This deployment expired {zoned(revision.valid_until!)}. {staff ? 'Change it or close it.' : 'Your team has not closed it yet.'}</Alert>}

      {/* ========== ACTIONS: staff ========== */}
      {(actions.change || actions.reopen || actions.print) && <Stack direction="row" useFlexGap spacing={1} sx={{
        flexWrap: "wrap"
      }}>
        {(actions.change || actions.reopen) && <Button variant="outlined" startIcon={<EditOutlinedIcon />} component={RouterLink} to={`/teams/${teamId}/deployments/${calloutId}/edit`} sx={{ minHeight: 44 }}>{actions.reopen ? 'Reopen' : 'Change'}</Button>}
        {actions.change && <ManagementButton variant="outlined" startIcon={<PersonAddAltOutlinedIcon />} onClick={() => setDialog('people')}>Add people</ManagementButton>}
        {actions.print && <ManagementButton variant="outlined" startIcon={<PictureAsPdfIcon />} busy={printing} onClick={() => void print()}>Print call list</ManagementButton>}
        {actions.change && <ManagementButton variant="outlined" color="error" onClick={() => setDialog('close')}>Close</ManagementButton>}
      </Stack>}

      {/* ========== COUNTS: staff ========== */}
      {counts && <Box role="group" aria-label="Counts" sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
        <Chip label={peopleText(counts)} />
        {countItems(counts).map(({ label, value }) => <Chip key={label} variant="outlined" label={`${label}: ${value}`} />)}
      </Box>}

      {/* The call list leads once the answer-by time has passed; until then, what is asked does. */}
      {staff && callsFirst(callout) ? <>{calls}{ask}{own}</> : <>{ask}{own}{calls}</>}
      {staff && <AnsweredList callout={callout} onRecord={setRecording} />}

      {/* ========== WHO ASKED, AND WHAT GOES WITH IT ========== */}
      {!replaced && <ServiceRequestCard teamId={teamId} request={callout.request} zone={zone} onReload={reload}
        save={actions.change || actions.reopen ? async (data) => show((await api.request(calloutId, data)).data) : undefined} />}
      {(activity || net || actions.change || actions.reopen) && <Paper component="section" aria-label="Activity and net" variant="outlined" sx={{ p: 2 }}>
        <Box sx={managementRow}>
          <Typography variant="h6" component="h2">Activity and net</Typography>
          {(actions.change || actions.reopen) && <ManagementButton variant="outlined" onClick={() => setDialog('links')}>{activity || net ? 'Edit' : 'Link'}</ManagementButton>}
        </Box>
        {activity && <Typography>Activity: <Link component={RouterLink} to={activityPath(teamId, activity.id)}>{activity.name}</Link>{activity.closed && ' (closed)'}</Typography>}
        {net && <Typography>Net: <Link component={RouterLink} to={`/nets/${net.id}`}>{net.name}</Link></Typography>}
        {!activity && !net && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>None linked.</Typography>}
      </Paper>}

      {/* ========== EARLIER VERSIONS ========== */}
      {callout.earlier.length > 0 && <Paper component="section" aria-label="Earlier versions" variant="outlined" sx={{ p: 2 }}>
        <Typography variant="h6" component="h2">Earlier versions</Typography>
        {callout.earlier.map((old) => <Box component="details" key={old.number} sx={{ borderTop: 1, borderColor: 'divider', '&:first-of-type': { borderTop: 0 } }}>
          <Typography component="summary" sx={{ cursor: 'pointer', py: 1.25 }}>Version {old.number}, {zoned(old.created_at)}. Replaced {zoned(old.replaced_at!)}</Typography>
          <Stack spacing={1} sx={{ pb: 2 }}>
            <Typography variant="subtitle1" component="h3">{callout.exercise && 'EXERCISE: '}{old.title}</Typography>
            <CalloutNotice teamId={teamId} revision={old} zone={zone} />
            {old.audience && <Typography variant="body2">To: {audienceText(old.audience)}{old.audience.people && `. ${old.audience.people.map(personLabel).join('; ')}`}</Typography>}
          </Stack>
        </Box>)}
      </Paper>}

      {/* ========== DIALOGS ========== */}
      {recording && <RecordDialog key={recording.membership_id} teamId={teamId} callout={callout} person={recording} onClose={() => setRecording(undefined)} onSaved={saved} onReload={reload} />}
      {dialog === 'people' && <AddPeopleDialog teamId={teamId} callout={callout} onClose={() => setDialog(undefined)} onSaved={saved} onReload={reload} />}
      {dialog === 'links' && <LinksDialog teamId={teamId} callout={callout} onClose={() => setDialog(undefined)} onSaved={saved} onReload={reload} />}
      {dialog === 'close' && <MemberDialog title="Close this deployment?" action="Close deployment" color="error" busy={Boolean(action.busy)} error={action.error}
        onClose={() => { setDialog(undefined); action.clearError(); }} onSubmit={close} onReload={reload}>
        <Typography>Nobody can answer it or record a call. Everything on it stays readable, and you can reopen it. {activity || net ? 'The linked activity and net stay as they are.' : ''}</Typography>
        {actions.text && callout.people?.some(wasTexted) && <AlsoText teamId={teamId} label="Also text those who were texted about it" checked={alsoText} onChange={setAlsoText}
          ask={{ ...textAsk(callout), stage: 'closed' }} />}
      </MemberDialog>}
    </Stack>
  );
}

export default function TeamCallout() {
  const { teamId, calloutId } = useParams();
  const { user, adminModeOpen } = useAuth();
  // Room at the bottom for the floating info button, which sits over the page's lower left on a phone.
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 8 }}>
    <TeamTrail />
    <CalloutPage key={`${teamId}-${calloutId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} calloutId={Number(calloutId)} />
  </Container>;
}
