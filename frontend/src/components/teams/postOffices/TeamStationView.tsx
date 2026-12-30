import { Fragment } from 'react';
import { Box } from '@mui/material';
import Sensitive from '../../shared/Sensitive';
import type { TeamOwnStation } from '../../../services/teamPostOffices';

// ========== THE TEAM'S OWN STATIONS ==========
// Spans, like PostOfficeView, so it also fits the county sheet and the binder.
// printing shows the Winlink address that Public mode hides on screen.
export default function TeamStationView({ stations, printing = false }: { stations: TeamOwnStation[]; printing?: boolean }) {
  return <Box component="span" role="list" sx={{ display: 'block', overflowWrap: 'anywhere' }}>
    {stations.map((station, index) => <Box key={station.callsign} component="span" role="listitem" data-pdf-avoid-break
      sx={{ display: 'block', mb: index === stations.length - 1 ? 0 : 1.5, '& > span': { display: 'block' } }}>
      <span><strong>{station.callsign}</strong>{station.use && ` · ${station.use}`}</span>
      {station.winlink_address && <span>{printing ? `Winlink: ${station.winlink_address}` : <>Winlink: <Sensitive kind="email" value={station.winlink_address} /></>}</span>}
      {/* Too long for a phone's column, so it may break after a dot. */}
      {station.packet_address && <span>Packet: {station.packet_address.split(/(?<=\.)/).map((part, i) => <Fragment key={i}>{i > 0 && <wbr />}{part}</Fragment>)}</span>}
    </Box>)}
  </Box>;
}
