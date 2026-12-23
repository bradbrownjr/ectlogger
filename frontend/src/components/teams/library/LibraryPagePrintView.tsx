import React, { useRef } from 'react';
import { Box } from '@mui/material';
import ReportPaper from '../../report/ReportPaper';
import ReportMasthead from '../../report/ReportMasthead';
import ReportFooter from '../../report/ReportFooter';
import { DocBody, useOrderedListStarts } from '../../netview/NetDocPrintView';
import { PRINT_PAGE_WIDTH } from '../../traffic/print/printStyles';
import { formatShortDateTime } from '../../../utils/dateUtils';
import { DRAFT_WORDS } from '../../../utils/teamLibrary';
import { printTaskListSx } from './pageStyles';

// ========== LIBRARY PAGE PRINT VIEW ==========
// The printable copy of a team library page, drawn on the same report parts as a net's script
// (NetDocPrintView): the team's name as the masthead, the page's title and its edition and dates
// under it, the page itself, and a footer line with the page's address. Rendered off-screen at the
// print width by utils/teamLibraryPdf.tsx and captured through utils/pdfExport.ts, so the PDF does
// not depend on what is open on screen.

export interface LibraryPagePrintViewProps {
  id: string;
  teamName: string;
  title: string;
  draft: boolean;
  /** "Edition 3", "Effective ...", "Review by ..." (utils/teamLibrary.ts::printedDetails). */
  details: string[];
  body: string;
  /** Where to find the latest copy, without the scheme. */
  address: string;
  preferUtc: boolean;
}

const LibraryPagePrintView: React.FC<LibraryPagePrintViewProps> = ({ id, teamName, title, draft, details, body, address, preferUtc }) => {
  const rootRef = useRef<HTMLDivElement>(null);
  const now = new Date().toISOString();
  useOrderedListStarts(rootRef);

  return (
    <div ref={rootRef} style={{ width: PRINT_PAGE_WIDTH, backgroundColor: '#ffffff' }}>
      <ReportPaper id={id}>
        <ReportMasthead eyebrow="Library" title={teamName} when={formatShortDateTime(now, preferUtc)} />
        {/* ---------- A page that is not in force says so before anything else ---------- */}
        {draft && <Box sx={{ border: '2px solid #000', p: 1, mb: 1.5, fontSize: 18, fontWeight: 800 }}>{DRAFT_WORDS}</Box>}
        {/* ---------- The page's own title, and what edition it is ---------- */}
        <Box component="h2" sx={{ fontSize: 26, lineHeight: 1.2, fontWeight: 800, m: 0, mb: 0.5, overflowWrap: 'anywhere' }}>{title}</Box>
        {details.length > 0 && <Box sx={{ fontSize: 14, color: 'text.secondary', mb: 2 }}>{details.join(' · ')}</Box>}
        <DocBody content={body} sx={printTaskListSx} imagesAsText />
        {/* ---------- Footer line: where the latest copy is ---------- */}
        <Box sx={{ mt: 3, fontSize: 12, color: 'text.secondary', overflowWrap: 'anywhere' }}>Latest copy: {address}</Box>
        <ReportFooter generatedAt={formatShortDateTime(now, preferUtc)} credit="From ECTLogger" />
      </ReportPaper>
    </div>
  );
};

export default LibraryPagePrintView;
