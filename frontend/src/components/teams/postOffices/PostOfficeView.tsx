import { Box } from '@mui/material';
import type { PostOffice } from '../../../services/teamPostOffices';
import { postOfficeLine } from '../../../utils/postOffices';

// ========== ORDER TO TRY THE NODES ==========
// Spans also fit inside the county sheet's definition-list values.
export default function PostOfficeView({ nodes, empty = 'Not stated' }: { nodes: PostOffice[]; empty?: string }) {
  if (!nodes.length) return <Box component="span" sx={{ color: 'text.secondary' }}>{empty}</Box>;
  return <Box component="span" role="list" sx={{ display: 'block', overflowWrap: 'anywhere' }}>
    {nodes.map((node, index) => <Box key={`${node.callsign}:${node.kind}`} component="span" role="listitem"
      data-pdf-avoid-break sx={{ display: 'block', mb: index === nodes.length - 1 ? 0 : 0.5 }}>
      {index + 1}. {postOfficeLine(node)}
    </Box>)}
  </Box>;
}
