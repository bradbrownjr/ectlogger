import { useState } from 'react';
import { Box, Button, Chip, Collapse, Link, Stack, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import type { CoverageLocation, CoveragePath } from '../../../services/api';
import { describeRadio } from '../../../utils/radioSetup';
import { coverageDay, earlierTwoWay, RESULT_LABELS, STATUS_COLORS, STATUS_LABELS } from '../../../utils/teamCoverage';
import { locationTypeLabel } from '../../../utils/teamLocations';

const FIRST = 8;

// ---------- One result: who, how, on what, when, and where it came from ----------
function PathLine({ path, onEdit }: { path: CoveragePath; onEdit?: (entryId: number) => void }) {
  const radios = path.radios.map((r) => [r.callsign, describeRadio(r)].filter(Boolean).join(': '));
  return <Box component="li" sx={{ py: 0.75 }}>
    <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>
      <strong>{path.to_name}</strong>: {RESULT_LABELS[path.result].toLowerCase()}{path.channel && `, ${path.channel}`}
    </Typography>
    <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>
      {coverageDay(path.tested_on)}{', '}
      {path.net_id !== null
        ? <Link component={RouterLink} to={`/nets/${path.net_id}`}>{path.net_name}</Link>
        : `entered by hand${path.source ? ` from ${path.source}` : ''}`}
      {earlierTwoWay(path) && `. ${earlierTwoWay(path)}`}
      {/* Team administrators only: a result from a net is corrected on the net. */}
      {onEdit && path.entry_id !== null && <>{' '}<Link component="button" type="button" variant="body2" sx={{ verticalAlign: 'baseline' }}
        aria-label={`Edit the result with ${path.to_name}`} onClick={() => onEdit(path.entry_id as number)}>Edit</Link></>}
    </Typography>
    {radios.length > 0 && <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>Radio: {radios.join('; ')}</Typography>}
    {path.note && <Typography variant="body2" sx={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}>{path.note}</Typography>}
  </Box>;
}

// ========== ONE LOCATION: its status, and what it reaches when opened ==========
export default function CoverageRow({ location, staff, onEdit }: { location: CoverageLocation; staff: boolean; onEdit?: (entryId: number) => void }) {
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);
  const { paths, relays, status } = location;
  const shown = all ? paths : paths.slice(0, FIRST);
  return <Box component="li" sx={{ py: 0.75 }}>
    <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
      <Stack spacing={0.25} sx={{ flex: '1 1 auto', minWidth: 0 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
          <Typography variant="h6" component="h2" sx={{ fontSize: '1rem', minWidth: 0, overflowWrap: 'anywhere', lineHeight: 1.3 }}>{location.name}</Typography>
          {status !== 'hub' && status !== 'repeater' && <Chip size="small" label={locationTypeLabel(location.location_type)} />}
          <Chip size="small" variant="outlined" color={STATUS_COLORS[status]} label={STATUS_LABELS[status]} />
          {/* Staff see every location, so they need to tell the ones the team staffs from the rest. */}
          {staff && location.is_supported && <Chip size="small" color="primary" variant="outlined" label="Supported" />}
        </Box>
        {relays.length > 0 && <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>Can relay: {relays.join(', ')}</Typography>}
        {location.last_tested && <Typography variant="body2" color="text.secondary">Last tested {coverageDay(location.last_tested)}</Typography>}
      </Stack>
      {paths.length > 0 && <Button size="small" sx={{ minHeight: 44, flexShrink: 0 }} aria-expanded={open} aria-label={`Results for ${location.name}`}
        endIcon={open ? <ExpandLessIcon /> : <ExpandMoreIcon />} onClick={() => setOpen(!open)}>Results</Button>}
    </Box>
    <Collapse in={open} unmountOnExit>
      <Box component="ul" sx={{ listStyle: 'none', m: 0, mt: 0.5, pl: { xs: 1, sm: 2 }, borderLeft: 2, borderColor: 'divider' }}>
        {shown.map((path) => <PathLine key={`${path.to_kind}-${path.to_location_id ?? path.to_name}-${path.channel}`} path={path} onEdit={onEdit} />)}
      </Box>
      {paths.length > shown.length && <Button size="small" sx={{ minHeight: 44 }} onClick={() => setAll(true)}>Show all {paths.length}</Button>}
    </Collapse>
  </Box>;
}
