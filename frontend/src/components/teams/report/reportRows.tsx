import { useState, type ReactNode } from 'react';
import { Box, ButtonBase, Stack, TextField, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { ManagementButton } from '../manage/ManagementControls';
import CopyButton from './CopyButton';
import type { ReportText } from '../../../services/teamReport';
import { typedText } from '../../../utils/monthlyReport';

// The rows of an ARES form, shared by Form 2 (ReportForm) and Form 4 (SectionReportForm).
// Item number, label, then one column for each value.
export const grid = { display: 'grid', alignItems: 'center', columnGap: { xs: 0.5, sm: 1 } } as const;
export const columns = { ...grid, gridTemplateColumns: { xs: '24px minmax(0, 1fr) 84px 96px', sm: '28px minmax(0, 1fr) 110px 130px' } } as const;
// An item with one text, and its copy button.
export const textColumns = { ...grid, gridTemplateColumns: { xs: '24px minmax(0, 1fr) 44px', sm: '28px minmax(0, 1fr) 44px' } } as const;
export const rowSx = { py: 0.5, borderTop: 1, borderColor: 'divider' } as const;
export const number = { variant: 'body2', color: 'text.secondary', component: 'span' } as const;
const valueSx = { fontSize: '1.25rem', overflowWrap: 'anywhere' } as const;

// ========== AN OPENING LABEL ==========
// The label is the way into the records, so every line is one tap away from them.
export function Label({ open, controls, onToggle, children }: {
  open: boolean;
  controls: string;
  onToggle: () => void;
  children: ReactNode;
}) {
  return <ButtonBase onClick={onToggle} aria-expanded={open} aria-controls={controls}
    sx={{ justifyContent: 'flex-start', textAlign: 'left', gap: 0.5, minHeight: 44, minWidth: 0, borderRadius: 1 }}>
    <Box component="span" sx={{ minWidth: 0 }}>{children}</Box>
    <ExpandMoreIcon fontSize="small" color="action" sx={{ flexShrink: 0, transform: open ? 'rotate(180deg)' : 'none' }} />
  </ButtonBase>;
}

// ========== ONE VALUE AND ITS COPY BUTTON ==========
// An empty value is one nobody gave: a dash, never 0.
export function Value({ shown, label }: { shown: string; label: string }) {
  return <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
    <Typography sx={valueSx} color={shown ? 'text.primary' : 'text.secondary'}>{shown || '-'}</Typography>
    <CopyButton text={shown} label={label} />
  </Box>;
}

// ========== AN ITEM THAT IS ONE TEXT ==========
export function TextRow({ item, label, value }: { item: string; label: string; value: string }) {
  return (
    <Box sx={{ ...textColumns, ...rowSx }}>
      <Typography {...number}>{item}</Typography>
      <Box>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{label}</Typography>
        <Typography sx={{ overflowWrap: 'anywhere' }}>{value}</Typography>
      </Box>
      <CopyButton text={value} label={label.toLowerCase()} />
    </Box>
  );
}

// ========== A BLOCK OF TEXT ==========
// save gets null to go back to the drafted text.
export function TextBlock({ entry, label, edit, busy, maxLength, save }: {
  entry: ReportText;
  label: string;
  edit: boolean;
  busy: boolean;
  maxLength: number;
  save: (value: string | null) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState('');
  const send = async (value: string | null) => {
    if (await save(value)) setEditing(false);
  };
  return (
    <Box sx={{ ...rowSx, py: 1 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1 }}>
        <Typography component="h3">{label}</Typography>
        <CopyButton text={entry.value} label={label.toLowerCase()} />
      </Box>
      {editing ? <Stack spacing={1}>
        <TextField multiline minRows={3} maxRows={14} fullWidth size="small" value={text} autoFocus
          onChange={(event) => setText(event.target.value)} slotProps={{
          htmlInput: { maxLength, 'aria-label': label }
        }} />
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          <ManagementButton variant="outlined" busy={busy} onClick={() => void send(typedText(text, entry.drafted))}>Save</ManagementButton>
          <ManagementButton onClick={() => setEditing(false)}>Cancel</ManagementButton>
          {entry.typed !== null && <ManagementButton busy={busy} onClick={() => void send(null)}>Use the drafted text</ManagementButton>}
        </Box>
      </Stack> : <>
        <Typography variant="body2" color={entry.value ? 'text.primary' : 'text.secondary'} sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
          {entry.value || 'Nothing to list.'}
        </Typography>
        {/* Shows when the text was edited and the records would now draft something else. */}
        {entry.typed !== null && entry.typed !== entry.drafted && <Typography variant="body2" component="p" sx={{
          color: "warning.main"
        }}>
          Edited. The drafted text is {entry.drafted ? 'different' : 'empty'}.
        </Typography>}
        {edit && <ManagementButton sx={{ ml: -1 }} onClick={() => { setText(entry.value); setEditing(true); }}>
          Edit
        </ManagementButton>}
      </>}
    </Box>
  );
}
