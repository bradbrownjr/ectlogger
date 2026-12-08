import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { Alert, Box, Button, Checkbox, FormControlLabel, MenuItem, Paper, Stack, Step, StepLabel, Stepper, TextField, Typography } from '@mui/material';
import PersonAddAltIcon from '@mui/icons-material/PersonAddAlt';
import { sampleTeams } from './fixtures';
import { BackLink, Unavailable } from './MockPage';
import { getTeamAccess } from './teamAccess';
import { TeamsMockFrame, useTeamsMock } from './TeamsMockLayout';

const steps = ['About you', 'Contact and preferences', 'Participation', 'Training', 'Stations and equipment'];
interface Answers {
  name: string; callsign: string; interests: string; contact: string; preferredContact: string;
  participation: string; training: string; equipment: string; consent: boolean;
}
const initialAnswers: Answers = { name: '', callsign: '', interests: '', contact: '', preferredContact: 'Email', participation: '', training: '', equipment: '', consent: false };

// ========== APPLICATION STEPS ==========

export default function TeamApplication() {
  const { teamId } = useParams();
  const { view } = useTeamsMock();
  const team = sampleTeams.find((item) => item.id === teamId);
  const access = team && getTeamAccess(team, view);
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState(initialAnswers);
  const [skipped, setSkipped] = useState<number[]>([]);
  const [attempted, setAttempted] = useState(false);
  const [message, setMessage] = useState('');
  const [submitted, setSubmitted] = useState(false);
  if (!team || !access?.canApply) return <Unavailable />;

  const set = (field: keyof Answers, value: string | boolean) => {
    setAnswers((current) => ({ ...current, [field]: value }));
    if (value && step >= 2) setSkipped((current) => current.filter((item) => item !== step));
  };
  const next = () => {
    setAttempted(true);
    if (step === 0 && (!answers.name.trim() || !answers.interests.trim())) return;
    if (step === 1 && (!answers.contact.trim() || !answers.consent)) return;
    setAttempted(false);
    setMessage('');
    setSkipped((current) => current.filter((item) => item !== step));
    setStep((current) => current + 1);
  };
  const skip = () => {
    const field = (['participation', 'training', 'equipment'] as const)[step - 2];
    if (field) set(field, '');
    setSkipped((current) => [...current.filter((item) => item !== step), step]);
    setStep((current) => current + 1);
    setMessage('');
  };
  const preview = [
    [answers.name, answers.callsign, answers.interests].filter(Boolean).join(' · '),
    [answers.contact, answers.preferredContact, answers.consent ? 'Data-use notice accepted' : ''].filter(Boolean).join(' · '),
    answers.participation, answers.training, answers.equipment,
  ];
  const path = `/teams/${team.id}`;
  return (
    <TeamsMockFrame>
      <BackLink path={path} label={team.name} />
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        <PersonAddAltIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary' }} />Apply to {team.name}
      </Typography>
      <Paper sx={{ p: { xs: 2, sm: 3 } }}>
        {submitted ? <Stack spacing={2}>
          <Alert severity="success">Application submitted for this preview.</Alert>
          <Typography variant="h6" component="h2">Next step</Typography>
          <Typography>A coordinator will contact you to discuss orientation.</Typography>
          <BackLink path={path} label={team.name} />
        </Stack> : <Stack spacing={2.5}>
          <Typography>{team.description}</Typography>
          <Typography variant="body2" color="text.secondary">After you apply, a coordinator will contact you about the next step.</Typography>
          {/* The compact progress text stays readable on a phone. */}
          <Box sx={{ display: { xs: 'block', sm: 'none' } }}><Typography variant="body2">Step {step + 1} of {steps.length}</Typography><Typography variant="h6" component="h2">{steps[step]}</Typography></Box>
          <Stepper activeStep={step} alternativeLabel sx={{ display: { xs: 'none', sm: 'flex' } }}>{steps.map((label) => <Step key={label}><StepLabel>{label}</StepLabel></Step>)}</Stepper>
          {message && <Alert severity="info">{message}</Alert>}
          {/* ========== ABOUT YOU ========== */}
          {step === 0 && <>
            <TextField required label="Name" value={answers.name} onChange={(event) => set('name', event.target.value)} error={attempted && !answers.name.trim()} />
            <TextField label="Callsign" value={answers.callsign} onChange={(event) => set('callsign', event.target.value)} />
            <TextField required label="Interests" value={answers.interests} onChange={(event) => set('interests', event.target.value)} error={attempted && !answers.interests.trim()} helperText="For example, radio, logging, or technical support." />
          </>}
          {/* ========== CONTACT AND PREFERENCES ========== */}
          {step === 1 && <>
            <TextField select label="Preferred contact" value={answers.preferredContact} onChange={(event) => set('preferredContact', event.target.value)}><MenuItem value="Email">Email</MenuItem><MenuItem value="Phone">Phone</MenuItem><MenuItem value="Text">Text</MenuItem></TextField>
            <TextField required label={answers.preferredContact === 'Email' ? 'Email' : 'Phone number'} value={answers.contact} onChange={(event) => set('contact', event.target.value)} error={attempted && !answers.contact.trim()} />
            <Typography variant="body2">The team uses these details to review your application and contact you about joining.</Typography>
            <FormControlLabel control={<Checkbox checked={answers.consent} onChange={(event) => set('consent', event.target.checked)} />} label="I agree to the team's data-use notice" />
            {attempted && !answers.consent && <Typography color="error" variant="body2">Please agree to continue.</Typography>}
          </>}
          {/* ========== OPTIONAL PERSONAL QUESTIONS ========== */}
          {step === 2 && <TextField select label="How would you like to participate?" value={answers.participation} onChange={(event) => set('participation', event.target.value)}>{['Not sure', 'Home support', 'Mobile', 'Field', 'Prefer not to say'].map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}</TextField>}
          {step === 3 && <TextField select label="Training" value={answers.training} onChange={(event) => set('training', event.target.value)}>{['Not sure', 'I have training to share', 'I would like training', 'Prefer not to say'].map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}</TextField>}
          {step === 4 && <TextField select label="Stations and equipment" value={answers.equipment} onChange={(event) => set('equipment', event.target.value)}>{['Not sure', 'Home station', 'Mobile station', 'Portable station', 'Prefer not to say'].map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}</TextField>}
          <Paper variant="outlined" sx={{ p: 2 }}><Typography variant="subtitle2">What the team will see</Typography><Typography variant="body2" color="text.secondary">{skipped.includes(step) ? 'Skipped' : preview[step] || 'Nothing entered yet.'}</Typography></Paper>
          <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
            {step > 0 && <Button variant="outlined" color="inherit" onClick={() => { setStep(step - 1); setAttempted(false); setMessage(''); }} sx={{ minHeight: 44 }}>Back</Button>}
            <Button variant="outlined" onClick={() => setMessage('Draft available while this page is open. Nothing is saved.')} sx={{ minHeight: 44 }}>Save draft</Button>
            {step >= 2 && <Button variant="outlined" onClick={step === steps.length - 1 ? () => { set('equipment', ''); setSubmitted(true); } : skip} sx={{ minHeight: 44 }}>{step === steps.length - 1 ? 'Skip and submit' : 'Skip'}</Button>}
            {step < steps.length - 1 ? <Button variant="contained" onClick={next} sx={{ minHeight: 44 }}>Next</Button> : <Button variant="contained" onClick={() => setSubmitted(true)} sx={{ minHeight: 44 }}>Submit</Button>}
          </Stack>
        </Stack>}
      </Paper>
    </TeamsMockFrame>
  );
}
