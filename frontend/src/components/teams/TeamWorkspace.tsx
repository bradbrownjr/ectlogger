import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Link as RouterLink, Outlet, useLocation, useParams } from 'react-router-dom';
import axios from 'axios';
import { Box, Button, Chip, CircularProgress, Link, Stack, Typography } from '@mui/material';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamDetail } from '../../services/api';
import { activitiesTileText } from '../../utils/teamHome';
import PageToolbar from '../shared/PageToolbar';
import { ProgramChips, TeamCallsign } from './TeamIdentity';
import { isCurrentArea, teamAreaAt, teamAreas } from './teamAreas';
import { TeamWorkspaceContext } from './teamWorkspaceContext';
import { useTeamAreaData } from './useTeamAreaData';

export default function TeamWorkspace() {
  const { teamId } = useParams();
  const { user, isAuthenticated, adminModeOpen } = useAuth();
  const { pathname, search, hash } = useLocation();
  const current = teamAreaAt(pathname, search, hash);
  // A new user or support session gets a fresh cache before anything is painted.
  return <Workspace key={`${teamId}:${user?.id}:${isAuthenticated}:${adminModeOpen}`} id={Number(teamId)}
    current={current} segment={pathname.split('/')[3] ?? ''} authenticated={isAuthenticated} adminModeOpen={adminModeOpen} />;
}

function Workspace({ id, current, segment, authenticated, adminModeOpen }: {
  id: number; current?: string; segment: string; authenticated: boolean; adminModeOpen: boolean;
}) {
  const [team, setTeam] = useState<TeamDetail>();
  const [error, setError] = useState<unknown>();
  const pending = useRef<Promise<{ data: TeamDetail }> | undefined>(undefined);
  const shown = useRef(false);
  const updateTeam = useCallback((detail: TeamDetail) => {
    shown.current = true;
    pending.current = Promise.resolve({ data: detail });
    setTeam(detail);
  }, []);
  // The first page and the route layout share one read, including in flight. A refresh keeps the title and bar up
  // unless the answer says this viewer can no longer open the team: a dropped connection doesn't.
  const readTeam = useCallback((refresh = false) => {
    if (!refresh && pending.current) return pending.current;
    const request = teamApi.get(id).then(({ data }) => {
      if (pending.current === request) { updateTeam(data); setError(undefined); }
      return { data };
    }).catch((failure: unknown) => {
      if (pending.current === request) {
        pending.current = undefined;
        const refused = axios.isAxiosError(failure) && [401, 403, 404].includes(failure.response?.status ?? 0);
        if (refused || !shown.current) { setTeam(undefined); shown.current = false; setError(failure); }
      }
      throw failure;
    });
    pending.current = request;
    return request;
  }, [id, updateTeam]);

  const primary = current !== undefined;
  useEffect(() => {
    if (primary && Number.isSafeInteger(id) && id > 0) void readTeam().catch(() => undefined);
  }, [primary, id, readTeam]);

  // Counts and permissions can change on any page, so the team is read again on the way to the next one.
  const last = useRef(segment);
  useEffect(() => {
    if (last.current === segment) return;
    last.current = segment;
    if (shown.current) void readTeam(true).catch(() => undefined);
  }, [segment, readTeam]);

  // After entering a team's areas, keep their summaries while visiting a deeper page.
  const [visitedAreas, setVisitedAreas] = useState(primary);
  if (primary && !visitedAreas) setVisitedAreas(true);
  const { summaries, locations, boards, plans, plansError, reloadActivities, reloadCallouts } = useTeamAreaData(visitedAreas ? team : undefined, authenticated, adminModeOpen, segment, primary);
  const open = boards?.filter((board) => !board.closed_at);
  const past = boards?.filter((board) => board.closed_at);
  const upcoming = plans?.filter((plan) => !plan.past && !plan.cancelled);
  const items = team ? teamAreas(team, {
    ...summaries,
    open: open?.length ? activitiesTileText(open) : 'None open',
    coming: upcoming?.length ? `${upcoming.length} planned` : 'None planned',
    past: past?.length ? `${past.length} past` : 'None yet',
  }, current) : [];
  // Direct links can open an empty area, such as a member's Deployments list.
  // Setup is a form unless this viewer opens it as Decisions.
  const hasBar = Boolean(team) && primary && (current !== 'setup' || isCurrentArea(items));
  const overview = current === '';
  const region = [team?.region, team?.country].filter(Boolean).join(', ');

  return (
    <TeamWorkspaceContext.Provider value={{ team, error, readTeam, updateTeam, boards, plans, plansError, locations, callouts: summaries.callouts, reloadCallouts, reloadActivities, hasBar }}>
      {hasBar && team && <Box component="header" sx={{ displayPrint: 'none' }}>
        <Box sx={{ px: { xs: 1.5, sm: 2 }, py: overview ? 1.5 : 1, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: { xs: 1, sm: 1.5 } }}>
          <Typography component={overview ? 'h1' : 'p'} variant={overview ? 'h5' : 'h6'} sx={{ overflowWrap: 'anywhere' }}>{team.name}<TeamCallsign callsign={team.callsign} /></Typography>
          {/* An area page has the name alone, so its own title and contents stay near the top. */}
          {overview && (team.description || region || team.section) && <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              flex: '1 1 180px',
              minWidth: 0,
              overflowWrap: 'anywhere',
              order: { xs: 2, md: 0 },
              flexBasis: { xs: '100%', md: 180 }
            }}>
            {team.description}
            {team.description && (region || team.section) && ' '}
            {region}
            {region && team.section && ' · '}
            {team.section && <>Reports to <Link component={RouterLink} to={`/teams/${team.section.id}`}>{team.section.name}</Link>.</>}
          </Typography>}
          <Stack
            direction="row"
            useFlexGap
            spacing={0.75}
            sx={{
              flexWrap: "wrap",
              ml: { sm: 'auto' },
              minWidth: 0,
              display: { xs: overview ? 'flex' : 'none', sm: 'flex' }
            }}>
            <ProgramChips programs={team.programs} />
            {team.stats && <Chip label={`${team.stats.member_count} ${team.stats.member_count === 1 ? 'member' : 'members'}`} size="small" variant="outlined" />}
            {!!open?.length && <Chip label={`${open.reduce((count, board) => count + board.in_count, 0)} in now`} size="small" color="success" variant="outlined" />}
          </Stack>
          {overview && team.actions.apply && <Button component={RouterLink} to={`/teams/${team.id}/apply`} variant="contained"
            startIcon={<PersonAddAltIcon />} sx={{ minHeight: 44 }}>Apply</Button>}
        </Box>
        <PageToolbar label="Team areas" items={items} navigation />
      </Box>}
      {/* Only the area body waits for its code, so the title and bar stay in view. */}
      <Suspense fallback={<Box sx={{ p: 2 }}><CircularProgress aria-label="Loading page" /></Box>}><Outlet /></Suspense>
    </TeamWorkspaceContext.Provider>
  );
}
