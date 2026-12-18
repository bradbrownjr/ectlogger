import { Button } from '@mui/material';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';

export default function TemplateButtons({ label, disabled, onDownload }: {
  label: string;
  disabled: boolean;
  onDownload: (example: boolean) => Promise<void>;
}) {
  return <>
    <Button variant="text" disabled={disabled} onClick={() => void onDownload(false)}
      aria-label={`${label} blank template`} sx={{ minHeight: 44, textTransform: 'none' }} startIcon={<FileDownloadOutlinedIcon />}>Blank template</Button>
    <Button variant="text" disabled={disabled} onClick={() => void onDownload(true)}
      aria-label={`${label} example file`} sx={{ minHeight: 44, textTransform: 'none' }} startIcon={<FileDownloadOutlinedIcon />}>Example file</Button>
  </>;
}
