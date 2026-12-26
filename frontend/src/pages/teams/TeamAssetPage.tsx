import { useCallback, useEffect, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Button, Chip, CircularProgress, Container, Link, Paper, Stack, Typography,
} from '@mui/material';
import GuideSection from '../../components/teams/guides/GuideSection';
import AntennaSection from '../../components/teams/sweeps/AntennaSection';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import MoreMenu from '../../components/shared/MoreMenu';
import TitleLink from '../../components/shared/TitleLink';
import MaintenanceSection from '../../components/teams/maintenance/MaintenanceSection';
import CustodyDialog, { type CustodyMode } from '../../components/teams/equipment/CustodyDialog';
import OwnershipSection from '../../components/teams/equipment/OwnershipSection';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useAuth } from '../../contexts/AuthContext';
import {
  teamAssetApi, teamCustodyApi, type TeamAssetDetail, type TeamAssetList, type TeamCustodyEvent, type TeamCustodyEventList,
} from '../../services/api';
import { usePageName } from '../../utils/pageTitle';
import { getErrorMessage } from '../../utils/apiErrors';
import {
  ackText, assetAssignmentText, assignmentText, awayNotReturned, dueText, eventMove, eventTitle, handoffTime, manifestSummary,
} from '../../utils/teamCustody';
import { CATEGORY_LABELS, conditionColor, CONDITION_LABELS, makeModelLine } from '../../utils/teamEquipment';
import { libraryDate } from '../../utils/teamLibrary';
import { ownerLine } from '../../utils/teamOwnership';

const panelPadding = { p: { xs: 2, sm: 3 } };

// The custody actions, in the order they show. The everyday moves are buttons; the rest are in More.
const ACTIONS: { mode: CustodyMode; label: string; allowed: (a: TeamAssetDetail['actions']) => boolean; everyday?: boolean }[] = [
  { mode: 'checkout', label: 'Check out', allowed: (a) => a.checkout, everyday: true },
  { mode: 'transfer', label: 'Transfer', allowed: (a) => a.transfer, everyday: true },
  { mode: 'return', label: 'Return', allowed: (a) => a.return_item, everyday: true },
  { mode: 'from_repair', label: 'Received from repair', allowed: (a) => a.from_repair, everyday: true },
  { mode: 'found', label: 'Found', allowed: (a) => a.found, everyday: true },
  { mode: 'to_repair', label: 'Send for repair', allowed: (a) => a.to_repair },
  { mode: 'missing', label: 'Mark missing', allowed: (a) => a.mark_missing },
  { mode: 'record_ack', label: 'Record acknowledgment', allowed: (a) => a.record_acknowledgment },
  { mode: 'correct', label: 'Correct the record', allowed: (a) => a.correct },
  { mode: 'problem', label: 'Report a problem', allowed: (a) => a.report_problem, everyday: true },
];

// ========== ONE HANDOFF ON THE TIMELINE ==========
// Title and time, the move, its terms, then the kit's manifest folded until opened.
function EventRow({ event, teamId }: { event: TeamCustodyEvent; teamId: number }) {
  const [open, setOpen] = useState(false);
  const move = eventMove(event);
  const terms = [
    event.purpose,
    event.due_on ? `Due ${libraryDate(event.due_on)}` : event.ongoing ? `Ongoing${event.review_on ? `, review ${libraryDate(event.review_on)}` : ''}` : '',
    event.expected_return_on ? `Expected back ${libraryDate(event.expected_return_on)}` : '',
    event.acknowledgment ? `Acknowledged ${ackText({ acknowledgment: event.acknowledgment, acknowledged_at: event.acknowledged_at, acknowledgment_pending: false }).replace(/^Acknowledged /, '')}` : '',
    event.condition ? `Condition ${CONDITION_LABELS[event.condition].toLowerCase()}` : '',
  ].filter(Boolean).join(' · ');
  const manifest = event.manifest;
  const names = (ids: number[]) => ids.map((id) => manifest?.present.find((p) => p.id === id)?.name
    ?? manifest?.away.find((p) => p.id === id)?.name ?? `#${id}`).join(', ');
  return (
    <Box component="li" sx={{ py: 1 }}>
      <Stack
        direction="row"
        useFlexGap
        sx={{
          justifyContent: "space-between",
          flexWrap: "wrap",
          columnGap: 1
        }}>
        <Typography sx={{
          fontWeight: "medium"
        }}>{eventTitle(event)}</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{handoffTime(event.happened_at)}</Typography>
      </Stack>
      {move && <Typography variant="body2">{move}</Typography>}
      {terms && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{terms}</Typography>}
      {event.note && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{event.note}</Typography>}
      <Typography variant="body2" component="p" sx={{
        color: "text.secondary"
      }}>
        {[event.recorded_by && `Recorded by ${event.recorded_by}`, event.corrected_by_event_id && 'Corrected later',
          event.corrects_event_id && 'Corrects an earlier entry'].filter(Boolean).join(' · ')}
      </Typography>
      {/* Shows on a kit's handoff that moved anything: what moved with it, folded until opened. */}
      {manifest && (manifest.present.length > 0 || manifest.away.length > 0) && <>
        <Button size="small" onClick={() => setOpen(!open)} aria-expanded={open} sx={{ px: 0, minWidth: 0 }}>
          {open ? 'Hide contents' : `Contents: ${manifestSummary(event)}`}
        </Button>
        {open && <Stack spacing={0.25} sx={{ pl: 1 }}>
          {manifest.present.length > 0 && <Typography variant="body2">
            {manifest.present.map((p, i) => <span key={p.id}>{i ? ', ' : ''}
              <Link component={RouterLink} to={`/teams/${teamId}/equipment/${p.id}`}>{p.name}</Link></span>)}
          </Typography>}
          {awayNotReturned(manifest).length > 0 && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Away: {awayNotReturned(manifest).map((p, i) => <span key={p.id}>{i ? ', ' : ''}
              <Link component={RouterLink} to={`/teams/${teamId}/equipment/${p.id}`}>{p.name}</Link>
              {` (${p.kind === 'missing' ? 'missing' : 'out for repair'})`}</span>)}
          </Typography>}
          {manifest.not_back.length > 0 && <Typography variant="body2" color="error">Did not come back: {names(manifest.not_back)}</Typography>}
          {manifest.damaged.length > 0 && <Typography variant="body2" sx={{
            color: "warning.main"
          }}>Came back damaged: {names(manifest.damaged)}</Typography>}
        </Stack>}
      </>}
    </Box>
  );
}

// ========== AN EQUIPMENT ITEM ==========
// Where it is now and the terms of the current handoff, the custody actions this viewer may take, what is
// inside it, and its custody history. A member sees their own handoffs only; the terms and history come from
// the server only to the holder and the team's equipment staff.
function AssetPage({ teamId, assetId }: { teamId: number; assetId: number }) {
  const [asset, setAsset] = useState<TeamAssetDetail>();
  usePageName(asset?.name);
  const [register, setRegister] = useState<TeamAssetList>();
  const [timeline, setTimeline] = useState<TeamCustodyEventList>();
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState<CustodyMode>();
  const ack = useManagementMutation();

  const load = useCallback(() => {
    teamAssetApi.get(teamId, assetId).then(({ data }) => {
      setAsset(data);
      setError('');
      if (data.actions.see_custody) teamCustodyApi.timeline(teamId, assetId).then(({ data: t }) => setTimeline(t)).catch(() => setTimeline(undefined));
    }).catch((err) => setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Equipment item not found.'
      : axios.isAxiosError(err) && err.response?.status === 403 ? "Only this team's members can see its equipment."
        : getErrorMessage(err, 'Could not load the item.')));
    teamAssetApi.list(teamId).then(({ data }) => setRegister(data)).catch(() => undefined);
  }, [teamId, assetId]);
  useEffect(() => { load(); }, [load]);

  const acknowledge = () => void ack.run('ack', 'Could not record your acknowledgment.', async () => {
    setAsset((await teamCustodyApi.acknowledge(teamId, assetId)).data);
    load();
  });

  const terms = asset?.custody;
  const due = dueText(terms);
  const acknowledged = ackText(terms);
  const actions = asset ? ACTIONS.filter((a) => a.allowed(asset.actions)) : [];
  const newest = timeline?.events.find((e) => e.kind !== 'problem' && e.asset.id === assetId);

  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the equipment list ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        <BackArrow to={`/teams/${teamId}/equipment`} label="Back to the equipment" />
        {asset?.name ?? 'Equipment'}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {ack.error && <Alert severity="error" onClose={ack.clearError}>{ack.error}</Alert>}
      {!asset && !error && <CircularProgress aria-label="Loading the item" />}

      {asset && <>
        {/* ========== WHERE IT IS NOW ========== */}
        <Paper component="section" aria-label="Where it is now" sx={panelPadding}>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {[CATEGORY_LABELS[asset.category], makeModelLine(asset)].filter(Boolean).join(' · ')}
          </Typography>
          <Stack
            direction="row"
            useFlexGap
            spacing={1}
            sx={{
              flexWrap: "wrap",
              alignItems: "center",
              mt: 1
            }}>
            <Typography variant="h6" component="p" sx={{ overflowWrap: 'anywhere' }}>{assetAssignmentText(asset)}</Typography>
            {asset.retired && <Chip size="small" variant="outlined" label="Retired" />}
            <Chip size="small" color={conditionColor(asset.condition)} variant={asset.condition === 'unknown' ? 'outlined' : 'filled'}
              label={CONDITION_LABELS[asset.condition]} />
            {terms?.overdue_since && <Chip size="small" color="error" label="Overdue" />}
          </Stack>
          {/* The owner's name: every teammate reads it. The rest is in Ownership and value, for equipment staff. */}
          <Typography variant="body2" color={asset.owner ? 'text.primary' : 'text.secondary'} sx={{ mt: 0.5 }}>
            {ownerLine(asset)}
          </Typography>
          {/* Shows for an item in a kit: the kit it moves with. */}
          {asset.outer_kit && <Typography variant="body2">Moves with{' '}
            <Link component={RouterLink} to={`/teams/${teamId}/equipment/${asset.outer_kit.id}`}>{asset.outer_kit.name}</Link></Typography>}
          <Stack spacing={0.25} sx={{ mt: 1 }}>
            {asset.assignment?.since && <Typography variant="body2">Since {handoffTime(asset.assignment.since)}</Typography>}
            {due && <Typography variant="body2" color={terms?.overdue_since ? 'error' : undefined}>{due}</Typography>}
            {terms?.purpose && <Typography variant="body2">For {terms.purpose}</Typography>}
            {terms?.expected_return_on && <Typography variant="body2">Expected back {libraryDate(terms.expected_return_on)}</Typography>}
            {asset.assignment?.kind === 'missing' && terms?.last_confirmed && <Typography variant="body2">
              Last confirmed: {assignmentText(terms.last_confirmed)}{terms.last_confirmed_at ? `, ${handoffTime(terms.last_confirmed_at)}` : ''}
            </Typography>}
            {asset.assignment?.kind === 'missing' && asset.assignment.member && <Typography variant="body2">
              Following it up: {asset.assignment.member.callsign || asset.assignment.member.name}</Typography>}
            {acknowledged && <Typography variant="body2" color={terms?.acknowledgment_pending ? 'warning.main' : 'text.secondary'}>{acknowledged}</Typography>}
            {asset.holder_left && <Typography variant="body2" sx={{
              color: "warning.main"
            }}>The holder has left the team. Record a return or transfer once it is recovered.</Typography>}
          </Stack>

          {/* ---------- The holder's own action, then the custodians' ---------- */}
          {(asset.actions.acknowledge || actions.length > 0) && <Stack
            direction="row"
            useFlexGap
            sx={{
              flexWrap: "wrap",
              gap: 1,
              mt: 2
            }}>
            {asset.actions.acknowledge && <Button variant="contained" onClick={acknowledge} disabled={Boolean(ack.busy)}
              startIcon={ack.busy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Acknowledge</Button>}
            {actions.filter((a) => a.everyday).map((a) => <Button key={a.mode} variant="outlined" sx={{ minHeight: 44 }} onClick={() => setDialog(a.mode)}>{a.label}</Button>)}
            <MoreMenu items={actions.filter((a) => !a.everyday).map((a) => ({
              label: a.label, disabled: a.mode === 'correct' && !newest, onClick: () => setDialog(a.mode) }))} />
          </Stack>}
        </Paper>

        {/* ========== ANTENNA SYSTEMS ========== */}
        {register && <AntennaSection team={teamId} asset={asset} register={register} />}

        {/* ========== OPERATING GUIDES: only kits have guide links ========== */}
        {asset.category === 'kit' && <GuideSection team={teamId} kit={asset.id} />}

        {/* ========== MAINTENANCE ========== */}
        {/* Shows when the viewer can read the plan or history, or when equipment needs attention. */}
        {register && <MaintenanceSection team={teamId} asset={asset} register={register} />}

        {/* ========== OWNERSHIP AND VALUE: team administrators and equipment managers ========== */}
        {asset.actions.see_ownership && <OwnershipSection teamId={teamId} asset={asset} onChanged={load} />}

        {/* ========== INSIDE IT (a kit) ========== */}
        {asset.contents.length > 0 && <Paper component="section" aria-label="Inside it" sx={panelPadding}>
          <Typography variant="h6" component="h2" gutterBottom>Inside it</Typography>
          <Box component="ul" sx={stripedRows}>
            {asset.contents.map((item) => <Box component="li" key={item.id}>
              <TitleLink to={`/teams/${teamId}/equipment/${item.id}`}>{item.name}</TitleLink>
              {item.content_count > 0 && <Typography component="span" variant="body2" sx={{
                color: "text.secondary"
              }}> ({item.content_count} inside)</Typography>}
            </Box>)}
          </Box>
        </Paper>}

        {/* ========== CUSTODY HISTORY: newest first ========== */}
        {timeline && <Paper component="section" aria-label="Custody history" sx={panelPadding}>
          <Typography variant="h6" component="h2">Custody history</Typography>
          {timeline.own_rows_only && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>The handoffs that name you.</Typography>}
          {timeline.events.length === 0
            ? <Typography
            sx={{
              color: "text.secondary",
              mt: 1
            }}>Nothing recorded yet.</Typography>
            : <Box component="ul" sx={(theme) => ({ ...stripedRows(theme), mt: 1 })}>
              {timeline.events.map((event) => <EventRow key={event.id} event={event} teamId={teamId} />)}
            </Box>}
        </Paper>}
      </>}

      {/* ========== DIALOGS ========== */}
      {asset && register && dialog && <CustodyDialog teamId={teamId} asset={asset} register={register} items={register.items}
        mode={dialog} correctsEventId={newest?.id} onClose={() => setDialog(undefined)} onSaved={load} onReload={load} />}
    </Stack>
  );
}

export default function TeamAssetPage() {
  const { teamId, assetId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const team = Number(teamId);
  const asset = Number(assetId);
  if (!Number.isSafeInteger(team) || team < 1 || !Number.isSafeInteger(asset) || asset < 1) {
    return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Equipment item not found.</Alert></Container>;
  }
  // Bottom padding keeps the last history row clear of the floating info button.
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 10 }}>
    <TeamTrail />
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <AssetPage key={`${team}-${asset}-${user?.id}-${adminModeOpen}`} teamId={team} assetId={asset} />
  </Container>;
}
