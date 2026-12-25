import { Box, CircularProgress, IconButton, Tooltip, Typography } from '@mui/material';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import PictureAsPdfOutlinedIcon from '@mui/icons-material/PictureAsPdfOutlined';
import BackArrow from '../BackArrow';

const titleSx = { typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1, overflowWrap: 'anywhere' } as const;
const iconButton = { minWidth: 44, minHeight: 44 } as const;

// ========== A MONTHLY REPORT'S TITLE AND COPIES ==========
export default function ReportHeader({ title, back, ready, printing, onPdf, onCsv }: {
  title: string;
  back?: { to: string; label: string };
  /** The report has loaded, so there is something to save. */
  ready: boolean;
  printing: boolean;
  onPdf: () => void;
  /** Absent when the viewer may not download it. */
  onCsv?: () => void;
}) {
  return <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1 }}>
    <Typography variant="h4" component="h1" sx={titleSx}>{back && <BackArrow {...back} />}{title}</Typography>
    {ready && <Box sx={{ display: 'flex', flexShrink: 0 }}>
      <Tooltip title="Save as PDF">
        <span><IconButton aria-label="Save as PDF" disabled={printing} sx={iconButton} onClick={onPdf}>
          {printing ? <CircularProgress size={20} /> : <PictureAsPdfOutlinedIcon fontSize="small" />}
        </IconButton></span>
      </Tooltip>
      {onCsv && <Tooltip title="Download as CSV">
        <IconButton aria-label="Download as CSV" sx={iconButton} onClick={onCsv}><FileDownloadOutlinedIcon fontSize="small" /></IconButton>
      </Tooltip>}
    </Box>}
  </Box>;
}
