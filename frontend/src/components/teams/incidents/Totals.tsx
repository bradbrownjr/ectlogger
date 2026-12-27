import { Alert, Box, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography } from '@mui/material';
import type { CountyNet, Participation, ParticipationLine } from '../../../services/teamIncidents';
import TitleLink from '../../shared/TitleLink';
import { KIND_LABELS } from '../../../utils/sectionNet';
import { frozenTableProps, frozenTableSx } from '../../../utils/frozenTable';
import { teamTime } from '../../../utils/tagBoard';

// ========== CHECK-INS BY COUNTY ==========
// For an incident, and for the section's Net check-ins page.

function Figure({ label, value }: { label: string; value: string | number }) {
  return <Box sx={{ minWidth: 0 }}>
    <Typography variant="h5" component="div">{value}</Typography>
    <Typography variant="body2" sx={{ color: 'text.secondary' }}>{label}</Typography>
  </Box>;
}

const kindsText = (line: ParticipationLine) => (['agency', 'member', 'iss', 'general'] as const)
  .filter((kind) => line.kinds[kind] > 0).map((kind) => `${KIND_LABELS[kind]} ${line.kinds[kind]}`).join(', ');
const detail = (line: ParticipationLine) => [kindsText(line), line.remote > 0 && `Remote ${line.remote}`].filter(Boolean).join(', ');

export function TotalsTable({ data }: { data: Participation }) {
  const missing = data.lines.filter((line) => line.listed && !line.check_ins);
  const heard = data.lines.filter((line) => line.check_ins > 0);
  return <Stack spacing={2}>
    <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))' }}>
      <Figure label="Check-ins" value={data.check_ins} />
      <Figure label="Different stations" value={data.stations} />
      <Figure label="Counties heard" value={`${data.counties_heard} of ${data.counties}`} />
      <Figure label="Rechecks" value={data.rechecks} />
    </Box>
    <Typography variant="body2" sx={{ color: 'text.secondary' }}>A station counts once on each net. Its rechecks on that net are counted apart.</Typography>
    {/* Desktop table */}
    {heard.length > 0 && <TableContainer component={Paper} variant="outlined" {...frozenTableProps} sx={(theme) => ({ ...frozenTableSx(theme), display: { xs: 'none', md: 'block' } })}>
      <Table size="small" aria-label="Check-ins by county">
        <TableHead><TableRow><TableCell>For</TableCell><TableCell align="right">Check-ins</TableCell><TableCell align="right">Nets</TableCell><TableCell>As</TableCell><TableCell>Stations</TableCell></TableRow></TableHead>
        <TableBody>{heard.map((line) => <TableRow key={`${line.county_id}-${line.name}`}>
          <TableCell scope="row" role="rowheader" sx={{ minWidth: 170, overflowWrap: 'anywhere' }}>{line.name}</TableCell>
          <TableCell align="right">{line.check_ins}</TableCell><TableCell align="right">{line.nets} of {data.nets.length}</TableCell>
          <TableCell>{detail(line)}</TableCell><TableCell sx={{ overflowWrap: 'anywhere' }}>{line.stations.join(', ')}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </TableContainer>}
    {/* Phone list */}
    <Stack spacing={1.5} sx={{ display: { xs: 'flex', md: 'none' } }}>{heard.map((line) => <Box key={`${line.county_id}-${line.name}`} sx={{ overflowWrap: 'anywhere' }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 1 }}><Typography sx={{ fontWeight: 600 }}>{line.name}</Typography><Typography>{line.check_ins}</Typography></Box>
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>{line.nets} of {data.nets.length} nets · {detail(line)}</Typography>
      <Typography variant="body2">{line.stations.join(', ')}</Typography>
    </Box>)}</Stack>
    {missing.length > 0 && data.nets.length > 0 && <Alert severity="info" icon={false}><strong>No check-ins:</strong> {missing.map((line) => line.name).join(', ')}</Alert>}
  </Stack>;
}

/** One county's own check-ins, net by net. */
export function CountyNets({ nets, zone }: { nets: CountyNet[]; zone: string }) {
  return <Stack spacing={1.5}>{nets.map((net) => <Box key={net.id} sx={{ overflowWrap: 'anywhere' }}>
    <TitleLink to={`/nets/${net.id}`}>{net.name}</TitleLink>
    <Typography variant="body2" sx={{ color: 'text.secondary' }}>{teamTime(net.started_at, zone)}</Typography>
    <Typography variant="body2">{net.check_ins.length ? net.check_ins.map((row) => [row.callsign, row.kind && row.kind !== 'agency' && KIND_LABELS[row.kind].toLowerCase(), row.remote && 'remote']
      .filter(Boolean).join(', ')).join('; ') : 'No check-ins for your county'}</Typography>
  </Box>)}</Stack>;
}
