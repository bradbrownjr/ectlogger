import { Checkbox, ListItemText, MenuItem, TextField } from '@mui/material';
import { PROGRAMS } from '../../utils/teams';

export default function TeamProgramsField({ programs, onChange, disabled }: {
  programs: string[];
  disabled?: boolean;
  onChange: (programs: string[]) => void;
}) {
  return (
    <TextField select label="Programs" value={programs} disabled={disabled}
      onChange={(event) => {
        const value = event.target.value;
        onChange(typeof value === 'string' ? value.split(',') : value);
      }}
      slotProps={{
        select: { multiple: true, renderValue: (selected) => (selected as string[]).map((code) => PROGRAMS[code] ?? code).join(', ') }
      }}
    >
      {/* Every program shows whether it is selected, including the hovered option. */}
      {Object.entries(PROGRAMS).map(([code, label]) => <MenuItem key={code} value={code}>
        <Checkbox size="small" checked={programs.includes(code)} sx={{ p: 0, mr: 1.5 }} />
        <ListItemText primary={label} />
      </MenuItem>)}
    </TextField>
  );
}
