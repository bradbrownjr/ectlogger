import { useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from '@mui/material';
import { antennaApi, purposes, type Comparison, type Reading, type Sweep } from '../../../services/teamSweeps';
import { results } from '../../../services/teamMaintenance';
import { libraryDate } from '../../../utils/teamLibrary';
import { saveBlob } from '../../../utils/teamExport';
import { getErrorMessage } from '../../../utils/apiErrors';
import { Upload } from './SweepForm';

export const heading = (s: Sweep) =>
  [libraryDate(s.tested_on), purposes[s.purpose], 'Version ' + s.version, '#' + s.id].join(' · ');

function context(s: Sweep) {
  return {
    'Date tested': libraryDate(s.tested_on),
    Setup: 'Version ' + s.version,
    Purpose: purposes[s.purpose],
    Operator: s.operator_label,
    Result: results[s.result],
    Review: s.review === 'reviewed' ? 'Reviewed' : 'Reported',
    'Outcome note': s.outcome_note,
    Instrument: s.instrument,
    Calibration: s.calibration,
    'Measurement point': s.measurement_point,
    'Range (MHz)': s.start_mhz + ' to ' + s.end_mhz,
    'Spacing (kHz)': s.sample_spacing_khz,
    'Position and height': s.antenna_position_height,
    'Feed line': s.feed_line_arrangement,
    Matching: s.tuner_state,
    'Weather and surroundings': s.weather_surroundings,
    'Limit from': s.limit_from || s.limit_library_title,
    Summary: s.summary,
    'Past record': s.source,
    'Maintenance record': s.record_id ? '#' + s.record_id : null,
  };
}
function Value({ reading }: { reading: Reading | null }) {
  if (!reading) return <>No reading</>;
  return (
    <Typography variant="body2" color={reading.above_limit ? 'warning.main' : undefined}>
      {reading.swr}
      {reading.upper_limit != null && ' (limit ' + reading.upper_limit + ')'}
      {reading.above_limit && ' · Above limit'}
    </Typography>
  );
}

// ========== SINGLE SWEEP AND SIDE-BY-SIDE EVIDENCE ==========
export default function Evidence({
  team,
  id,
  row,
  comparison,
  options,
  choose,
  close,
  saved,
}: {
  team: number;
  id: number;
  row: Sweep;
  comparison?: Comparison;
  options: Sweep[];
  choose: (partner: number) => void;
  close: () => void;
  saved: () => void;
}) {
  const [error, setError] = useState('');
  const left = context(row);
  const right = comparison && context(comparison.right);
  const readings =
    comparison?.readings ?? row.readings.map((r) => ({ frequency_mhz: r.frequency_mhz, left: r, right: null }));
  return (
    <Dialog open fullWidth maxWidth="sm" onClose={close}>
      <DialogTitle>{comparison ? 'Compare sweeps' : 'Sweep details'}</DialogTitle>
      <DialogContent dividers sx={{ px: { xs: 1.5, sm: 3 }, overflowWrap: 'anywhere' }}>
        <Stack spacing={2}>
          {comparison && (
            <TextField
              select
              label="Compare with"
              value={comparison.right.id}
              onChange={(e) => choose(Number(e.target.value))}
              sx={{ mt: 1 }}
            >
              {options
                .filter((s) => s.actions.compare && s.id !== row.id)
                .map((s) => (
                  <MenuItem key={s.id} value={s.id} sx={{ whiteSpace: 'normal' }}>
                    {heading(s)}
                  </MenuItem>
                ))}
            </TextField>
          )}
          <Box
            component="dl"
            sx={{
              display: 'grid',
              gridTemplateColumns: right ? 'minmax(0,1fr) minmax(0,1fr)' : '1fr',
              columnGap: 2,
              margin: 0,
            }}
          >
            {(Object.keys(left) as (keyof typeof left)[]).map(
              (key) =>
                (left[key] || right?.[key]) && (
                  <Box key={key} sx={{ display: 'contents' }}>
                    <Typography
                      component="dt"
                      variant="body2"
                      sx={{
                        color: "text.secondary",
                        gridColumn: '1/-1',
                        mt: 0.5
                      }}>
                      {key}
                    </Typography>
                    <Typography component="dd" variant="body2">
                      {left[key] || 'None'}
                    </Typography>
                    {right && (
                      <Typography component="dd" variant="body2">
                        {right[key] || 'None'}
                      </Typography>
                    )}
                  </Box>
                ),
            )}
          </Box>
          {/* ---------- Keep the warning beside the readings even on a small screen. ---------- */}
          {!!comparison?.differences.length && (
            <Alert severity="warning">
              {comparison.differences.map((d) => (
                <div key={d}>{d}</div>
              ))}
            </Alert>
          )}
          {readings.length ? (
            <Table size="small" sx={{ tableLayout: 'fixed', '& th,& td': { px: 0.5 } }}>
              <TableHead>
                <TableRow>
                  <TableCell>MHz</TableCell>
                  <TableCell>{comparison ? 'SWR #' + row.id : 'SWR'}</TableCell>
                  {comparison && <TableCell>SWR #{comparison.right.id}</TableCell>}
                </TableRow>
              </TableHead>
              <TableBody>
                {readings.map((r) => (
                  <TableRow key={r.frequency_mhz}>
                    <TableCell>{r.frequency_mhz}</TableCell>
                    <TableCell>
                      <Value reading={r.left} />
                    </TableCell>
                    {comparison && (
                      <TableCell>
                        <Value reading={r.right} />
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <Typography>No readings recorded.</Typography>
          )}
          {error && <Alert severity="error">{error}</Alert>}
          {!comparison &&
            row.actions.download &&
            row.attachments.map((file) => (
              <Button
                key={file.id}
                onClick={async () => {
                  try {
                    saveBlob((await antennaApi(team).download(id, row.id, file.id)).data, file.file_name);
                  } catch (err) {
                    setError(getErrorMessage(err, 'Could not download the file.'));
                  }
                }}
              >
                {file.file_name}
              </Button>
            ))}
          {!comparison && row.actions.upload && <Upload team={team} id={id} row={row} done={saved} />}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={close}>Close</Button>
      </DialogActions>
    </Dialog>
  );
}
