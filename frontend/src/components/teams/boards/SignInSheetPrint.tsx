import { useLayoutEffect, useRef, useState, type CSSProperties } from 'react';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import ReportFooter from '../../report/ReportFooter';
import ReportMasthead from '../../report/ReportMasthead';
import {
  LANDSCAPE_PAGE_HEIGHT, LANDSCAPE_PAGE_WIDTH, cellStyle, gridTableStyle, printPageStyle,
} from '../../traffic/print/printStyles';
import type { Sheet, SheetHeading, SheetRow } from '../../../services/teamTagBoards';
import { paginateSheet, sheetDate, sheetName, sheetTime } from '../../../utils/signInSheet';
import { zoneName } from '../../../utils/tagBoard';

// ========== SIGN-IN SHEET PAGES ==========
// A served agency's attendance roster for the table by the door, drawn off
// screen for utils/pdfExport.ts::exportPagesToPdf. Letter landscape, always
// light. It has no signature or attestation column: the agency copies the rows
// into its own spreadsheet (TEAM-ACTIVATION-CALLOUTS.md 5.19). The layout's
// footer is the agency's text, printed exactly as stored.
//
// Every page repeats the heading, the column names and the footer. The view
// draws each block once to measure it, then lays out its own pages.

const light = createTheme();
const pageStyle: CSSProperties = { ...printPageStyle, width: LANDSCAPE_PAGE_WIDTH };
const label: CSSProperties = { ...cellStyle, fontWeight: 700, fontSize: 10 };
// Tall enough to write in by hand.
const cell: CSSProperties = { ...cellStyle, height: 34, verticalAlign: 'middle', overflowWrap: 'anywhere' };
const block: CSSProperties = { display: 'flow-root' };
const SAFETY_PX = 6;

const COLUMNS: { heading: SheetHeading; width: string; value: (row: SheetRow, sheet: Sheet) => string }[] = [
  { heading: 'name', width: '20%', value: sheetName },
  { heading: 'title', width: '12%', value: row => row.title ?? '' },
  { heading: 'agency', width: '14%', value: row => row.agency ?? '' },
  { heading: 'phone', width: '12%', value: row => row.phone ?? '' },
  { heading: 'email', width: '18%', value: row => row.email ?? '' },
  { heading: 'travel', width: '10%', value: row => row.travel_minutes == null ? '' : `${row.travel_minutes} min` },
  { heading: 'time_in', width: '7%', value: (row, sheet) => sheetTime(row.time_in, sheet) },
  { heading: 'time_out', width: '7%', value: (row, sheet) => sheetTime(row.time_out, sheet) },
];

export function SheetHead({ sheet }: { sheet: Sheet }) {
  const { labels, title } = sheet.layout;
  const fields = [
    [labels.occasion, sheet.occasion, '40%'],
    [labels.date, sheetDate(sheet.date), '20%'],
    [labels.start, sheetTime(sheet.start, sheet), '20%'],
    [labels.end, sheetTime(sheet.end, sheet), '20%'],
  ];
  return <div style={block}>
    <ReportMasthead compact eyebrow={sheet.team_name} title={title} whenDetail={sheet.layout.agency ?? undefined} />
    <table style={gridTableStyle}>
      <tbody>
        <tr>{fields.map(([name, , width]) => <td key={name} style={{ ...label, width }}>{name}</td>)}</tr>
        <tr>{fields.map(([name, value]) => <td key={name} style={{ ...cell, fontSize: 13 }}>{value}</td>)}</tr>
      </tbody>
    </table>
    <div style={{ fontSize: 9, margin: '4px 0 6px' }}>Times are in {zoneName(sheet.timezone)}.</div>
  </div>;
}

export function SheetTable({ sheet, rows }: { sheet: Sheet; rows: number[] }) {
  return <table style={gridTableStyle}>
    <colgroup>{COLUMNS.map(column => <col key={column.heading} style={{ width: column.width }} />)}</colgroup>
    <thead>
      <tr>{COLUMNS.map(column => <th key={column.heading} style={{ ...label, textAlign: 'left', verticalAlign: 'bottom' }}>
        {sheet.layout.labels[column.heading]}
      </th>)}</tr>
    </thead>
    <tbody>
      {rows.map((index, line) => <tr key={line}>
        {COLUMNS.map(column => <td key={column.heading} style={cell}>
          {index < 0 ? '' : column.value(sheet.rows[index], sheet)}
        </td>)}
      </tr>)}
    </tbody>
  </table>;
}

export function SheetFoot({ sheet, page, pages, printedAt }: { sheet: Sheet; page: number; pages: number; printedAt: string }) {
  const { footer_text: footer, source, revision_date: revised, title } = sheet.layout;
  return <div style={block}>
    {footer && <div style={{ whiteSpace: 'pre-wrap', fontSize: 9, marginTop: 8 }}>{footer}</div>}
    {/* A plain sheet has no agency text, so there is no source to name. */}
    {source && <div style={{ fontSize: 9, marginTop: 4 }}>
      {[`Layout: ${title}`, `Source: ${source}`, revised && `Revised ${sheetDate(revised)}`].filter(Boolean).join(' · ')}
    </div>}
    <div style={{ fontSize: 9, textAlign: 'right', marginTop: 4 }}>Page {page} of {pages}</div>
    <ReportFooter generatedAt={printedAt} credit="Made with ECTLogger" />
  </div>;
}

interface Props {
  id: string;
  sheet: Sheet;
  printedAt: string;
  onReady: () => void;
}

export default function SignInSheetPrint({ id, sheet, printedAt, onReady }: Props) {
  const [pages, setPages] = useState<number[][]>();
  const measure = useRef<HTMLDivElement>(null);
  const all = sheet.rows.map((_, index) => index);
  // A blank sheet, or one for a board still open, takes late arrivals by hand.
  const fill = sheet.blank || !sheet.end;

  // ========== MEASURE, THEN SPLIT INTO PAGES ==========
  useLayoutEffect(() => {
    const root = measure.current;
    if (!root || pages) return;
    const height = (name: string) => (root.querySelector(`[data-measure="${name}"]`) as HTMLElement).offsetHeight;
    const lines = Array.from(root.querySelectorAll<HTMLElement>('[data-measure="rows"] tbody tr'), row => row.offsetHeight);
    // The last measured line is an empty one.
    const empty = lines.pop() ?? 0;
    const columnNames = root.querySelector<HTMLElement>('[data-measure="rows"] thead')!.offsetHeight;
    const capacity = LANDSCAPE_PAGE_HEIGHT - (printPageStyle.padding as number) * 2 - height('head') - height('foot')
      - columnNames - SAFETY_PX;
    setPages(paginateSheet(lines, capacity, empty, fill));
  }, [pages, fill]);

  useLayoutEffect(() => {
    if (pages) onReady();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pages]);

  return <ThemeProvider theme={light}>
    {pages ? <div id={id}>
      {pages.map((rows, index) => <div key={index} data-pdf-page
        style={{ ...pageStyle, minHeight: LANDSCAPE_PAGE_HEIGHT, display: 'flex', flexDirection: 'column' }}>
        <SheetHead sheet={sheet} />
        <SheetTable sheet={sheet} rows={rows} />
        <div style={{ marginTop: 'auto' }}>
          <SheetFoot sheet={sheet} page={index + 1} pages={pages.length} printedAt={printedAt} />
        </div>
      </div>)}
    </div> : <div ref={measure} style={pageStyle}>
      {/* The measuring pass is never exported. */}
      <div data-measure="head" style={block}><SheetHead sheet={sheet} /></div>
      <div data-measure="rows"><SheetTable sheet={sheet} rows={[...all, -1]} /></div>
      <div data-measure="foot" style={block}><SheetFoot sheet={sheet} page={1} pages={1} printedAt={printedAt} /></div>
    </div>}
  </ThemeProvider>;
}
