import { Box } from '@mui/material';
import ReportSectionTitle from '../../report/ReportSectionTitle';

// ========== PIECES OF THE PRINTED ARES FORMS (Form 2 and Form 4) ==========
export const table = {
  width: '100%', borderCollapse: 'collapse', fontSize: 12, // an ordinary month fits one page
  '& td, & th': { borderBottom: 1, borderColor: 'divider', py: '1px', px: 1, textAlign: 'left', verticalAlign: 'top' },
  '& .figure': { textAlign: 'right', whiteSpace: 'nowrap' },
} as const;

export function Text({ title, text }: { title: string; text: string }) {
  return <Box data-pdf-avoid-break="true">
    <ReportSectionTitle>{title}</ReportSectionTitle>
    <Box sx={{ fontSize: 12, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{text || 'None.'}</Box>
  </Box>;
}
