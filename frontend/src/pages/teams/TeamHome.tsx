import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Container, Divider, Link, List, ListItem, ListItemButton, ListItemText, Paper, Stack, Typography } from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import GroupsIcon from '@mui/icons-material/Groups';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import Sensitive from '../../components/shared/Sensitive';
import { ProgramChips } from '../../components/teams/TeamIdentity';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamDetail, type TeamSectionLinkResponse, type TeamSectionPerson, type TeamSectionShare } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';

const panelPadding = { p: { xs: 2, sm: 3 } };

// ========== SECTION SHARE ==========
function SharedPeople({ title, people }: { title: string; people: TeamSectionPerson[] }) {
  return <Paper component="section" sx={panelPadding}>
    <Typography variant="h6" component="h2" sx={{ mb: 1 }}>{title}</Typography>
    {people.length ? <Stack component="ul" spacing={1} sx={{ listStyle: 'none', p: 0, m: 0 }}>
      {people.map((person, index) => <Box component="li" key={index}>
        <Typography>{person.name || person.callsign}</Typography>
        <Typography variant="body2" color="text.secondary">{[person.name && person.callsign, ...person.titles].filter(Boolean).join(' · ')}</Typography>
        {/* Contact details appear only when included in the share. */}
        {person.contact && <>
          <Typography variant="body2" color="text.secondary">{[
            person.contact.email && <Sensitive key="email" kind="email" value={person.contact.email} />,
            person.contact.phone_cell && <Sensitive key="cell" kind="phone" value={person.contact.phone_cell} />,
            person.contact.phone_home && <Sensitive key="home" kind="phone" value={person.contact.phone_home} />,
          ].filter(Boolean).map((part, index) => <span key={index}>{index > 0 && ' · '}{part}</span>)}</Typography>
          {(person.contact.ok_to_text != null || person.contact.ok_to_call != null) && <Typography variant="body2" color="text.secondary">
            {[person.contact.ok_to_text == null ? null : `Text: ${person.contact.ok_to_text ? 'Yes' : 'No'}`, person.contact.ok_to_call == null ? null : `Call: ${person.contact.ok_to_call ? 'Yes' : 'No'}`].filter(Boolean).join(' · ')}
          </Typography>}
        </>}
      </Box>)}
    </Stack> : <Typography variant="body2" color="text.secondary">No {title.toLowerCase()} listed.</Typography>}
  </Paper>;
}

function SectionSummary({ share }: { share: TeamSectionShare }) {
  return <>
    {/* A field omitted by the API is not shared with this viewer. */}
    {share.leadership && <SharedPeople title="Leadership" people={share.leadership} />}
    {share.member_list && <SharedPeople title="Members" people={share.member_list} />}
  </>;
}

// ========== LINKED TEAMS ==========
function SectionLinks({ links }: { links: TeamSectionLinkResponse[] }) {
  return <Paper component="section" sx={panelPadding}>
    <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Teams</Typography>
    {links.length ? <List disablePadding>{links.map((link, index) => {
      const content = <><ListItemText primary={link.name} secondary={link.region} sx={{ minWidth: 0, overflowWrap: 'anywhere' }} />{link.may_open && link.status === 'pending' && <Chip size="small" label="Pending" variant="outlined" />}{!link.may_open && <Typography variant="body2" color="text.secondary">{link.status === 'pending' ? 'Pending' : 'Linked'}</Typography>}{link.may_open && <ChevronRightIcon fontSize="small" color="action" />}</>;
      return <ListItem key={link.id} disablePadding divider={index < links.length - 1}>
        {/* Only rows the API says are visible link to the team page. */}
        {link.may_open ? <ListItemButton component={RouterLink} to={`/teams/${link.team_id}`} sx={{ minHeight: 48, gap: 1 }}>{content}</ListItemButton> : <Box sx={{ display: 'flex', alignItems: 'center', minHeight: 48, width: '100%', px: 2, gap: 1 }}>{content}</Box>}
      </ListItem>;
    })}</List> : <Typography variant="body2" color="text.secondary">No teams linked.</Typography>}
  </Paper>;
}

// ========== TEAM HOME ==========
export default function TeamHome() {
  const { teamId } = useParams();
  const { isAuthenticated, adminModeOpen } = useAuth();
  const [team, setTeam] = useState<TeamDetail | null>(null);
  const [share, setShare] = useState<TeamSectionShare | null>(null);
  const [links, setLinks] = useState<TeamSectionLinkResponse[] | null>(null);
  const [error, setError] = useState('');
  const [extraError, setExtraError] = useState('');
  const [unavailable, setUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true); setTeam(null); setShare(null); setLinks(null); setError(''); setExtraError(''); setUnavailable(false);
    const id = Number(teamId);
    if (!Number.isSafeInteger(id) || id < 1) { setUnavailable(true); setLoading(false); return () => { active = false; }; }
    teamApi.get(id).then(async (response) => {
      if (!active) return;
      const detail = response.data;
      setTeam(detail);
      setLoading(false);
      const requests: Promise<void>[] = [];
      // Section leadership reads the share here. The team's own roster staff have the
      // roster; their preview of the share belongs on the management page.
      if (detail.kind === 'team' && detail.actions.see_section_share && !detail.actions.see_full_roster) requests.push(teamApi.sectionShare(id).then((result) => { if (active) setShare(result.data); }));
      if (detail.kind === 'section' && detail.actions.see_members_view) requests.push(teamApi.sectionLinks(id).then((result) => { if (active) setLinks(result.data); }));
      const results = await Promise.allSettled(requests);
      if (active && results.some((result) => result.status === 'rejected')) setExtraError('Could not load all team information.');
    }).catch((err) => {
      if (!active) return;
      if (axios.isAxiosError(err) && err.response?.status === 404) setUnavailable(true);
      else setError(getErrorMessage(err, 'Could not load the team.'));
      setLoading(false);
    });
    return () => { active = false; };
  }, [teamId, isAuthenticated, adminModeOpen]);

  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
    <Box><Button component={RouterLink} to="/teams" startIcon={<ArrowBackIcon />} sx={{ minHeight: 44 }}>Teams</Button></Box>
    {/* A 404 covers both hidden and missing teams. */}
    {unavailable && <Paper sx={panelPadding}><Typography variant="h5" component="h1">Team unavailable</Typography></Paper>}
    {error && <Alert severity="error">{error}</Alert>}
    {loading && <CircularProgress aria-label="Loading team" />}
    {team && <>
      {/* ========== TEAM IDENTITY AND LINKS ========== */}
      <Paper component="header" sx={{ p: { xs: 2, sm: 4 } }}><Stack spacing={1.5}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere' }}><GroupsIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary', flexShrink: 0 }} />{team.name}</Typography>
        {team.description && <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{team.description}</Typography>}
        <Stack spacing={0.75}>
          {(team.region || team.country) && <Typography variant="body2" color="text.secondary">{[team.region, team.country].filter(Boolean).join(', ')}</Typography>}
          {team.section && <Typography variant="body2" color="text.secondary">Reports to: <Link component={RouterLink} to={`/teams/${team.section.id}`}>{team.section.name}</Link></Typography>}
        </Stack>
        <ProgramChips programs={team.programs} />
        {(team.actions.see_directory || team.actions.apply) && <><Divider /><Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
          {team.actions.see_directory && <Button component={RouterLink} to={`/teams/${team.id}/roster`} variant="contained" startIcon={<GroupsIcon />} sx={{ minHeight: 44 }}>Roster</Button>}
          {team.actions.apply && <Button component={RouterLink} to={`/teams/${team.id}/apply`} variant="contained" startIcon={<PersonAddAltIcon />} sx={{ minHeight: 44 }}>Apply</Button>}
        </Stack></>}
      </Stack></Paper>
      {/* ========== MEMBER TOTALS ========== */}
      {team.stats && <Box component="section" aria-label="Team totals" sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: 2 }}>
        {[{ label: team.stats.member_count === 1 ? 'Member' : 'Members', value: team.stats.member_count }, { label: 'Hours this month', value: team.stats.hours_this_month }, { label: 'Hours this year', value: team.stats.hours_this_year }].filter((stat) => stat.value != null).map((stat) => <Paper key={stat.label} sx={{ p: { xs: 1, sm: 2 }, textAlign: 'center' }}><Typography variant="h5" component="div">{stat.value}</Typography><Typography variant="body2" color="text.secondary">{stat.label}</Typography></Paper>)}
      </Box>}
      {/* M3: Add training and capability attention when those records exist. */}
      {/* M4: Add upcoming nets and events when team schedules are available. */}
      {extraError && <Alert severity="error">{extraError}</Alert>}
      {/* Section share and section links appear only for eligible viewers. */}
      {share && <SectionSummary share={share} />}
      {links && <SectionLinks links={links} />}
    </>}
  </Stack></Container>;
}
