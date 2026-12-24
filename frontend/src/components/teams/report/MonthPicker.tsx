import { Box, MenuItem, TextField } from '@mui/material';
import { MONTH_NAMES, monthValue } from '../../../utils/monthlyReport';
import { yearChoices } from '../../../utils/teamHours';

// ========== MONTH PICKER ==========
// Months that haven't started can't be chosen: there is nothing in them yet.
export default function MonthPicker({ month, timezone, onChange }: { month: string; timezone: string; onChange: (month: string) => void }) {
  // The team's month now: the latest one that can be chosen.
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: timezone, year: 'numeric', month: '2-digit' })
    .format(new Date()).slice(0, 7);
  const year = Number(month.slice(0, 4));
  const number = Number(month.slice(5, 7));
  const thisYear = Number(today.slice(0, 4));
  const choose = (nextYear: number, next: number) => {
    const chosen = monthValue(nextYear, next);
    onChange(chosen > today ? today : chosen);
  };
  return <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5 }}>
    <TextField select size="small" label="Month" value={number} sx={{ minWidth: 140 }}
      onChange={(event) => choose(year, Number(event.target.value))}>
      {MONTH_NAMES.map((name, index) => <MenuItem key={name} value={index + 1}
        disabled={monthValue(year, index + 1) > today}>{name}</MenuItem>)}
    </TextField>
    <TextField select size="small" label="Year" value={year} sx={{ minWidth: 100 }}
      onChange={(event) => choose(Number(event.target.value), number)}>
      {yearChoices(thisYear, year).map((choice) => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}
    </TextField>
  </Box>;
}
