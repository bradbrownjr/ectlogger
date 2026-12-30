import BackArrow from '../../components/teams/BackArrow';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Chip, CircularProgress, Container, Fab, IconButton, ListItemText, Menu, MenuItem, Paper, Stack,
  Tooltip, Typography,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import AddIcon from '@mui/icons-material/Add';
import MailIcon from '@mui/icons-material/Mail';
import BookmarkBorderIcon from '@mui/icons-material/BookmarkBorder';
import FilterListIcon from '@mui/icons-material/FilterList';
import MoreVertIcon from '@mui/icons-material/MoreVert';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import FileUploadOutlinedIcon from '@mui/icons-material/FileUploadOutlined';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import AskUpdateDialog from '../../components/teams/AskUpdateDialog';
import AddMemberDialog from '../../components/teams/AddMemberDialog';
import ApplicationsPanel from '../../components/teams/ApplicationsPanel';
import ChangeRequestsPanel from '../../components/teams/ChangeRequestsPanel';
import ClaimsPanel from '../../components/teams/ClaimsPanel';
import RosterExportDialog from '../../components/teams/RosterExportDialog';
import RosterList from '../../components/teams/RosterList';
import RosterStationSearch from '../../components/teams/RosterStationSearch';
import { DeleteViewDialog, SaveViewDialog } from '../../components/teams/SavedViewDialogs';
import { emailsText } from '../../utils/teamAskUpdate';
import TeamTabs from '../../components/teams/TeamTabs';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import {
  teamApi, type TeamActions, type TeamChangeResponse, type TeamDetail, type TeamHeldClaim, type TeamMemberResponse, type TeamSavedView, type TeamSavedViewList, type TeamStationSearch,
  type TeamStationSearchResponse, type TeamUnitResponse,
} from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { emptySearch, groupBySearch, hasCanDoParams, searchFromCanDoParams, searchToSend } from '../../utils/teamStations';
import {
  questionChanged, questionToSave, SAVED_VIEW_LIMIT, savedByLine, needsUpdateNotice, savedViewFromParam, searchFromSaved, viewDefinition, viewForSaved,
} from '../../utils/teamSavedViews';
import { formatTime } from '../../utils/dateUtils';
import { rosterHasTraining } from '../../utils/teamTraining';
import { rosterHasBackground } from '../../utils/teamBackgroundCheck';
import { matchesRosterSearch, matchesRosterView, mayImportRoster, rosterViewFromParam, rosterViews, teamViewKey, type RosterView } from '../../utils/teams';

// ========== ROSTER TABS ==========
function rosterTabs(actions: TeamActions) {
  return [
    { id: 'roster', label: 'Roster' },
    ...(actions.review_applications ? [{ id: 'applications', label: 'Applications' }] : []),
  ];
}

// ========== STATION SEARCH GROUPS ==========
// In this order. Not stated is unknown, never "cannot": it is kept apart from Does not match.
const SEARCH_GROUPS = [
  { id: 'matches', label: 'Matches', open: true, empty: 'No one matches.',
    caption: 'A station on their record does what each line asks.' },
  { id: 'needs_confirmation', label: 'Needs confirmation', open: true, empty: 'No one to confirm.',
    caption: 'Close, but something is not recorded or not tested. Ask them, or record a test.' },
  { id: 'does_not_match', label: 'Does not match', open: false, empty: '',
    caption: 'Their stations say they lack something asked for.' },
  { id: 'not_stated', label: 'Not stated', open: false, empty: '',
    caption: 'No station on these records says. Ask them, or add their stations.' },
] as const;

const peopleText = (count: number) => `${count} ${count === 1 ? 'person' : 'people'}`;

// ========== TEAM ROSTER ==========
// Remounted (key) for each team, account and admin mode, so a roster loaded for one viewer is never
// shown to the next, even for a moment.
export default function TeamRoster() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <TeamRosterPage key={teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen })} />;
}

function TeamRosterPage() {
  const { hasBar, readTeam } = useTeamWorkspace();
  const { teamId } = useParams();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const { isAuthenticated, adminModeOpen, user } = useAuth();
  const id = Number(teamId);
  const validId = Number.isSafeInteger(id) && id >= 1;

  const [team, setTeam] = useState<TeamDetail | null>(null);
  usePageName(team?.name);
  const [members, setMembers] = useState<TeamMemberResponse[] | null>(null);
  const [actions, setActions] = useState<TeamActions | null>(null);
  // Roster staff only: the units a unit-scoped grant covers (empty when it covers the whole team).
  const [wholeTeam, setWholeTeam] = useState(true);
  // As the API sent it: true or false for roster staff, absent for everyone else (utils/teams.ts::mayImportRoster).
  const [managesWholeTeam, setManagesWholeTeam] = useState<boolean | null | undefined>();
  const [manageableUnitIds, setManageableUnitIds] = useState<number[]>([]);
  const [requests, setRequests] = useState<TeamChangeResponse[]>([]);
  const [claims, setClaims] = useState<{ teamId: number; userId?: number; rows: TeamHeldClaim[] }>();
  const [claimsError, setClaimsError] = useState('');
  const [units, setUnits] = useState<TeamUnitResponse[]>([]);
  const [unitError, setUnitError] = useState('');
  const [error, setError] = useState('');
  const [extraError, setExtraError] = useState('');
  const [unavailable, setUnavailable] = useState(!validId);
  const [refresh, setRefresh] = useState(0);
  const [query, setQuery] = useState('');
  const [view, setView] = useState<RosterView>('all');
  // Sent to roster staff once the team has a review period; it adds the two review filters.
  const [reviewPeriod, setReviewPeriod] = useState<number | null>(null);
  // The filter named in the page address, applied once the first load says which filters exist.
  const namedView = useRef(params.get('view'));
  const [showAdd, setShowAdd] = useState(false);
  const [showExport, setShowExport] = useState(false);
  // Records ticked on the list (roster staff), and the request to send to them.
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
  const [asking, setAsking] = useState(false);
  const [sentText, setSentText] = useState('');
  // Station search (roster staff): the question asked, and the server's answer for it. A link
  // made for the old Can do filter (?bands=...&together=...) opens as requirement lines.
  const [search, setSearch] = useState<TeamStationSearch>(() => searchFromCanDoParams(params) ?? emptySearch());
  const [searchResult, setSearchResult] = useState<{ query: string; data: TeamStationSearchResponse; at: string } | null>(null);
  const [searchError, setSearchError] = useState('');
  // The search stays folded away until the header's filter button opens it (or a search is on).
  const [searchOpen, setSearchOpen] = useState(false);
  // Saved views (roster staff): the team's named roster questions. savedId is the one on screen; the roster's
  // own view and search are then the working copy of it, and Save changes writes them back.
  const [savedViews, setSavedViews] = useState<TeamSavedViewList | null>(null);
  const [viewsError, setViewsError] = useState('');
  const [savedId, setSavedId] = useState<number | null>(null);
  const [viewDialog, setViewDialog] = useState<'save' | 'rename' | 'delete' | null>(null);
  const [viewMenu, setViewMenu] = useState<HTMLElement | null>(null);
  const chipRow = useRef<HTMLDivElement>(null);
  // Opens a saved view: its built-in chip, and its search filled in and folded open (a view with no
  // search leaves the search folded away). The caller passes what the roster offers, which a load
  // has not put in state yet.
  const openSaved = useCallback((saved: TeamSavedView, period: number | null | undefined, hasTraining: boolean, hasBackground: boolean) => {
    setSavedId(saved.id);
    setView(viewForSaved(saved, period, hasTraining, hasBackground));
    setSearch(searchFromSaved(saved));
    setSearchOpen(Boolean(saved.search));
  }, []);
  // Drop the old Can do parameters from the address once read, so a reload starts clean.
  useEffect(() => {
    if (!hasCanDoParams(params)) return;
    const next = new URLSearchParams(params);
    ['bands', 'modes', 'kinds', 'together'].forEach((key) => next.delete(key));
    setParams(next, { replace: true });
  }, [params, setParams]);

  // ---------- Load the team, its roster, and what staff need besides ----------
  useEffect(() => {
    if (!validId) return undefined;
    let active = true;
    setError(''); setExtraError(''); setUnitError(''); setClaimsError(''); setUnavailable(false);
    (async () => {
      try {
        // A roster change can update the member count in the shared title.
        const [teamResponse, rosterResponse] = await Promise.all([readTeam(refresh > 0), teamApi.roster(id)]);
        if (!active) return;
        const { members: list, actions: rosterActions, manages_whole_team: whole, manageable_unit_ids: unitIds, review_period_days: period } = rosterResponse.data;
        setReviewPeriod(period ?? null);
        // A link from Needs attention names a filter (?view=review_overdue), or a saved view
        // (?view=saved-12, opened below once the saved views are read); keep the viewer's own
        // choice on a later reload.
        const named = namedView.current;
        if (namedView.current) setView(rosterViewFromParam(namedView.current, period, rosterHasTraining(list), rosterHasBackground(list)));
        namedView.current = null;
        setTeam(teamResponse.data); setMembers(list); setActions(rosterActions);
        setWholeTeam(whole !== false); setManagesWholeTeam(whole); setManageableUnitIds(unitIds ?? []);
        // The API sends roster scope only to roster staff. Claim review also requires an active team.
        if (isAuthenticated && typeof whole === 'boolean' && !teamResponse.data.archived) {
          void teamApi.heldClaims(id).then(({ data }) => {
            if (active) setClaims({ teamId: id, userId: user?.id, rows: data });
          }).catch(() => {
            if (!active) return;
            setClaims({ teamId: id, userId: user?.id, rows: [] });
            setClaimsError('Could not load the accounts to confirm.');
          });
        } else {
          setClaims(undefined);
        }
        // Staff also read the waiting change requests, and anyone who may add a record needs the units.
        const [changes, unitList, viewList] = await Promise.allSettled([
          rosterActions.see_full_roster ? teamApi.changeRequests(id) : Promise.resolve(null),
          rosterActions.create_member_record ? teamApi.units(id) : Promise.resolve(null),
          rosterActions.see_full_roster ? teamApi.savedViews(id) : Promise.resolve(null),
        ]);
        if (!active) return;
        setSavedViews(viewList.status === 'fulfilled' && viewList.value ? viewList.value.data : null);
        setViewsError(viewList.status === 'rejected' ? 'Could not load the saved views.' : '');
        // A deleted or unknown saved view in the link leaves the roster on All, with no error.
        const linked = viewList.status === 'fulfilled' && viewList.value ? savedViewFromParam(named, viewList.value.data.views) : null;
        if (linked) openSaved(linked, period, rosterHasTraining(list), rosterHasBackground(list));
        setRequests(changes.status === 'fulfilled' && changes.value ? changes.value.data : []);
        setUnits(unitList.status === 'fulfilled' && unitList.value ? unitList.value.data : []);
        if (changes.status === 'rejected') setExtraError('Could not load the waiting changes.');
        if (unitList.status === 'rejected') setUnitError('Could not load the team’s units.');
      } catch (err) {
        if (!active) return;
        // A refused or failed reload shows no earlier copy of the roster: drop everything loaded for it.
        setTeam(null); setMembers(null); setActions(null); setRequests([]); setUnits([]); setSavedViews(null); setSavedId(null);
        setWholeTeam(true); setManagesWholeTeam(undefined); setManageableUnitIds([]);
        setClaims(undefined);
        // A 404 covers a hidden team and a roster the viewer may not read.
        if (axios.isAxiosError(err) && err.response?.status === 404) setUnavailable(true);
        else setError(getErrorMessage(err, 'Could not load the roster.'));
      }
    })();
    return () => { active = false; };
  }, [readTeam, id, validId, isAuthenticated, adminModeOpen, refresh, user?.id, openSaved]);

  const staff = Boolean(actions?.see_full_roster);
  // Staff rows carry training counts once the team has chosen its training: adds Training needed.
  const training = staff && rosterHasTraining(members ?? []);
  // Staff rows carry background_check_needed once the team asks for a background check: adds Background check needed.
  const background = staff && rosterHasBackground(members ?? []);

  // ---------- Ask the server whose stations meet the search ----------
  const asked = staff ? searchToSend(search) : null;
  const askedKey = asked ? JSON.stringify(asked) : '';
  const searchOn = Boolean(asked);
  const searchShown = staff && (searchOpen || searchOn);
  useEffect(() => {
    if (!askedKey) { setSearchResult(null); setSearchError(''); return undefined; }
    let active = true;
    setSearchError('');
    teamApi.stationSearch(id, JSON.parse(askedKey)).then(({ data }) => { if (active) setSearchResult({ query: askedKey, data, at: new Date().toISOString() }); })
      .catch((err) => { if (active) { setSearchResult(null); setSearchError(getErrorMessage(err, 'Could not search the stations.')); } });
    return () => { active = false; };
  }, [id, askedKey, refresh]);
  // Only an answer to the question now on screen is used.
  const searchData = searchOn && searchResult?.query === askedKey ? searchResult.data : null;
  const tabs = actions ? rosterTabs(actions) : [];
  const tabId = tabs.find((tab) => tab.id === params.get('tab'))?.id ?? tabs[0]?.id ?? 'roster';
  const setTab = (next: string) => {
    const nextParams = new URLSearchParams(params);
    if (next === tabs[0]?.id) nextParams.delete('tab'); else nextParams.set('tab', next);
    setParams(nextParams);
  };

  const filtered = useMemo(
    () => (members ?? []).filter((member) => matchesRosterSearch(member, query) && (!staff || matchesRosterView(member, view))),
    [members, query, view, staff],
  );
  // With the station search on: the rows the other filters keep, in the search's four groups,
  // each with the reason it is there. Nothing stated is its own group, never "does not match".
  const groups = useMemo(() => (searchData ? groupBySearch(filtered, searchData) : null), [filtered, searchData]);
  const reasons = useMemo(() => (groups
    ? new Map(Object.values(groups).flat().map((entry) => [entry.row.id, entry.reason])) : undefined), [groups]);

  // ---------- Which units the Add member dialog may offer ----------
  // Whole-team staff may use any active unit (optional). A unit-scoped manager may use only the
  // units their grant covers, and must pick at least one.
  const scoped = !wholeTeam;
  const offeredUnits = useMemo(() => {
    const active = units.filter((unit) => !unit.archived_at);
    return scoped ? active.filter((unit) => manageableUnitIds.includes(unit.id)) : active;
  }, [units, scoped, manageableUnitIds]);

  // Only ticked people on screen count, so nobody hidden by a filter is emailed.
  const chosen = useMemo(() => filtered.filter((member) => selected.has(member.id) && member.actions.manage).map((member) => member.id), [filtered, selected]);
  const mayAsk = staff && !team?.archived && Boolean(members?.some((member) => member.actions.manage));
  const selection = mayAsk ? { ids: new Set(chosen), onChange: (ids: number[], on: boolean) => {
    setSentText('');
    setSelected(() => { const next = new Set(chosen); ids.forEach((mid) => (on ? next.add(mid) : next.delete(mid))); return next; });
  } } : undefined;
  const nameFor = (membershipId: number) => members?.find((member) => member.id === membershipId)?.name || 'A member';
  const versionFor = (membershipId: number) => members?.find((member) => member.id === membershipId)?.version;
  const reload = () => setRefresh((value) => value + 1);
  const reloadClaims = (inviteId: number) => {
    setClaims((current) => current && { ...current, rows: current.rows.filter((claim) => claim.invite_id !== inviteId) });
    reload();
  };
  // ---------- Saved views ----------
  const savedList = savedViews?.views ?? [];
  const selectedView = savedList.find((item) => item.id === savedId) ?? null;
  // A view whose stored search no longer fits can always be saved over (Save changes clears needs_update).
  const viewChanged = Boolean(selectedView && (selectedView.needs_update || questionChanged(selectedView, view, search)));
  const atViewLimit = savedList.length >= (savedViews?.limit ?? SAVED_VIEW_LIMIT);
  // The row scrolls sideways, so a view opened from a link or just saved is brought into sight.
  useEffect(() => {
    if (savedId == null) return;
    chipRow.current?.querySelector(`[data-saved-chip="${savedId}"]`)?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  }, [savedId, savedList.length]);
  const reloadViews = async () => {
    try {
      const { data } = await teamApi.savedViews(id);
      setSavedViews(data); setViewsError('');
    } catch (err) { setViewsError(getErrorMessage(err, 'Could not load the saved views.')); }
  };
  // Each returns '' once it worked, or the message the dialog shows.
  const saveView = async (name: string) => {
    try {
      const { data } = await teamApi.saveView(id, { name, ...questionToSave(view, search) });
      await reloadViews();
      setSavedId(data.id); setViewDialog(null);
      return '';
    } catch (err) { void reloadViews(); return getErrorMessage(err, 'Could not save the view.'); }
  };
  const renameView = async (name: string) => {
    if (!selectedView) return '';
    try {
      await teamApi.changeView(id, selectedView.id, { version: selectedView.version, name });
      await reloadViews(); setViewDialog(null);
      return '';
    } catch (err) { void reloadViews(); return getErrorMessage(err, 'Could not rename the view.'); }
  };
  const deleteView = async () => {
    if (!selectedView) return '';
    try {
      await teamApi.deleteView(id, selectedView.id, selectedView.version);
      await reloadViews();
      setSavedId(null); setViewDialog(null);
      return '';
    } catch (err) { void reloadViews(); return getErrorMessage(err, 'Could not delete the view.'); }
  };
  // Writes the roster's chip and search back into the view on screen.
  const saveViewChanges = async () => {
    setViewMenu(null);
    if (!selectedView) return;
    try {
      await teamApi.changeView(id, selectedView.id, { version: selectedView.version, ...questionToSave(view, search) });
      await reloadViews();
    } catch (err) { setViewsError(getErrorMessage(err, 'Could not save the changes.')); void reloadViews(); }
  };
  const pickBuiltIn = (next: RosterView) => { setSavedId(null); setView(next); };
  const builtinCaption = rosterViews(reviewPeriod, training, background).find((item) => item.id === view)?.caption ?? '';
  const loading = !members && !error && !unavailable;
  const profilePath = (member: TeamMemberResponse) => `/teams/${id}/members/${member.id}`;

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
      {unavailable && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography variant="h5" component="h1" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>{!hasBar && <BackArrow to={`/teams/${teamId}`} label="Back to the team" />}Roster unavailable</Typography></Paper>}
      {error && <Alert severity="error">{error}</Alert>}
      {loading && <CircularProgress aria-label="Loading roster" />}
      {members && actions && team && <>
        {/* ========== LIST PAGE HEADER ========== */}
        {/* The server sorts the roster by last name, so there are no sort toggles. */}
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
          <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere' }}>
            {!hasBar && <BackArrow to={`/teams/${teamId}`} label={`Back to ${team.name}`} />}Roster
            {!hasBar && <Typography component="span" variant="subtitle1" sx={{
              color: "text.secondary"
            }}>{team.name}</Typography>}
          </Typography>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 0.5, ml: { xs: -0.5, sm: 0 } }}>
            {/* Roster staff: opens the station search; primary while it is open. */}
            {staff && <Button size="small" color={searchShown ? 'primary' : 'inherit'} startIcon={<FilterListIcon />} sx={{ minHeight: 44 }}
              aria-pressed={searchShown} onClick={() => setSearchOpen((open) => !open)}>Search stations</Button>}
            {/* Shows for those who may import (an administrator or whole-team roster manager, team not archived). */}
            {mayImportRoster({ manages_whole_team: managesWholeTeam }, team) && <Button size="small" color="inherit" startIcon={<FileUploadOutlinedIcon />}
              sx={{ minHeight: 44 }} onClick={() => navigate(`/teams/${id}/roster/import`)}>Import</Button>}
            {/* Shows for anyone who may download a roster file: the directory, the full roster, or both. */}
            {(actions.export_directory || actions.export_staff_roster) && <Button size="small" color="inherit" startIcon={<FileDownloadOutlinedIcon />}
              sx={{ minHeight: 44 }} onClick={() => setShowExport(true)}>Export</Button>}
          </Box>
        </Box>
        {extraError && <Alert severity="error">{extraError}</Alert>}
        <TeamTabs label="Roster sections" tabs={tabs} value={tabId} onChange={setTab}>
          {tabId === 'roster' && <Stack spacing={2}>
            {/* ========== WAITING CHANGE REQUESTS (staff) ========== */}
            {staff && requests.length > 0 && <ChangeRequestsPanel teamId={id} requests={requests} nameFor={nameFor} versionFor={versionFor} onChanged={reload} />}
            {/* ========== ACCOUNT LINKS TO REVIEW (roster staff) ========== */}
            {claims?.teamId === id && claims.userId === user?.id && <>
              {claimsError && <Alert severity="error">{claimsError}</Alert>}
              <ClaimsPanel key={`${id}:${user?.id}`} teamId={id} claims={claims.rows} preferUtc={user?.prefer_utc} onChanged={reloadClaims} />
            </>}
            {/* ========== SEARCH AND SAVED VIEWS ========== */}
            <Box>
              <AdminFilterBar value={query} onChange={setQuery} placeholder="Search name or callsign" />
              {/* M3: a Training select joins the search row for staff. */}
              {staff && <>
                {/* Roster views: the built-in chips, then the team's saved views, in one row of small chips that scrolls sideways on a narrow screen. */}
                <Stack ref={chipRow} direction="row" spacing={1} aria-label="Roster views" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, scrollbarWidth: 'thin' }}>
                  {rosterViews(reviewPeriod, training, background).map((item) => (
                    <Chip key={item.id} clickable size="small" color={view === item.id && !selectedView ? 'primary' : 'default'} variant={view === item.id && !selectedView ? 'filled' : 'outlined'}
                      label={`${item.label} (${members.filter((member) => matchesRosterView(member, item.id)).length})`}
                      onClick={() => pickBuiltIn(item.id)} sx={{ flexShrink: 0 }} />
                  ))}
                  {/* The team's saved views come after the built-in ones; the bookmark marks them. */}
                  {savedList.map((item) => (
                    <Chip key={`saved-${item.id}`} data-saved-chip={item.id} clickable size="small" icon={<BookmarkBorderIcon />} color={savedId === item.id ? 'primary' : 'default'}
                      variant={savedId === item.id ? 'filled' : 'outlined'} label={item.name}
                      onClick={() => openSaved(item, reviewPeriod, training, background)} sx={{ flexShrink: 0, maxWidth: 240 }} />
                  ))}
                </Stack>
                {viewsError && <Alert severity="error" sx={{ mt: 1 }}>{viewsError}</Alert>}
                {/* ========== VIEW DEFINITION ========== */}
                {/* The chip's built-in caption, or a saved view's whole question, who saved it and when. */}
                {selectedView ? <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.5 }}>
                  <Box sx={{ flex: 1, minWidth: 0, overflowWrap: 'anywhere' }}>
                    <Typography variant="body2" component="p" sx={{
                      color: "text.secondary"
                    }}>{viewDefinition(builtinCaption, selectedView.search)}</Typography>
                    {needsUpdateNotice(selectedView) && <Typography variant="body2" component="p" sx={{
                      color: "warning.main"
                    }}>{needsUpdateNotice(selectedView)}</Typography>}
                    <Typography variant="body2" component="p" sx={{
                      color: "text.secondary"
                    }}>
                      {savedByLine(selectedView, user?.prefer_utc)}{viewChanged && <Typography component="span" variant="body2" sx={{
                      color: "warning.main"
                    }}>{' '}Changed since saved.</Typography>}
                    </Typography>
                  </Box>
                  {/* Whoever saved the view, or a team administrator. */}
                  {selectedView.can_change && <Tooltip title="Saved view options">
                    <IconButton size="small" aria-label="Saved view options" aria-haspopup="menu" onClick={(event) => setViewMenu(event.currentTarget)}><MoreVertIcon fontSize="small" /></IconButton>
                  </Tooltip>}
                </Box> : <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>{builtinCaption}</Typography>}
                <Menu anchorEl={viewMenu} open={Boolean(viewMenu)} onClose={() => setViewMenu(null)}>
                  <MenuItem disabled={!viewChanged} onClick={() => void saveViewChanges()}><ListItemText>Save changes</ListItemText></MenuItem>
                  <MenuItem onClick={() => { setViewMenu(null); setViewDialog('rename'); }}><ListItemText>Rename</ListItemText></MenuItem>
                  <MenuItem onClick={() => { setViewMenu(null); setViewDialog('delete'); }}><ListItemText>Delete</ListItemText></MenuItem>
                </Menu>
                {/* ========== STATION SEARCH (staff) ========== */}
                {searchShown && <RosterStationSearch search={search} onChange={setSearch} offerTraining={training}
                  onSaveView={savedViews?.may_save ? () => setViewDialog('save') : undefined}
                  saveViewBlocked={atViewLimit ? `A team can keep ${savedViews?.limit ?? SAVED_VIEW_LIMIT} saved views. Delete one first.` : undefined} />}
              </>}
            </Box>
            {/* ========== SELECTED MEMBERS (roster staff) ========== */}
            {sentText && <Alert severity="success" onClose={() => setSentText('')}>{sentText}</Alert>}
            {/* Shows once somebody is ticked, and stays in sight while the list scrolls.
                The icon is left off on a phone, so it all fits on one line. */}
            {chosen.length > 0 && <Paper variant="outlined" sx={{ position: 'sticky', top: 8, zIndex: 2, px: { xs: 1, sm: 2 }, py: 0.5, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: { xs: 0.5, sm: 1 } }}>
              <Typography sx={{ flexGrow: 1 }}>{chosen.length} selected</Typography>
              <Button color="inherit" sx={{ minHeight: 44 }} onClick={() => setSelected(new Set())}>Clear</Button>
              <Button variant="contained" startIcon={<MailIcon />} sx={{ minHeight: 44, '& .MuiButton-startIcon': { display: { xs: 'none', sm: 'inherit' } } }} onClick={() => setAsking(true)}>Ask to update</Button>
            </Paper>}
            {searchError && <Alert severity="error">{searchError}</Alert>}
            {searchOn && !searchData && !searchError && <CircularProgress size={24} aria-label="Searching stations" />}
            {/* ========== ROSTER (no station search) ========== */}
            {!searchOn && <>
              <RosterList members={filtered} staff={staff} profilePath={profilePath} selection={selection} />
              {!filtered.length && <Typography sx={{
                color: "text.secondary"
              }}>No matching members.</Typography>}
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{peopleText(filtered.length)}</Typography>
            </>}
            {/* ========== STATION SEARCH RESULTS: four groups ========== */}
            {/* Matches and Needs confirmation stay open; Does not match and Not stated fold with their count. */}
            {groups && <>
              {searchResult && <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>Results as of {formatTime(searchResult.at, user?.prefer_utc)}</Typography>}
              {SEARCH_GROUPS.map((group) => {
                const rows = groups[group.id];
                const list = <>
                  <Typography
                    variant="body2"
                    sx={{
                      color: "text.secondary",
                      mb: 1
                    }}>{group.caption}</Typography>
                  <RosterList members={rows.map((entry) => entry.row)} staff={staff} reasons={reasons} profilePath={profilePath} selection={selection} />
                </>;
                if (group.open) return (
                  <Box component="section" key={group.id} aria-label={group.label}>
                    <Typography variant="h6" component="h2">{group.label} ({rows.length})</Typography>
                    {rows.length ? list : <Typography sx={{
                      color: "text.secondary"
                    }}>{group.empty}</Typography>}
                  </Box>
                );
                if (!rows.length) return null;
                return <Accordion key={group.id} disableGutters variant="outlined">
                  <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                    <Typography>{group.label} ({rows.length})</Typography>
                  </AccordionSummary>
                  <AccordionDetails>{list}</AccordionDetails>
                </Accordion>;
              })}
              {searchData && searchData.not_searched > 0 && <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {searchData.not_searched} {searchData.not_searched === 1 ? 'record is' : 'records are'} outside your units and {searchData.not_searched === 1 ? 'was' : 'were'} not searched.
              </Typography>}
            </>}
          </Stack>}
          {/* Reviewers open the application queue from its tab or a Teams card. */}
          {tabId === 'applications' && actions.review_applications &&
            <ApplicationsPanel key={id} teamId={id} members={members} preferUtc={user?.prefer_utc} onChanged={reload} />}
        </TeamTabs>
        {/* ========== FLOATING ACTION BUTTON ========== */}
        {/* Staff who may add a record without an account. */}
        {tabId === 'roster' && actions.create_member_record && <Tooltip title="Add member"><Fab color="primary" aria-label="Add member" sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={() => setShowAdd(true)}><AddIcon /></Fab></Tooltip>}
        {viewDialog === 'save' && <SaveViewDialog mode="save" initialName="" others={savedList} onSubmit={saveView} onClose={() => setViewDialog(null)}
          definition={viewDefinition(builtinCaption, questionToSave(view, search).search)} />}
        {viewDialog === 'rename' && selectedView && <SaveViewDialog mode="rename" initialName={selectedView.name} others={savedList.filter((item) => item.id !== selectedView.id)}
          definition={viewDefinition(rosterViews(reviewPeriod, training, background).find((item) => item.id === selectedView.builtin)?.caption ?? '', selectedView.search)}
          onSubmit={renameView} onClose={() => setViewDialog(null)} />}
        {viewDialog === 'delete' && selectedView && <DeleteViewDialog view={selectedView} onConfirm={deleteView} onClose={() => setViewDialog(null)} />}
        {asking && <AskUpdateDialog teamId={id} memberIds={chosen} nameFor={nameFor} onClose={() => setAsking(false)}
          onSent={({ invites, asks }) => { setAsking(false); setSelected(new Set()); setSentText(`Sending ${emailsText(invites + asks)}.`); reload(); }} />}
        {showExport && <RosterExportDialog teamId={id} actions={actions} onClose={() => setShowExport(false)} />}
        {showAdd && <AddMemberDialog teamId={id} units={offeredUnits} requireUnit={scoped} unitError={unitError}
          onClose={() => setShowAdd(false)} onCreated={(memberId) => navigate(`/teams/${id}/members/${memberId}`)} />}
      </>}
    </Stack></Container>
  );
}
