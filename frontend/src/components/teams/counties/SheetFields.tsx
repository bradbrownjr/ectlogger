import { TextField } from '@mui/material';
import type { CountySheetFields } from '../../../services/api';
import { badLink, SHEET_FIELDS } from '../../../utils/countySheets';

// ========== THE TYPED LINES OF A SHEET: the team's form and the section's ==========
export default function SheetFields<T extends CountySheetFields>({ value, onChange }: { value: T; onChange: (value: T) => void }) {
  return (
    <>{SHEET_FIELDS.map(({ key, label, help, link, max }) => {
      const wrong = Boolean(link && badLink(value[key]));
      return (
        <TextField key={key} label={label} value={value[key]} multiline={!link} minRows={link ? undefined : 2} fullWidth
          type={link ? 'url' : undefined} error={wrong} helperText={wrong ? 'Enter a web address that starts with https://' : help}
          onChange={(event) => onChange({ ...value, [key]: event.target.value })} slotProps={{
          htmlInput: { maxLength: max }
        }} />
      );
    })}</>
  );
}
