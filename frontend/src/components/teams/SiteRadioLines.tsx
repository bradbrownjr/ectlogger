import { Box } from '@mui/material';
import type { SiteRadioLine } from '../../services/api';
import { siteLineTested, siteLineText } from '../../utils/siteRadio';

// ========== WHAT WORKS BY RADIO FROM A PLACE, one line each ==========
// On a location's row, and on a county's sheet and its PDF, in the text size around it.
export default function SiteRadioLines({ lines }: { lines: SiteRadioLine[] }) {
  return <Box component="ul" sx={{ m: 0, p: 0, listStyle: 'none' }}>
    {lines.map((line) => <Box component="li" key={siteLineText(line)} sx={{ overflowWrap: 'anywhere' }}>
      {siteLineText(line)}
      <Box component="span" sx={{ color: 'text.secondary' }}>: {siteLineTested(line)}</Box>
    </Box>)}
  </Box>;
}
