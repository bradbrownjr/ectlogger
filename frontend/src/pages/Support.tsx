import { useEffect, useState } from 'react';
import {
  Alert, Box, Button, CircularProgress, Container, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableFooter, TableHead,
  TableRow, Typography,
} from '@mui/material';
import { supportApi, type SupportPublic } from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import { kofiAddress, money, monthName, totalYearCents, yearCents, yearSoFar } from '../utils/support';

// ========== SUPPORT PAGE ==========
// Public. What the site costs to run, what came in, and a plain link to Ko-fi: no widget, image or script from there.
// Everything on it is set in Admin > Support. Nothing here says the site is short of money.
export default function Support() {
  const [about, setAbout] = useState<SupportPublic | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    supportApi.about().then(({ data }) => { if (active) setAbout(data); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load this page.')); });
    return () => { active = false; };
  }, []);

  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <Paper sx={{ p: { xs: 2, sm: 4 } }}>
      <Stack spacing={3}>
        <Typography variant="h4" component="h1">Support ECTLogger</Typography>
        {error && <Alert severity="error">{error}</Alert>}
        {!about && !error && <CircularProgress aria-label="Loading" />}
        {about && !about.open && <Typography>This site doesn&apos;t take donations.</Typography>}
        {about?.open && <Figures about={about} />}
      </Stack>
    </Paper>
  </Container>;
}

const CELLS = { '& .MuiTableCell-root': { px: { xs: 0.75, sm: 2 } }, '& td, & th': { fontVariantNumeric: 'tabular-nums' }, '& thead th': { whiteSpace: 'nowrap' } };

function Figures({ about }: { about: Extract<SupportPublic, { open: true }> }) {
  const show = (cents: number) => money(cents, about.currency);
  const year = totalYearCents(about.costs);
  const soFar = yearSoFar(about.donations);
  return (
    <>
      {about.message && <Typography sx={{ whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>{about.message}</Typography>}
      <Box>
        <Button variant="contained" href={kofiAddress(about.kofi_name)} target="_blank" rel="noopener noreferrer" sx={{ minHeight: 44 }}>Donate on Ko-fi</Button>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 1
          }}>You can give once or monthly, any amount you like.</Typography>
      </Box>

      {/* ---------- What it costs: a yearly cost shows its twelfth, and a monthly one its year ---------- */}
      {about.costs.length > 0 && <Box component="section" aria-labelledby="support-costs">
        <Typography variant="h6" component="h2" id="support-costs">What it costs</Typography>
        <TableContainer>
          <Table size="small" aria-labelledby="support-costs" sx={CELLS}>
            <TableHead><TableRow><TableCell>For</TableCell><TableCell align="right">A month</TableCell><TableCell align="right">A year</TableCell></TableRow></TableHead>
            <TableBody>{about.costs.map((cost, i) => <TableRow key={i}>
              <TableCell component="th" scope="row" sx={{ overflowWrap: 'anywhere' }}>
                {cost.name}
                {cost.note && <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>{cost.note}</Typography>}
              </TableCell>
              <TableCell align="right">{show(yearCents(cost) / 12)}</TableCell>
              <TableCell align="right">{show(yearCents(cost))}</TableCell>
            </TableRow>)}</TableBody>
            <TableFooter><TableRow sx={{ '& .MuiTableCell-root': { color: 'text.primary', fontSize: '0.875rem', fontWeight: 600 } }}>
              <TableCell component="th" scope="row">Total</TableCell>
              <TableCell align="right">{show(year / 12)}</TableCell>
              <TableCell align="right">{show(year)}</TableCell>
            </TableRow></TableFooter>
          </Table>
        </TableContainer>
      </Box>}

      {/* ---------- Donations: only the months somebody entered, since a blank isn't zero ---------- */}
      {about.donations.length > 0 && <Box component="section" aria-labelledby="support-donations">
        <Typography variant="h6" component="h2" id="support-donations">Donations</Typography>
        {soFar !== null && <Typography sx={{ mb: 1 }}>{show(soFar)} so far in {new Date().getFullYear()}.</Typography>}
        <TableContainer>
          <Table size="small" aria-labelledby="support-donations" sx={CELLS}>
            <TableHead><TableRow><TableCell>Month</TableCell><TableCell align="right">Received</TableCell></TableRow></TableHead>
            <TableBody>{about.donations.map(({ month, amount_cents }) => <TableRow key={month}>
              <TableCell component="th" scope="row">{monthName(month)}</TableCell>
              <TableCell align="right">{show(amount_cents)}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </TableContainer>
      </Box>}
    </>
  );
}
