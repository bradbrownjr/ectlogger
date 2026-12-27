import { Alert, Box, Stack, Typography } from '@mui/material';
import type { TeamImportDetail, TeamUnitResponse } from '../../../services/api';
import { setMeaning, unitChoices, unmappedValueRows, type MeaningChoices } from '../../../utils/teamImports';
import { SensitiveText } from '../../shared/Sensitive';
import MeaningSelect from './MeaningSelect';

const rowSx = {
  display: 'grid', gridTemplateColumns: { xs: '1fr', md: 'minmax(0, 1fr) 90px minmax(0, 1.4fr)' },
  gap: { xs: 0.5, md: 2 }, alignItems: 'start', p: 1.5, border: 1, borderColor: 'divider', borderRadius: 1,
  '&:nth-of-type(even)': { bgcolor: 'action.hover' },
} as const;

// ========== STEP 2: VALUES ==========
// For each column whose values need a meaning (a status, a yes or no, a choice, a unit), the different
// values in the file with how many rows hold each, and a choice of what each means. The values are
// restricted data: they are drawn on this page from the draft and kept in its state only.
export default function ValuesStep({ detail, choices, units, disabled, onChoices }: {
  detail: TeamImportDetail;
  choices: MeaningChoices;
  units: readonly TeamUnitResponse[];
  disabled: boolean;
  onChoices: (choices: MeaningChoices) => void;
}) {
  const unitOptions = unitChoices(units);
  const unmapped = unmappedValueRows(detail.value_needs, choices);
  const targetFor = (key: string) => detail.targets.find((target) => target.key === key);

  return (
    <Stack spacing={3}>
      <Typography sx={{
        color: "text.secondary"
      }}>
        Say what each value in your file means. A blank cell is unknown and changes nothing on a record.
      </Typography>
      {/* The count stays on screen while the choices change. */}
      <Box aria-live="polite">
        {unmapped > 0
          ? <Alert severity="warning">{unmapped} {unmapped === 1 ? 'row has' : 'rows have'} a value with no meaning chosen. Those rows will be errors until you choose.</Alert>
          : detail.value_needs.some((need) => need.values.length) && <Alert severity="success">Every value has a meaning.</Alert>}
      </Box>
      {detail.value_needs.every((need) => need.values.length === 0) &&
        <Typography>No column needs its values explained. Go on to Review.</Typography>}

      {detail.value_needs.filter((need) => need.values.length > 0).map((need) => {
        const target = targetFor(need.target);
        if (!target) return null;
        return (
          <Box key={need.target} component="section" aria-label={`Values in ${need.column}`}>
            <Typography variant="h6" component="h3" sx={{ overflowWrap: 'anywhere' }}>{need.column}</Typography>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mb: 1
              }}>Holds: {target.label}</Typography>
            <Stack spacing={1} component="ul" sx={{ listStyle: 'none', p: 0, m: 0 }}>
              <Box component="li" aria-hidden sx={{ display: { xs: 'none', md: 'grid' }, gridTemplateColumns: rowSx.gridTemplateColumns, gap: 2, px: 1.5 }}>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>Value in your file</Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>Rows</Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>Means</Typography>
              </Box>
              {need.values.map((entry) => <Box component="li" key={entry.value} sx={rowSx}>
                <Typography sx={{ overflowWrap: 'anywhere' }}><SensitiveText text={entry.value} /></Typography>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>{entry.rows} {entry.rows === 1 ? 'row' : 'rows'}</Typography>
                <MeaningSelect target={target} value={choices[need.target]?.[entry.value]} units={unitOptions} label={entry.value} disabled={disabled}
                  onChange={(meaning) => onChoices(setMeaning(choices, need.target, entry.value, meaning))} />
              </Box>)}
            </Stack>
            {need.more && <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mt: 1
              }}>
              Only the first 200 different values are listed. Rows with any other value will be errors.
            </Typography>}
          </Box>
        );
      })}
    </Stack>
  );
}
