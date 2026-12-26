import { useId, useState, type FormEvent } from 'react';
import { Box, Collapse, Paper, Stack, TextField, Typography } from '@mui/material';
import { ManagementButton } from '../manage/ManagementControls';
import CopyButton from './CopyButton';
import ReportRecords from './ReportRecords';
import { columns, Label, number, rowSx, TextBlock, textColumns, TextRow, Value } from './reportRows';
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
    <Typography variant="body2" sx={{
      color: "text.secondary"
    }}>{label}</Typography>
    <Typography sx={{ overflowWrap: 'anywhere' }} color={entry.value ? 'text.primary' : 'text.secondary'}>
      {entry.value || 'Not filled in'}
    </Typography>
  </>;
  return (
    <Box sx={{ ...textColumns, ...rowSx }}>
      <Typography {...number}>{item}</Typography>
      {data.actions.edit ? <Label open={open} controls={body} onToggle={toggle}>{shown}</Label> : <Box>{shown}</Box>}
      <CopyButton text={entry.value} label={label} />
      {data.actions.edit && <Collapse in={open} id={body} unmountOnExit sx={{ gridColumn: '2 / -1' }}>
        <Box component="form" onSubmit={submit} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, py: 1 }}>
          <TextField size="small" label={label} value={text} onChange={(event) => setText(event.target.value)}
            sx={{ flex: '1 1 180px' }} helperText={entry.typed !== null && entry.drafted ? `From the team: ${entry.drafted}` : 'Remembered for next month.'}
            slotProps={{
              htmlInput: { maxLength: 200 }
            }} />
          <ManagementButton type="submit" variant="outlined" busy={busy}>Save</ManagementButton>
        </Box>
      </Collapse>}
    </Box>
  );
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
  return (
    <Box component="form" onSubmit={submit} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'flex-start' }}>
      <TextField size="small" label={label} value={text} onChange={(event) => setText(event.target.value)}
        sx={{ width: 220 }} error={!!text.trim() && value === null}
        helperText={text.trim() && value === null ? (isHours(valueKey) ? 'A number of hours.' : 'A whole number.') : undefined}
        slotProps={{
          htmlInput: { inputMode: isHours(valueKey) ? 'decimal' : 'numeric' }
        }} />
      <ManagementButton type="submit" variant="outlined" busy={busy} disabled={value === null || value === entry.typed}>Save</ManagementButton>
      {entry.typed !== null && <ManagementButton busy={busy} onClick={() => void restore()}>
        {entry.computed === null ? 'Clear' : `Use ${formatValue(valueKey, entry.computed)}`}
      </ManagementButton>}
    </Box>
  );
}

// Shows under a label when somebody typed over the figure: both are kept in sight.
function typedNote(data: MonthlyReportData, key: ReportValueKey, name: string) {
  const entry = data.values[key];
  if (entry.typed === null) return null;
  const counted = entry.computed === null ? 'Typed in' : `Typed over ${formatValue(key, entry.computed)}`;
  return (
    <Typography
      key={key}
      variant="body2"
      component="span"
      sx={{
        color: "warning.main",
        display: 'block'
      }}>
      {name ? `${name}: ${counted.toLowerCase()}` : counted}
    </Typography>
  );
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
    {keys.map((key, index) => <Value key={key} shown={formatValue(key, data.values[key].value)} label={`item ${item} ${names[index]}`.trim()} />)}
    <Collapse in={open} id={body} unmountOnExit sx={{ gridColumn: '2 / -1' }}>
      <Stack spacing={1.5} sx={{ py: 1 }}>
        <ReportRecords teamId={teamId} data={data} valueKey={keys[0]} />
        {data.actions.edit && keys.map((key, index) => <TypedFigure key={key} valueKey={key} data={data} busy={busy} save={save}
          label={pair ? `Your ${names[index]}` : 'Your figure'} />)}
      </Stack>
    </Collapse>
  </Box>;
}

// ========== THE FORM, IN ARRL'S ORDER ==========
export default function ReportForm({ teamId, data, busy, save }: Shared) {
  const shared = { teamId, data, busy, save };
  const text = (name: ReportTextKey, label: string) => <TextBlock label={label} entry={data.texts[name]} edit={data.actions.edit}
    busy={busy} maxLength={8000} save={(value) => save({ texts: { [name]: value } })} />;
  return (
    <Paper component="section" aria-label="Form 2" sx={{ p: { xs: 1.5, sm: 2.5 } }}>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Form 2</Typography>
      <HeaderRow name="section" item="1" label="Section" {...shared} />
      <TextRow item="2" label="Month and year" value={monthLabel(data.month)} />
      <HeaderRow name="jurisdiction" item="3" label="Jurisdiction" {...shared} />
      <HeaderRow name="ec_name" item="" label="Emergency Coordinator" {...shared} />
      {NET_ITEMS.map(({ key, item, label }) => <FigureRow key={key} item={item} label={label} keys={[key]} {...shared} />)}
      {text('activity_details', 'Activity details')}
      <Box sx={{ ...columns, ...rowSx, py: 1 }}>
        <Box />
        <Typography component="h3" variant="subtitle2">Events this month</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            textAlign: "right",
            pr: '44px'
          }}>Events</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            textAlign: "right",
            pr: '44px',
            whiteSpace: 'nowrap'
          }}>Hours</Typography>
      </Box>
      {categoryRows(data.categories).map((row) => <FigureRow key={row} item={row} {...shared}
        label={data.categories[row].replace(/ events$/, '')} keys={[`count_${row}`, `hours_${row}`]} />)}
      {text('comments', 'Administrative and other comments')}
    </Paper>
  );
}
