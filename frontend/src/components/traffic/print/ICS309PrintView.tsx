import React, { useLayoutEffect, useRef, useState } from 'react';
import RevisionOriginal from '../../netview/RevisionOriginal';
import {
  PRINT_PAGE_HEIGHT, PRINT_PAGE_WIDTH, printPageStyle, gridTableStyle, cellStyle, labelCaptionStyle,
} from './printStyles';
import { Ics309Page, splitIcs309Pages } from '../../../utils/ics309';

// ========== ICS309PrintView ==========
// The ICS 309 Communications Log as ARES groups print it: the community form,
// "ICS 309 (rev. Dec 2017)". FEMA publishes no ICS 309. Labels and columns
// follow that form exactly, and the backend's CSV and closing email use the
// same wording (backend/app/services/ics309_log.py::ICS309_LABELS).
// Fed by GET /nets/{id}/export/ics309?format=json (netApi.getIcs309Log),
// built by the same _build_ics309_data() as the CSV download.
//
// One renderer for both PDFs: the Reports menu's ICS-309 PDF (NetView,
// exportPagesToPdf) and the ICS-309 pages of the net report's PDF
// (NetReport, exportToPdf).
//
// Each page is a full form (GitHub #23): blocks 1-4 at the top, block 5's
// log, blocks 6, 7 and 8 ("Page x of y", counted within this form) at the
// foot, and a row is never split across pages. Like ICS214PrintView, it
// renders every block and row once to measure them, splits the rows into
// pages (utils/ics309.ts::splitIcs309Pages), then draws each page
// `pageHeight` px tall and marked data-pdf-page, with the space under the
// last row left as blank log, as on the paper form. The page is laid out
// at `width` so the measuring pass wraps rows exactly as the export does.

export interface Ics309LogEntry {
  time: string;
  from_station: string;
  /** The form's FROM "Msg #": a traffic message number or an off-net message ID */
  from_msg_number?: string;
  to_station: string;
  to_msg_number?: string;
  message: string;
  corrected?: boolean;
  deleted?: boolean;
  original_values?: Record<string, any> | null;
  check_in_details?: { location: string; weather: string } | null;
}

export interface Ics309LogData {
  incident_name: string;
  operational_period_from: string | null;
  operational_period_to: string | null;
  radio_operator: string;
  channel: string;
  entries: Ics309LogEntry[];
  prepared_by: string;
  prepared_at: string | null;
}

interface Ics309PrintViewProps {
  id: string;
  data: Ics309LogData;
  revision?: string;
  revisionNote?: string;
  /** px; the form's width, also its width in the export (default: a full Letter page) */
  width?: number;
  /** px; each page's height (default: a Letter page with no running footer) */
  pageHeight?: number;
  /** px; a blank form's rows are this tall, to write in */
  rowHeight?: number;
  /** Called once the pages are drawn */
  onReady?: () => void;
}

const label: React.CSSProperties = { ...cellStyle, fontWeight: 700, fontSize: 10, borderBottom: 0 };
const value: React.CSSProperties = { ...cellStyle, borderTop: 0, height: 18 };
const head: React.CSSProperties = { ...cellStyle, fontWeight: 700, fontSize: 10, textAlign: 'center', verticalAlign: 'middle' };
const entryCell: React.CSSProperties = { ...cellStyle, fontSize: 10, overflowWrap: 'anywhere' };
// The column widths, as on the form
const COLUMNS = ['10%', '14%', '8%', '14%', '8%', '46%'];
// Slack for rounding between the measuring pass and the pages
const SAFETY_PX = 6;

const ICS309PrintView: React.FC<Ics309PrintViewProps> = ({
  id, data, revision, revisionNote, width = PRINT_PAGE_WIDTH, pageHeight = PRINT_PAGE_HEIGHT, rowHeight, onReady,
}) => {
  const pageStyle: React.CSSProperties = { ...printPageStyle, width };
  // The pages, kept with the data and size they were measured for
  const [layout, setLayout] = useState<{ data: Ics309LogData; width: number; pageHeight: number; pages: Ics309Page[] } | null>(null);
  const measure = useRef<HTMLDivElement>(null);
  const pages = layout && layout.data === data && layout.width === width && layout.pageHeight === pageHeight
    ? layout.pages : null;

  // ========== BLOCKS 1-4 ==========
  const top = (
    <>
      <table style={gridTableStyle}>
        <tbody>
          <tr>
            <td style={{ ...cellStyle, fontWeight: 700, fontSize: 13, textAlign: 'center', padding: '5px 6px' }}>
              ICS 309 Communications Log
            </td>
          </tr>
        </tbody>
      </table>
      <table style={{ ...gridTableStyle, marginTop: -1 }}>
        <tbody>
          <tr>
            <td style={{ ...label, width: '55%' }}>1. Incident Name and Activation Number</td>
            <td style={{ ...label, width: '45%' }}>2. Operational Period (Date/Time)</td>
          </tr>
          <tr>
            <td style={value}>{data.incident_name}</td>
            <td style={value}>
              From: {data.operational_period_from || ''}<br />
              To: {data.operational_period_to || ''}
            </td>
          </tr>
        </tbody>
      </table>
      <table style={{ ...gridTableStyle, marginTop: -1 }}>
        <tbody>
          <tr>
            <td style={{ ...label, width: '50%' }}>3. Radio Net Name (for NCS) or Position/Tactical Call</td>
            <td style={{ ...label, width: '50%' }}>4. Radio Operator (Name, Call Sign)</td>
          </tr>
          <tr>
            <td style={value}>{data.incident_name}{data.channel ? ` (${data.channel})` : ''}</td>
            <td style={value}>{data.radio_operator}</td>
          </tr>
        </tbody>
      </table>
    </>
  );

  // ========== BLOCK 5: COMMUNICATIONS LOG ==========
  const logHead = (
    <thead>
      <tr>
        <td colSpan={6} style={{ ...cellStyle, fontWeight: 700, fontSize: 11, backgroundColor: '#e6e6e6', position: 'relative', textAlign: 'center' }}>
          <span style={{ position: 'absolute', left: 6 }}>5.</span>
          COMMUNICATIONS LOG
        </td>
      </tr>
      <tr>
        <td rowSpan={2} style={{ ...head, width: COLUMNS[0] }}>Time<br />(24:00)</td>
        <td colSpan={2} style={head}>FROM</td>
        <td colSpan={2} style={head}>TO</td>
        <td rowSpan={2} style={{ ...head, width: COLUMNS[5], textAlign: 'left' }}>Message</td>
      </tr>
      <tr>
        <td style={{ ...head, width: COLUMNS[1] }}>Call Sign/ID</td>
        <td style={{ ...head, width: COLUMNS[2] }}>Msg #</td>
        <td style={{ ...head, width: COLUMNS[3] }}>Call Sign/ID</td>
        <td style={{ ...head, width: COLUMNS[4] }}>Msg #</td>
      </tr>
    </thead>
  );

  const entryRow = (i: number) => {
    const entry = data.entries[i];
    return (
      // A deleted check-in is struck on each cell, not the row: the PDF is
      // drawn by html2canvas, which only draws an element's own text
      // decoration, so a strike set on the <tr> never reached the PDF.
      <tr key={i}>
        {(['time', 'from_station', 'from_msg_number', 'to_station', 'to_msg_number', 'message'] as const).map((field) => (
          <td key={field} style={{ ...entryCell, height: rowHeight, ...(field === 'time' ? { whiteSpace: 'nowrap' } : {}), ...(entry.deleted ? { textDecoration: 'line-through' } : {}) }}>
            {field === 'message' && entry.check_in_details && entry.original_values && !entry.deleted ? (
              <>Check-in{(entry.check_in_details.location || entry.original_values.check_in_details?.location) && <> from <RevisionOriginal row={entry} path={['check_in_details', 'location']} enabled />{entry.check_in_details.location}</>}
                {(entry.check_in_details.weather || entry.original_values.check_in_details?.weather) && <> | WX: <RevisionOriginal row={entry} path={['check_in_details', 'weather']} enabled />{entry.check_in_details.weather}</>}</>
            ) : <><RevisionOriginal row={entry} path={[field]} enabled />{entry[field] || ''}</>}
          </td>
        ))}
      </tr>
    );
  };

  const logTable = (rows: number[], filler?: number) => (
    <table style={{ ...gridTableStyle, marginTop: -1 }}>
      <colgroup>{COLUMNS.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
      {logHead}
      <tbody>
        {rows.map(entryRow)}
        {/* The rest of the page: the form's empty log, columns ruled to the foot */}
        {filler !== undefined && filler > 0 && (
          <tr style={{ height: filler }}>
            {COLUMNS.map((_, i) => <td key={i} style={{ ...cellStyle, padding: 0 }} />)}
          </tr>
        )}
      </tbody>
    </table>
  );

  // ========== BLOCKS 6-8 ==========
  const footer = (page: number, total: number) => (
    <>
      <table style={{ ...gridTableStyle, marginTop: -1 }}>
        <tbody>
          <tr>
            <td style={{ ...label, width: '45%' }}>6. Prepared By (Name, Call Sign)</td>
            <td style={{ ...label, width: '30%' }}>7. Date &amp; Time Prepared</td>
            <td style={{ ...label, width: '25%' }}>8.</td>
          </tr>
          <tr>
            <td style={value}>{data.prepared_by}</td>
            <td style={value}>{data.prepared_at || ''}</td>
            <td style={{ ...value, fontWeight: 700 }}>{revision && <>{revision}<br /></>}Page {page + 1} of {total}</td>
          </tr>
        </tbody>
      </table>
      <div style={{ marginTop: 6, color: '#000000' }}>
        <span style={{ ...(labelCaptionStyle as React.CSSProperties), fontWeight: 400, fontSize: 9 }}>ICS 309 (rev. Dec 2017){revisionNote && ` - ${revisionNote}`}</span>
      </div>
    </>
  );

  // ========== MEASURE, THEN SPLIT INTO PAGES ==========
  useLayoutEffect(() => {
    const root = measure.current;
    if (!root || pages) return;
    const height = (name: string) => (root.querySelector(`[data-measure="${name}"]`) as HTMLElement | null)?.offsetHeight ?? 0;
    // The log is measured with its headings, which set the column widths, so
    // each row wraps as it will on the page
    const rows = Array.from(root.querySelectorAll('[data-measure="log"] tbody tr'), (tr) => (tr as HTMLElement).offsetHeight);
    const logHeadHeight = (root.querySelector('[data-measure="log"] thead') as HTMLElement | null)?.offsetHeight ?? 0;
    const pagePadding = (printPageStyle.padding as number) * 2;
    const fixed = pagePadding + height('top') + logHeadHeight + height('footer') + SAFETY_PX;
    setLayout({ data, width, pageHeight, pages: splitIcs309Pages(rows, pageHeight - fixed) });
  }, [pages, data, width, pageHeight]);

  useLayoutEffect(() => {
    if (pages) onReady?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pages]);

  if (!pages) {
    // ========== MEASURING PASS (never exported) ==========
    return (
      <div ref={measure} style={pageStyle}>
        <div data-measure="top">{top}</div>
        <div data-measure="log">{logTable(data.entries.map((_, i) => i))}</div>
        <div data-measure="footer">{footer(0, 1)}</div>
      </div>
    );
  }

  // ========== THE PAGES ==========
  return (
    <div id={id}>
      {pages.map((page, p) => (
        <div
          key={p}
          data-pdf-page
          style={{ ...pageStyle, height: pageHeight, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}
        >
          {top}
          {logTable(page.rows, page.filler)}
          <div style={{ marginTop: 'auto' }}>{footer(p, pages.length)}</div>
        </div>
      ))}
    </div>
  );
};

export default ICS309PrintView;
