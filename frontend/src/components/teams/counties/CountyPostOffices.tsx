import { Box, Paper, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography } from '@mui/material';
import type { SectionCountyRow } from '../../../services/api';
import { NOT_SHARED, NOT_STATED } from '../../../utils/countySheets';
import { frozenCellTint, frozenTableProps, frozenTableSx } from '../../../utils/frozenTable';
import { countyPostOffices, countyStations, sharedPostOffices } from '../../../utils/postOffices';
import PostOfficeView from '../postOffices/PostOfficeView';
import TeamStationView from '../postOffices/TeamStationView';

// ========== POST OFFICES BY COUNTY ==========
// Only the county's own shared list counts. Leaders' own lists stay on the sheet.
export default function CountyPostOffices({ rows }: { rows: SectionCountyRow[] }) {
  const counties = rows.map((row) => ({ row, nodes: countyPostOffices(row), stations: countyStations(row) }));
  if (!counties.some(({ nodes, stations }) => nodes.length || stations.length)) return null;
  const shared = sharedPostOffices(counties);
  return <Paper component="section" aria-labelledby="county-post-offices" sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
    <Typography id="county-post-offices" variant="h6" component="h2" sx={{ mb: 1 }}>Post offices by county</Typography>
    <TableContainer {...frozenTableProps} sx={(theme) => ({ ...frozenTableSx(theme), maxWidth: '100%' })}
      tabIndex={0} role="region" aria-labelledby="county-post-offices">
      <Table size="small" aria-labelledby="county-post-offices" sx={{
        tableLayout: 'fixed', '& th, & td': { overflowWrap: 'anywhere', verticalAlign: 'top', px: { xs: 0.5, sm: 2 } },
      }}>
        <TableHead><TableRow>
          <TableCell sx={{ width: { xs: '30%', sm: '23%' } }}>County</TableCell>
          <TableCell sx={{ width: { xs: '41.5%', sm: '45%' } }}>Stations and post offices</TableCell>
          <TableCell>Shared with</TableCell>
        </TableRow></TableHead>
        <TableBody>{counties.map((county, index) => {
          const { row, nodes, stations } = county;
          const callsigns = [...new Set(nodes.map(({ callsign }) => callsign.toUpperCase()))];
          const overlaps = callsigns.flatMap((call) => {
            const others = shared.get(call)?.filter((other) => other !== county);
            return others?.length ? [`${call}: ${others.map(({ row: other }) => other.name).join(', ')}`] : [];
          });
          return <TableRow key={row.id === null ? `team-${row.team_id}` : `county-${row.id}`}
            sx={{ backgroundColor: index % 2 ? 'action.hover' : undefined }}>
            <TableCell sx={(theme) => frozenCellTint(index % 2 ? theme.palette.action.hover : null)}>{row.name}</TableCell>
            <TableCell>
              {/* Whose mail to look for, then where to leave it. */}
              {stations.length > 0 && <Box sx={{ mb: 1.5, pb: 1.5, borderBottom: 1, borderColor: 'divider' }}><TeamStationView stations={stations} /></Box>}
              <PostOfficeView nodes={nodes} empty={row.source === 'not_shared' ? NOT_SHARED : NOT_STATED} />
            </TableCell>
            <TableCell sx={{ whiteSpace: 'pre-line' }}>{overlaps.join('\n')}</TableCell>
          </TableRow>;
        })}</TableBody>
      </Table>
    </TableContainer>
  </Paper>;
}
