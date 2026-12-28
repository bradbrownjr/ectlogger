import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import type { AfterActionText } from '../../../services/teamIncidents';
import { layBoxes, listed, PRINT_BOXES, printedBoxes, reportDate, type BoxPart } from '../../../utils/afterAction';
import ExerciseMarking from '../../traffic/print/ExerciseMarking';
import { gridTableStyle, PRINT_PAGE_HEIGHT, PRINT_PAGE_WIDTH, printPageStyle } from '../../traffic/print/printStyles';

// ========== THE AFTER-ACTION REPORT, ON PAPER ==========
// Laid out like the Maine Section ARES/RACES/AUXCOM After Action Report (221225): the tan band, the heading rows and
// four boxes that fill the page. Each report starts a page. It lays out its own pages for exportPagesToPdf: the text is
// measured as it will print, then split (utils/afterAction.ts layBoxes). onReady: the pages are drawn.

export interface PrintPicture { name: string; url: string; width: number; height: number }
export interface PrintReport {
  key: string; group: string; event: string; report: AfterActionText; followUp?: string | null;
  exercise: boolean; pictures: PrintPicture[]; otherFiles: string[];
  /** Nothing is typed in it: the attached files are the report. */
  filesOnly: boolean;
}

const PAD = 8;
const FOOTER = 26;
const LINE = 19;
// 14 px is 10 pt on the paper: the page's 780 px are 195.9 mm.
const words: CSSProperties = { fontSize: 14, lineHeight: `${LINE}px`, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' };
const cell: CSSProperties = { border: '1px solid #000', padding: '5px 8px', fontSize: 14, lineHeight: '18px', verticalAlign: 'middle', color: '#000' };
const boxInside: CSSProperties = { padding: '4px 8px', boxSizing: 'border-box' };
const HEADING = LINE + 10;
const INNER = PRINT_PAGE_WIDTH - 2 * PAD - 2;
const page: CSSProperties = { ...printPageStyle, padding: PAD, height: PRINT_PAGE_HEIGHT, position: 'relative', overflow: 'hidden' };

const Mark = ({ on }: { on: boolean }) => <span style={{ whiteSpace: 'nowrap' }}>[{on ? <strong>X</strong> : <>&nbsp;&nbsp;</>}]</span>;

function Heading({ sheet, first }: { sheet: PrintReport; first: boolean }) {
  const { report } = sheet;
  const row = (left: ReactNode, right?: ReactNode) => <tr><td style={cell} colSpan={right === undefined ? 2 : 1}>{left}</td>{right !== undefined && <td style={cell}>{right}</td>}</tr>;
  return <>
    {sheet.exercise && <ExerciseMarking position="top" />}
    <table style={gridTableStyle}>
      <colgroup><col style={{ width: '64%' }} /><col style={{ width: '36%' }} /></colgroup>
      <tbody>
        <tr><td colSpan={2} style={{ ...cell, backgroundColor: '#c4bd97', textAlign: 'center', fontFamily: "'Times New Roman', Times, serif", fontWeight: 700, fontSize: 18, lineHeight: '24px', padding: '8px' }}>
          ARES/RACES/AUXCOM After Action Report - Debrief for Activations, Drills and Exercises</td></tr>
        {row(<><strong>Group Name:</strong> {sheet.group}</>, <><strong>Date:</strong> {reportDate(report.written_on)}</>)}
        {row(<><strong>Event Name:</strong> {sheet.event}</>)}
        {first && row(<><strong>Completed By Name and Callsign:</strong> {report.completed_by}</>, <><strong>Position:</strong> {report.position}</>)}
      </tbody>
    </table>
    {first && <table style={{ ...gridTableStyle, marginTop: -1 }}><tbody><tr>
      <td style={{ ...cell, width: '14%', fontWeight: 700 }}>Objectives:</td>
      <td style={{ ...cell, width: '13%' }}>Met: <Mark on={report.objectives === 'met'} /></td>
      <td style={{ ...cell, width: '16%' }}>Not Met: <Mark on={report.objectives === 'not_met'} /></td>
      <td style={{ ...cell, width: '57%', fontStyle: 'italic', fontSize: 13 }}>For an activation you may not have had set objectives. Did you meet your mission / SOP requirements?</td>
    </tr></tbody></table>}
  </>;
}

const Footer = ({ number, of }: { number: number; of: number }) => <div style={{ position: 'absolute', left: PAD, right: PAD, bottom: 4, display: 'flex', justifyContent: 'space-between', fontSize: 11, color: '#444' }}>
  <span>Layout follows the Maine Section form 221225</span><span>Made with ECTLogger · {window.location.host}</span><span>Page {number} of {of}</span>
</div>;

export default function ReportPrint({ id, sheets, onReady }: { id: string; sheets: PrintReport[]; onReady: () => void }) {
  const measure = useRef<HTMLDivElement>(null);
  const [laid, setLaid] = useState<BoxPart[][][]>();

  // ========== MEASURE, THEN SPLIT INTO PAGES ==========
  useLayoutEffect(() => {
    const root = measure.current;
    if (!root || laid) return;
    const text = root.querySelector<HTMLElement>('[data-measure="text"]')!;
    const height = (value: string) => { text.textContent = value; return text.offsetHeight; };
    const inside = PRINT_PAGE_HEIGHT - 2 * PAD - FOOTER;
    setLaid(sheets.map((sheet, index) => {
      if (sheet.filesOnly) return [];
      const top = (which: string) => root.querySelector<HTMLElement>(`[data-measure="${which}${index}"]`)!.offsetHeight;
      return layBoxes(printedBoxes(sheet.report, [...sheet.pictures.map((item) => item.name), ...sheet.otherFiles], sheet.followUp),
        { first: inside - top('first'), later: inside - top('later'), heading: HEADING, line: LINE }, height);
    }));
  }, [laid, sheets]);
  useLayoutEffect(() => {
    if (laid) onReady();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [laid]);

  if (!laid) return <div ref={measure} style={{ ...printPageStyle, padding: PAD }}>
    {sheets.map((sheet, index) => <div key={sheet.key}>
      <div data-measure={`first${index}`} style={{ display: 'flow-root' }}><Heading sheet={sheet} first /></div>
      <div data-measure={`later${index}`} style={{ display: 'flow-root' }}><Heading sheet={sheet} first={false} /></div>
    </div>)}
    <div data-measure="text" style={{ ...words, width: INNER - 16 }} />
  </div>;

  // ========== THE PAGES ==========
  return <div id={id}>{sheets.map((sheet, index) => {
    // With only files, a page saying which file to open, unless they are all pictures.
    const cover = sheet.filesOnly && sheet.otherFiles.length > 0;
    const forms = laid[index].length + (cover ? 1 : 0);
    const of = forms + sheet.pictures.length;
    return <div key={sheet.key}>
      {cover && <div data-pdf-page style={page}>
        <Heading sheet={sheet} first />
        <p style={{ ...words, fontSize: 16, margin: '24px 8px' }}>The report is in the attached {sheet.otherFiles.length === 1 ? 'file' : 'files'}: {listed(sheet.otherFiles)}</p>
        <Footer number={1} of={of} />
      </div>}
      {laid[index].map((parts, number) => <div key={number} data-pdf-page style={page}>
        <Heading sheet={sheet} first={number === 0} />
        {parts.map((part) => <div key={part.box} style={{ ...boxInside, height: part.height, border: '1px solid #000', borderTop: 0 }}>
          <div style={{ ...words, fontWeight: 700 }}>{PRINT_BOXES[part.box][1]}{part.continued && ' (continued)'}</div>
          <div style={words}>{part.text}</div>
        </div>)}
        <Footer number={number + 1} of={of} />
      </div>)}
      {sheet.pictures.map((picture, number) => {
        const [wide, tall] = [PRINT_PAGE_WIDTH - 2 * PAD, PRINT_PAGE_HEIGHT - 2 * PAD - FOOTER - 60];
        const scale = Math.min(wide / picture.width, tall / picture.height);
        return <div key={picture.url} data-pdf-page style={page}>
          <div style={{ fontSize: 14, lineHeight: '20px', height: 48 }}><strong>{sheet.group}</strong><br />{sheet.event}, {picture.name}</div>
          <img src={picture.url} alt="" style={{ display: 'block', margin: '0 auto', width: picture.width * scale, height: picture.height * scale }} />
          <Footer number={forms + number + 1} of={of} />
        </div>;
      })}
    </div>;
  })}</div>;
}
