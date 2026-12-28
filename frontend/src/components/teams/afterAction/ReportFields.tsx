import type { ReactNode } from 'react';
import { Box, Button, FormControl, FormControlLabel, FormHelperText, FormLabel, Radio, RadioGroup, Stack, TextField, Typography } from '@mui/material';
import type { AfterActionText } from '../../../services/teamIncidents';
import { OBJECTIVES, REPORT_QUESTIONS, reportDate, type ReportTextKey } from '../../../utils/afterAction';

// ========== THE AFTER-ACTION REPORT'S FIELDS, WRITING AND READING ==========
// One form and one reading view for an incident's report and an activity's. The order is the paper form's
// (utils/afterAction.ts). labels: an activity keeps its own two headings.

export type ReportDraft = Record<keyof AfterActionText, string>;
export type ReportLabels = Partial<Record<ReportTextKey, string>>;
const FIELDS: readonly (keyof AfterActionText)[] = ['written_on', 'completed_by', 'position', 'objectives', 'went_well', 'to_improve', 'not_met_reason', 'other'];

export const draftOf = (report?: Partial<AfterActionText> | null) =>
  Object.fromEntries(FIELDS.map((key) => [key, report?.[key] ?? ''])) as ReportDraft;
export const saveOf = (draft: ReportDraft) =>
  Object.fromEntries(FIELDS.map((key) => [key, draft[key].trim() || null])) as unknown as AfterActionText;

export function ReportFields({ draft, onChange, labels = {}, before, after, event }: {
  draft: ReportDraft; onChange: (draft: ReportDraft) => void; labels?: ReportLabels; before?: ReactNode; after?: ReactNode; event: string;
}) {
  const set = (key: keyof AfterActionText) => ({ value: draft[key], onChange: (e: { target: { value: string } }) => onChange({ ...draft, [key]: e.target.value }) });
  const question = (key: ReportTextKey) => <TextField key={key} multiline minRows={3} fullWidth label={labels[key] ?? REPORT_QUESTIONS.find(([name]) => name === key)![1]} {...set(key)}
    slotProps={{ htmlInput: { maxLength: 10000 } }} />;
  return <>
    {before}
    <Typography variant="body2" sx={{ color: 'text.secondary' }}>Event name: {event}</Typography>
    <TextField type="date" label="Date" {...set('written_on')} sx={{ maxWidth: { sm: 220 } }} slotProps={{ inputLabel: { shrink: true } }} />
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'repeat(2, minmax(0, 1fr))' } }}>
      <TextField label="Completed by" {...set('completed_by')} helperText="Name and callsign" slotProps={{ htmlInput: { maxLength: 200 } }} />
      <TextField label="Position" {...set('position')} slotProps={{ htmlInput: { maxLength: 200 } }} />
    </Box>
    <FormControl>
      <FormLabel>Objectives</FormLabel>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
        <RadioGroup row aria-label="Objectives" {...set('objectives')}>
          {Object.entries(OBJECTIVES).map(([value, label]) => <FormControlLabel key={value} value={value} label={label} control={<Radio />} sx={{ minHeight: 44 }} />)}
        </RadioGroup>
        {draft.objectives && <Button size="small" sx={{ minHeight: 44 }} onClick={() => onChange({ ...draft, objectives: '' })}>Clear</Button>}
      </Box>
      <FormHelperText sx={{ mx: 0 }}>For an activation with no set objectives, did you meet your mission or SOP requirements?</FormHelperText>
    </FormControl>
    {REPORT_QUESTIONS.map(([key]) => question(key))}
    {after}
  </>;
}

const Answer = ({ label, children }: { label: string; children: ReactNode }) => <Box>
  <Typography component="h3" variant="subtitle1" sx={{ fontWeight: 'bold' }}>{label}</Typography>
  <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{children}</Typography>
</Box>;

/** What was filled in, and nothing for what wasn't. */
export function ReportText({ report, labels = {}, after = [] }: { report: Partial<AfterActionText>; labels?: ReportLabels; after?: readonly (readonly [string, string])[] }) {
  const by = [reportDate(report.written_on), [report.completed_by, report.position].filter(Boolean).join(', ')].filter(Boolean).join(' · ');
  return <Stack spacing={1.5}>
    {by && <Typography variant="body2" sx={{ color: 'text.secondary' }}>{by}</Typography>}
    {report.objectives && <Typography><strong>Objectives:</strong> {OBJECTIVES[report.objectives]}</Typography>}
    {REPORT_QUESTIONS.filter(([key]) => report[key]?.trim()).map(([key, label]) => <Answer key={key} label={labels[key] ?? label}>{report[key]}</Answer>)}
    {after.map(([label, text]) => <Answer key={label} label={label}>{text}</Answer>)}
  </Stack>;
}
