import { useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Box, Chip, Link, Paper, Stack, Typography } from '@mui/material';
import { ManagementButton, managementRow, stripedRows } from '../manage/ManagementControls';
import CountyFiguresDialog from './CountyFiguresDialog';
import type { SectionCounty, SectionReportData } from '../../../services/sectionReport';
import { formatShortDateTime } from '../../../utils/dateUtils';
import { isCounted, STATUS_LABELS } from '../../../utils/sectionReport';

// ========== EACH COUNTY'S REPORT FOR THE MONTH ==========
export default function SectionReportCounties({ sectionId, data, onSaved }: {
  sectionId: number;
  data: SectionReportData;
  onSaved: (report?: SectionReportData) => void;
}) {
  const [editing, setEditing] = useState<SectionCounty>();
  const counted = data.counties.filter(isCounted).length;
  return (
    <Paper component="section" aria-label="Counties" sx={{ p: { xs: 1.5, sm: 2.5 } }}>
      <Box sx={{ ...managementRow, mb: 1 }}>
        <Typography variant="h6" component="h2">Counties</Typography>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{counted} of {data.counties.length - data.vacant.length} in the figures</Typography>
      </Box>
      {!data.counties.length && <Typography sx={{
        color: "text.secondary"
      }}>
        No counties listed. Add them on <Link component={RouterLink} to={`/teams/${sectionId}/counties`}>Counties</Link>.
      </Typography>}
      <Stack component="ul" spacing={0.5} sx={stripedRows}>
        {data.counties.map((county) => <Box component="li" key={`${county.county_id}-${county.team_id}`} sx={managementRow}>
          <Box sx={{ minWidth: 0, flex: '1 1 150px' }}>
            <Typography>{county.name}</Typography>
            {isCounted(county) && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {[county.reporter, county.at && formatShortDateTime(county.at, false)].filter(Boolean).join(', ')}
            </Typography>}
          </Box>
          <Chip size="small" label={STATUS_LABELS[county.status]} variant={isCounted(county) ? 'filled' : 'outlined'}
            color={isCounted(county) ? 'success' : county.status === 'vacant' ? 'default' : 'warning'} />
          {/* A team's own submitted report is never typed over here. */}
          {data.actions.edit && county.status !== 'reported' && <ManagementButton size="small" onClick={() => setEditing(county)}
            aria-label={`${county.status === 'entered' ? 'Edit' : 'Enter'} figures for ${county.name}`}>
            {county.status === 'entered' ? 'Edit' : 'Enter'}
          </ManagementButton>}
        </Box>)}
      </Stack>
      {editing && <CountyFiguresDialog sectionId={sectionId} data={data} county={editing} onClose={() => setEditing(undefined)} onSaved={onSaved} />}
    </Paper>
  );
}
