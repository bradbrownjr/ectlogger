import { useState } from 'react';
import { Box, Button, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { sectionReportApi, type SectionCounty, type SectionReportData } from '../../../services/sectionReport';
import type { ReportValueKey } from '../../../services/teamReport';
import { isHours, monthLabel } from '../../../utils/monthlyReport';
import { eventLines, netLines, readValues, typedValues } from '../../../utils/sectionReport';

// ========== WHAT A COUNTY REPORTED ON ARRL'S SITE OR ON PAPER ==========
export default function CountyFiguresDialog({ sectionId, data, county, onClose, onSaved }: {
  sectionId: number;
  data: SectionReportData;
  county: SectionCounty;
  onClose: () => void;
  /** With no report: somebody else changed it, so read it again. */
  onSaved: (report?: SectionReportData) => void;
}) {
  const [typed, setTyped] = useState(() => typedValues(county));
  const [reporter, setReporter] = useState(county.reporter);
  const [details, setDetails] = useState(county.activity_details);
  const [comments, setComments] = useState(county.comments);
  const { busy, error, run } = useManagementMutation();
  const report = sectionReportApi(sectionId, data.month);
  const entered = county.status === 'entered' && county.county_id !== null;
  const { values, wrong } = readValues(typed);

  const save = () => void run('save', 'Could not save the figures.', async () => {
    const { data: saved } = await report.enter({
      // A linked team that isn't on the section's list is put there by its first entry.
      county_id: county.county_id, team_id: county.county_id === null ? county.team_id : null,
      version: county.entry_version, values, reporter, activity_details: details, comments,
    });
    onSaved(saved);
    onClose();
  });
  const remove = () => void run('remove', 'Could not remove the figures.', async () => {
    onSaved((await report.remove(county.county_id as number, county.entry_version)).data);
    onClose();
  });
  const figure = (key: ReportValueKey, label: string) => <TextField key={key} size="small" label={label} value={typed[key] ?? ''} fullWidth
    error={wrong.includes(key)} helperText={wrong.includes(key) ? (isHours(key) ? 'A number of hours.' : 'A whole number.') : undefined}
    onChange={(event) => setTyped({ ...typed, [key]: event.target.value })}
    slotProps={{
      htmlInput: { inputMode: isHours(key) ? 'decimal' : 'numeric' }
    }} />;

  return (
    <MemberDialog title={`${county.name}, ${monthLabel(data.month)}`} action="Save" maxWidth="sm" busy={Boolean(busy)} error={error}
      disabled={wrong.length > 0 || Object.keys(values).length === 0} onReload={() => { onSaved(); onClose(); }} onClose={onClose} onSubmit={save}>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Copy the county&apos;s Form 2. Leave a box empty when the county gave no figure, and type 0 only when it reported 0.
        {county.team_id !== null && ' If its team submits this month here, that report is used instead.'}
      </Typography>
      <TextField size="small" label="Reported by" value={reporter} fullWidth helperText="Name and callsign. The callsign goes on Form 4."
        onChange={(event) => setReporter(event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 2 }}>
        {netLines.map(({ item, label, keys }) => figure(keys[0], `${item}. ${label}`))}
      </Box>
      {/* Items 8 to 15: the number of events beside their person-hours. */}
      <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(0, 3fr) minmax(0, 2fr)', gap: 2 }}>
        {eventLines(data.categories).flatMap(({ item, label, keys }) => [figure(keys[0], `${item}. ${label}`), figure(keys[1], `${item}. Hours`)])}
      </Box>
      <TextField label="Activity details" value={details} multiline minRows={2} maxRows={10} fullWidth onChange={(event) => setDetails(event.target.value)} slotProps={{
        htmlInput: { maxLength: 8000 }
      }} />
      <TextField label="Administrative and other comments" value={comments} multiline minRows={2} maxRows={10} fullWidth onChange={(event) => setComments(event.target.value)} slotProps={{
        htmlInput: { maxLength: 8000 }
      }} />
      {entered && <Button color="error" sx={{ minHeight: 44, alignSelf: 'flex-start' }} disabled={Boolean(busy)} onClick={remove}>Remove these figures</Button>}
    </MemberDialog>
  );
}
