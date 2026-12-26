import { Box, Card, CardActions, CardContent, Chip, Stack, Typography } from '@mui/material';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import UnarchiveOutlinedIcon from '@mui/icons-material/UnarchiveOutlined';
import CardActionButton from '../../CardActionButton';
import Sensitive from '../../shared/Sensitive';
import TitleLink from '../../shared/TitleLink';
import SiteRadioLines from '../SiteRadioLines';
import type { TeamLocation } from '../../../services/api';
import { locationTypeLabel, radioFacts } from '../../../utils/teamLocations';

interface Handlers {
  /** Team administrators: change, archive and restore. */
  manage: boolean;
  onEdit: (location: TeamLocation) => void;
  onArchive: (location: TeamLocation) => void;
  onRestore: (location: TeamLocation) => void;
}

// ========== WHAT A LOCATION SHOWS ==========
// Name and chips, what works by radio from there, then what the server sent only to team staff: the address,
// coordinates, note and extra columns. Shared by the list rows and the cards.
function LocationFacts({ location, staff, onOpen }: { location: TeamLocation; staff: boolean; onOpen?: () => void }) {
  const details = [...radioFacts(location), ...Object.entries(location.details ?? {})];
  return (
    <>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
        <Typography variant="h6" component="h2" sx={{ fontSize: '1rem', minWidth: 0, overflowWrap: 'anywhere', lineHeight: 1.3 }}>
          <TitleLink onClick={onOpen}>{location.name}</TitleLink>
        </Typography>
        <Chip size="small" label={locationTypeLabel(location.location_type)} />
        {/* Staff see every location, so they need to tell the ones the team staffs from the rest. */}
        {staff && location.is_supported && <Chip size="small" color="primary" variant="outlined" label="Supported" />}
        {location.archived && <Chip size="small" variant="outlined" label="Archived" />}
      </Box>
      {/* Everybody who sees the location: they may be sent there. Nothing shows when nothing is stated. */}
      {location.radio_capabilities.length > 0 && <Box sx={{ typography: 'body2' }}><SiteRadioLines lines={location.radio_capabilities} /></Box>}
      {location.shares_station && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Takes part in SHARES</Typography>}
      {/* Staff only: the server sends these to team staff alone. */}
      {location.address && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          overflowWrap: 'anywhere'
        }}><Sensitive kind="address" value={location.address} /></Typography>}
      {location.coordinates && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          overflowWrap: 'anywhere'
        }}>{location.coordinates}</Typography>}
      {location.notes && <Typography variant="body2" sx={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}>{location.notes}</Typography>}
      {details.length > 0 && <Stack component="dl" spacing={0} sx={{ m: 0 }}>
        {details.map(([label, value]) => <Box key={label} sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', minWidth: 0 }}>
          <Typography component="dt" variant="body2" sx={{
            color: "text.secondary"
          }}>{label}:</Typography>
          <Typography component="dd" variant="body2" sx={{ m: 0, overflowWrap: 'anywhere' }}>{value}</Typography>
        </Box>)}
      </Stack>}
    </>
  );
}

// The name opens the location for whoever has its Edit button.
const openFor = (manage: boolean, location: TeamLocation, onEdit: (location: TeamLocation) => void) =>
  (manage && !location.archived ? () => onEdit(location) : undefined);

// ========== LOCATION LIST ROW (striped list; the page puts stripedRows on the list) ==========
export function LocationListRow({ location, staff, manage, onEdit, onArchive, onRestore }: Handlers & { location: TeamLocation; staff: boolean }) {
  return <Box component="li" sx={{ display: 'flex', flexDirection: { xs: 'column', sm: 'row' }, alignItems: 'flex-start', gap: { xs: 0, sm: 1 }, opacity: location.archived ? 0.75 : 1, py: 0.75 }}>
    <Stack spacing={0.25} sx={{ flex: '1 1 auto', minWidth: 0 }}><LocationFacts location={location} staff={staff} onOpen={openFor(manage, location, onEdit)} /></Stack>
    {/* Team administrators only. */}
    {manage && <Box sx={{ display: 'flex', flexWrap: 'wrap', flexShrink: 0, ml: { xs: -1, sm: 'auto' } }}>
      {location.archived
        ? <CardActionButton icon={<UnarchiveOutlinedIcon />} label="Restore" tooltip={`Restore ${location.name}`} color="primary" onClick={() => onRestore(location)} />
        : <>
          <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${location.name}`} onClick={() => onEdit(location)} />
          <CardActionButton icon={<ArchiveOutlinedIcon />} label="Archive" tooltip={`Archive ${location.name}`} color="error" onClick={() => onArchive(location)} />
        </>}
    </Box>}
  </Box>;
}

// ========== LOCATION CARD (DESIGN.md "Card Grids" and "Card Action Buttons") ==========
export function LocationCard({ location, staff, manage, onEdit, onArchive, onRestore }: Handlers & { location: TeamLocation; staff: boolean }) {
  return <Card variant="outlined" sx={{ display: 'flex', flexDirection: 'column', width: '100%', opacity: location.archived ? 0.75 : 1 }}>
    <CardContent sx={{ flex: '1 1 auto', pb: manage ? 1 : 2 }}><Stack spacing={0.5}><LocationFacts location={location} staff={staff} onOpen={openFor(manage, location, onEdit)} /></Stack></CardContent>
    {/* Team administrators only, ordered neutral, destructive, then the main action. */}
    {manage && <CardActions disableSpacing sx={{ flexWrap: 'wrap', gap: 0.5, pt: 0 }}>
      {location.archived
        ? <CardActionButton icon={<UnarchiveOutlinedIcon />} label="Restore" tooltip="Restore the location" color="primary" onClick={() => onRestore(location)} />
        : <>
          <CardActionButton icon={<ArchiveOutlinedIcon />} label="Archive" tooltip="Archive the location" color="error" onClick={() => onArchive(location)} />
          <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip="Edit the location" color="primary" onClick={() => onEdit(location)} />
        </>}
    </CardActions>}
  </Card>;
}
