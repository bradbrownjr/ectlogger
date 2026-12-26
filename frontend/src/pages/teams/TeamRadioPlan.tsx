import { useCallback, useEffect, useState } from 'react';
import { Link as RouterLink, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, List, ListItem, ListItemText, Paper, Stack, TextField, Typography } from '@mui/material';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import MemberDialog from '../../components/teams/MemberDialog';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import PlanVersionView from '../../components/teams/radio/PlanVersionView';
import TitleLink from '../../components/shared/TitleLink';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamDetail } from '../../services/api';
import { teamRadioPlanApi, type RadioPlan, type RadioPlanVersion } from '../../services/teamRadioPlans';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { approvalLine, shownVersion, versionLine } from '../../utils/radioPlan';
import { exportRadioPlanCard } from '../../utils/radioPlanPdf';

// ========== RADIO PLAN PAGE ==========
// The adopted version, which is what a teammate sees. Staff also read the draft (?view=draft) and any
// earlier version (?version=ID); editors adopt or discard the draft and archive the plan.
function PlanPage({ teamId, planId }: { teamId: number; planId: number }) {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const earlierId = Number(params.get('version')) || null;
  const [team, setTeam] = useState<TeamDetail>();
    const [plan, setPlan] = useState<RadioPlan>();
  const [mayEdit, setMayEdit] = useState(false);
  const [earlier, setEarlier] = useState<RadioPlanVersion>();
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState<'adopt' | 'discard' | 'archive'>();
  const [approvedBy, setApprovedBy] = useState('');
  const [printing, setPrinting] = useState(false);
  const [printError, setPrintError] = useState('');
  const action = useManagementMutation();

  // ---------- Loading ----------
  const load = useCallback(() => {
    let active = true;
    const failed = (err: unknown) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 404 ? 'This radio plan is not available.' : status === 403 ? "Only this team's members can see its radio plans."
        : getErrorMessage(err, 'Could not load the radio plan.'));
    };
    Promise.all([teamRadioPlanApi.get(teamId, planId), teamRadioPlanApi.list(teamId), teamApi.get(teamId)]).then(([saved, list, detail]) => {
      if (!active) return;
      setPlan(saved.data); setMayEdit(list.data.may_edit); setTeam(detail.data); setError('');
    }).catch(failed);
    return () => { active = false; };
  }, [teamId, planId]);
  useEffect(() => load(), [load]);
  useEffect(() => {
    setEarlier(undefined);
    if (!earlierId) return undefined;
    let active = true;
    teamRadioPlanApi.version(teamId, planId, earlierId).then(({ data }) => { if (active) setEarlier(data); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load that version.')); });
    return () => { active = false; };
  }, [teamId, planId, earlierId]);

  const here = `/teams/${teamId}/radio-plans/${planId}`;
  const version = !plan ? undefined : earlierId ? earlier : (params.get('view') === 'draft' && plan.draft) || shownVersion(plan);
  const isDraft = version?.state === 'draft';
  const isEarlier = version?.state === 'replaced';
  const draft = plan?.draft;

  // ---------- Changes ----------
  const open = (next: typeof dialog) => { action.clearError(); setApprovedBy(''); setDialog(next); };
  const close = () => { setDialog(undefined); action.clearError(); };
  const done = (saved: RadioPlan) => { setPlan(saved); setDialog(undefined); navigate(here, { replace: true }); };
  const adopt = () => draft && void action.run('adopt', 'Could not adopt the plan.', async () =>
    done((await teamRadioPlanApi.adopt(teamId, planId, draft.version, approvedBy.trim() || null)).data));
  const discard = () => draft && void action.run('discard', 'Could not discard the draft.', async () => {
    const { data } = await teamRadioPlanApi.discardDraft(teamId, planId, draft.version);
    if (data) done(data);
    else navigate(`/teams/${teamId}/radio-plans`, { replace: true });
  });
  const setArchived = (archive: boolean) => plan && void action.run('archive', archive ? 'Could not archive the plan.' : 'Could not restore the plan.', async () =>
    done((await (archive ? teamRadioPlanApi.archive : teamRadioPlanApi.restore)(teamId, planId, plan.version)).data));

  usePageName(version?.name);

  const print = async () => {
    if (!version || !team || printing) return;
    setPrinting(true);
    setPrintError('');
    try {
      await exportRadioPlanCard(team.name, version);
    } catch (err) {
      console.error('Failed to export the radio plan card:', err);
      setPrintError('Could not make the PDF.');
    } finally {
      setPrinting(false);
    }
  };

  const button = { minHeight: 44 };
  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the plans ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        <BackArrow to={`/teams/${teamId}/radio-plans`} label="Back to the radio plans" />{version?.name ?? 'Radio plan'}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {printError && <Alert severity="error" onClose={() => setPrintError('')}>{printError}</Alert>}
      {/* Restore has no dialog of its own. */}
      {action.error && !dialog && <Alert severity="error" onClose={action.clearError}>{action.error}</Alert>}
      {!error && !version && <CircularProgress aria-label="Loading the radio plan" />}

      {plan && version && <>
        {/* ========== WHICH VERSION THIS IS ========== */}
        <Box>
          <Typography sx={{
            color: "text.secondary"
          }}>{versionLine(version, version.timezone)}</Typography>
          {!isDraft && <Typography sx={{
            color: "text.secondary"
          }}>{approvalLine(version)}{version.adopted_by ? `. Adopted by ${version.adopted_by}.` : '.'}</Typography>}
        </Box>
        {plan.archived && <Alert severity="info">This plan is archived. Members can't see it.</Alert>}
        {/* The draft: it is not what the team uses yet. */}
        {isDraft && <Alert severity="warning" action={plan.adopted ? <Button color="inherit" component={RouterLink} to={here} sx={button}>View adopted</Button> : undefined}>
          This is a draft. {plan.adopted ? `Version ${plan.adopted.number} stays in force until it is adopted.` : "Members can't see it until it is adopted."}
        </Alert>}
        {/* An earlier version, opened from the list below. */}
        {isEarlier && <Alert severity="warning" action={<Button color="inherit" component={RouterLink} to={here} sx={button}>View {plan.adopted ? 'adopted' : 'draft'}</Button>}>
          This is an earlier version. It is no longer in force.
        </Alert>}
        {/* The adopted plan, for staff, while a newer draft exists. */}
        {!isDraft && !isEarlier && draft && <Alert severity="info" action={<Button color="inherit" component={RouterLink} to={`${here}?view=draft`} sx={button}>View draft</Button>}>
          A newer draft has been started. This version stays in force until the draft is adopted.
        </Alert>}

        {/* ========== ACTIONS ========== */}
        <Stack direction="row" useFlexGap spacing={1} sx={{
          flexWrap: "wrap"
        }}>
          {/* No card for an earlier version: a printed one would pass for the plan in force. */}
          {!isEarlier && !plan.archived && <Button variant={isDraft ? 'outlined' : 'contained'} startIcon={<PictureAsPdfIcon />} disabled={printing} onClick={() => void print()} sx={button}>
            {isDraft ? 'Draft card' : 'Print card'}
          </Button>}
          {mayEdit && !plan.archived && !isEarlier && <Button variant="outlined" startIcon={<EditOutlinedIcon />} component={RouterLink} to={`${here}/edit`} sx={button}>{draft ? 'Edit draft' : 'Edit'}</Button>}
          {/* On the draft only, so whoever adopts it has it in front of them. */}
          {mayEdit && !plan.archived && isDraft && <>
            <Button variant="outlined" color="error" onClick={() => open('discard')} sx={button}>Discard draft</Button>
            <Button variant="contained" color="success" disabled={!version.entries.length} onClick={() => open('adopt')} sx={button}>Adopt</Button>
          </>}
          {mayEdit && !isDraft && !isEarlier && (plan.archived
            ? <Button variant="outlined" disabled={Boolean(action.busy)} onClick={() => setArchived(false)} sx={button}>Restore</Button>
            : <Button variant="outlined" color="error" onClick={() => open('archive')} sx={button}>Archive</Button>)}
        </Stack>

        <PlanVersionView version={version} />

        {/* ========== EARLIER VERSIONS: staff only (the server sends them to nobody else) ========== */}
        {plan.earlier.length > 0 && <Paper component="section" aria-label="Earlier versions" sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography variant="h6" component="h2">Earlier versions</Typography>
          <List disablePadding>
            {plan.earlier.map((old) => <ListItem key={old.id} disableGutters>
              <ListItemText primary={<TitleLink to={`${here}?version=${old.id}`}>{versionLine(old, version.timezone)}</TitleLink>} secondary={`${old.name}. ${approvalLine(old)}.`} />
            </ListItem>)}
          </List>
        </Paper>}
      </>}

      {/* ========== DIALOGS ========== */}
      {dialog === 'adopt' && draft && <MemberDialog title={`Adopt ${draft.name}?`} action="Adopt" color="success" busy={Boolean(action.busy)} error={action.error} onClose={close} onSubmit={adopt} onReload={() => { close(); load(); }}>
        <Typography>Members see it, and nets linked to the team list its channels first.{plan?.adopted ? ` Version ${plan.adopted.number} moves to Earlier versions.` : ''}</Typography>
        <TextField label="Approved by" value={approvedBy} fullWidth autoFocus placeholder="Name and agency" onChange={(e) => setApprovedBy(e.target.value)} helperText="Printed on the card. Optional." slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
      </MemberDialog>}
      {dialog === 'discard' && <MemberDialog title="Discard this draft?" action="Discard" color="error" busy={Boolean(action.busy)} error={action.error} onClose={close} onSubmit={discard} onReload={() => { close(); load(); }}>
        <Typography>{plan?.adopted ? `The draft is deleted. Version ${plan.adopted.number} stays in force.` : 'The plan was never adopted, so it is deleted with its draft.'}</Typography>
      </MemberDialog>}
      {dialog === 'archive' && <MemberDialog title={`Archive ${version?.name}?`} action="Archive" color="error" busy={Boolean(action.busy)} error={action.error} onClose={close} onSubmit={() => setArchived(true)} onReload={() => { close(); load(); }}>
        <Typography>Members no longer see it, and nets stop listing its channels first. You can restore it.</Typography>
      </MemberDialog>}
    </Stack>
  );
}

export default function TeamRadioPlan() {
  const { teamId, planId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 8 }}>
    <TeamTrail />
    <PlanPage key={`${teamId}-${planId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} planId={Number(planId)} />
  </Container>;
}
