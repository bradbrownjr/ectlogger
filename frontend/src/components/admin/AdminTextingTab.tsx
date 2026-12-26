import React, { useEffect, useState } from 'react';
import {
  Alert, Box, Button, CircularProgress, FormControl, FormControlLabel, FormLabel, Link, Radio, RadioGroup, Stack, Switch, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { textingApi, type TextingAdmin, type TextingMode, type TextingSettingsUpdate } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { docsLink } from '../../utils/docsLinks';
import { showNumber, TEXTING_PAGES } from '../../utils/textNumbers';
import CopyField from '../shared/CopyField';
import { SensitiveTextField } from '../shared/Sensitive';

// ========== ADMIN > TEXTING ==========
// The site's one Twilio account (backend routers/texting.py). The API key secret and auth token are never
// sent back: the form says only whether each is saved. Setup steps: docs/admins/texting.md.
const DOCS_URL = docsLink('https://ectlogger.us/docs/admins/texting/');
const MODES: Record<TextingMode, string> = {
  off: 'Off',
  signup: 'Sign-ups only, while Twilio approves the number. No text is sent.',
  on: 'On',
};
const TEXT_FIELDS = ['operator_name', 'support_email', 'account_sid', 'api_key_sid', 'from_number'] as const;
type Form = Record<typeof TEXT_FIELDS[number] | 'api_key_secret' | 'auth_token' | 'monthly_limit', string> & { mode: TextingMode };

const formOf = (data: TextingAdmin): Form => ({
  mode: data.mode, monthly_limit: String(data.monthly_limit), api_key_secret: '', auth_token: '',
  operator_name: data.operator_name ?? '', support_email: data.support_email ?? '', account_sid: data.account_sid ?? '',
  api_key_sid: data.api_key_sid ?? '', from_number: showNumber(data.from_number),
});

const AdminTextingTab: React.FC<{ showSnackbar: (message: string, severity: 'success' | 'error') => void }> = ({ showSnackbar }) => {
  const [saved, setSaved] = useState<TextingAdmin | null>(null);
  const [form, setForm] = useState<Form | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<string[] | null>(null);

  useEffect(() => {
    let active = true;
    textingApi.adminGet().then(({ data }) => { if (active) { setSaved(data); setForm(formOf(data)); } })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load the texting settings.')); });
    return () => { active = false; };
  }, []);

  if (!saved || !form) return <Box sx={{ p: 3 }}>{error ? <Alert severity="error">{error}</Alert> : <CircularProgress aria-label="Loading" />}</Box>;

  const run = async (action: () => Promise<void>) => {
    setBusy(true); setError('');
    try { await action(); } catch (err) { setError(getErrorMessage(err, 'Could not save this.')); } finally { setBusy(false); }
  };

  const save = () => run(async () => {
    const changes: TextingSettingsUpdate = { mode: form.mode, monthly_limit: Number(form.monthly_limit) };
    TEXT_FIELDS.forEach((name) => { changes[name] = form[name].trim(); });
    if (form.api_key_secret.trim()) changes.api_key_secret = form.api_key_secret.trim();
    if (form.auth_token.trim()) changes.auth_token = form.auth_token.trim();
    const { data } = await textingApi.adminSave(changes);
    setSaved(data); setForm(formOf(data)); setProblems(null);
    showSnackbar('Texting settings saved', 'success');
  });

  // The team switch saves at once, and leaves whatever is typed in the form alone.
  const setTeam = (id: number, change: { enabled?: boolean; limit?: number }) => run(async () => { setSaved((await textingApi.adminSetTeam(id, change)).data); });
  const check = () => run(async () => { setProblems((await textingApi.adminCheck()).data.problems); });

  const field = (name: Exclude<keyof Form, 'mode'>, label: string, props: React.ComponentProps<typeof TextField> = {}) => (
    <TextField label={label} value={form[name]} disabled={busy} autoComplete="off" fullWidth
      onChange={(event) => setForm({ ...form, [name]: event.target.value })} {...props} />
  );
  // Hidden in Public mode, like every other address and number.
  const contact = (name: 'support_email' | 'from_number', label: string, kind: 'email' | 'phone', helperText: string) => (
    <SensitiveTextField kind={kind} type={kind === 'phone' ? 'tel' : 'email'} label={label} value={form[name]} disabled={busy} autoComplete="off" fullWidth
      helperText={helperText} onChange={(event) => setForm({ ...form, [name]: event.target.value })} />
  );
  const secret = (name: 'api_key_secret' | 'auth_token', label: string, has: boolean) =>
    field(name, label, { type: 'password', autoComplete: 'new-password', helperText: has ? 'Saved. Leave this empty to keep it.' : 'Not saved yet.' });
  const grid = { display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'repeat(2, minmax(0, 1fr))' }, gap: 2 };

  return (
    <Stack spacing={3} sx={{ p: { xs: 2, sm: 3 } }}>
      <Box>
        <Typography variant="h6" component="h2">Text messages</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          One Twilio account sends texts for every team. <Link href={DOCS_URL} target="_blank" rel="noopener noreferrer">Setup steps</Link>
        </Typography>
      </Box>
      {saved.outgoing_off && <Alert severity="warning">This server has EMAIL_ENABLED off, so it sends no texts either.</Alert>}

      {/* ========== THE ACCOUNT ========== */}
      <Stack component="form" spacing={2} autoComplete="off" onSubmit={(event: React.FormEvent) => { event.preventDefault(); void save(); }}>
        <FormControl disabled={busy}>
          <FormLabel id="texting-mode">Texting</FormLabel>
          <RadioGroup aria-labelledby="texting-mode" value={form.mode} onChange={(event) => setForm({ ...form, mode: event.target.value as TextingMode })}>
            {Object.entries(MODES).map(([mode, label]) => <FormControlLabel key={mode} value={mode} control={<Radio />} label={label} />)}
          </RadioGroup>
        </FormControl>
        <Box sx={grid}>
          {field('operator_name', 'Run by', { helperText: 'Your name, or your organization\u2019s. Shown to people before they agree.', slotProps: { htmlInput: { maxLength: 120 } } })}
          {contact('support_email', 'Help email', 'email', 'Shown on the public pages about texts.')}
          {field('account_sid', 'Account SID', { helperText: 'Starts with AC.' })}
          {secret('auth_token', 'Auth token', saved.has_auth_token)}
          {field('api_key_sid', 'API key SID', { helperText: 'Starts with SK.' })}
          {secret('api_key_secret', 'API key secret', saved.has_api_key_secret)}
          {contact('from_number', 'Phone number', 'phone', 'The Twilio number texts come from.')}
          {field('monthly_limit', 'Most texts a month', { type: 'number', slotProps: { htmlInput: { min: 0, max: 100000 } }, helperText: `${saved.sent_this_month} sent this month, codes included.` })}
        </Box>
        {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}
        {problems && (problems.length ? <Alert severity="warning">{problems.join(' ')}</Alert>
          : <Alert severity="success">Twilio accepted the settings, and the number can send texts. This doesn&apos;t say whether the number is approved.</Alert>)}
        <Stack direction="row" spacing={1}>
          <Button type="submit" variant="contained" disabled={busy} sx={{ minHeight: 44 }}>Save</Button>
          <Button disabled={busy || saved.missing.length > 0} onClick={() => void check()} sx={{ minHeight: 44 }}>Check with Twilio</Button>
        </Stack>
      </Stack>

      {/* ========== WHAT TWILIO ASKS FOR ========== */}
      {saved.mode !== 'off' && <Stack spacing={2}>
        <Typography variant="subtitle1" component="h3">Addresses Twilio asks for</Typography>
        <Box sx={grid}>
          <CopyField label="Opt-in page" value={window.location.origin + TEXTING_PAGES.signUp} />
          <CopyField label="Terms of Service" value={window.location.origin + TEXTING_PAGES.terms} />
          <CopyField label="Privacy Policy" value={window.location.origin + TEXTING_PAGES.privacy} />
          <CopyField label="Replies (A message comes in)" value={saved.reply_url} />
        </Box>
      </Stack>}

      {/* ========== TEAMS ========== */}
      <Box>
        <Typography variant="subtitle1" component="h3">Teams that can use texts</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Sent and Limit count deployment texts this month.</Typography>
        {!saved.teams.length ? <Typography sx={{
          color: "text.secondary"
        }}>No teams yet.</Typography> : <TableContainer>
          <Table size="small" sx={{ '& .MuiTableCell-root': { px: { xs: 0.75, sm: 2 } } }}>
            <TableHead><TableRow><TableCell>Team</TableCell><TableCell align="right">Texting</TableCell><TableCell align="right">Limit</TableCell><TableCell align="right">Sent</TableCell><TableCell align="right">Signed up</TableCell></TableRow></TableHead>
            <TableBody>{saved.teams.map((team) => <TableRow key={team.id}>
              <TableCell>{team.name}</TableCell>
              {/* The two that are changed come first, so a phone shows them without scrolling. */}
              <TableCell align="right"><Switch checked={team.enabled} disabled={busy} onChange={(event) => void setTeam(team.id, { enabled: event.target.checked })}
                slotProps={{
                  input: { 'aria-label': `Texting for ${team.name}` }
                }} /></TableCell>
              {/* Saved on leaving the box, like the switch beside it. */}
              <TableCell align="right"><TextField key={team.limit} size="small" type="number" defaultValue={team.limit} disabled={busy} sx={{ width: 96 }}
                onBlur={(event) => { const limit = Number(event.target.value); if (event.target.value !== '' && limit !== team.limit) void setTeam(team.id, { limit }); }}
                slotProps={{
                  htmlInput: { min: 0, max: 100000, 'aria-label': `Deployment texts a month for ${team.name}` }
                }} /></TableCell>
              <TableCell align="right">{team.sent_this_month}</TableCell>
              <TableCell align="right">{team.signed_up}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </TableContainer>}
      </Box>
    </Stack>
  );
};

export default AdminTextingTab;
