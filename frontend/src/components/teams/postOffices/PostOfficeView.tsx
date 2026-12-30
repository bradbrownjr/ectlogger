import { Box } from '@mui/material';
import type { PostOffice } from '../../../services/teamPostOffices';
import { POST_OFFICE_KINDS, postOfficeDetails, postOfficeStatus } from '../../../utils/postOffices';

// ========== ORDER TO TRY THE NODES ==========
// Spans also fit inside the county sheet's definition-list values. The words, not a color,
// say a node is unconfirmed: this prints in black and white.
export default function PostOfficeView({ nodes, empty = 'Not stated' }: { nodes: PostOffice[]; empty?: string }) {
  if (!nodes.length) return <Box component="span" sx={{ color: 'text.secondary' }}>{empty}</Box>;
  return <Box component="span" role="list" sx={{ display: 'block', overflowWrap: 'anywhere' }}>
    {nodes.map((node, index) => {
      const details = postOfficeDetails(node);
      return <Box key={`${node.callsign}:${node.kind}`} component="span" role="listitem"
        data-pdf-avoid-break sx={{ display: 'block', mb: index === nodes.length - 1 ? 0 : 1.5, '& > span': { display: 'block' } }}>
        <span>{index + 1}. <strong>{node.callsign}</strong> · {POST_OFFICE_KINDS[node.kind]}</span>
        {details && <span>{details}</span>}
        <span>{postOfficeStatus(node)}</span>
      </Box>;
    })}
  </Box>;
}
