import { useState } from 'react';
import { Box, Button, Chip, Collapse, Link, Stack, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import type { CoverageLocation } from '../../../services/api';
import { coverageDay, groupResults, STATUS_COLORS, STATUS_LABELS, type ResultGroup } from '../../../utils/teamCoverage';
import { locationTypeLabel } from '../../../utils/teamLocations';

// How many nets or typed-in results show before Show all.
const FIRST = 5;

// ---------- What one net or one typed-in result found ----------
function Results({ group, onEdit }: { group: ResultGroup; onEdit?: (entryId: number) => void }) {
  const { first } = group;
  const quiet = { variant: 'body2', color: 'text.secondary', sx: { overflowWrap: 'anywhere' } } as const;
  return <Box component="li" sx={{ py: 0.75 }}>
    <Typography {...quiet}>
      {coverageDay(first.tested_on)}{', '}
      {first.net_id !== null
        ? <Link component={RouterLink} to={`/nets/${first.net_id}`}>{first.net_name}</Link>
        : `entered by hand${first.source ? ` from ${first.source}` : ''}`}
      {/* Team administrators only: a result from a net is corrected on the net. */}
      {onEdit && first.entry_id !== null && <>{' '}<Link component="button" type="button" variant="body2" sx={{ verticalAlign: 'baseline' }}
        aria-label={`Edit the result with ${first.to_name}`} onClick={() => onEdit(first.entry_id as number)}>Edit</Link></>}
    </Typography>
    {group.lines.map((line) => <Typography key={line.key} sx={{ overflowWrap: 'anywhere' }}><strong>{line.label}:</strong> {line.names.join(', ')}</Typography>)}
    {group.notes.map((note) => <Typography key={note} variant="body2" sx={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}>{note}</Typography>)}
    {group.radios.length > 0 && <Typography {...quiet}>Radio: {group.radios.join('; ')}</Typography>}
  </Box>;
}

// ========== ONE LOCATION: its status, and what it reaches when opened ==========
export default function CoverageRow({ location, staff, onEdit }: { location: CoverageLocation; staff: boolean; onEdit?: (entryId: number) => void }) {
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);
  const { paths, relays, status } = location;
  const groups = groupResults(paths);
  return (
    <Box component="li" sx={{ py: 0.75 }}>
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
          {location.last_tested && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Last tested {coverageDay(location.last_tested)}</Typography>}
        </Stack>
        {paths.length > 0 && <Button size="small" sx={{ minHeight: 44, flexShrink: 0 }} aria-expanded={open} aria-label={`Results for ${location.name}`}
          endIcon={open ? <ExpandLessIcon /> : <ExpandMoreIcon />} onClick={() => setOpen(!open)}>Results</Button>}
      </Box>
      <Collapse in={open} unmountOnExit>
        <Box component="ul" sx={{ listStyle: 'none', m: 0, mt: 0.5, pl: { xs: 1, sm: 2 }, borderLeft: 2, borderColor: 'divider' }}>
          {groups.slice(0, all ? undefined : FIRST).map((group) => <Results key={group.key} group={group} onEdit={onEdit} />)}
        </Box>
        {!all && groups.length > FIRST && <Button size="small" sx={{ minHeight: 44 }} onClick={() => setAll(true)}>Show all {groups.length}</Button>}
      </Collapse>
    </Box>
  );
}
