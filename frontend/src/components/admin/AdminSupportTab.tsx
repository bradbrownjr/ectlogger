import React, { useEffect, useRef, useState } from 'react';
import {
  Alert, Box, Button, CircularProgress, IconButton, Link, MenuItem, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  TextField, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import DeleteIcon from '@mui/icons-material/Delete';
import { supportApi, type SupportAdmin, type SupportCost, type SupportCurrency } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { moveEntry } from '../../utils/channelPlan';
import { docsLink } from '../../utils/docsLinks';
import { CURRENCIES, money, monthName, recentMonths, SUPPORT_PAGE } from '../../utils/support';
import { centsToInput, inputToCents } from '../../utils/teamOwnership';

// ========== ADMIN > SUPPORT ==========
// The public page /support (pages/Support.tsx): the Ko-fi page it links to, its message, what the site costs, and what
// came in each month. Setup: docs/admins/support-page.md.
const DOCS_URL = docsLink('https://ectlogger.us/docs/admins/support-page/');
// Filled in until the first save, and saved only then. Gifts to a person aren't deductible; gifts to a qualified
// organization are (IRS Publication 526, "Contributions You Can't Deduct").
const FIRST_MESSAGE = 'ECTLogger is free, and it will stay free. If it helps you or your team, please consider a donation toward what it costs to run. '
  + 'Giving is optional, and donations are not tax-deductible.';
const AMOUNT_PROBLEM = 'Enter an amount, such as 12.50.';
const AMOUNT_WIDTH = { width: { xs: '100%', sm: 130 } };
const MOVE_SX = { width: 44, height: 44 };

interface CostRow { key: number; name: string; note: string; amount: string; per: SupportCost['per'] }
interface Form { kofi_name: string; message: string; currency: SupportCurrency; costs: CostRow[] }
const badAmount = (typed: string) => { const cents = inputToCents(typed); return cents === null || Number.isNaN(cents); };

const AdminSupportTab: React.FC<{ showSnackbar: (message: string, severity: 'success' | 'error') => void }> = ({ showSnackbar }) => {
  const [saved, setSaved] = useState<SupportAdmin | null>(null);
  const [form, setForm] = useState<Form | null>(null);
  const [month, setMonth] = useState(recentMonths()[0]);
  const [received, setReceived] = useState('');
  const [tried, setTried] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const nextKey = useRef(0);

  const formOf = (data: SupportAdmin): Form => ({
    kofi_name: data.kofi_name ?? '', message: data.message ?? FIRST_MESSAGE, currency: data.currency,
    costs: data.costs.map((cost) => ({ key: nextKey.current++, name: cost.name, note: cost.note ?? '', amount: centsToInput(cost.amount_cents), per: cost.per })),
  });

  useEffect(() => {
    let active = true;
    supportApi.adminGet().then(({ data }) => { if (active) { setSaved(data); setForm(formOf(data)); } })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load the Support page settings.')); });
    return () => { active = false; };
  }, []);

  if (!saved || !form) return <Box sx={{ p: 3 }}>{error ? <Alert severity="error">{error}</Alert> : <CircularProgress aria-label="Loading" />}</Box>;

  const run = async (action: () => Promise<void>) => {
    setBusy(true); setError('');
    try { await action(); } catch (err) { setError(getErrorMessage(err, 'Could not save this.')); } finally { setBusy(false); }
  };

  const save = () => {
    setTried(true);
    if (form.costs.some((cost) => !cost.name.trim() || badAmount(cost.amount))) return;
    void run(async () => {
      const { data } = await supportApi.adminSave({
        kofi_name: form.kofi_name.trim(), message: form.message, currency: form.currency,
        costs: form.costs.map(({ name, note, amount, per }) => ({ name: name.trim(), note: note.trim() || null, amount_cents: inputToCents(amount) ?? 0, per })),
      });
      setSaved(data); setForm(formOf(data)); setTried(false);
      showSnackbar('Support page saved', 'success');
    });
  };

  // A month saves by itself, and leaves whatever is typed in the form above alone.
  const saveMonth = () => run(async () => {
    setSaved((await supportApi.adminSaveMonth(month, inputToCents(received) ?? 0)).data);
    setReceived('');
    showSnackbar(`${monthName(month)} saved`, 'success');
  });
  const removeMonth = (gone: string) => run(async () => { setSaved((await supportApi.adminRemoveMonth(gone)).data); });

  const setCost = (key: number, change: Partial<CostRow>) =>
    setForm({ ...form, costs: form.costs.map((cost) => (cost.key === key ? { ...cost, ...change } : cost)) });
  const already = saved.donations.find((entry) => entry.month === month);
  const badReceived = received !== '' && badAmount(received);

  return (
    <Stack spacing={3} sx={{ p: { xs: 2, sm: 3 } }}>
      <Box>
        <Typography variant="h6" component="h2">Support page</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          A public page that says what the site costs to run and links to your Ko-fi page. <Link href={DOCS_URL} target="_blank" rel="noopener noreferrer">How it works</Link>
          {saved.kofi_name && <> · <Link href={SUPPORT_PAGE} target="_blank" rel="noopener">Open the page</Link></>}
        </Typography>
      </Box>
      {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}

      {/* ========== THE PAGE ========== */}
      <Stack component="form" spacing={2} autoComplete="off" noValidate onSubmit={(event: React.FormEvent) => { event.preventDefault(); save(); }}>
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'repeat(2, minmax(0, 1fr))' }, gap: 2 }}>
          <TextField label="Ko-fi page" value={form.kofi_name} disabled={busy} onChange={(event) => setForm({ ...form, kofi_name: event.target.value })}
            helperText="Its name or address. The Support page is closed while this is empty." slotProps={{
            htmlInput: { maxLength: 200 }
          }} />
          <TextField select label="Currency" value={form.currency} disabled={busy} onChange={(event) => setForm({ ...form, currency: event.target.value as SupportCurrency })}>
            {Object.entries(CURRENCIES).map(([code, name]) => <MenuItem key={code} value={code}>{name} ({code})</MenuItem>)}
          </TextField>
        </Box>
        <TextField label="Message" value={form.message} disabled={busy} multiline minRows={3} onChange={(event) => setForm({ ...form, message: event.target.value })}
          helperText="Leave out the last sentence if your organization is a registered charity."
          slotProps={{
            htmlInput: { maxLength: 1000 }
          }} />

        {/* ---------- Costs, in the order the page lists them ---------- */}
        <Typography variant="subtitle1" component="h3">What it costs</Typography>
        {form.costs.map((cost, i) => {
          const label = cost.name.trim() || `cost ${i + 1}`;
          return (
            <Box key={cost.key} role="group" aria-label={label} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'flex-start', pb: { xs: 2, md: 0 }, borderBottom: { xs: 1, md: 0 }, borderColor: 'divider' }}>
              <TextField size="small" label="For" value={cost.name} disabled={busy} sx={{ flex: '1 1 180px' }} error={tried && !cost.name.trim()}
                helperText={tried && !cost.name.trim() ? 'Say what it is for.' : undefined} onChange={(event) => setCost(cost.key, { name: event.target.value })}
                slotProps={{
                  htmlInput: { maxLength: 80 }
                }} />
              <TextField size="small" label="Note (optional)" value={cost.note} disabled={busy} sx={{ flex: '2 1 200px' }} onChange={(event) => setCost(cost.key, { note: event.target.value })}
                slotProps={{
                  htmlInput: { maxLength: 200 }
                }} />
              <TextField size="small" label="Amount" value={cost.amount} disabled={busy} sx={AMOUNT_WIDTH} error={tried && badAmount(cost.amount)}
                helperText={tried && badAmount(cost.amount) ? AMOUNT_PROBLEM : undefined} onChange={(event) => setCost(cost.key, { amount: event.target.value })}
                slotProps={{
                  htmlInput: { inputMode: 'decimal', maxLength: 14 }
                }} />
              <TextField size="small" select label="Paid" value={cost.per} disabled={busy} sx={AMOUNT_WIDTH}
                onChange={(event) => setCost(cost.key, { per: event.target.value as CostRow['per'] })}>
                <MenuItem value="month">Monthly</MenuItem>
                <MenuItem value="year">Yearly</MenuItem>
              </TextField>
              <Box sx={{ display: 'flex' }}>
                <Tooltip title="Move up"><span><IconButton sx={MOVE_SX} disabled={busy || i === 0} aria-label={`Move ${label} up`}
                  onClick={() => setForm({ ...form, costs: moveEntry(form.costs, i, -1) })}><ArrowUpwardIcon fontSize="small" /></IconButton></span></Tooltip>
                <Tooltip title="Move down"><span><IconButton sx={MOVE_SX} disabled={busy || i === form.costs.length - 1} aria-label={`Move ${label} down`}
                  onClick={() => setForm({ ...form, costs: moveEntry(form.costs, i, 1) })}><ArrowDownwardIcon fontSize="small" /></IconButton></span></Tooltip>
                <Tooltip title="Remove"><span><IconButton sx={MOVE_SX} color="error" disabled={busy} aria-label={`Remove ${label}`}
                  onClick={() => setForm({ ...form, costs: form.costs.filter((other) => other.key !== cost.key) })}><DeleteIcon fontSize="small" /></IconButton></span></Tooltip>
              </Box>
            </Box>
          );
        })}
        <Stack direction="row" spacing={1}>
          <Button type="submit" variant="contained" disabled={busy} sx={{ minHeight: 44 }}>Save</Button>
          <Button startIcon={<AddIcon />} disabled={busy || form.costs.length >= 50} sx={{ minHeight: 44 }}
            onClick={() => setForm({ ...form, costs: [...form.costs, { key: nextKey.current++, name: '', note: '', amount: '', per: 'month' }] })}>Add a cost</Button>
        </Stack>
      </Stack>

      {/* ========== WHAT CAME IN ========== */}
      <Box>
        <Typography variant="subtitle1" component="h3">Donations</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 2
          }}>Type each month&apos;s total from Ko-fi. Nothing about who gave is kept here.</Typography>
        <Box component="form" noValidate sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'flex-start' }}
          onSubmit={(event: React.FormEvent) => { event.preventDefault(); if (!badAmount(received)) void saveMonth(); }}>
          <TextField select size="small" label="Month" value={month} disabled={busy} sx={{ width: { xs: '100%', sm: 200 } }} onChange={(event) => setMonth(event.target.value)}
            slotProps={{
              select: { MenuProps: { slotProps: { paper: { sx: { maxHeight: 320 } } } } }
            }}>
            {recentMonths().map((each) => <MenuItem key={each} value={each}>{monthName(each)}</MenuItem>)}
          </TextField>
          <TextField size="small" label="Received" value={received} disabled={busy} sx={{ width: { xs: '100%', sm: 200 } }} error={badReceived}
            helperText={badReceived ? AMOUNT_PROBLEM : already && `Replaces ${money(already.amount_cents, saved.currency)}.`} onChange={(event) => setReceived(event.target.value)}
            slotProps={{
              htmlInput: { inputMode: 'decimal', maxLength: 14 }
            }} />
          <Button type="submit" variant="outlined" disabled={busy || badAmount(received)} sx={{ minHeight: 40 }}>Save month</Button>
        </Box>
        {saved.donations.length > 0 && <TableContainer sx={{ mt: 2, maxWidth: 480 }}>
          <Table size="small">
            <TableHead><TableRow><TableCell>Month</TableCell><TableCell align="right">Received</TableCell><TableCell aria-label="Remove" /></TableRow></TableHead>
            <TableBody>{saved.donations.map((entry) => <TableRow key={entry.month}>
              <TableCell>{monthName(entry.month)}</TableCell>
              <TableCell align="right">{money(entry.amount_cents, saved.currency)}</TableCell>
              <TableCell align="right" padding="none"><Tooltip title="Remove"><span><IconButton sx={MOVE_SX} color="error" disabled={busy} aria-label={`Remove ${monthName(entry.month)}`}
                onClick={() => void removeMonth(entry.month)}><DeleteIcon fontSize="small" /></IconButton></span></Tooltip></TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </TableContainer>}
      </Box>
    </Stack>
  );
};

export default AdminSupportTab;
