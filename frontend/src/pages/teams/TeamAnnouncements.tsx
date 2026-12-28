import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Card, CardContent, Checkbox, Chip, CircularProgress, Container, Fab, FormControlLabel, MenuItem, Paper, Stack, TextField, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import AudienceField, { audienceIds, audienceInput, NO_AUDIENCE, type Audience } from '../../components/teams/AudienceField';
import BackArrow from '../../components/teams/BackArrow';
import MemberDialog from '../../components/teams/MemberDialog';
import { ManagementButton } from '../../components/teams/manage/ManagementControls';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import MarkdownEditor from '../../components/shared/MarkdownEditor';
import MarkdownRender from '../../components/shared/MarkdownRender';
import { useAuth } from '../../contexts/AuthContext';
import { announcementApi, type Announcement, type AnnouncementPage } from '../../services/teamAnnouncements';
import { teamCalloutApi, type CalloutOptions } from '../../services/teamCallouts';
import { getErrorMessage } from '../../utils/apiErrors';
import { announcedTo, emailedText, MESSAGE_MAX, SHOW_DAYS } from '../../utils/announcements';
import { usePageName } from '../../utils/pageTitle';
import { personLabel, teamTime } from '../../utils/tagBoard';

// ========== SENDING ONE ==========
function SendDialog({ teamId, onSent, onClose }: { teamId: number; onSent: (page: AnnouncementPage) => void; onClose: () => void }) {
  const [options, setOptions] = useState<CalloutOptions>();
  const [failed, setFailed] = useState('');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [exercise, setExercise] = useState(false);
  const [days, setDays] = useState(3);
  const [who, setWho] = useState<Audience>(NO_AUDIENCE);
  const { busy, error, run } = useManagementMutation();
  // State changes only on the next paint, so a quick second click is stopped here.
  const sending = useRef(false);
  useEffect(() => {
    let active = true;
    teamCalloutApi(teamId).options().then(({ data }) => { if (active) setOptions(data); })
      .catch((err) => { if (active) setFailed(getErrorMessage(err, "Could not load your team's people.")); });
    return () => { active = false; };
  }, [teamId]);
  const count = audienceIds(options, who)?.length ?? 0;
  const long = message.trim().length > MESSAGE_MAX;
  const submit = () => {
    const audience = audienceInput(who);
    if (sending.current || !audience) return;
    sending.current = true;
    void run('send', 'Could not send the announcement.', async () => {
      onSent((await announcementApi(teamId).send({ subject: subject.trim(), message: message.trim(), exercise, show_days: days, audience })).data);
      onClose();
    }).finally(() => { sending.current = false; });
  };
  return <MemberDialog title="New announcement" action={count ? `Send to ${count === 1 ? '1 person' : `${count} people`}` : 'Send'} maxWidth="sm" busy={Boolean(busy)}
    error={error || failed} disabled={!subject.trim() || !message.trim() || long || !count} onClose={onClose} onSubmit={submit}>
    <TextField label="Subject" required fullWidth value={subject} onChange={(e) => setSubject(e.target.value)} slotProps={{ htmlInput: { maxLength: 200 } }} />
    <MarkdownEditor label="Message" value={message} onChange={setMessage} minRows={6} error={long}
      helperText={long ? `${message.trim().length} characters. The most is ${MESSAGE_MAX}.` : undefined} />
    {options ? <AudienceField options={options} value={who} note="Someone who joins later doesn't get it." onChange={(change) => setWho((now) => ({ ...now, ...change }))} />
      : !failed && <CircularProgress aria-label="Loading your team's people" />}
    <Box><FormControlLabel sx={{ minHeight: 44 }} label="This is for an exercise" control={<Checkbox checked={exercise} onChange={(_, on) => setExercise(on)} />} /></Box>
    <TextField select fullWidth label="Show in ECTLogger for" value={days} onChange={(e) => setDays(Number(e.target.value))}
      helperText="It shows at the top of every page until then, or until the person closes it">
      {SHOW_DAYS.map((value) => <MenuItem key={value} value={value}>{value === 1 ? '1 day' : `${value} days`}</MenuItem>)}
    </TextField>
    <Alert severity="info">It is emailed now and can't be changed afterward. People with no ECTLogger account need a call.</Alert>
  </MemberDialog>;
}

// ========== ONE ANNOUNCEMENT ==========
function AnnouncementCard({ item, zone, onDelete }: { item: Announcement; zone: string; onDelete: () => void }) {
  const { audience } = item;
  return <Card variant="outlined" component="article" aria-label={item.subject}><CardContent>
    <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'flex-start', gap: 1 }}>
      <Box sx={{ minWidth: 0 }}>
        <Typography variant="h6" component="h2" sx={{ overflowWrap: 'anywhere', lineHeight: 1.3 }}>{item.subject}</Typography>
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>{[item.team.name, item.sent_by, teamTime(item.sent_at, zone)].filter(Boolean).join(' · ')}</Typography>
      </Box>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        {item.exercise && <Chip size="small" color="warning" label="EXERCISE" />}
        {item.may_delete && <ManagementButton color="error" onClick={onDelete}>Delete</ManagementButton>}
      </Box>
    </Box>
    <Box sx={{ mt: 1, overflowWrap: 'anywhere' }}><MarkdownRender content={item.message} emptyText="" imagesAsText /></Box>
    {audience && <Box sx={{ mt: 1, pt: 1, borderTop: 1, borderColor: 'divider' }}>
      <Typography variant="body2">To: {announcedTo(audience)}. {emailedText(audience)}</Typography>
      {audience.not_emailed.length > 0 && <Typography variant="body2">Not emailed: {audience.not_emailed.map(personLabel).join(', ')}. Call them.</Typography>}
    </Box>}
  </CardContent></Card>;
}

// ========== TEAM ANNOUNCEMENTS ==========
// Newest first. A member sees the ones sent to them, their section's among them.
function AnnouncementsPage({ teamId }: { teamId: number }) {
  const { hasBar, team, readTeam } = useTeamWorkspace();
  usePageName(team?.name);
  const [page, setPage] = useState<AnnouncementPage>();
  const [error, setError] = useState('');
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState<Announcement>();
  const { busy, error: actionError, run, clearError } = useManagementMutation();
  useEffect(() => {
    let active = true;
    void readTeam().catch(() => undefined);
    announcementApi(teamId).list().then(({ data }) => { if (active) setPage(data); }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      setError(status === 404 ? 'Team unavailable.' : status === 403 ? "Only this team's members can see its announcements." : getErrorMessage(err, 'Could not load the announcements.'));
    });
    return () => { active = false; };
  }, [readTeam, teamId]);
  const more = () => void run('more', 'Could not load the rest.', async () => {
    const { data } = await announcementApi(teamId).list(page!.before!);
    setPage((now) => now && { ...data, announcements: [...now.announcements, ...data.announcements] });
  });
  const add = <Button variant="contained" startIcon={<AddIcon />} sx={{ minHeight: 44 }} onClick={() => setAdding(true)}>New announcement</Button>;

  return <Stack spacing={2}>
    <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
      {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}Announcements
    </Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {!page && !error && <CircularProgress aria-label="Loading the announcements" />}
    {page && !page.announcements.length && <Paper sx={{ p: { xs: 2, sm: 3 } }}>
      {page.may_send ? <Stack spacing={1.5} sx={{ alignItems: 'flex-start' }}>
        <Typography>Tell your team something that needs no answer. To ask who can come, open a deployment.</Typography>{add}
      </Stack> : <Typography sx={{ color: 'text.secondary' }}>No announcements yet.</Typography>}
    </Paper>}
    {page?.announcements.map((item) => <AnnouncementCard key={item.id} item={item} zone={page.timezone} onDelete={() => setDeleting(item)} />)}
    {actionError && !deleting && <Alert severity="error">{actionError}</Alert>}
    {page?.before && <Box><ManagementButton variant="outlined" busy={busy === 'more'} onClick={more}>Show older</ManagementButton></Box>}
    {page?.may_send && <Tooltip title="New announcement"><Fab color="primary" aria-label="New announcement" sx={{ position: 'fixed', bottom: 16, right: 16 }} onClick={() => setAdding(true)}><AddIcon /></Fab></Tooltip>}

    {/* ========== DIALOGS ========== */}
    {adding && <SendDialog teamId={teamId} onSent={setPage} onClose={() => setAdding(false)} />}
    {deleting && <MemberDialog title="Delete this announcement?" action="Delete" color="error" busy={Boolean(busy)} error={actionError}
      onClose={() => { clearError(); setDeleting(undefined); }}
      onSubmit={() => void run('delete', 'Could not delete the announcement.', async () => {
        await announcementApi(teamId).remove(deleting.id);
        setPage((now) => now && { ...now, announcements: now.announcements.filter(({ id }) => id !== deleting.id) });
        setDeleting(undefined);
      })}>
      <Typography>It is taken out of ECTLogger for everyone. Emails already sent stay in people's inboxes.</Typography>
    </MemberDialog>}
  </Stack>;
}

export default function TeamAnnouncements() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <AnnouncementsPage key={`${teamId}-${user?.id}-${adminModeOpen}`} teamId={Number(teamId)} />
  </Container>;
}
