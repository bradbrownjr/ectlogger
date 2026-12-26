import { Box, Typography } from '@mui/material';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';
import ReportPaper from '../../report/ReportPaper';
import ReportSectionTitle from '../../report/ReportSectionTitle';
import type { PrintGuide } from '../../../services/teamGuides';
import { CATEGORY_LABELS } from '../../../utils/teamEquipment';
import { reviewed, revision, runtimeLine } from '../../../utils/teamGuides';

// ========== LETTER COPY ==========
// Use only the server's print fields. Do not fetch embedded images or print link destinations.
export default function GuidePaper({ guide }: { guide: PrintGuide }) {
  return (
    <ReportPaper id="kit-guide">
      <Box sx={{ overflowWrap: 'anywhere' }}>
        <Typography variant="h5">{guide.kit_name}</Typography>
        <Typography variant="h6">{guide.title}</Typography>
        <Typography variant="body2">
          {revision(guide)} · {reviewed(guide)}
        </Typography>
        {/* The reasons tell a field operator which steps may be out of date. */}
        {guide.needs_review && (
          <Typography sx={{
            fontWeight: "bold"
          }}>
            Needs review{guide.reasons.filter((r) => r !== reviewed(guide)).map((reason) => ' · ' + reason)}
          </Typography>
        )}
        <ReportSectionTitle>Kit contents</ReportSectionTitle>
        {!guide.contents.length && <Typography>No items recorded.</Typography>}
        {guide.contents.map((part, i) => (
          <Typography key={i} variant="body2">
            {[part.name, CATEGORY_LABELS[part.category], part.make, part.model, part.asset_tag]
              .filter(Boolean)
              .join(' · ')}
          </Typography>
        ))}
        <ReportSectionTitle>Runtime</ReportSectionTitle>
        <Typography variant="body2">{runtimeLine(guide)}</Typography>
        {/* File guides travel with a separately printed file. */}
        {guide.kind === 'file' ? (
          <Typography sx={{
            mt: 2
          }}>Print with this guide: {guide.file_name}</Typography>
        ) : (
          <Box
            sx={{
              fontSize: 14,
              '& h1,& h2,& h3,& h4,& p': { my: 0.5 },
              '& h1,& h2,& h3': { fontSize: 16, mt: 1.5 },
              '& pre': { whiteSpace: 'pre-wrap' },
            }}
          >
            <ReactMarkdown
              remarkPlugins={[remarkGfm, remarkBreaks]}
              components={{ img: ({ alt }) => <>{alt}</>, a: ({ children }) => <>{children}</> }}
            >
              {guide.body}
            </ReactMarkdown>
          </Box>
        )}
        {/* Keep the handwritten record together across page breaks. */}
        <Box data-pdf-avoid-break="" sx={{ mt: 2, p: 1.5, border: 1, borderColor: 'divider' }}>
          <ReportSectionTitle sx={{ mt: 0, mb: 1 }}>Quick test record</ReportSectionTitle>
          <Box sx={{ display: 'flex', gap: 2 }}>
            {['Date', 'Operator', 'Result'].map((label) => (
              <Box key={label} sx={{ flex: 1, height: 38, borderBottom: 1 }}>
                {label}
              </Box>
            ))}
          </Box>
          <Typography sx={{
            mt: 1
          }}>Problems found</Typography>
          {Array.from({ length: 5 }, (_, i) => (
            <Box key={i} sx={{ height: 23, borderBottom: 1 }} />
          ))}
        </Box>
      </Box>
    </ReportPaper>
  );
}
