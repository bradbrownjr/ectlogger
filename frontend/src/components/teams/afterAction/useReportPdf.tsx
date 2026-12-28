import { useRef, useState } from 'react';
import { Box } from '@mui/material';
import type { AfterActionText } from '../../../services/teamIncidents';
import { hasText, isPicture } from '../../../utils/afterAction';
import { exportPagesToPdf } from '../../../utils/pdfExport';
import ReportPrint, { type PrintPicture, type PrintReport } from './ReportPrint';
import type { AttachedFile } from './ReportFiles';

// ========== MAKING THE PDF ==========
// The print view is drawn off the screen, only while its PDF is being made.

export interface ReportToPrint {
  key: string; group: string; event: string; exercise: boolean; report: AfterActionText; followUp?: string | null;
  files: readonly AttachedFile[]; load: (file: AttachedFile) => Promise<Blob>;
}
const PRINT_ID = 'after-action-print';

async function picture(file: AttachedFile, blob: Blob): Promise<PrintPicture> {
  const url = URL.createObjectURL(blob);
  const image = new Image();
  image.src = url;
  try {
    await image.decode();
  } catch (err) {
    URL.revokeObjectURL(url);
    throw err;
  }
  // The browser has already turned a photo upright.
  return { name: file.file_name, url, width: image.naturalWidth, height: image.naturalHeight };
}

export function useReportPdf() {
  const [sheets, setSheets] = useState<PrintReport[]>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const name = useRef('');

  const finish = (made: PrintReport[] | undefined) => {
    made?.forEach((sheet) => sheet.pictures.forEach(({ url }) => URL.revokeObjectURL(url)));
    setSheets(undefined);
    setBusy(false);
  };
  const make = async (filename: string, reports: readonly ReportToPrint[]) => {
    setBusy(true);
    setError('');
    name.current = filename;
    const made: PrintReport[] = [];
    try {
      for (const { files, load, ...rest } of reports) {
        const sheet: PrintReport = { ...rest, pictures: [], otherFiles: [], filesOnly: files.length > 0 && !hasText(rest.report) && !rest.followUp };
        made.push(sheet);
        for (const file of files) {
          if (isPicture(file)) {
            const blob = await load(file);
            // One the browser can't draw is named with the other files.
            await picture(file, blob).then((item) => sheet.pictures.push(item), () => sheet.otherFiles.push(file.file_name));
          } else sheet.otherFiles.push(file.file_name);
        }
      }
      setSheets(made);
    } catch {
      setError('Could not make the PDF.');
      finish(made);
    }
  };
  const node = sheets && <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: 800 }}>
    <ReportPrint id={PRINT_ID} sheets={sheets} onReady={() => {
      exportPagesToPdf(PRINT_ID, { filename: name.current, addTimestamp: false }).catch(() => setError('Could not make the PDF.')).finally(() => finish(sheets));
    }} />
  </Box>;
  return { make, busy, error, node };
}

export const pdfName = (...parts: string[]) => ['after-action', ...parts].join('-').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
