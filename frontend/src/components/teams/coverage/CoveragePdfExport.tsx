import { useEffect } from 'react';
import { Box, ThemeProvider, createTheme } from '@mui/material';
import type { TeamCoverageData } from '../../../services/api';
import { exportElementToPdf } from '../../../utils/pdfExport';
import { PRINT_PAGE_WIDTH } from '../../traffic/print/printStyles';
import CoveragePrintView, { coverageCopyLabel } from './CoveragePrintView';

const PRINT_ID = 'team-coverage-print';
const light = createTheme();

// The print view is mounted at Letter width only while saving a copy.
export default function CoveragePdfExport({ teamName, data, generatedAt, showNotReached, filename, onDone }: {
  teamName: string; data: TeamCoverageData; generatedAt: string; showNotReached: boolean; filename: string;
  onDone: (saved: boolean) => void;
}) {
  useEffect(() => {
    let active = true;
    // The map has to mount before the exporter starts waiting for its tiles.
    const frame = requestAnimationFrame(() => {
      exportElementToPdf(PRINT_ID, {
        filename, addTimestamp: false, pageFooter: `${teamName} · ${coverageCopyLabel(data.may_see_details)}`,
      }).then(() => { if (active) onDone(true); }, () => { if (active) onDone(false); });
    });
    return () => {
      active = false;
      cancelAnimationFrame(frame);
    };
  }, [data, filename, onDone, teamName]);

  return <ThemeProvider theme={light}>
    <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: PRINT_PAGE_WIDTH }}>
      <CoveragePrintView id={PRINT_ID} teamName={teamName} data={data} generatedAt={generatedAt} showNotReached={showNotReached} />
    </Box>
  </ThemeProvider>;
}
