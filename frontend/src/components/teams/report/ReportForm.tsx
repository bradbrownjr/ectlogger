import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { Box, ButtonBase, Collapse, Paper, Stack, TextField, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { ManagementButton } from '../manage/ManagementControls';
import CopyButton from './CopyButton';
import ReportRecords from './ReportRecords';
import type {
  MonthlyReportData, ReportEdit, ReportHeaderKey, ReportTextKey, ReportValueKey,
} from '../../../services/teamReport';
import {
  categoryRows, formatValue, isHours, monthLabel, NET_ITEMS, typedNumber, typedText,
} from '../../../utils/monthlyReport';

type Save = (edit: ReportEdit) => Promise<boolean>;
interface Shared {
  teamId: number;
  data: MonthlyReportData;
  busy: boolean;
  save: Save;
}

// Item number, label, then one column for each value.
const grid = { display: 'grid', alignItems: 'center', columnGap: { xs: 0.5, sm: 1 } } as const;
const columns = { ...grid, gridTemplateColumns: { xs: '24px minmax(0, 1fr) 84px 96px', sm: '28px minmax(0, 1fr) 110px 130px' } } as const;
const rowSx = { py: 0.5, borderTop: 1, borderColor: 'divider' } as const;
const number = { variant: 'body2', color: 'text.secondary', component: 'span' } as const;
const valueSx = { fontSize: '1.25rem', overflowWrap: 'anywhere' } as const;

// ========== AN OPENING LABEL ==========
// The label is the way into the records, so every line is one tap away from them.
function Label({ open, controls, onToggle, children }: {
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

// ========== A TEXT ITEM: SECTION, JURISDICTION, EC ==========
function HeaderRow({ name, item, label, data, busy, save }: Omit<Shared, 'teamId'> & {
  name: ReportHeaderKey;
  item: string;
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const body = useId();
  const entry = data.header[name];
  const toggle = () => { setText(entry.value); setOpen(!open); };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (await save({ header: { [name]: typedText(text, entry.drafted)?.trim() || null } })) setOpen(false);
  };
  const shown = <>
    <Typography variant="body2" color="text.secondary">{label}</Typography>
    <Typography sx={{ overflowWrap: 'anywhere' }} color={entry.value ? 'text.primary' : 'text.secondary'}>
      {entry.value || 'Not filled in'}
    </Typography>
  </>;
  return <Box sx={{ ...grid, ...rowSx, gridTemplateColumns: { xs: '24px minmax(0, 1fr) 44px', sm: '28px minmax(0, 1fr) 44px' } }}>
    <Typography {...number}>{item}</Typography>
    {data.actions.edit ? <Label open={open} controls={body} onToggle={toggle}>{shown}</Label> : <Box>{shown}</Box>}
    <CopyButton text={entry.value} label={label} />
    {data.actions.edit && <Collapse in={open} id={body} unmountOnExit sx={{ gridColumn: '2 / -1' }}>
      <Box component="form" onSubmit={submit} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, py: 1 }}>
        <TextField size="small" label={label} value={text} onChange={(event) => setText(event.target.value)}
          inputProps={{ maxLength: 200 }} sx={{ flex: '1 1 180px' }}
          helperText={entry.typed !== null && entry.drafted ? `From the team: ${entry.drafted}` : 'Remembered for next month.'} />
        <ManagementButton type="submit" variant="outlined" busy={busy}>Save</ManagementButton>
      </Box>
    </Collapse>}
  </Box>;
}

// ========== TYPING A FIGURE OVER ECTLOGGER'S ==========
function TypedFigure({ valueKey, label, data, busy, save }: Omit<Shared, 'teamId'> & {
  valueKey: ReportValueKey;
  label: string;
}) {
  const entry = data.values[valueKey];
  const [text, setText] = useState(entry.typed === null ? '' : String(entry.typed));
  const value = typedNumber(valueKey, text);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (value !== null) await save({ values: { [valueKey]: value } });
  };
  const restore = async () => {
    if (await save({ values: { [valueKey]: null } })) setText('');
  };
  return <Box component="form" onSubmit={submit} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'flex-start' }}>
    <TextField size="small" label={label} value={text} onChange={(event) => setText(event.target.value)}
      inputProps={{ inputMode: isHours(valueKey) ? 'decimal' : 'numeric' }} sx={{ width: 220 }}
      error={!!text.trim() && value === null}
      helperText={text.trim() && value === null ? (isHours(valueKey) ? 'A number of hours.' : 'A whole number.') : undefined} />
    <ManagementButton type="submit" variant="outlined" busy={busy} disabled={value === null || value === entry.typed}>Save</ManagementButton>
    {entry.typed !== null && <ManagementButton busy={busy} onClick={() => void restore()}>
      {entry.computed === null ? 'Clear' : `Use ${formatValue(valueKey, entry.computed)}`}
    </ManagementButton>}
  </Box>;
}

// ========== ONE VALUE AND ITS COPY BUTTON ==========
function Value({ valueKey, label, data }: { valueKey: ReportValueKey; label: string; data: MonthlyReportData }) {
  const shown = formatValue(valueKey, data.values[valueKey].value);
  return <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
    <Typography sx={valueSx} color={shown ? 'text.primary' : 'text.secondary'}>{shown || '-'}</Typography>
    <CopyButton text={shown} label={label} />
  </Box>;
}

// Shows under a label when somebody typed over the figure: both are kept in sight.
function typedNote(data: MonthlyReportData, key: ReportValueKey, name: string) {
  const entry = data.values[key];
  if (entry.typed === null) return null;
  const counted = entry.computed === null ? 'Typed in' : `Typed over ${formatValue(key, entry.computed)}`;
  return <Typography key={key} variant="caption" color="warning.main" component="span" sx={{ display: 'block' }}>
    {name ? `${name}: ${counted.toLowerCase()}` : counted}
  </Typography>;
}

// ========== ONE NUMBERED LINE ==========
// keys: one value (items 4 to 7), or the number and person-hours (items 8 to 15).
function FigureRow({ item, label, keys, teamId, data, busy, save }: Shared & {
  item: string;
  label: string;
  keys: ReportValueKey[];
}) {
  const [open, setOpen] = useState(false);
  const body = useId();
  const pair = keys.length === 2;
  const names = pair ? ['events', 'person-hours'] : [''];
  return <Box sx={{ ...columns, ...rowSx }}>
    <Typography {...number}>{item}</Typography>
    <Box sx={{ minWidth: 0, gridColumn: pair ? 'auto' : '2 / 4' }}>
      <Label open={open} controls={body} onToggle={() => setOpen(!open)}>
        <Typography component="span" sx={{ overflowWrap: 'anywhere' }}>{label}</Typography>
        {keys.map((key, index) => typedNote(data, key, names[index]))}
      </Label>
    </Box>
    {keys.map((key, index) => <Value key={key} valueKey={key} label={`item ${item} ${names[index]}`.trim()} data={data} />)}
    <Collapse in={open} id={body} unmountOnExit sx={{ gridColumn: '2 / -1' }}>
      <Stack spacing={1.5} sx={{ py: 1 }}>
        <ReportRecords teamId={teamId} data={data} valueKey={keys[0]} />
        {data.actions.edit && keys.map((key, index) => <TypedFigure key={key} valueKey={key} data={data} busy={busy} save={save}
          label={pair ? `Your ${names[index]}` : 'Your figure'} />)}
      </Stack>
    </Collapse>
  </Box>;
}

// ========== A BLOCK OF TEXT ==========
function TextBlock({ name, label, data, busy, save }: Omit<Shared, 'teamId'> & { name: ReportTextKey; label: string }) {
  const entry = data.texts[name];
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState('');
  const send = async (value: string | null) => {
    if (await save({ texts: { [name]: value } })) setEditing(false);
  };
  return <Box sx={{ ...rowSx, py: 1 }}>
    <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1 }}>
      <Typography component="h3">{label}</Typography>
      <CopyButton text={entry.value} label={label.toLowerCase()} />
    </Box>
    {editing ? <Stack spacing={1}>
      <TextField multiline minRows={3} maxRows={14} fullWidth size="small" value={text} autoFocus
        inputProps={{ maxLength: 8000, 'aria-label': label }} onChange={(event) => setText(event.target.value)} />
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
      {entry.typed !== null && entry.typed !== entry.drafted && <Typography variant="caption" color="warning.main" component="p">
        Edited. The drafted text is {entry.drafted ? 'different' : 'empty'}.
      </Typography>}
      {data.actions.edit && <ManagementButton sx={{ ml: -1 }} onClick={() => { setText(entry.value); setEditing(true); }}>
        Edit
      </ManagementButton>}
    </>}
  </Box>;
}

// ========== THE FORM, IN ARRL'S ORDER ==========
export default function ReportForm({ teamId, data, busy, save }: Shared) {
  const shared = { teamId, data, busy, save };
  return <Paper component="section" aria-label="Form 2" sx={{ p: { xs: 1.5, sm: 2.5 } }}>
    <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Form 2</Typography>
    <HeaderRow name="section" item="1" label="Section" {...shared} />
    <Box sx={{ ...grid, ...rowSx, gridTemplateColumns: { xs: '24px minmax(0, 1fr) 44px', sm: '28px minmax(0, 1fr) 44px' } }}>
      <Typography {...number}>2</Typography>
      <Box>
        <Typography variant="body2" color="text.secondary">Month and year</Typography>
        <Typography>{monthLabel(data.month)}</Typography>
      </Box>
      <CopyButton text={monthLabel(data.month)} label="month and year" />
    </Box>
    <HeaderRow name="jurisdiction" item="3" label="Jurisdiction" {...shared} />
    <HeaderRow name="ec_name" item="" label="Emergency Coordinator" {...shared} />
    {NET_ITEMS.map(({ key, item, label }) => <FigureRow key={key} item={item} label={label} keys={[key]} {...shared} />)}
    <TextBlock name="activity_details" label="Activity details" data={data} busy={busy} save={save} />
    <Box sx={{ ...columns, ...rowSx, py: 1 }}>
      <Box />
      <Typography component="h3" variant="subtitle2">Events this month</Typography>
      <Typography variant="caption" color="text.secondary" textAlign="right" sx={{ pr: '44px' }}>Events</Typography>
      <Typography variant="caption" color="text.secondary" textAlign="right" sx={{ pr: '44px', whiteSpace: 'nowrap' }}>Hours</Typography>
    </Box>
    {categoryRows(data.categories).map((row) => <FigureRow key={row} item={row} {...shared}
      label={data.categories[row].replace(/ events$/, '')} keys={[`count_${row}`, `hours_${row}`]} />)}
    <TextBlock name="comments" label="Administrative and other comments" data={data} busy={busy} save={save} />
  </Paper>;
}
