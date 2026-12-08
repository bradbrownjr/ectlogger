import { useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import {
  Box, Button, Card, CardContent, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  MenuItem, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import GroupsIcon from '@mui/icons-material/Groups';
import { sampleTeams, type Application, type TeamMember } from './fixtures';
import { BackLink, Unavailable } from './MockPage';
import MockTabs from './MockTabs';
import { getTeamAccess } from './teamAccess';
import { TeamsMockFrame, useTeamsMock } from './TeamsMockLayout';
import AdminFilterBar from '../components/admin/AdminFilterBar';

// Deployment values are stored lower case; show them in sentence case.
const deploymentLabel = (value: string) => value.charAt(0).toUpperCase() + value.slice(1);

const savedViews = [
  { label: 'All', description: 'All roster records', match: (_member: TeamMember) => true },
  { label: 'Deployable', description: 'Active and willing to deploy', match: (m: TeamMember) => m.stage === 'active' && m.deployment === 'willing' },
  { label: 'Unable to deploy', description: 'Active and unable to deploy', match: (m: TeamMember) => m.stage === 'active' && m.deployment === 'unable' },
  { label: 'Reserve', description: 'Reserve members', match: (m: TeamMember) => m.stage === 'reserve' },
  { label: 'Home-based', description: 'Active or reserve members supporting from home or remotely', match: (m: TeamMember) => (m.stage === 'active' || m.stage === 'reserve') && m.participation.some((place) => place === 'home' || place === 'remote') },
  { label: 'Trainees', description: 'Trainees', match: (m: TeamMember) => m.stage === 'trainee' },
  { label: 'Interested', description: 'Interested, not yet in training', match: (m: TeamMember) => m.stage === 'interested' },
  { label: 'Historical', description: 'Historical records', match: (m: TeamMember) => m.stage === 'historical' },
  { label: 'Unclassified', description: 'Conditional or unknown deployment', match: (m: TeamMember) => m.stage !== 'historical' && (m.deployment === 'unknown' || m.deployment === 'conditional') },
] as const;

export function MemberBadges({ member }: { member: TeamMember }) {
  const participation = member.participation.map((value) => value === 'home' && member.independentSupportStation ? 'Home-based' : ({ home: 'Home', mobile: 'Mobile', field: 'Field', remote: 'Remote' })[value]);
  return (
    <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5}>
      <Chip size="small" label={member.stage === 'external' ? 'External' : member.stage.charAt(0).toUpperCase() + member.stage.slice(1)} />
      {member.historical && <Chip size="small" label={member.historical.disposition} variant="outlined" />}
      {participation.map((label) => <Chip key={label} size="small" label={label} variant="outlined" />)}
    </Stack>
  );
}

const nextSteps = ['Coordinator will call', 'Orientation', 'Mentor', 'Training', 'Introductory net'];

// ========== APPLICATION REVIEW ==========

function ApplicationReview({ applications }: { applications: readonly Application[] }) {
  const [selected, setSelected] = useState<Application | null>(null);
  const [step, setStep] = useState('');
  const [decision, setDecision] = useState('');
  const open = (application: Application) => { setSelected(application); setStep(''); setDecision(''); };

  return (
    <>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Pending applications</Typography>
      {applications.filter((item) => item.status === 'pending').map((application) => (
        <Box key={application.id} sx={{ borderBottom: 1, borderColor: 'divider' }}>
          <Button fullWidth onClick={() => open(application)} sx={{ minHeight: 56, justifyContent: 'flex-start', textTransform: 'none', textAlign: 'left' }}>
            <Box>
              <Typography>{application.name}</Typography>
              <Typography variant="body2" color="text.secondary">
                {application.sections?.find((s) => s.title === 'About you')?.answer ?? 'No interests given'}
                {' · '}
                {application.reviewDueInDays < 0 ? 'Review overdue' : `Review due in ${application.reviewDueInDays} days`}
                {' · '}
                {application.sections?.filter((s) => s.state === 'answered').length ?? 0} of 5 sections shared
              </Typography>
            </Box>
          </Button>
        </Box>
      ))}
      {!applications.some((item) => item.status === 'pending') && <Typography>No pending applications.</Typography>}
      {selected && (
        <Dialog open onClose={() => setSelected(null)} fullWidth maxWidth="sm" aria-labelledby="review-title">
          <DialogTitle id="review-title">{selected.name}</DialogTitle>
          <DialogContent>
            {decision ? <Typography>{decision}. Next step: {step}.</Typography> : (
              <Stack spacing={2} sx={{ pt: 1 }}>
                {selected.sections?.map((section) => (
                  <Box key={section.title}>
                    <Typography variant="subtitle2">{section.title}</Typography>
                    <Typography variant="body2" color="text.secondary">{section.answer}</Typography>
                  </Box>
                ))}
                <TextField select required label="Next step" value={step} onChange={(event) => setStep(event.target.value)}>
                  {nextSteps.map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}
                </TextField>
              </Stack>
            )}
          </DialogContent>
          <DialogActions>
            <Button color="inherit" variant="outlined" onClick={() => setSelected(null)} sx={{ minHeight: 44 }}>Close</Button>
            {!decision && (
              <>
                <Button color="error" disabled={!step} onClick={() => setDecision('Declined')} sx={{ minHeight: 44 }}>Decline</Button>
                <Button variant="contained" disabled={!step} onClick={() => setDecision('Approved')} sx={{ minHeight: 44 }}>Approve</Button>
              </>
            )}
          </DialogActions>
        </Dialog>
      )}
    </>
  );
}

// ========== ROSTER ==========

export default function TeamRoster() {
  const { teamId } = useParams();
  const [params, setParams] = useSearchParams();
  const { view, linkTo } = useTeamsMock();
  const [query, setQuery] = useState('');
  const [saved, setSaved] = useState(0);
  const [training, setTraining] = useState('');
  const [capability, setCapability] = useState('');
  const team = sampleTeams.find((item) => item.id === teamId);
  const access = team && getTeamAccess(team, view);
  if (!team || !access?.canSeeRoster) return <Unavailable />;

  const staff = Boolean(access.member?.grants?.includes('roster'));
  const canReview = Boolean(access.member?.grants?.includes('applications'));
  const tab = canReview && params.get('tab') === 'applications' ? 1 : 0;
  const setTab = (value: number) => {
    const next = new URLSearchParams(params);
    if (value === 1) next.set('tab', 'applications');
    else next.delete('tab');
    setParams(next);
  };
  const visible = team.members.filter((m) => staff ? m.stage !== 'external' : ['active', 'reserve', 'trainee'].includes(m.stage));
  const topicOptions = [...new Set(team.training.map((record) => record.topic || record.course))].sort();
  const filtered = visible.filter((member) => {
    const matchesName = `${member.name} ${member.callsign ?? ''}`.toLowerCase().includes(query.toLowerCase().trim());
    const matchesTraining = !training || team.training.some((record) => record.memberId === member.id && (record.topic || record.course) === training);
    const matchesCapability = !capability || member.stations?.some((station) => station.capabilities.includes(capability as 'HF' | 'Winlink' | 'LoRa mesh' | 'Deployable station'));
    return matchesName && (!staff || (savedViews[saved].match(member) && matchesTraining && matchesCapability));
  });
  const path = `/teams/${team.id}`;
  const contact = (member: TeamMember) => access.member && member.shareWithTeam ? `${member.email} · ${member.phone}` : '';
  const profile = (member: TeamMember) => linkTo(`${path}/members/${member.id}`);

  return (
    <TeamsMockFrame maxWidth="lg">
      <BackLink path={path} label={team.name} />
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        <GroupsIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary' }} />Roster
      </Typography>
      <MockTabs labels={canReview ? ['Roster', 'Applications'] : ['Roster']} value={tab} onChange={setTab}>
        {tab === 1 ? <ApplicationReview applications={team.applications} /> : (
          <Stack spacing={2}>
            {/* ========== SEARCH AND STAFF FILTERS ========== */}
            {/* The app's standard filter row: a small search box with the other
                filters beside it, wrapping to full lines on a phone. */}
            <Box>
              <AdminFilterBar value={query} onChange={setQuery} placeholder="Search name or callsign">
                {staff && (
                  <>
                    <TextField select size="small" label="Training" value={training} onChange={(event) => setTraining(event.target.value)} sx={{ minWidth: 160, flex: { xs: '1 1 100%', sm: '0 1 auto' } }}>
                      <MenuItem value="">All</MenuItem>
                      {topicOptions.map((topic) => <MenuItem key={topic} value={topic}>{topic}</MenuItem>)}
                    </TextField>
                    <TextField select size="small" label="Capability" value={capability} onChange={(event) => setCapability(event.target.value)} sx={{ minWidth: 160, flex: { xs: '1 1 100%', sm: '0 1 auto' } }}>
                      <MenuItem value="">All</MenuItem>
                      {['HF', 'Winlink', 'LoRa mesh', 'Deployable station'].map((option) => <MenuItem key={option} value={option}>{option}</MenuItem>)}
                    </TextField>
                  </>
                )}
              </AdminFilterBar>
              {staff && (
                <>
                  {/* Saved views: one row of small chips, like the net header's frequency
                      chips. On a narrow screen the row scrolls sideways instead of wrapping. */}
                  <Stack direction="row" spacing={1} aria-label="Saved views"
                    sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, scrollbarWidth: 'thin' }}>
                    {savedViews.map((item, index) => (
                      <Chip key={item.label} clickable size="small" color={saved === index ? 'primary' : 'default'} variant={saved === index ? 'filled' : 'outlined'}
                        label={`${item.label} (${visible.filter(item.match).length})`} onClick={() => setSaved(index)} sx={{ flexShrink: 0 }} />
                    ))}
                  </Stack>
                  <Typography variant="caption" color="text.secondary">{savedViews[saved].description}</Typography>
                </>
              )}
            </Box>
            {/* ========== DESKTOP TABLE ========== */}
            <TableContainer sx={{ display: { xs: 'none', md: 'block' } }}>
              <Table>
                <TableHead><TableRow>
                  <TableCell>Name</TableCell><TableCell>Callsign</TableCell><TableCell>Title</TableCell>
                  {access.member && <TableCell>Unit</TableCell>}
                  {staff && <><TableCell>Stage and participation</TableCell><TableCell>Deployment</TableCell><TableCell>Last confirmed</TableCell></>}
                  {access.member && !staff && <TableCell>Contact</TableCell>}
                </TableRow></TableHead>
                <TableBody>{filtered.map((member) => (
                  <TableRow key={member.id} hover>
                    <TableCell><Button component={RouterLink} to={profile(member)} sx={{ minHeight: 44, textTransform: 'none' }}>{member.name}</Button></TableCell>
                    <TableCell>{member.callsign}</TableCell><TableCell>{member.title}</TableCell>
                    {access.member && <TableCell>{member.unitNumber}</TableCell>}
                    {staff && <><TableCell><MemberBadges member={member} /></TableCell><TableCell>{deploymentLabel(member.deployment)}</TableCell><TableCell>{member.lastConfirmed || 'Unknown'}</TableCell></>}
                    {access.member && !staff && <TableCell>{contact(member) || 'Not shared'}</TableCell>}
                  </TableRow>
                ))}</TableBody>
              </Table>
            </TableContainer>
            {/* ========== PHONE CARDS ========== */}
            <Stack spacing={1} sx={{ display: { xs: 'flex', md: 'none' } }}>
              {filtered.map((member) => (
                <Card variant="outlined" key={member.id}>
                  <CardContent>
                    <Button component={RouterLink} to={profile(member)} sx={{ minHeight: 44, textTransform: 'none', p: 0 }}>{member.name}</Button>
                    <Typography variant="body2" color="text.secondary">{[member.callsign, member.title, access.member && member.unitNumber ? `Unit ${member.unitNumber}` : ''].filter(Boolean).join(' · ') || 'No callsign'}</Typography>
                    {staff && <Stack spacing={1} sx={{ mt: 1 }}><MemberBadges member={member} /><Typography variant="body2">Deployment: {deploymentLabel(member.deployment).toLowerCase()}</Typography><Typography variant="body2">Last confirmed: {member.lastConfirmed || 'Unknown'}</Typography></Stack>}
                    {access.member && !staff && contact(member) && <Typography variant="body2" sx={{ mt: 1 }}>{contact(member)}</Typography>}
                  </CardContent>
                </Card>
              ))}
            </Stack>
            {!filtered.length && <Typography color="text.secondary">No matching members.</Typography>}
            <Typography variant="body2" color="text.secondary">{filtered.length} {filtered.length === 1 ? 'person' : 'people'}</Typography>
          </Stack>
        )}
      </MockTabs>
    </TeamsMockFrame>
  );
}
