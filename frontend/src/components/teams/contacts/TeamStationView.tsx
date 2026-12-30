import { Box } from '@mui/material';
import type { TeamOwnStation, TeamStationDesk } from '../../../services/teamContacts';
import { callsignBeside } from '../../../utils/teamContacts';
import ReachLines from './ReachLines';

function Lines({ place, use, email, person, printing }: { place: TeamStationDesk; use?: string; email?: string; person: string; printing: boolean }) {
  const beside = [place.name && callsignBeside(place), use].filter(Boolean).join(' · ');
  return <>
    <span><strong>{place.name || place.callsign}</strong>{beside && ` · ${beside}`}</span>
    <ReachLines emails={email ? [email] : []} phones={[['Phone', place.phone]]} winlink={place.winlink_address} packet={place.packet_address}
      extensions={place.extensions} person={person} printing={printing} />
  </>;
}

// ========== THE TEAM'S OWN STATIONS ==========
// Spans, like PostOfficeView, so it also fits the county sheet and the binder.
export default function TeamStationView({ stations, printing = false }: { stations: TeamOwnStation[]; printing?: boolean }) {
  return <Box component="span" role="list" sx={{ display: 'block', overflowWrap: 'anywhere' }}>
    {stations.map((station, index) => {
      const called = station.name || station.callsign;
      return <Box key={called} component="span" role="listitem" data-pdf-avoid-break
        sx={{ display: 'block', mb: index === stations.length - 1 ? 0 : 1.5, '& > span': { display: 'block' } }}>
        <Lines place={station} use={station.use} email={station.email} person={called} printing={printing} />
        {/* ---------- Its desks ---------- */}
        {station.desks.map((desk) => <Box key={desk.name} component="span" sx={{ mt: 0.75, ml: 0.5, pl: 1.5, borderLeft: 2, borderColor: 'divider', '& > span': { display: 'block' } }}>
          <Lines place={desk} person={`${called}, ${desk.name}`} printing={printing} />
        </Box>)}
      </Box>;
    })}
  </Box>;
}
