import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Card, CardActions, CardContent, Chip, CircularProgress, Collapse, Container, Fab, Paper, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutlineOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import ReplayIcon from '@mui/icons-material/Replay';
import CardActionButton from '../../components/CardActionButton';
import BackArrow from '../../components/teams/BackArrow';
import { ActionDialog, CloseActionDialog, RetestDialog } from '../../components/teams/OpenActionDialogs';
import { SensitiveText } from '../../components/shared/Sensitive';
import TitleLink from '../../components/shared/TitleLink';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { type TeamDetail } from '../../services/api';
import { teamOpenActionApi, type OpenAction, type OpenActionList } from '../../services/teamOpenActions';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { formatDate } from '../../utils/dateUtils';
import { holderText, linkPath, LINK_KIND_LABELS, retestText } from '../../utils/openActions';
import { libraryDate } from '../../utils/teamLibrary';

type Dialog = { type: 'add' } | { type: 'edit' | 'close' | 'retest'; action: OpenAction };

// ========== ONE ACTION ==========
// What needs doing, who has it and by when, then where it came from. A closed one says how and by whom.
function ActionCard({ teamId, action, onOpen }: { teamId: number; action: OpenAction; onOpen: (dialog: Dialog) => void }) {
  const { user } = useAuth();
  const closed = action.closed_at !== null;
  const retest = retestText(action);
  const buttons = closed ? action.actions.edit : action.actions.edit || action.actions.close;
  return (
    <Card variant="outlined">
      <CardContent sx={{ pb: buttons ? 0 : undefined, overflowWrap: 'anywhere' }}>
        <Box sx={{ display: 'flex', alignItems: 'flex-start', flexWrap: 'wrap', gap: 1 }}>
          <Typography
            variant="subtitle1"
            component="h3"
            sx={{
              fontWeight: "medium",
              flex: '1 1 200px',
              minWidth: 0,
              whiteSpace: 'pre-wrap'
            }}><SensitiveText text={action.what} /></Typography>
          {action.overdue && <Chip size="small" color="error" label="Overdue" />}
          {action.mine && !closed && <Chip size="small" color="primary" variant="outlined" label="Yours" />}
        </Box>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          {[holderText(action), !closed && (action.due_on ? `Due ${libraryDate(action.due_on)}` : 'No due date')].filter(Boolean).join(' · ')}
        </Typography>
        {action.source && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>From <SensitiveText text={action.source} /></Typography>}
        {action.link && <Typography variant="body2">{LINK_KIND_LABELS[action.link.kind]}: <TitleLink to={linkPath(teamId, action.link)}>{action.link.title}</TitleLink></Typography>}
        {/* Only someone who may change the action is told that there is a link they can't open. */}
        {action.link_hidden && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Links to something you can&apos;t open</Typography>}
        {closed && <>
          <Typography sx={{ mt: 1, whiteSpace: 'pre-wrap' }}><SensitiveText text={action.closed_how ?? ''} /></Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Closed {formatDate(action.closed_at ?? '', user?.prefer_utc)}{action.closed_by ? ` by ${action.closed_by}` : ''}</Typography>
        </>}
        {retest && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}><SensitiveText text={retest} /></Typography>}
      </CardContent>
      {buttons && <CardActions disableSpacing sx={{ flexWrap: 'wrap' }}>
        {action.actions.edit && !closed && <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip="Edit this action" onClick={() => onOpen({ type: 'edit', action })} />}
        {action.actions.edit && closed && <CardActionButton icon={<ReplayIcon />} label="Retest" tooltip="Set the retest date or record its result" onClick={() => onOpen({ type: 'retest', action })} />}
        {action.actions.close && <CardActionButton icon={<CheckCircleOutlineIcon />} label="Close" color="success" tooltip="Close this action" onClick={() => onOpen({ type: 'close', action })} />}
      </CardActions>}
    </Card>
  );
}

// ========== OPEN ACTIONS ==========
// One list for the whole team: what needs doing, who has it and by when. Every teammate reads it. The server
// says who may add (`may_add`) and what each card's buttons are (`actions`).
function OpenActionsPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [list, setList] = useState<OpenActionList>();
  const [error, setError] = useState('');
  const [showClosed, setShowClosed] = useState(false);
  const [dialog, setDialog] = useState<Dialog>();

  const load = useCallback(() => {
    teamOpenActionApi.list(teamId).then(({ data }) => { setList(data); setError(''); })
      .catch((err) => setError(axios.isAxiosError(err) && err.response?.status === 403
        ? "Only this team's members can see its open actions." : getErrorMessage(err, 'Could not load the open actions.')));
  }, [teamId]);
  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch(() => undefined);
    load();
    return () => { active = false; };
  }, [readTeam, teamId, load]);

  const close = () => setDialog(undefined);
  const saved = () => { setDialog(undefined); load(); };

  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the team ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        Open actions
        {!hasBar && team && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!list && !error && <CircularProgress aria-label="Loading the open actions" />}
      {team?.archived && <Alert severity="info">This team is archived. Its open actions can be read but not changed.</Alert>}
      {list && <>
        {/* ========== OPEN: soonest due first ========== */}
        {list.open.length === 0 && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography sx={{
          color: "text.secondary"
        }}>
          {list.may_add ? 'Nothing is open. Use the Add button for work a drill, an event or an inspection left to do.' : 'Nothing is open.'}
        </Typography></Paper>}
        {list.open.map((action) => <ActionCard key={action.id} teamId={teamId} action={action} onOpen={setDialog} />)}
        {/* ========== CLOSED: newest first, folded away ========== */}
        {list.closed.length > 0 && <Box component="section" aria-label="Closed actions">
          <Button variant="outlined" color="inherit" aria-expanded={showClosed} onClick={() => setShowClosed(!showClosed)} sx={{ minHeight: 44 }}>
            {showClosed ? 'Hide closed' : `Show closed (${list.closed.length})`}
          </Button>
          <Collapse in={showClosed} unmountOnExit><Stack spacing={2} sx={{ pt: 2 }}>
            {list.closed.map((action) => <ActionCard key={action.id} teamId={teamId} action={action} onOpen={setDialog} />)}
          </Stack></Collapse>
        </Box>}
        {/* ========== FLOATING ACTION BUTTON ========== */}
        {list.may_add && <Tooltip title="Add an action"><Fab color="primary" aria-label="Add an action" sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={() => setDialog({ type: 'add' })}><AddIcon /></Fab></Tooltip>}
      </>}
      {/* ========== DIALOGS ========== */}
      {dialog?.type === 'add' && <ActionDialog teamId={teamId} onClose={close} onSaved={saved} />}
      {dialog?.type === 'edit' && <ActionDialog teamId={teamId} action={dialog.action} onClose={close} onSaved={saved} />}
      {dialog?.type === 'close' && <CloseActionDialog teamId={teamId} action={dialog.action} onClose={close} onSaved={saved} />}
      {dialog?.type === 'retest' && <RetestDialog teamId={teamId} action={dialog.action} onClose={close} onSaved={saved} />}
    </Stack>
  );
}

export default function TeamOpenActions() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <OpenActionsPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
