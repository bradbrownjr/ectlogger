import BackArrow from '../../components/teams/BackArrow';
import { useEffect, useState } from 'react';
import { Navigate, useLocation, useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Button, Checkbox, CircularProgress, Container, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, ListItemText, MenuItem, Paper, Stack, Step, StepLabel, Stepper, TextField, Typography,
} from '@mui/material';
import FormWizardFooter from '../../components/forms/FormWizardFooter';
import { SensitiveText, SensitiveTextField } from '../../components/shared/Sensitive';
import ApplicationAnswer from '../../components/teams/ApplicationAnswer';
import TeamError from '../../components/teams/TeamError';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamAnswerSection, type TeamApplicationResponse, type TeamDetail } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import {
  APPLICATION_SECTIONS, applicationSubmitIssues, buildApplicationAnswers, DEPLOYMENT_LABELS,
  memberLabel, NEXT_STEPS, PARTICIPATION_LABELS, STATION_CHOICES, TRAINING_CHOICES,
} from '../../utils/teams';
import { signInPath } from '../../utils/redirectPath';

const touchTarget = { minHeight: 44 };
const lastStep = APPLICATION_SECTIONS.length - 1;

function savedStep(application: TeamApplicationResponse) {
  // The API stores the answers. This browser only remembers the step at that version.
  try {
    const stored = localStorage.getItem(`team-application-step:${application.id}`);
    const [version, step] = stored?.split(':').map(Number) ?? [];
    if (version === application.version && Number.isInteger(step) && step >= 0 && step <= lastStep) return step;
  } catch {
    // Storage can be unavailable in a restricted browser.
  }
  const missing = APPLICATION_SECTIONS.findIndex(({ id }) => !application.answers[id]);
  return missing === -1 ? lastStep : missing;
}

function accountAnswers({ name, callsign, email }: { name?: string; callsign?: string; email: string }): Record<string, TeamAnswerSection> {
  const [first = '', ...last] = name?.trim().split(/\s+/) ?? [];
  return {
    about: { state: 'answered', values: { first_name: first, last_name: last.join(' '), callsign: callsign ?? '' } },
    contact: { state: 'answered', values: email ? { email } : {} },
  };
}

// ========== APPLICATION ROUTE ==========
export default function TeamApply() {
  const { teamId } = useParams();
  const location = useLocation();
  const { user } = useAuth();
  // Return to this application after signing in.
  if (!user) return <Navigate replace to={signInPath(location.pathname + location.search)} />;
  return <ApplicationPage key={`${teamId}:${user.id}`} teamId={Number(teamId)} user={user} />;
}

function ApplicationPage({ teamId, user }: { teamId: number; user: { email: string; name?: string; callsign?: string } }) {
  const navigate = useNavigate();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [application, setApplication] = useState<TeamApplicationResponse>();
  const [answers, setAnswers] = useState(() => accountAnswers(user));
  const [step, setStep] = useState(0);
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState<'save' | 'submit' | 'withdraw'>();
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);
  const teamPath = `/teams/${teamId}`;
  const { id: sectionId, label } = APPLICATION_SECTIONS[step];
  const optionalChoice = sectionId === 'training' ? { field: 'training', choices: TRAINING_CHOICES }
    : sectionId === 'stations' ? { field: 'equipment', choices: STATION_CHOICES } : null;
  const section = answers[sectionId];
  const values = section?.values ?? {};

  // ========== LOAD THE TEAM AND LATEST APPLICATION ==========
  useEffect(() => {
    if (!Number.isSafeInteger(teamId) || teamId < 1) {
      setError('Team not found.');
      return;
    }
    let active = true;
    const load = async () => {
      try {
        const [detail, mine] = await Promise.all([
          teamApi.get(teamId),
          teamApi.myApplication(teamId).catch((err: unknown) => {
            if (axios.isAxiosError(err) && err.response?.status === 404) return null;
            throw err;
          }),
        ]);
        if (!active) return;
        setTeam(detail.data);
        setApplication(mine?.data);
        // Draft answers take precedence over account defaults.
        if (mine?.data.status === 'draft') {
          setAnswers((defaults) => ({ ...defaults, ...mine.data.answers }));
          setStep(savedStep(mine.data));
        }
      } catch (err) {
        if (active) setError(getErrorMessage(err, 'Could not load the application.'));
      }
    };
    void load();
    return () => { active = false; };
  }, [teamId, user.callsign, user.email, user.name]);

  // ========== EDIT, SAVE, AND SUBMIT ==========
  const setValue = (field: string, value: string | boolean | string[]) => {
    const next = { ...values };
    if (value === '') delete next[field];
    else next[field] = value;
    setAnswers({ ...answers, [sectionId]: { state: 'answered', values: next } });
    setError(''); setNotice('');
  };
  const setState = (state: TeamAnswerSection['state']) => {
    setAnswers({ ...answers, [sectionId]: { state, values } });
    setError(''); setNotice('');
  };
  const text = (key: string) => {
    const value = values[key];
    return typeof value === 'string' ? value : '';
  };
  const preference = (key: string) => typeof values[key] === 'boolean' ? String(values[key]) : '';
  const participation: string[] = Array.isArray(values.participation) ? values.participation : [];
  const issues = applicationSubmitIssues(answers, user.email, accepted);
  const nextIssue = issues.find((issue) => issue.section === sectionId);
  const move = (next: number) => { setStep(next); setError(''); setNotice(''); };

  const persist = async (submit: boolean) => {
    if (submit && issues.length) {
      move(APPLICATION_SECTIONS.findIndex(({ id }) => id === issues[0].section));
      setError(issues[0].message);
      return;
    }
    setBusy(submit ? 'submit' : 'save'); setError(''); setNotice('');
    try {
      const sections = { ...answers };
      // On submission, optional sections left empty count as skipped. Drafts can leave them open.
      if (submit) {
        for (const { id } of APPLICATION_SECTIONS.slice(2)) {
          const item = sections[id];
          if (!item || (item.state === 'answered' && !Object.values(item.values ?? {}).some((value) =>
            Array.isArray(value) ? value.length > 0 : Boolean(value)))) sections[id] = { state: 'skipped' };
        }
      }
      const input = { answers: buildApplicationAnswers(sections) };
      const saved = application?.status === 'draft'
        ? await teamApi.updateApplication(teamId, { ...input, version: application.version })
        : await teamApi.createApplication(teamId, input);
      setApplication(saved.data);
      try {
        localStorage.setItem(`team-application-step:${saved.data.id}`, `${saved.data.version}:${step}`);
      } catch {
        // The answers have already been saved on the server.
      }
      if (submit) {
        const result = await teamApi.submitApplication(teamId, { version: saved.data.version, data_use_accepted: accepted });
        setApplication(result.data);
      } else setNotice('Draft saved.');
    } catch (err) {
      setError(getErrorMessage(err, submit ? 'Could not submit the application.' : 'Could not save the draft.'));
    } finally {
      setBusy(undefined);
    }
  };
  // Stale application: fetch the saved copy, and drop answers typed against the old one.
  const reloadApplication = async () => {
    setError(''); setNotice(''); setConfirmWithdraw(false);
    try {
      const { data } = await teamApi.myApplication(teamId);
      setApplication(data);
      if (data.status === 'draft') {
        setAnswers((defaults) => ({ ...defaults, ...data.answers }));
        setStep(savedStep(data));
      }
    } catch (err) {
      setError(getErrorMessage(err, 'Could not reload the application.'));
    }
  };
  const withdraw = async () => {
    if (!application) return;
    setBusy('withdraw'); setError(''); setNotice('');
    try {
      const { data } = await teamApi.withdrawApplication(teamId, application.version);
      setApplication(data);
      setConfirmWithdraw(false);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not withdraw the application.'));
    } finally {
      setBusy(undefined);
    }
  };
  const restart = () => {
    setApplication(undefined);
    setAnswers(accountAnswers(user));
    setAccepted(false);
    move(0);
  };

  // ========== APPLICATION STATUS ==========
  const status = application?.status;
  const draft = status === 'draft';
  const pending = status === 'pending';
  const mayApply = team?.actions.apply;
  const unavailable = !mayApply && !pending && status !== 'approved' && status !== 'declined';
  const refusal = team?.archived ? 'This team is archived.'
    : !team?.discoverable ? 'This team accepts members by invitation.'
    : 'You already have a roster record on this team.';
  // "other" is the reviewer's own wording, shown as written.
  const nextStep = application?.next_step === 'other' ? null
    : application?.next_step && NEXT_STEPS[application.next_step as keyof typeof NEXT_STEPS];

  return (
    <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
        {/* Shows while loading the team or if the team could not be read. */}
        {!team && (error ? <Alert severity="error"><SensitiveText text={error} /></Alert> : <CircularProgress aria-label="Loading application" />)}
        {team && <>
          <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere' }}>
            <BackArrow to={teamPath} label={`Back to ${team.name}`} />Apply to {team.name}
          </Typography>
          <Paper sx={{ p: { xs: 2, sm: 3 } }}>
            <Stack spacing={2}>
              {/* Status takes precedence over eligibility for applications the account already filed. */}
              {unavailable && <Typography>{refusal}</Typography>}
              {pending && <Typography variant="h6" component="h2">Waiting for review</Typography>}
              {status === 'approved' && <>
                <Alert severity="success">Your application was approved.</Alert>
                {/* Older approvals may have no next step. */}
                {nextStep && <Typography>Your next step is {nextStep}.</Typography>}
                {application?.next_step === 'other' && application.next_step_note && <Typography sx={{ overflowWrap: 'anywhere' }}>Your next step: {application.next_step_note}</Typography>}
              </>}
              {/* After a decline or a withdrawal the person may apply again while the team takes applications. */}
              {status === 'declined' && <Typography>Your application was declined.</Typography>}
              {status === 'withdrawn' && !unavailable && <Typography>You withdrew your application.</Typography>}
              {(status === 'declined' || status === 'withdrawn') && mayApply &&
                <Box><Button variant="contained" onClick={restart} sx={touchTarget}>Start a new application</Button></Box>}
              {/* Only a draft or a new application may be edited. */}
              {mayApply && (!status || draft) && <>
                {/* Introduce the team on the first step. */}
                {step === 0 && <>
                  {team.description && <Typography sx={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}>{team.description}</Typography>}
                  <Typography variant="body2" sx={{
                    color: "text.secondary"
                  }}>A team administrator will review your application.</Typography>
                </>}
                {/* ========== STEP INDICATOR ========== */}
                <Stack spacing={2} aria-live="polite">
                  <Box sx={{ display: { xs: 'block', sm: 'none' } }}>
                    <Typography variant="body2">Step {step + 1} of {APPLICATION_SECTIONS.length}</Typography>
                    <Typography variant="h6" component="h2">{label}</Typography>
                  </Box>
                  <Stepper activeStep={step} alternativeLabel sx={{ display: { xs: 'none', sm: 'flex' } }}>
                    {APPLICATION_SECTIONS.map(({ id, label: title }) => <Step key={id}><StepLabel>{title}</StepLabel></Step>)}
                  </Stepper>
                </Stack>
                {/* ========== ANSWER FIELDS ========== */}
                <Stack component="fieldset" disabled={Boolean(busy)} spacing={2} sx={{ border: 0, p: 0, m: 0, minWidth: 0 }}>
                  {/* The required About you section is always answered. */}
                  {sectionId === 'about' && <>
                    <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
                      <TextField fullWidth label="First name" autoComplete="given-name" value={text('first_name')} onChange={(e) => setValue('first_name', e.target.value)} slotProps={{
                        htmlInput: { maxLength: 100 }
                      }} />
                      <TextField fullWidth label="Last name" autoComplete="family-name" value={text('last_name')} onChange={(e) => setValue('last_name', e.target.value)} slotProps={{
                        htmlInput: { maxLength: 100 }
                      }} />
                    </Stack>
                    <TextField label="Callsign" value={text('callsign')} onChange={(e) => setValue('callsign', e.target.value)} slotProps={{
                      htmlInput: { maxLength: 50 }
                    }} />
                    <TextField required multiline label="Interests" value={text('interests')} onChange={(e) => setValue('interests', e.target.value)} helperText="For example, radio, logging, or technical support." />
                  </>}
                  {/* The questions show unless the applicant ticked Prefer not to say. A section left
                      blank counts as skipped on submission. Consent is separate. */}
                  {section?.state !== 'private' && <>
                    {sectionId === 'contact' && <>
                      <SensitiveTextField kind="email" label="Email" type="email" autoComplete="email" value={text('email')} onChange={(e) => setValue('email', e.target.value)} slotProps={{ htmlInput: { maxLength: 255 } }} />
                      <SensitiveTextField kind="phone" label="Cell phone" type="tel" autoComplete="tel" value={text('phone')} onChange={(e) => setValue('phone', e.target.value)} slotProps={{ htmlInput: { maxLength: 40 } }} />
                      {([{ key: 'ok_to_text', label: 'OK to text' }, { key: 'ok_to_call', label: 'OK to call' }] as const).map((choice) => (
                        <TextField key={choice.key} select label={choice.label} value={preference(choice.key)}
                          onChange={(e) => setValue(choice.key, e.target.value === '' ? '' : e.target.value === 'true')}>
                          <MenuItem value="">Leave blank</MenuItem><MenuItem value="true">Yes</MenuItem><MenuItem value="false">No</MenuItem>
                        </TextField>
                      ))}
                    </>}
                    {sectionId === 'participation' && <>
                      <TextField select label="Willingness to deploy" value={text('deployment')} onChange={(e) => setValue('deployment', e.target.value)}>
                        <MenuItem value="">Leave blank</MenuItem>
                        {Object.entries(DEPLOYMENT_LABELS).map(([value, title]) => <MenuItem key={value} value={value}>{title}</MenuItem>)}
                      </TextField>
                      <TextField select label="Participation places" value={participation}
                        onChange={(e) => { const selected = e.target.value as unknown; setValue('participation', typeof selected === 'string' ? selected.split(',').filter(Boolean) : selected as string[]); }}
                        slotProps={{
                          select: { multiple: true, renderValue: (selected) => (selected as string[]).map((place) => memberLabel(PARTICIPATION_LABELS, place)).join(', ') }
                        }}>
                        {Object.entries(PARTICIPATION_LABELS).map(([value, title]) => <MenuItem key={value} value={value}>
                          <Checkbox size="small" checked={participation.includes(value)} /><ListItemText primary={title} />
                        </MenuItem>)}
                      </TextField>
                    </>}
                    {optionalChoice && <TextField select label={label} value={text(optionalChoice.field)}
                      onChange={(e) => setValue(optionalChoice.field, e.target.value)}>
                      <MenuItem value="">Leave blank</MenuItem>
                      {Object.entries(optionalChoice.choices).map(([value, title]) => <MenuItem key={value} value={value}>{title}</MenuItem>)}
                    </TextField>}
                  </>}
                  {/* ========== PREFER NOT TO SAY ========== */}
                  {/* Every optional section. On Contact only when the account email can stand in as the way to reach them. */}
                  {sectionId !== 'about' && (sectionId !== 'contact' || user.email) &&
                    <FormControlLabel label="Prefer not to say" control={<Checkbox checked={section?.state === 'private'}
                      onChange={(e) => setState(e.target.checked ? 'private' : 'answered')} />} />}
                  {sectionId === 'contact' && <>
                    <Typography variant="body2">The team uses these details to review your application and contact you about joining. Application notices go to your account email.</Typography>
                    <FormControlLabel control={<Checkbox required checked={accepted} onChange={(e) => { setAccepted(e.target.checked); setError(''); }} />}
                      label="I agree to the team's data use statement" />
                  </>}
                </Stack>
                {/* ========== SHARING PREVIEW ========== */}
                <Paper variant="outlined" sx={{ p: 2 }}>
                  <Typography variant="subtitle2">What the team will see</Typography>
                  <ApplicationAnswer id={sectionId} section={section} />
                  {sectionId === 'contact' && accepted && <Typography variant="body2">Data use statement accepted.</Typography>}
                </Paper>
                {notice && <Alert severity="success">{notice}</Alert>}
                {error && !confirmWithdraw && <TeamError message={error} onReload={() => void reloadApplication()}><SensitiveText text={error} /></TeamError>}
                {/* ========== FORM FOOTER ========== */}
                <Box component="fieldset" disabled={Boolean(busy)} sx={{ border: 0, p: 0, m: 0, minWidth: 0, '& .MuiButton-root': touchTarget }}>
                  <FormWizardFooter onCancel={() => navigate(teamPath)} onPrevious={step > 0 ? () => move(step - 1) : undefined}
                    onNext={step < lastStep ? () => nextIssue ? setError(nextIssue.message) : move(step + 1) : undefined}>
                    <Button variant="outlined" onClick={() => void persist(false)} disabled={Boolean(busy)}
                      startIcon={busy === 'save' ? <CircularProgress size={20} /> : undefined}>Save draft</Button>
                    {step === lastStep && <Button variant="contained" onClick={() => void persist(true)} disabled={Boolean(busy)}
                      startIcon={busy === 'submit' ? <CircularProgress size={20} /> : undefined}>Submit</Button>}
                  </FormWizardFooter>
                </Box>
              </>}
              {/* Drafts and pending applications can be withdrawn. */}
              {(draft || pending) && <Box><Button color="error" variant="outlined" onClick={() => { setError(''); setConfirmWithdraw(true); }}
                disabled={Boolean(busy)} sx={touchTarget}>Withdraw</Button></Box>}
            </Stack>
          </Paper>
        </>}
        {/* ========== WITHDRAW CONFIRMATION ========== */}
        <Dialog open={confirmWithdraw} onClose={busy ? undefined : () => setConfirmWithdraw(false)} aria-labelledby="withdraw-title" fullWidth maxWidth="xs">
          <DialogTitle id="withdraw-title">Withdraw application?</DialogTitle>
          <DialogContent>
            <Typography>{draft ? 'This ends your draft.' : 'The team will stop reviewing your application.'}</Typography>
            {error && <TeamError message={error} onReload={() => void reloadApplication()} sx={{ mt: 2 }}><SensitiveText text={error} /></TeamError>}
          </DialogContent>
          <DialogActions disableSpacing sx={{ flexWrap: 'wrap', gap: 1 }}>
            <Button color="inherit" variant="outlined" disabled={Boolean(busy)} sx={touchTarget} onClick={() => setConfirmWithdraw(false)}>Cancel</Button>
            <Button color="error" variant="contained" disabled={Boolean(busy)} sx={touchTarget} onClick={() => void withdraw()}
              startIcon={busy === 'withdraw' ? <CircularProgress size={20} /> : undefined}>Withdraw</Button>
          </DialogActions>
        </Dialog>
      </Stack></Container>
  );
}
