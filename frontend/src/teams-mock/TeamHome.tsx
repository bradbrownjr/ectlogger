import { Link as RouterLink, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider,
  List, ListItem, ListItemButton, ListItemIcon, ListItemText, Paper, Stack, Typography,
} from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import AssignmentOutlinedIcon from '@mui/icons-material/AssignmentOutlined';
import BuildOutlinedIcon from '@mui/icons-material/BuildOutlined';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import DescriptionOutlinedIcon from '@mui/icons-material/DescriptionOutlined';
import GroupsIcon from '@mui/icons-material/Groups';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import PersonOutlineIcon from '@mui/icons-material/PersonOutline';
import PlaceOutlinedIcon from '@mui/icons-material/PlaceOutlined';
import RadioIcon from '@mui/icons-material/Radio';
import SchoolOutlinedIcon from '@mui/icons-material/SchoolOutlined';
import { getAttention, type AttentionItem } from './attention';
import { dateFromToday, getMemberCount, sampleTeams, type Team } from './fixtures';
import SectionSummary from './SectionSummary';
import { getTeamAccess } from './teamAccess';
import { ProgramChips } from './TeamIdentity';
import { TeamsMockFrame, useTeamsMock } from './TeamsMockLayout';

const dateLabel = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
const attentionIcons = {
  equipment: BuildOutlinedIcon,
  applications: AssignmentOutlinedIcon,
  training: SchoolOutlinedIcon,
  profile: PersonOutlineIcon,
  procedure: DescriptionOutlinedIcon,
  coverage: PlaceOutlinedIcon,
};
const buttonSize = { minHeight: 44 };
const panelPadding = { p: { xs: 2, sm: 3 } };
const rowSx = { minHeight: 48, borderRadius: 1, px: { xs: 0.5, sm: 1 }, gap: 1 };

function dueLabel(item: AttentionItem): string {
  if (item.status) return item.status;
  if (item.days < 0) return `${-item.days} ${item.days === -1 ? 'day' : 'days'} overdue`;
  if (item.days === 0) return 'Due today';
  return `Due ${dateLabel.format(dateFromToday(item.days))}`;
}

// ========== MEMBER SUMMARY ==========

function TeamStats({ team }: { team: Team }) {
  const today = dateFromToday(0);
  const yearActivities = team.activities.filter(({ date }) => date.getFullYear() === today.getFullYear());
  const monthActivities = yearActivities.filter(({ date }) => date.getMonth() === today.getMonth());
  const sumHours = (activities: Team['activities']) => activities.reduce((sum, { hours }) => sum + hours, 0);
  const stats = [
    { label: 'Members', value: getMemberCount(team) },
    { label: 'Hours this month', value: sumHours(monthActivities) },
    { label: 'Hours this year', value: sumHours(yearActivities) },
  ];
  return (
    <Box
      component="section"
      aria-label="Team totals"
      sx={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: { xs: 1, sm: 2 } }}
    >
      {stats.map(({ label, value }) => (
        <Paper key={label} sx={{ p: { xs: 1, sm: 2 }, textAlign: 'center' }}>
          <Typography variant="h5" component="div">{value}</Typography>
          <Typography variant="body2" color="text.secondary">{label}</Typography>
        </Paper>
      ))}
    </Box>
  );
}

function AttentionPanel({ items, path }: { items: readonly AttentionItem[]; path: string }) {
  const { linkTo } = useTeamsMock();

  // Members with no due items do not need an attention panel.
  if (!items.length) return null;

  return (
    <Paper component="section" sx={panelPadding}>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Needs attention</Typography>
      <List disablePadding>
        {items.map((item, index) => {
          const Icon = attentionIcons[item.kind];
          return (
            <ListItem key={item.id} disablePadding divider={index < items.length - 1}>
              <ListItemButton component={RouterLink} to={item.kind === 'applications' ? linkTo(`${path}/roster`, { tab: 'applications' }) : item.memberId ? linkTo(`${path}/members/${item.memberId}`) : linkTo(path, { item: item.id })} sx={{ ...rowSx, flexWrap: 'wrap' }}>
                <ListItemIcon sx={{ minWidth: 24 }}><Icon fontSize="small" /></ListItemIcon>
                <ListItemText
                  primary={item.description}
                  primaryTypographyProps={{ variant: 'body2' }}
                  sx={{ flex: '1 1 135px', minWidth: 0 }}
                />
                <Chip
                  label={dueLabel(item)}
                  size="small"
                  color={item.days < 0 ? 'error' : 'warning'}
                  variant="outlined"
                  sx={{ ml: 'auto' }}
                />
                <ChevronRightIcon fontSize="small" color="action" />
              </ListItemButton>
            </ListItem>
          );
        })}
      </List>
    </Paper>
  );
}

// ========== UPCOMING NETS AND TRAINING ==========

function UpcomingEvents({ events, publicOnly, path }: { events: Team['events']; publicOnly: boolean; path: string }) {
  const { linkTo } = useTeamsMock();

  return (
    <Paper component="section" sx={panelPadding}>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>
        {publicOnly ? 'Public schedules and nets' : 'Upcoming nets and training'}
      </Typography>
      {events.length ? (
        <List disablePadding>
          {events.map((event, index) => (
            <ListItem key={event.id} disablePadding divider={index < events.length - 1}>
              <ListItemButton component={RouterLink} to={linkTo(path, { item: `event-${event.id}` })} sx={rowSx}>
                <ListItemIcon sx={{ minWidth: 24 }}>
                  {event.kind === 'net' ? <RadioIcon fontSize="small" /> : <SchoolOutlinedIcon fontSize="small" />}
                </ListItemIcon>
                <ListItemText
                  primary={event.name}
                  secondary={[event.schedule, dateLabel.format(dateFromToday(event.daysFromToday)), event.time].filter(Boolean).join(' · ')}
                />
                <ChevronRightIcon fontSize="small" color="action" />
              </ListItemButton>
            </ListItem>
          ))}
        </List>
      ) : (
        <Typography variant="body2" color="text.secondary">Nothing scheduled.</Typography>
      )}
    </Paper>
  );
}

// ========== TEAM HOME ==========

export default function TeamHome() {
  const { teamId } = useParams();
  const [params] = useSearchParams();
  const { view, linkTo } = useTeamsMock();
  const navigate = useNavigate();
  const team = sampleTeams.find(({ id }) => id === teamId);
  const access = team && getTeamAccess(team, view);
  const back = (
    <Box>
      <Button component={RouterLink} to={linkTo('/teams')} startIcon={<ArrowBackIcon />} sx={buttonSize}>
        Teams
      </Button>
    </Box>
  );

  // Use the same page for unknown teams and private teams outside the viewer's access.
  if (!team || !access?.canOpen) {
    return (
      <TeamsMockFrame>
        {back}
        <Paper sx={panelPadding}>
          <Typography variant="h5" component="h1">Team unavailable</Typography>
        </Paper>
      </TeamsMockFrame>
    );
  }

  const { member, section, canApply, canSeeRoster } = access;
  const path = `/teams/${team.id}`;
  const items = member ? getAttention(team, member) : [];
  const events = team.events.filter((event) => member || event.public)
    .sort((a, b) => a.daysFromToday - b.daysFromToday);
  // Resolve dialog links against visible rows to keep restricted records out of other views.
  const selectedItem = items.find(({ id }) => id === params.get('item'));
  const selectedEvent = !section && events.find(({ id }) => `event-${id}` === params.get('item'));
  const detailTitle = selectedItem?.description || (selectedEvent && selectedEvent.name);
  const closeDetail = () => navigate(linkTo(path), { replace: true });

  return (
    <TeamsMockFrame>
      {back}
      {/* ========== TEAM IDENTITY AND LINKS ========== */}
      <Paper component="header" sx={{ p: { xs: 2, sm: 4 } }}>
        <Stack spacing={1.5}>
          <Typography
            variant="h4"
            component="h1"
            sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}
          >
            <GroupsIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary', flexShrink: 0 }} />
            {team.name}
          </Typography>
          <Typography>{team.description}</Typography>
          <Stack spacing={0.75}>
            <Typography variant="body2" color="text.secondary">{team.region}, {team.country}</Typography>
            {/* Section links are shown to the team and its linked section. */}
            {(member || section) && team.section && (
              <Typography variant="body2" color="text.secondary">Reports to: {team.section.name}</Typography>
            )}
          </Stack>
          <ProgramChips programs={team.programs} />
          <Divider />
          <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
            {canSeeRoster && (
              <Button
                component={RouterLink}
                to={linkTo(`${path}/roster`)}
                variant={member ? 'contained' : 'outlined'}
                startIcon={<GroupsIcon />}
                sx={buttonSize}
              >
                Roster
              </Button>
            )}
            {canApply && (
              <Button
                component={RouterLink}
                to={linkTo(`${path}/apply`)}
                variant={section ? 'outlined' : 'contained'}
                startIcon={<PersonAddAltIcon />}
                sx={buttonSize}
              >
                Apply
              </Button>
            )}
          </Stack>
        </Stack>
      </Paper>

      {/* ========== VIEW-SPECIFIC CONTENT ========== */}
      {member && (
        <>
          <TeamStats team={team} />
          <AttentionPanel items={items} path={path} />
        </>
      )}
      {section ? <SectionSummary team={team} share={section} /> : (
        <UpcomingEvents events={events} publicOnly={!member} path={path} />
      )}

      {/* ========== DETAILS FOR THE SELECTED ROW ========== */}
      {detailTitle && (
        <Dialog open fullWidth maxWidth="xs" onClose={closeDetail} aria-labelledby="teams-detail-title">
          <DialogTitle id="teams-detail-title">{detailTitle}</DialogTitle>
          <DialogContent>
            {selectedItem && (
              <Stack spacing={1}>
                <Typography variant="body2" color="text.secondary">
                  {selectedItem.status ? `${selectedItem.status} since ${dateLabel.format(dateFromToday(selectedItem.days))}` : dueLabel(selectedItem)}
                </Typography>
                <Typography>{selectedItem.detail}</Typography>
              </Stack>
            )}
            {selectedEvent && (
              <Stack spacing={1}>
                <Typography variant="body2" color="text.secondary">
                  {dateLabel.format(dateFromToday(selectedEvent.daysFromToday))} · {selectedEvent.time}
                </Typography>
                <Typography>{selectedEvent.details}</Typography>
              </Stack>
            )}
          </DialogContent>
          <DialogActions>
            <Button variant="outlined" color="inherit" onClick={closeDetail} sx={buttonSize}>Close</Button>
            {selectedItem?.memberId && (
              <Button component={RouterLink} to={linkTo(`${path}/members/${selectedItem.memberId}`)} variant="contained" sx={buttonSize}>
                Profile
              </Button>
            )}
          </DialogActions>
        </Dialog>
      )}
    </TeamsMockFrame>
  );
}
