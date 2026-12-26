import { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Chip, CircularProgress, Container, Fab, Button, Paper, Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import CategoryOutlinedIcon from '@mui/icons-material/CategoryOutlined';
import SortByAlphaIcon from '@mui/icons-material/SortByAlpha';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import ViewListIcon from '@mui/icons-material/ViewList';
import ViewModuleIcon from '@mui/icons-material/ViewModule';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import BackArrow from '../../components/teams/BackArrow';
import ImportLocationsDialog from '../../components/teams/locations/ImportLocationsDialog';
import LocationDialog from '../../components/teams/locations/LocationDialog';
import { LocationCard, LocationListRow } from '../../components/teams/locations/LocationRow';
import MemberDialog from '../../components/teams/MemberDialog';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamLocationApi, type TeamDetail, type TeamLocation, type TeamLocationImportResult, type TeamLocationList } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import {
  filterLocations, LOCATION_CHIP_LABELS, locationTypeLabel, matchesChip, sortLocations, typesInUse, type LocationChip, type LocationSort,
} from '../../utils/teamLocations';

const panelPadding = { p: { xs: 2, sm: 3 } };
const VIEW_KEY = 'ectlogger.teamLocations.view';
type View = 'list' | 'cards';

type Dialog =
  | { type: 'edit'; location?: TeamLocation }
  | { type: 'archive'; location: TeamLocation }
  | { type: 'import' };

// The saved view is a per-browser convenience; a browser without storage reads as the list.
function savedView(): View {
  try { return localStorage.getItem(VIEW_KEY) === 'cards' ? 'cards' : 'list'; } catch { return 'list'; }
}

// ========== TEAM LOCATIONS ==========
// The places the team supports or works from. Teammates read it, but the server sends a member only the supported
// locations, by name, type and what works by radio; team staff (anyone holding a grant) read every location with its address, coordinates,
// notes and extra columns; team administrators (`may_manage`) add, change, archive, restore and import. Which of
// these a viewer is, is the server's call: nothing here hides what the server did not send.
function LocationsPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [list, setList] = useState<TeamLocationList>();
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [chip, setChip] = useState<LocationChip>('all');
  const [type, setType] = useState('');
  const [sort, setSort] = useState<LocationSort>('name');
  const [view, setView] = useState<View>(savedView);
  const [dialog, setDialog] = useState<Dialog>();
  const [imported, setImported] = useState<TeamLocationImportResult>();
  const action = useManagementMutation();

  // ---------- Reading the list again after a change ----------
  // Staff always fetch the archived ones too, so each chip can show its count; a member is sent none.
  const load = useCallback(() => {
    teamLocationApi.list(teamId, true)
      .then(({ data }) => { setList(data); setError(''); })
      .catch((err) => setError(axios.isAxiosError(err) && err.response?.status === 403
        ? "Only this team's members can see its locations."
        : getErrorMessage(err, 'Could not load the locations.')));
  }, [teamId]);

  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [readTeam, teamId]);
  useEffect(() => { load(); }, [load]);

  const manage = Boolean(list?.may_manage);
  const staff = Boolean(list?.may_see_details);
  const all = useMemo(() => list?.locations ?? [], [list]);
  const shown = useMemo(() => sortLocations(filterLocations(all, { query, type, chip }), sort), [all, query, type, chip, sort]);
  const types = useMemo(() => typesInUse(all.filter((l) => matchesChip(l, chip))), [all, chip]);
  const count = (c: LocationChip) => all.filter((l) => matchesChip(l, c)).length;
  const chips = (['all', 'supported', 'not_supported', 'archived'] as LocationChip[]).filter((c) => count(c) > 0 || c === 'all');

  const changeView = (_: unknown, next: View | null) => {
    if (!next) return;
    setView(next);
    try { localStorage.setItem(VIEW_KEY, next); } catch { /* A browser without storage keeps the choice for this visit only. */ }
  };
  const open = (next: Dialog) => { action.clearError(); setDialog(next); };
  const closeDialog = () => { setDialog(undefined); action.clearError(); };

  const archive = (location: TeamLocation) => void action.run('archive', 'Could not archive the location.', async () => {
    await teamLocationApi.archive(teamId, location.id, location.version);
    setDialog(undefined);
    load();
  });
  const restore = (location: TeamLocation) => void action.run('restore', 'Could not restore the location.', async () => {
    await teamLocationApi.restore(teamId, location.id, location.version);
    load();
  });

  const handlers = { manage, onEdit: (location: TeamLocation) => open({ type: 'edit', location }),
    onArchive: (location: TeamLocation) => open({ type: 'archive', location }), onRestore: restore };

  return (
    <Stack spacing={2}>
      {/* ========== LIST PAGE HEADER: title on the left, import, sort and view on the right (DESIGN.md) ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
          {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
          Locations
          {!hasBar && team && <Typography
            component="span"
            variant="subtitle1"
            sx={{
              color: "text.secondary",
              minWidth: 0
            }}>{team.name}</Typography>}
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          {/* Team administrators only. */}
          {manage && <Button color="inherit" startIcon={<UploadFileIcon />} sx={{ minHeight: 44 }} onClick={() => open({ type: 'import' })}>Import</Button>}
          <ToggleButtonGroup size="small" exclusive value={sort} aria-label="Sort the locations" onChange={(_, next: LocationSort | null) => { if (next) setSort(next); }}>
            <ToggleButton value="name" aria-label="Sort alphabetically"><Tooltip title="Sort alphabetically"><SortByAlphaIcon fontSize="small" /></Tooltip></ToggleButton>
            <ToggleButton value="type" aria-label="Sort by type"><Tooltip title="Sort by type"><CategoryOutlinedIcon fontSize="small" /></Tooltip></ToggleButton>
          </ToggleButtonGroup>
          <ToggleButtonGroup size="small" exclusive value={view} aria-label="View the locations" onChange={changeView}>
            <ToggleButton value="list" aria-label="List view"><Tooltip title="List view"><ViewListIcon fontSize="small" /></Tooltip></ToggleButton>
            <ToggleButton value="cards" aria-label="Card view"><Tooltip title="Card view"><ViewModuleIcon fontSize="small" /></Tooltip></ToggleButton>
          </ToggleButtonGroup>
        </Box>
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {/* Restore errors show here; the others stay in their dialog. */}
      {action.error && !dialog && <Alert severity="error" onClose={action.clearError}>{action.error}</Alert>}
      {imported && <Alert severity="success" onClose={() => setImported(undefined)}>
        {imported.added === 0 ? 'No new locations were added.' : `Added ${imported.added} ${imported.added === 1 ? 'location' : 'locations'}.`}
        {imported.already_on_list > 0 && ` ${imported.already_on_list} already on the list ${imported.already_on_list === 1 ? 'was' : 'were'} left as ${imported.already_on_list === 1 ? 'it is' : 'they are'}.`}
        {imported.repeated > 0 && ` ${imported.repeated} repeated in the file ${imported.repeated === 1 ? 'was' : 'were'} skipped.`}
      </Alert>}
      {!list && !error && <CircularProgress aria-label="Loading the locations" />}
      {team?.archived && <Alert severity="info">This team is archived. Its locations can be read but not changed.</Alert>}
      {/* Shows to team staff: why a member's list is shorter. */}
      {staff && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Members see only the locations marked supported: the name, type and what works by radio. Addresses, coordinates and notes are for team staff.</Typography>}

      {list && <Paper component="section" aria-label="Locations" sx={panelPadding}>
        {/* ========== SEARCH AND FILTERS ========== */}
        {all.length > 0 && <>
          <AdminFilterBar value={query} onChange={setQuery} placeholder="Search locations…" />
          <Stack direction="row" spacing={1} role="group" aria-label="Filter the locations" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, mb: 1.5, scrollbarWidth: 'thin' }}>
            {/* Status chips: staff see every status; a member is sent only supported locations, so there is nothing to split. */}
            {staff && chips.map((c) => <Chip key={c} size="small" clickable sx={{ flexShrink: 0 }} color={chip === c ? 'primary' : 'default'}
              variant={chip === c ? 'filled' : 'outlined'} label={`${LOCATION_CHIP_LABELS[c]} (${count(c)})`} aria-pressed={chip === c}
              onClick={() => { setChip(c); setType(''); }} />)}
            {/* Type chips: only the types in the list, so a short list is not a wall of chips. */}
            {types.length > 1 && types.map((t) => <Chip key={t} size="small" clickable sx={{ flexShrink: 0 }} color={type === t ? 'primary' : 'default'}
              variant={type === t ? 'filled' : 'outlined'} label={locationTypeLabel(t)} aria-pressed={type === t}
              onClick={() => setType(type === t ? '' : t)} />)}
          </Stack>
        </>}

        {/* ========== EMPTY STATES ========== */}
        {all.length === 0 && (manage
          ? <Typography>No locations yet. Use the Add button to record the first one, or import an agency's site list.</Typography>
          : <Typography sx={{
          color: "text.secondary"
        }}>{staff ? 'No locations recorded yet.' : 'No supported locations have been listed yet.'}</Typography>)}
        {all.length > 0 && shown.length === 0 && <Typography sx={{
          color: "text.secondary"
        }}>Nothing matches.</Typography>}

        {/* ========== LOCATIONS 1: striped list ========== */}
        {shown.length > 0 && view === 'list' && <Stack component="ul" spacing={0.5} sx={stripedRows}>
          {shown.map((location) => <LocationListRow key={location.id} location={location} staff={staff} {...handlers} />)}
        </Stack>}

        {/* ========== LOCATIONS 2: cards (DESIGN.md "Card Grids") ========== */}
        {shown.length > 0 && view === 'cards' && <Box sx={{
          display: 'grid', gap: { xs: 2, sm: 3 },
          gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(max(280px, calc(100% / 6 - 20px)), 1fr))' },
        }}>
          {shown.map((location) => <Box key={location.id} sx={{ display: 'flex', minWidth: 0 }}><LocationCard location={location} staff={staff} {...handlers} /></Box>)}
        </Box>}
      </Paper>}

      {/* ========== FLOATING ACTION BUTTON: team administrators add a location ========== */}
      {manage && <Tooltip title="Add a location"><Fab color="primary" aria-label="Add a location" sx={{ position: 'fixed', bottom: 16, right: 16 }}
        onClick={() => open({ type: 'edit' })}><AddIcon /></Fab></Tooltip>}

      {/* ========== DIALOGS ========== */}
      {dialog?.type === 'edit' && <LocationDialog teamId={teamId} location={dialog.location} onClose={closeDialog} onSaved={load} />}
      {dialog?.type === 'import' && <ImportLocationsDialog teamId={teamId} onClose={closeDialog} onImported={(result) => { setImported(result); load(); }} />}
      {dialog?.type === 'archive' && <MemberDialog title={`Archive ${dialog.location.name}?`} action="Archive" color="error" busy={Boolean(action.busy)}
        error={action.error} onClose={closeDialog} onSubmit={() => archive(dialog.location)} onReload={() => { closeDialog(); load(); }}>
        <Typography>It leaves the list and is kept. Equipment kept there still shows it. You can restore it from Archived.</Typography>
      </MemberDialog>}
    </Stack>
  );
}

export default function TeamLocations() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <LocationsPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
