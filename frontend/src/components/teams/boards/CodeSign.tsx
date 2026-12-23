import { useLayoutEffect } from 'react';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import ReportFooter from '../../report/ReportFooter';
import ReportMasthead from '../../report/ReportMasthead';
import { PRINT_PAGE_HEIGHT, printPageStyle } from '../../traffic/print/printStyles';

const light = createTheme();
export interface Sign { name: string; kind: string; lines: string[]; url: string; image: string }

// ========== THE QR CODE AS A SIGN FOR THE DOOR ==========
// One Letter page, always light, drawn off screen for utils/pdfExport.ts::exportPagesToPdf.
export default function CodeSign({ id, sign, onReady }: { id: string; sign: Sign; onReady: () => void }) {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useLayoutEffect(() => onReady(), []);
  return <ThemeProvider theme={light}>
    <div id={id}>
      <div data-pdf-page style={{ ...printPageStyle, minHeight: PRINT_PAGE_HEIGHT, display: 'flex', flexDirection: 'column' }}>
        <ReportMasthead eyebrow={sign.kind} title={sign.name} />
        {sign.lines.map(line => <div key={line} style={{ fontSize: 22, lineHeight: 1.5, overflowWrap: 'anywhere' }}>{line}</div>)}
        <div style={{ textAlign: 'center', margin: 'auto 0' }}>
          <img src={sign.image} alt="" style={{ width: 480, height: 480 }} />
          <div style={{ fontSize: 28, fontWeight: 700, marginTop: 8 }}>Scan, sign in, then tap Tag me in</div>
          <div style={{ fontSize: 13, marginTop: 12, overflowWrap: 'anywhere' }}>{sign.url}</div>
        </div>
        <ReportFooter generatedAt={new Date().toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })} credit="Made with ECTLogger" />
      </div>
    </div>
  </ThemeProvider>;
}
