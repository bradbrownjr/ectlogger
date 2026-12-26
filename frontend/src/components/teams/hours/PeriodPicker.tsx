import { useState } from 'react';
import { Box, Button, MenuItem, TextField } from '@mui/material';
import {
  PERIOD_LABELS, periodFor, periodMode, periodParts, yearChoices, type PeriodMode, type PeriodParts,
} from '../../../utils/teamHours';

const MONTHS = Array.from({ length: 12 }, (_, index) => new Date(Date.UTC(2000, index, 1))
  .toLocaleDateString(undefined, { month: 'long', timeZone: 'UTC' }));
const field = { minWidth: 120, flex: { xs: '1 1 120px', sm: '0 0 auto' } } as const;

// ========== PERIOD PICKER ==========
// The period is the page's address, so every choice here is handed back as one.
// shown is the range on screen, or today's date twice before anything loaded.
export default function PeriodPicker({ period, shown, thisYear, onChange }: {
  period: string;
  shown: { first_day: string; last_day: string };
  thisYear: number;
  onChange: (period: string) => void;
}) {
  const mode = periodMode(period);
  const parts = periodParts(period, shown);
  const set = (next: PeriodMode, change: Partial<PeriodParts> = {}) => onChange(periodFor(next, { ...parts, ...change }));

  return <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5, alignItems: 'center' }}>
    <TextField select size="small" label="Period" value={mode ?? ''} sx={field}
      onChange={(event) => set(event.target.value as PeriodMode)}>
      {(Object.keys(PERIOD_LABELS) as PeriodMode[]).map((key) => <MenuItem key={key} value={key}>{PERIOD_LABELS[key]}</MenuItem>)}
    </TextField>
    {/* Shows for a chosen month. */}
    {mode === 'month' && <TextField select size="small" label="Month" value={parts.month} sx={field}
      onChange={(event) => set('month', { month: Number(event.target.value) })}>
      {MONTHS.map((name, index) => <MenuItem key={name} value={index + 1}>{name}</MenuItem>)}
    </TextField>}
    {/* Shows for a chosen quarter. */}
    {mode === 'quarter' && <TextField select size="small" label="Quarter" value={parts.quarter} sx={field}
      onChange={(event) => set('quarter', { quarter: Number(event.target.value) })}>
      {['Jan to Mar', 'Apr to Jun', 'Jul to Sep', 'Oct to Dec'].map((months, index) =>
        <MenuItem key={months} value={index + 1}>{`Q${index + 1}, ${months}`}</MenuItem>)}
    </TextField>}
    {(mode === 'month' || mode === 'quarter' || mode === 'year') && <TextField select size="small" label="Year" value={parts.year} sx={field}
      onChange={(event) => set(mode, { year: Number(event.target.value) })}>
      {yearChoices(thisYear, parts.year).map((year) => <MenuItem key={year} value={year}>{year}</MenuItem>)}
    </TextField>}
    {/* Remounted per period, so the two boxes always start from the address. */}
    {mode === 'dates' && <TwoDates key={period} from={parts.from} to={parts.to} onShow={(from, to) => set('dates', { from, to })} />}
  </Box>;
}

// ========== TWO DATES ==========
// Applied by a button: a half-typed date is not a period.
function TwoDates({ from, to, onShow }: { from: string; to: string; onShow: (from: string, to: string) => void }) {
  const [first, setFirst] = useState(from);
  const [last, setLast] = useState(to);
  return (
    <Box component="form" sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5, alignItems: 'center' }}
      onSubmit={(event) => { event.preventDefault(); onShow(first, last); }}>
      <TextField size="small" type="date" label="From" value={first} sx={field} onChange={(event) => setFirst(event.target.value)}
        slotProps={{
          inputLabel: { shrink: true }
        }} />
      <TextField size="small" type="date" label="To" value={last} sx={field} onChange={(event) => setLast(event.target.value)}
        slotProps={{
          inputLabel: { shrink: true }
        }} />
      <Button type="submit" variant="outlined" sx={{ minHeight: 44 }} disabled={!first || !last || first > last}>Show</Button>
    </Box>
  );
}
