import { useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import {
  Alert, Avatar, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, MenuItem, Paper, Stack, Switch, TextField, Typography,
} from '@mui/material';
import AttachFileIcon from '@mui/icons-material/AttachFile';
import PersonIcon from '@mui/icons-material/Person';
import { sampleTeams, type Team, type TeamMember } from './fixtures';
import { BackLink, Unavailable } from './MockPage';
import MockTabs from './MockTabs';
import { MemberBadges } from './TeamRoster';
import { getTeamAccess } from './teamAccess';
import { TeamsMockFrame, useTeamsMock } from './TeamsMockLayout';

const tabs = ['About', 'Contact and sharing', 'Participation', 'Training', 'Stations and equipment'];
const tabIds = ['about', 'contact', 'participation', 'training', 'stations'];

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <Box><Typography variant="body2" color="text.secondary">{label}</Typography><Typography component="div">{children}</Typography></Box>;
}

function EditDialog({ title, value, onClose, onApply }: { title: string; value: string; onClose: () => void; onApply: (value: string) => void }) {
  const [draft, setDraft] = useState(value);
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>Edit {title.toLowerCase()}</DialogTitle>
      <DialogContent><TextField autoFocus fullWidth label={title} value={draft} onChange={(event) => setDraft(event.target.value)} sx={{ mt: 1 }} /></DialogContent>
      <DialogActions>
        <Button color="inherit" variant="outlined" onClick={onClose} sx={{ minHeight: 44 }}>Cancel</Button>
        <Button variant="contained" onClick={() => { onApply(draft); onClose(); }} sx={{ minHeight: 44 }}>Done</Button>
      </DialogActions>
    </Dialog>
  );
}

function PersonalDetails({ team, member, staff, own }: { team: Team; member: TeamMember; staff: boolean; own: boolean }) {
  const [params, setParams] = useSearchParams();
  const initial = tabIds.indexOf(params.get('tab') || 'about');
  const tab = Math.max(0, initial);
  const setTab = (nextTab: number) => {
    const next = new URLSearchParams(params);
    if (nextTab) next.set('tab', tabIds[nextTab]);
    else next.delete('tab');
    setParams(next);
  };
  const [email, setEmail] = useState(member.email);
  const [phone, setPhone] = useState(member.phone);
  const [skills, setSkills] = useState(member.skills?.join(', ') || '');
  const [deployment, setDeployment] = useState(member.deployment);
  const [trainingNote, setTrainingNote] = useState('');
  const [stationNote, setStationNote] = useState('');
  const [shareSection, setShareSection] = useState(Boolean(member.shareWithSection));
  const [okayCall, setOkayCall] = useState(Boolean(member.okayToCall));
  const [okayText, setOkayText] = useState(Boolean(member.okayToText));
  const [confirmed, setConfirmed] = useState(false);
  const [editing, setEditing] = useState<'Email' | 'Phone' | 'Skills' | 'Training' | 'Station' | null>(null);
  const [background, setBackground] = useState(member.backgroundCheck?.done || 'Unknown');
  const [backgroundDate, setBackgroundDate] = useState(member.backgroundCheck?.date || '');
  const records = team.training.filter((record) => record.memberId === member.id);
  const latest = new Map<string, string>();
  for (const record of records) {
    const topic = record.topic || record.course;
    if (!latest.get(topic) || record.completedOn > latest.get(topic)!) latest.set(topic, record.completedOn);
  }
  const attendance = member.attendance || [];
  const now = new Date();
  const year = attendance.filter(({ date }) => date.slice(0, 4) === String(now.getFullYear()));
  const month = year.filter(({ date }) => Number(date.slice(5, 7)) === now.getMonth() + 1);
  const total = (rows: typeof attendance) => rows.reduce((sum, row) => sum + row.hours, 0);
  const canEdit = own || staff;

  return (
    <>
      {confirmed && <Alert severity="success">Profile confirmed for this preview.</Alert>}
      <MockTabs labels={tabs} value={tab} onChange={setTab}>
        {/* ========== ABOUT ========== */}
        {tab === 0 && <Stack spacing={2}>
          <Stack direction="row" spacing={2} alignItems="center">
            <Avatar sx={{ width: 64, height: 64, bgcolor: 'primary.main' }}>{member.name.split(' ').map((part) => part[0]).join('')}</Avatar>
            <Box><Typography variant="h6" component="h2">{member.name}</Typography><Typography color="text.secondary">{member.callsign || 'No amateur callsign'}</Typography></Box>
          </Stack>
          <MemberBadges member={member} />
          <Field label="EMA unit">{member.unitNumber ?? 'None'}</Field>
          {team.country === 'United States' && <Field label="GMRS callsign">{member.gmrsCallsign || 'None'}</Field>}
          <Field label="Appointment">{member.title ? `${member.title}, appointed by ${member.appointment?.appointedBy || 'team leadership'} on ${member.appointment?.date || 'date unknown'}` : 'None'}</Field>
          <Field label="Other teams">{member.otherTeams?.join(', ') || 'None listed'}</Field>
          <Field label="Background skills">{skills || 'None listed'}</Field>
          {canEdit && <Box><Button variant="outlined" onClick={() => setEditing('Skills')} sx={{ minHeight: 44 }}>Edit skills</Button></Box>}
        </Stack>}
        {/* ========== CONTACT AND SHARING ========== */}
        {tab === 1 && <Stack spacing={2}>
          <Field label="Email">{email}</Field>
          {canEdit && <Box><Button variant="outlined" onClick={() => setEditing('Email')} sx={{ minHeight: 44 }}>Edit email</Button></Box>}
          <Field label="Phone">{phone}</Field>
          {canEdit && <Box><Button variant="outlined" onClick={() => setEditing('Phone')} sx={{ minHeight: 44 }}>Edit phone</Button></Box>}
          <FormControlLabel control={<Switch checked={okayText} onChange={(event) => setOkayText(event.target.checked)} disabled={!canEdit} />} label="Okay to text" />
          <FormControlLabel control={<Switch checked={okayCall} onChange={(event) => setOkayCall(event.target.checked)} disabled={!canEdit} />} label="Okay to call" />
          <FormControlLabel control={<Switch checked={shareSection} onChange={(event) => setShareSection(event.target.checked)} disabled={!canEdit} />} label="Share my contact details with the section" />
          <Typography variant="body2" color="text.secondary">A team lead can change this at your request. The change is recorded.</Typography>
          <TextField select label="Background check done" value={background} onChange={(event) => setBackground(event.target.value as typeof background)} disabled={!canEdit}>
            {['Yes', 'No', 'Unknown'].map((option) => <MenuItem key={option} value={option}>{option}</MenuItem>)}
          </TextField>
          <TextField label="Background check date" type="date" value={backgroundDate} onChange={(event) => setBackgroundDate(event.target.value)} disabled={!canEdit} InputLabelProps={{ shrink: true }} />
          <Typography variant="body2" color="text.secondary">For information only.</Typography>
        </Stack>}
        {/* ========== PARTICIPATION ========== */}
        {tab === 2 && <Stack spacing={2}>
          <TextField select label="Deployment willingness" value={deployment} onChange={(event) => setDeployment(event.target.value as typeof deployment)} disabled={!canEdit}>
            {['willing', 'unable', 'not willing', 'conditional', 'unknown'].map((option) => <MenuItem key={option} value={option} sx={{ textTransform: 'capitalize' }}>{option}</MenuItem>)}
          </TextField>
          <Stack direction="row" spacing={3}><Field label="Hours this month">{total(month)}</Field><Field label="Hours this year">{total(year)}</Field></Stack>
          <Typography variant="h6" component="h2">Attendance</Typography>
          {attendance.length ? attendance.map((item) => <Box key={item.name}><Typography>{item.name}</Typography><Typography variant="body2" color="text.secondary">{item.kind} · {item.date} · {item.hours} h</Typography></Box>) : <Typography color="text.secondary">No attendance recorded.</Typography>}
        </Stack>}
        {/* ========== TRAINING ========== */}
        {tab === 3 && <Stack spacing={2}>
          <Typography variant="h6" component="h2">Last trained</Typography>
          {latest.size ? [...latest].map(([topic, date]) => <Field key={topic} label={topic}>{date}</Field>) : <Typography color="text.secondary">No training recorded.</Typography>}
          {records.length > 0 && <Typography variant="h6" component="h2">Training records</Typography>}
          {records.map((record) => <Paper variant="outlined" sx={{ p: 2 }} key={record.id}>
            <Stack spacing={0.75}>
              <Stack direction="row" useFlexGap flexWrap="wrap" alignItems="center" spacing={1}>
                <Typography>{record.course}</Typography>
                <Chip size="small" label={record.status === 'verified' ? 'Verified' : record.status === 'pending' ? 'Waiting for review' : 'Self-reported'} color={record.status === 'verified' ? 'success' : record.status === 'pending' ? 'warning' : 'default'} variant="outlined" />
                {record.certificate && <AttachFileIcon fontSize="small" aria-label="Certificate attached" />}
              </Stack>
              <Typography variant="body2" color="text.secondary">{record.completedOn} · {record.source || 'Added by member'} · {record.trainer || 'Trainer not listed'}</Typography>
              {record.status === 'pending' && records.some((previous) => previous.topic === record.topic && previous.status === 'verified') && (
                <Typography variant="body2" color="text.secondary">
                  Last verified: {records.filter((previous) => previous.topic === record.topic && previous.status === 'verified').map((previous) => previous.completedOn).sort().reverse()[0]}
                </Typography>
              )}
            </Stack>
          </Paper>)}
          {trainingNote && <Typography>Waiting for review: {trainingNote}</Typography>}
          {canEdit && <Box><Button variant="outlined" onClick={() => setEditing('Training')} sx={{ minHeight: 44 }}>Add training</Button></Box>}
          {records.some((record) => record.status === 'pending') && <Typography variant="body2" color="text.secondary">Verification is completed by training staff.</Typography>}
        </Stack>}
        {/* ========== STATION CONFIGURATIONS ========== */}
        {tab === 4 && <Stack spacing={2}>
          {(['Home', 'Vehicles', 'Deployable'] as const).map((context) => <Box component="section" key={context}>
            <Typography variant="h6" component="h2" sx={{ mb: 1 }}>{context}</Typography>
            {(member.stations || []).filter((station) => station.context === context).map((station) => (
              <Paper key={station.name} variant="outlined" sx={{ p: 2, mb: 1 }}>
                <Stack spacing={0.5}>
                  <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1} alignItems="center"><Typography>{station.name}</Typography>{station.status && <Chip label={station.status} color="error" size="small" variant="outlined" />}</Stack>
                  <Typography variant="body2">Radio: {station.radio}</Typography>
                  <Typography variant="body2">Bands and modes: {station.bandsModes}</Typography>
                  <Typography variant="body2">Power: {station.power}</Typography>
                  <Typography variant="body2">Antenna: {station.antenna}</Typography>
                </Stack>
              </Paper>
            ))}
            {!member.stations?.some((station) => station.context === context) && <Typography color="text.secondary">None listed.</Typography>}
          </Box>)}
          {stationNote && <Typography>Station update: {stationNote}</Typography>}
          {canEdit && <Box><Button variant="outlined" onClick={() => setEditing('Station')} sx={{ minHeight: 44 }}>Edit stations</Button></Box>}
        </Stack>}
        {tab === 0 && member.pendingChange && <Alert severity="info" variant="outlined" sx={{ mt: 2 }}>Waiting for review: {member.pendingChange.field} changed from {member.pendingChange.approved} to {member.pendingChange.proposed}.</Alert>}
        {own && <Button variant="contained" onClick={() => setConfirmed(true)} sx={{ minHeight: 44, mt: 3 }}>Confirm still correct</Button>}
      </MockTabs>
      {editing && <EditDialog title={editing} value={editing === 'Email' ? email : editing === 'Phone' ? phone : editing === 'Skills' ? skills : editing === 'Training' ? trainingNote : stationNote} onClose={() => setEditing(null)} onApply={editing === 'Email' ? setEmail : editing === 'Phone' ? setPhone : editing === 'Skills' ? setSkills : editing === 'Training' ? setTrainingNote : setStationNote} />}
    </>
  );
}

// ========== MEMBER PROFILE AND ROLE BOUNDARY ==========

export default function MemberProfile() {
  const { teamId, memberId } = useParams();
  const { view } = useTeamsMock();
  const team = sampleTeams.find((item) => item.id === teamId);
  const access = team && getTeamAccess(team, view);
  const member = team?.members.find((item) => item.id === memberId);
  const staff = Boolean(access?.member?.grants?.includes('roster'));
  const directoryPerson = member && ['active', 'reserve', 'trainee'].includes(member.stage);
  if (!team || !access?.canSeeRoster || !member || (!staff && !directoryPerson)) return <Unavailable />;

  const own = access.member?.id === member.id;
  const full = own || staff;
  const contactShared = access.section ? member.shareWithSection : member.shareWithTeam;
  return (
    <TeamsMockFrame>
      <BackLink path={`/teams/${team.id}/roster`} label="Roster" />
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        <PersonIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary' }} />{member.name}
      </Typography>
      {full ? <PersonalDetails key={member.id} team={team} member={member} staff={staff} own={own} /> : (
        <Paper sx={{ p: { xs: 2, sm: 3 } }}>
          <Stack spacing={2}>
            <Field label="Callsign">{member.callsign || 'None'}</Field>
            <Field label="Title">{member.title || 'None'}</Field>
            {access.member && <Field label="Unit">{member.unitNumber ?? 'None'}</Field>}
            {contactShared && <><Field label="Email">{member.email}</Field><Field label="Phone">{member.phone}</Field></>}
          </Stack>
        </Paper>
      )}
    </TeamsMockFrame>
  );
}
