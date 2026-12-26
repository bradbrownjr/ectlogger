import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Fab, MenuItem, Paper, Stack, TextField, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import AntennaSection from '../../components/teams/sweeps/AntennaSection';
import BackArrow from '../../components/teams/BackArrow';
import TitleLink from '../../components/shared/TitleLink';
import AssetDialog from '../../components/teams/equipment/AssetDialog';
import EquipmentList from '../../components/teams/equipment/EquipmentList';
import MemberDialog from '../../components/teams/MemberDialog';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamAssetApi, type TeamAsset, type TeamAssetList, type TeamDetail } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { assetAssignmentText, dueText } from '../../utils/teamCustody';
import {
  buildEquipmentTree, CATEGORIES, CATEGORY_LABELS, CHIP_CAPTIONS, CHIP_LABELS, chipFromQuery, filterEquipment, flattenEquipment,
  matchesChip, OPTIONAL_CHIPS, type EquipmentChip,
} from '../../utils/teamEquipment';
import { stripedRows } from '../../components/teams/manage/ManagementControls';

const panelPadding = { p: { xs: 2, sm: 3 } };
const CHIPS: EquipmentChip[] = ['all', 'held_by_me', 'overdue', 'needs_repair', 'out_for_repair', 'missing', 'to_recover', 'inventory_due', 'retired'];

type Dialog =
  | { type: 'add'; parentId: number | null }
  | { type: 'edit'; asset: TeamAsset }
  | { type: 'retire'; asset: TeamAsset };

// ========== TEAM EQUIPMENT ==========
// The team's equipment register: kits with what is inside them, and loose items. Teammates read it;
// team administrators and equipment managers (`may_edit`) add and change it. Serial numbers and notes
// come from the server only for staff and equipment managers. The list is fetched whole and filtered
// here, so each chip can show its count; Retired fetches the retired items instead.
function EquipmentPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [register, setRegister] = useState<TeamAssetList>();
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  // A Needs attention link opens the list on its chip (?filter=overdue).
  const [searchParams] = useSearchParams();
  const [chip, setChip] = useState<EquipmentChip | 'not_reviewed' | 'maintenance_due'>(() => {
    const filter = searchParams.get('filter');
    return filter === 'not_reviewed' || filter === 'maintenance_due' ? filter : chipFromQuery(filter);
  });
  const [dialog, setDialog] = useState<Dialog>();
  const action = useManagementMutation();
  const retiredView = chip === 'retired';

  // ---------- Reading the register again after a change ----------
  const load = useCallback(() => {
    teamAssetApi.list(teamId, retiredView ? { status: 'retired' } : {})
      .then(({ data }) => { setRegister(data); setError(''); })
      .catch((err) => setError(axios.isAxiosError(err) && err.response?.status === 403
        ? "Only this team's members can see its equipment."
        : getErrorMessage(err, 'Could not load the equipment.')));
  }, [teamId, retiredView]);

  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [readTeam, teamId]);
  useEffect(() => { load(); }, [load]);

  const items = useMemo(() => register?.items ?? [], [register]);
  const maintenanceFilter = chip === 'not_reviewed' || chip === 'maintenance_due';
  const shown = useMemo(() => {
    if (chip === 'not_reviewed' || chip === 'maintenance_due') {
      const matches = items.filter(item => chip === 'not_reviewed'
        ? item.maintenance?.state === 'not_reviewed' : item.maintenance?.due);
      return filterEquipment(matches, { query, category, chip: 'all' });
    }
    return filterEquipment(items, { query, category, chip });
  }, [items, query, category, chip]);
  const tree = useMemo(() => buildEquipmentTree(shown), [shown]);
  // Kits start folded. While anything is being searched or filtered they open, so a match is never hidden inside one.
  const [openKits, setOpenKits] = useState<Set<number>>(new Set());
  const narrowed = Boolean(query.trim() || category || chip !== 'all');
  const rows = useMemo(() => flattenEquipment(tree, (id) => narrowed || openKits.has(id)), [tree, narrowed, openKits]);
  const toggleKit = (id: number) => setOpenKits((current) => {
    const next = new Set(current);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });
  const mayEdit = Boolean(register?.may_edit);
  const count = (c: EquipmentChip) => c === 'retired' || c === 'all'
    ? (c === chip ? items.length : undefined)
    : items.filter((a) => matchesChip(a, c)).length;
  // Held by me, Overdue and To recover show only when they match something (or are selected).
  const chips = retiredView ? CHIPS : CHIPS.filter((c) => !OPTIONAL_CHIPS.includes(c) || c === chip || (count(c) ?? 0) > 0);
  // ---------- Equipment I hold: what this viewer has, at the top ----------
  const mine = retiredView ? [] : items.filter((a) => a.held_by_me && !(a.parent && items.some((k) => k.id === a.parent!.id && k.held_by_me)));

  const retire = (asset: TeamAsset) => void action.run('retire', 'Could not retire the item.', async () => {
    await teamAssetApi.retire(teamId, asset.id, asset.version);
    setDialog(undefined);
    load();
  });
  const restore = (asset: TeamAsset) => void action.run('restore', 'Could not restore the item.', async () => {
    await teamAssetApi.restore(teamId, asset.id, asset.version);
    load();
  });
  const closeDialog = () => { setDialog(undefined); action.clearError(); };

  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the team ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
          {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
          Equipment
          {!hasBar && team && <Typography
            component="span"
            variant="subtitle1"
            sx={{
              color: "text.secondary",
              minWidth: 0
            }}>{team.name}</Typography>}
        </Typography>
        <Stack
          direction="row"
          sx={{
            gap: 1,
            flexWrap: "wrap"
          }}>
          {/* Only offer imports the team response allows. */}
          {team?.may_import_kinds?.some((kind) => kind === 'assets' || kind === 'sweeps') &&
            <Button component={RouterLink} to={`/teams/${teamId}/roster/import`} variant="outlined" size="small" sx={{ minHeight: 44 }}>Imports</Button>}
          {/* Shows when the server allows the team maintenance queue. */}
          {register?.may_see_maintenance && <Button component={RouterLink} to={`/teams/${teamId}/equipment/maintenance`} variant="outlined" size="small" sx={{ minHeight: 44 }}>Maintenance</Button>}
          {/* Every teammate can open the list of owners. */}
          <Button component={RouterLink} to={`/teams/${teamId}/equipment/owners`} variant="outlined" size="small" sx={{ minHeight: 44 }}>Owners</Button>
        </Stack>
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {/* Restore errors show here; retire errors stay in their dialog. */}
      {action.error && !dialog && <Alert severity="error" onClose={action.clearError}>{action.error}</Alert>}
      {!register && !error && <CircularProgress aria-label="Loading the equipment" />}
      {team?.archived && <Alert severity="info">This team is archived. Its equipment can be read but not changed.</Alert>}

      {/* ========== EQUIPMENT I HOLD: shows when the viewer holds something ========== */}
      {mine.length > 0 && <Paper component="section" aria-labelledby="equipment-i-hold" sx={panelPadding}>
        <Typography id="equipment-i-hold" variant="h6" component="h2" gutterBottom>Equipment I hold</Typography>
        <Box component="ul" sx={stripedRows}>
          {mine.map((asset) => <Box component="li" key={asset.id}>
            <Stack
              direction="row"
              useFlexGap
              sx={{
                justifyContent: "space-between",
                flexWrap: "wrap",
                columnGap: 1,
                alignItems: "center"
              }}>
              <TitleLink to={`/teams/${teamId}/equipment/${asset.id}`} fontWeight="medium">{asset.name}</TitleLink>
              <Stack
                direction="row"
                useFlexGap
                spacing={0.5}
                sx={{
                  flexWrap: "wrap",
                  alignItems: "center"
                }}>
                {dueText(asset.custody) && <Typography variant="body2" color={asset.custody?.overdue_since ? 'error' : 'text.secondary'}>{dueText(asset.custody)}</Typography>}
                {asset.custody?.overdue_since && <Chip size="small" color="error" label="Overdue" />}
                {asset.actions.acknowledge && <Chip size="small" color="warning" label="Acknowledge" clickable component={RouterLink}
                  to={`/teams/${teamId}/equipment/${asset.id}`} />}
              </Stack>
            </Stack>
            {asset.content_count > 0 && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{assetAssignmentText(asset)}, {asset.content_count} inside</Typography>}
          </Box>)}
        </Box>
      </Paper>}

      {register && <Paper component="section" aria-label="Equipment" sx={panelPadding}>
        {/* ========== SEARCH AND FILTERS ========== */}
        <AdminFilterBar value={query} onChange={setQuery} placeholder="Search equipment…">
          <TextField select size="small" label="Category" value={category} onChange={(e) => setCategory(e.target.value)} sx={{ minWidth: 160 }}>
            <MenuItem value="">All categories</MenuItem>
            {CATEGORIES.map((c) => <MenuItem key={c} value={c}>{CATEGORY_LABELS[c]}</MenuItem>)}
          </TextField>
        </AdminFilterBar>
        <Stack direction="row" spacing={1} role="group" aria-label="Filter the equipment" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, mb: 1.5, scrollbarWidth: 'thin' }}>
          {chips.map((c) => {
            const n = count(c);
            return <Chip key={c} size="small" clickable sx={{ flexShrink: 0 }} color={chip === c ? 'primary' : 'default'} variant={chip === c ? 'filled' : 'outlined'}
              label={n === undefined ? CHIP_LABELS[c] : `${CHIP_LABELS[c]} (${n})`} onClick={() => setChip(c)} aria-pressed={chip === c} />;
          })}
          {/* Shows the two maintenance filters to equipment staff on the live register. */}
          {register.may_see_maintenance && !retiredView && (['not_reviewed', 'maintenance_due'] as const).map(key =>
            <Chip key={key} size="small" clickable sx={{ flexShrink: 0 }} label={key === 'not_reviewed' ? 'Not reviewed' : 'Maintenance due'}
              color={chip === key ? 'primary' : 'default'} variant={chip === key ? 'filled' : 'outlined'}
              onClick={() => setChip(key)} aria-pressed={chip === key} />)}
        </Stack>
        {/* Shows under a chip whose name needs saying what it counts. */}
        {!maintenanceFilter && CHIP_CAPTIONS[chip] && <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 1.5
          }}>{CHIP_CAPTIONS[chip]}</Typography>}

        {/* ========== THE REGISTER: kits with their contents nested, then loose items ========== */}
        {tree.length === 0 && <Typography sx={{
          color: "text.secondary"
        }}>
          {items.length ? 'Nothing matches.' : retiredView ? 'No retired equipment.'
            : mayEdit ? 'No equipment yet. Use the Add button to register the first item.' : 'No equipment yet.'}
        </Typography>}
        <EquipmentList teamId={teamId} rows={rows} showDetails={register.may_see_details} onToggleKit={toggleKit}
          onEdit={(asset) => { action.clearError(); setDialog({ type: 'edit', asset }); }}
          onAddInside={(asset) => { action.clearError(); setDialog({ type: 'add', parentId: asset.id }); }}
          onRetire={(asset) => { action.clearError(); setDialog({ type: 'retire', asset }); }}
          onRestore={restore} />
      </Paper>}

      {/* ========== ANTENNA SYSTEMS: independent of the equipment filters ========== */}
      {register && !retiredView && <AntennaSection team={teamId} register={register} />}

      {/* ========== FLOATING ACTION BUTTON: editors register an item ========== */}
      {mayEdit && <Tooltip title="Add equipment"><Fab color="primary" aria-label="Add equipment" sx={{ position: 'fixed', bottom: 16, right: 16 }}
        onClick={() => { action.clearError(); setDialog({ type: 'add', parentId: null }); }}><AddIcon /></Fab></Tooltip>}

      {/* ========== DIALOGS ========== */}
      {register && dialog?.type === 'add' && <AssetDialog teamId={teamId} parentId={dialog.parentId} register={register} onClose={closeDialog} onSaved={load} />}
      {register && dialog?.type === 'edit' && <AssetDialog teamId={teamId} asset={dialog.asset} register={register} onClose={closeDialog} onSaved={load} />}
      {dialog?.type === 'retire' && <MemberDialog title={`Retire ${dialog.asset.name}?`} action="Retire" color="error" busy={Boolean(action.busy)} error={action.error}
        onClose={closeDialog} onSubmit={() => retire(dialog.asset)} onReload={() => { closeDialog(); load(); }}>
        <Typography>It leaves the equipment list and is kept with its history. You can restore it from Retired.</Typography>
      </MemberDialog>}
    </Stack>
  );
}

export default function TeamEquipment() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <EquipmentPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
