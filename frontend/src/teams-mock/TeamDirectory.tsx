import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Box, Button, Card, CardActions, CardContent, Dialog, DialogActions,
  DialogContent, DialogTitle, Fab, MenuItem, Stack, TextField, ToggleButton,
  ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArrowForwardIcon from '@mui/icons-material/ArrowForward';
import AssignmentOutlinedIcon from '@mui/icons-material/AssignmentOutlined';
import GroupsIcon from '@mui/icons-material/Groups';
import PeopleAltOutlinedIcon from '@mui/icons-material/PeopleAltOutlined';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import PlaceOutlinedIcon from '@mui/icons-material/PlaceOutlined';
import SortByAlphaIcon from '@mui/icons-material/SortByAlpha';
import CardActionButton from '../components/CardActionButton';
import { getMemberCount, programsByCountry, sampleTeams, type Country, type Team } from './fixtures';
import { getTeamAccess } from './teamAccess';
import { ProgramChips, TeamAvatar } from './TeamIdentity';
import { TeamsMockFrame, useTeamsMock } from './TeamsMockLayout';

type SortOrder = 'name' | 'size' | 'region';

function compareTeams(a: Team, b: Team, sort: SortOrder): number {
  const alphabetical = a.name.localeCompare(b.name);
  if (sort === 'size') return getMemberCount(b) - getMemberCount(a) || alphabetical;
  if (sort === 'region') return a.region.localeCompare(b.region) || alphabetical;
  return alphabetical;
}

const actionGroup = { display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 };

// ========== DIRECTORY CARD ==========

function TeamCard({ team }: { team: Team }) {
  const { view, linkTo } = useTeamsMock();
  const navigate = useNavigate();
  const { member, canApply } = getTeamAccess(team, view);
  const count = getMemberCount(team);
  const path = `/teams/${team.id}`;
  const canReview = member?.grants?.includes('applications')
    && team.applications.some(({ status }) => status === 'pending');

  return (
    <Card component="article" sx={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
      <CardContent sx={{ flex: 1 }}>
        <Stack spacing={1.25}>
          <Stack direction="row" alignItems="center" spacing={1.5}>
            <TeamAvatar team={team} />
            <Box>
              <Typography variant="subtitle1" component="h3" fontWeight="medium">{team.name}</Typography>
              <Typography variant="body2" color="text.secondary">{team.region}, {team.country}</Typography>
            </Box>
          </Stack>
          <ProgramChips programs={team.programs} />
          <Typography variant="body2" color="text.secondary">
            {count} {count === 1 ? 'member' : 'members'}
          </Typography>
        </Stack>
      </CardContent>
      {/* ========== STAFF AND STANDARD CARD ACTIONS ========== */}
      <CardActions
        disableSpacing
        sx={{ flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 0.5 }}
      >
        {/* Application review is available to approvers with pending applications. */}
        {canReview && (
          <Box sx={actionGroup}>
            <CardActionButton
              icon={<AssignmentOutlinedIcon />}
              label="Review"
              tooltip="Review applications"
              onClick={() => navigate(linkTo(`${path}/roster`, { tab: 'applications' }))}
            />
          </Box>
        )}
        <Box sx={actionGroup}>
          <CardActionButton
            icon={<ArrowForwardIcon />}
            label="Open"
            color={canApply ? 'inherit' : 'primary'}
            tooltip={`Open ${team.name}`}
            onClick={() => navigate(linkTo(path))}
          />
          {/* Apply opens the application page. The footer performs no submission. */}
          {canApply && (
            <CardActionButton
              icon={<PersonAddAltIcon />}
              label="Apply"
              color="primary"
              tooltip={`Apply to ${team.name}`}
              onClick={() => navigate(linkTo(`${path}/apply`))}
            />
          )}
        </Box>
      </CardActions>
    </Card>
  );
}

function TeamGroup({ title, teams }: { title: string; teams: readonly Team[] }) {
  if (!teams.length) return null;

  return (
    <Box component="section">
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>{title}</Typography>
      <Box
        sx={{
          display: 'grid',
          gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(min(100%, 300px), 1fr))' },
          gap: { xs: 2, sm: 3 },
        }}
      >
        {teams.map((team) => <TeamCard key={team.id} team={team} />)}
      </Box>
    </Box>
  );
}

// ========== TEAM SETUP PREVIEW ==========

function StartTeamDialog({ onClose }: { onClose: () => void }) {
  const [country, setCountry] = useState<Country>('United States');
  const [programs, setPrograms] = useState<string[]>([]);
  const [name, setName] = useState('');

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs" aria-labelledby="teams-start-title">
      <DialogTitle id="teams-start-title">Start a team</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <TextField label="Team name" value={name} onChange={(event) => setName(event.target.value)} />
          <TextField
            select
            label="Country"
            value={country}
            onChange={(event) => {
              setCountry(event.target.value as Country);
              setPrograms([]);
            }}
          >
            {Object.keys(programsByCountry).map((option) => (
              <MenuItem key={option} value={option}>{option}</MenuItem>
            ))}
          </TextField>
          <TextField
            select
            label="Programs"
            value={programs}
            onChange={(event) => {
              const value = event.target.value;
              setPrograms(typeof value === 'string' ? value.split(',') : value);
            }}
            SelectProps={{ multiple: true }}
          >
            {programsByCountry[country].map((option) => <MenuItem key={option} value={option}>{option}</MenuItem>)}
          </TextField>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button variant="outlined" color="inherit" onClick={onClose} sx={{ minHeight: 44 }}>Close</Button>
      </DialogActions>
    </Dialog>
  );
}

// ========== TEAMS DIRECTORY ==========

export default function TeamDirectory() {
  const { view } = useTeamsMock();
  const [sort, setSort] = useState<SortOrder>('name');
  const [showStart, setShowStart] = useState(false);
  const ordered = [...sampleTeams].sort((a, b) => compareTeams(a, b, sort));
  const memberships = ordered.filter((team) => getTeamAccess(team, view).member);
  const discoverable = ordered.filter((team) => team.discoverable && !getTeamAccess(team, view).member);

  return (
    <TeamsMockFrame maxWidth="lg">
      {/* ========== PAGE TITLE AND CONTROLS ========== */}
      {/* Same header as the Schedule page: title on the left, list controls as
          small icon toggles on the right (DESIGN.md "List Page Header"). */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography
          variant="h4"
          component="h1"
          sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}
        >
          <GroupsIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary' }} />
          Teams
        </Typography>
        {/* Sort order toggle */}
        <ToggleButtonGroup
          value={sort}
          exclusive
          onChange={(_, next: SortOrder | null) => { if (next) setSort(next); }}
          size="small"
        >
          <ToggleButton value="name" aria-label="sort alphabetically">
            <Tooltip title="Sort alphabetically"><SortByAlphaIcon fontSize="small" /></Tooltip>
          </ToggleButton>
          <ToggleButton value="size" aria-label="sort by size">
            <Tooltip title="Sort by number of members"><PeopleAltOutlinedIcon fontSize="small" /></Tooltip>
          </ToggleButton>
          <ToggleButton value="region" aria-label="sort by region">
            <Tooltip title="Sort by region"><PlaceOutlinedIcon fontSize="small" /></Tooltip>
          </ToggleButton>
        </ToggleButtonGroup>
      </Box>

      {/* ========== TEAMS BY MEMBERSHIP ========== */}
      <TeamGroup title="Your teams" teams={memberships} />
      <TeamGroup title={memberships.length ? 'Other teams' : 'Discover teams'} teams={discoverable} />

      {/* ========== FLOATING ACTION BUTTON ========== */}
      {/* Start a team: the same place and look as Create schedule on the
          Schedule page. Only the team lead sees the setup preview. */}
      {view === 'lead' && (
        <Tooltip title="Start a team">
          <Fab color="primary" aria-label="start a team" sx={{ position: 'fixed', bottom: 16, right: 16 }}
            onClick={() => setShowStart(true)}>
            <AddIcon />
          </Fab>
        </Tooltip>
      )}
      {view === 'lead' && showStart && <StartTeamDialog onClose={() => setShowStart(false)} />}
    </TeamsMockFrame>
  );
}
