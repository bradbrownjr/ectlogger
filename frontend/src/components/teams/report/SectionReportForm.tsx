import { useId, useState, type FormEvent } from 'react';
import { Box, Collapse, Paper, TextField, Typography } from '@mui/material';
import { ManagementButton } from '../manage/ManagementControls';
import { columns, Label, number, rowSx, TextBlock, TextRow, Value } from './reportRows';
import type { SectionReportData, SectionReportEdit } from '../../../services/sectionReport';
import type { ReportTextKey } from '../../../services/teamReport';
import { formatValue, monthLabel } from '../../../utils/monthlyReport';
import { countyPart, eventLines, isCounted, nameList, netLines, notGiven, typedPositions, type FigureLine } from '../../../utils/sectionReport';

interface Shared {
  data: SectionReportData;
  busy: boolean;
  save: (edit: SectionReportEdit) => Promise<boolean>;
}
const note = { variant: 'body2', color: 'text.secondary', component: 'span', sx: { display: 'block' } } as const;

// ========== A SUM, AND EACH COUNTY'S PART IN IT ==========
function SumRow({ line, data }: { line: FigureLine; data: SectionReportData }) {
  const [open, setOpen] = useState(false);
  const body = useId();
  const pair = line.keys.length === 2;
  const names = pair ? ['events', 'person-hours'] : [''];
  return (
    <Box sx={{ ...columns, ...rowSx }}>
      <Typography {...number}>{line.item}</Typography>
      <Box sx={{ minWidth: 0, gridColumn: pair ? 'auto' : '2 / 4' }}>
        <Label open={open} controls={body} onToggle={() => setOpen(!open)}>
          <Typography component="span" sx={{ overflowWrap: 'anywhere' }}>{line.label}</Typography>
          {/* Shows when a county reported and left this figure out, so the sum lacks it. */}
          {notGiven(line, data.totals).map((text) => <Typography
            key={text}
            variant="body2"
            component="span"
            sx={{
              color: "warning.main",
              display: 'block'
            }}>{text}</Typography>)}
        </Label>
      </Box>
      {line.keys.map((key, index) => <Value key={key} shown={formatValue(key, data.totals[key].value)} label={`item ${line.item} ${names[index]}`.trim()} />)}
      <Collapse in={open} id={body} unmountOnExit sx={{ gridColumn: '2 / -1' }}>
        <Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0, py: 1 }}>
          {data.counties.map((county) => <Box component="li" key={`${county.county_id}-${county.team_id}`}
            sx={{ display: 'flex', justifyContent: 'space-between', gap: 2, py: 0.25 }}>
            <Typography variant="body2" sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>{county.name}</Typography>
            <Typography variant="body2" color={isCounted(county) ? 'text.primary' : 'text.secondary'} sx={{ textAlign: 'right' }}>
              {countyPart(county, line)}
            </Typography>
          </Box>)}
          {!data.counties.length && <Typography variant="body2" component="li" sx={{
            color: "text.secondary"
          }}>No counties listed.</Typography>}
        </Box>
      </Collapse>
    </Box>
  );
}

// ========== ITEM 3: POSITIONS FILLED ==========
// No county's report holds it, so the section types it. It stands until it is changed.
function PositionsRow({ data, busy, save }: Shared) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const body = useId();
  const shown = data.positions === null ? '' : String(data.positions);
  const value = typedPositions(text);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (value !== undefined && (await save({ positions: value }))) setOpen(false);
  };
  const label = <>
    <Typography component="span">DECs and ECs appointed</Typography>
    {data.positions_carried && <Typography {...note}>From an earlier month</Typography>}
    {data.positions === null && <Typography {...note}>Not filled in</Typography>}
  </>;
  return (
    <Box sx={{ ...columns, ...rowSx }}>
      <Typography {...number}>3</Typography>
      <Box sx={{ minWidth: 0, gridColumn: '2 / 4' }}>
        {data.actions.edit ? <Label open={open} controls={body} onToggle={() => { setText(shown); setOpen(!open); }}>{label}</Label> : label}
      </Box>
      <Value shown={shown} label="item 3" />
      {data.actions.edit && <Collapse in={open} id={body} unmountOnExit sx={{ gridColumn: '2 / -1' }}>
        <Box component="form" onSubmit={submit} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, py: 1 }}>
          <TextField size="small" label="DECs and ECs appointed" value={text} onChange={(event) => setText(event.target.value)}
            sx={{ width: 240 }} error={value === undefined} helperText={value === undefined ? 'A whole number up to 1,000.' : 'Remembered for the next months.'}
            slotProps={{
              htmlInput: { inputMode: 'numeric' }
            }} />
          <ManagementButton type="submit" variant="outlined" busy={busy} disabled={value === undefined}>Save</ManagementButton>
        </Box>
      </Collapse>}
    </Box>
  );
}

// ========== WHO REPORTED ==========
// The ECs come from the counties' reports. A DEC reports for no county, so theirs are typed.
function ReportersRows({ data, busy, save }: Shared) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const body = useId();
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (await save({ dec_callsigns: text.trim() || null })) setOpen(false);
  };
  const label = <>
    <Typography component="span">DECs and ECs reporting</Typography>
    {data.no_callsign.length > 0 && <Typography
      variant="body2"
      component="span"
      sx={{
        color: "warning.main",
        display: 'block'
      }}>
      Counted with no callsign: {nameList(data.no_callsign)}
    </Typography>}
  </>;
  return (
    <>
      <Box sx={{ ...columns, ...rowSx }}>
        <Box />
        <Box sx={{ minWidth: 0, gridColumn: '2 / 4' }}>
          {data.actions.edit ? <Label open={open} controls={body} onToggle={() => { setText(data.dec_callsigns); setOpen(!open); }}>{label}</Label> : label}
        </Box>
        <Value shown={String(data.reporters)} label="the number of DECs and ECs reporting" />
        {data.actions.edit && <Collapse in={open} id={body} unmountOnExit sx={{ gridColumn: '2 / -1' }}>
          <Box component="form" onSubmit={submit} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, py: 1 }}>
            <TextField size="small" label="DECs who reported" value={text} onChange={(event) => setText(event.target.value)}
              sx={{ flex: '1 1 200px' }} helperText="Callsigns. ECs are listed from their counties' reports." slotProps={{
              htmlInput: { maxLength: 500 }
            }} />
            <ManagementButton type="submit" variant="outlined" busy={busy}>Save</ManagementButton>
          </Box>
        </Collapse>}
      </Box>
      {data.reporter_callsigns.length > 0 && <TextRow item="" label="Callsigns reporting" value={data.reporter_callsigns.join(', ')} />}
    </>
  );
}

// ========== THE FORM, IN ARRL'S ORDER ==========
export default function SectionReportForm(shared: Shared) {
  const { data, busy, save } = shared;
  const text = (name: ReportTextKey, label: string) => <TextBlock label={label} entry={data.texts[name]} edit={data.actions.edit}
    busy={busy} maxLength={60_000} save={(value) => save({ [name]: value })} />;
  return (
    <Paper component="section" aria-label="Form 4" sx={{ p: { xs: 1.5, sm: 2.5 } }}>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Form 4</Typography>
      <TextRow item="1" label="Section" value={data.section_name} />
      <TextRow item="2" label="Month and year" value={monthLabel(data.month)} />
      <PositionsRow {...shared} />
      {netLines.map((line) => <SumRow key={line.item} line={line} data={data} />)}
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
      {eventLines(data.categories).map((line) => <SumRow key={line.item} line={line} data={data} />)}
      <ReportersRows {...shared} />
      {text('activity_details', 'Activity details')}
      {text('comments', 'Administrative and other comments')}
    </Paper>
  );
}
