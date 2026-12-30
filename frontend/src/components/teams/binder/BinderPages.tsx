import { useRef, type ReactNode } from 'react';
import { Box } from '@mui/material';
import ReportPaper from '../../report/ReportPaper';
import ReportMasthead from '../../report/ReportMasthead';
import ReportSectionTitle from '../../report/ReportSectionTitle';
import ICS213PrintView from '../../traffic/print/ICS213PrintView';
import ICS309PrintView from '../../traffic/print/ICS309PrintView';
import ICS214PrintView from '../../ics214/ICS214PrintView';
import { DocBody, useOrderedListStarts } from '../../netview/NetDocPrintView';
import { PRINT_PAGE_WIDTH } from '../../traffic/print/printStyles';
import { adoptionFacts, printedDetails } from '../../../utils/teamLibrary';
import { sectionLabel, type BinderChanges, type BinderPart, type BlankForm, type TableRow } from '../../../utils/teamBinder';
import type { TeamLibraryItem } from '../../../services/api';
import type { Ics214Form } from '../../../utils/ics214';
import PostOfficeView from '../contacts/PostOfficeView';
import TeamStationView from '../contacts/TeamStationView';
import { printTaskListSx } from '../library/pageStyles';

// ========== THE BINDER'S PAGES ==========
// Print views only, drawn off screen by utils/teamBinderPdf.tsx, which puts the footer on every page. A radio plan is
// the plan's own card (radio/RadioPlanCardView.tsx) and a form is the app's own form, so neither is drawn twice.

const cell = { p: '6px 8px 6px 0', verticalAlign: 'top', textAlign: 'left', borderBottom: 1, borderColor: 'divider', overflowWrap: 'anywhere', whiteSpace: 'pre-line' } as const;

const Sheet = ({ children, width = PRINT_PAGE_WIDTH }: { children: ReactNode; width?: number }) => <div style={{ width, backgroundColor: '#ffffff' }}>
  <ReportPaper id="binder-page">{children}</ReportPaper>
</div>;

const Heading = ({ section, title }: { section: string; title: string }) => <Box sx={{ mb: 2 }}>
  {section !== title && <Box sx={{ fontSize: 13, fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'text.secondary' }}>{section}</Box>}
  <Box component="h2" sx={{ fontSize: 28, lineHeight: 1.2, fontWeight: 800, m: 0, overflowWrap: 'anywhere' }}>{title}</Box>
</Box>;

/** A list: the first column is what each row is about. The heading row repeats on every page. */
function PrintTable({ columns, rows }: { columns: { label: string; width: string }[]; rows: TableRow[] }) {
  return <Box component="table" sx={{ width: '100%', borderCollapse: 'collapse', fontSize: 14, lineHeight: 1.4, tableLayout: 'fixed' }}>
    <thead><tr>{columns.map(({ label, width }) => <Box key={label} component="th" scope="col" sx={{ ...cell, width, fontSize: 12, fontWeight: 700 }}>{label}</Box>)}</tr></thead>
    <tbody>{rows.map((row, i) => <tr key={i}>{row.cells.map((text, c) => {
      const [first, ...rest] = text.split('\n');
      return <Box key={c} component="td" sx={{ ...cell, ...(c === 0 && row.indent ? { pl: `${row.indent * 18}px` } : {}) }}>
        {c === 0 ? <><Box component="span" sx={{ fontWeight: 700 }}>{first}</Box>{rest.length > 0 && `\n${rest.join('\n')}`}</> : text}
      </Box>;
    })}</tr>)}</tbody>
  </Box>;
}

const CONTACT_COLUMNS = [['Contact', '24%'], ['', '14%'], ['Phone', '16%'], ['Email', '30%'], ['Notes', '16%']];
function Contacts({ rows }: { rows: TableRow[] }) {
  const used = CONTACT_COLUMNS.map((_, i) => rows.some((row) => row.cells[i]));
  const total = CONTACT_COLUMNS.reduce((sum, [, width], i) => sum + (used[i] ? parseFloat(width) : 0), 0);
  return <PrintTable columns={CONTACT_COLUMNS.filter((_, i) => used[i]).map(([label, width]) => ({ label, width: `${(parseFloat(width) * 100) / total}%` }))}
    rows={rows.map((row) => ({ cells: row.cells.filter((_, i) => used[i]) }))} />;
}

function LibraryPage({ item, body, width }: { item: TeamLibraryItem; body?: string; width?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useOrderedListStarts(ref);
  const details = [...adoptionFacts(item.adoption), ...printedDetails(item)];
  return <div ref={ref} data-pdf-page={body === undefined ? true : undefined}><Sheet width={width}>
    <Heading section={sectionLabel('library')} title={item.title} />
    {details.length > 0 && <Box sx={{ fontSize: 14, color: 'text.secondary', mb: 2 }}>{details.join(' · ')}</Box>}
    {/* An uploaded PDF has its own title sheet and its pages follow. */}
    {body !== undefined && (body.trim() ? <DocBody content={body} sx={printTaskListSx} imagesAsText />
      : <Box sx={{ fontSize: 16 }}>This page has nothing on it yet.</Box>)}
  </Sheet></div>;
}

/** Any part but a radio plan or a form. */
export function BinderPartView({ part, body = '', width }: { part: BinderPart; body?: string; width?: number }) {
  const { content } = part;
  if (content.type === 'page' || content.type === 'pdf') return <LibraryPage item={content.item} body={content.type === 'page' ? body : undefined} width={width} />;
  return <Sheet width={width}>
    <Heading section={sectionLabel(part.section)} title={part.title} />
    {content.type === 'post_offices' && <>
      {content.stations && <Box sx={{ mb: 3 }}><Box component="h2" sx={{ fontSize: 18, m: 0, mb: 1 }}>Team contacts</Box><TeamStationView stations={content.stations} printing /></Box>}
      {content.stations && <Box component="h2" sx={{ fontSize: 18, m: 0, mb: 1 }}>Post offices and BBS nodes, in the order to try them</Box>}
      <PostOfficeView nodes={content.nodes} />
    </>}
    {content.type === 'table' && <PrintTable columns={content.columns} rows={content.rows} />}
    {content.type === 'separate' && <>
      <Box sx={{ fontSize: 16, mb: 1.5 }}>These are files and links in the team's library. Print each one and put it behind this sheet.</Box>
      <PrintTable columns={[{ label: 'Title', width: '45%' }, { label: 'What it is', width: '55%' }]} rows={content.items.map(({ title, what }) => ({ cells: [title, what] }))} />
    </>}
    {content.type === 'agencies' && content.agencies.map((agency) => <Box key={agency.name} sx={{ mb: 4 }}>
      <Box data-pdf-avoid-break>
        <Box component="h3" sx={{ fontSize: 20, fontWeight: 800, m: 0 }}>{agency.name}</Box>
        <Box sx={{ fontSize: 14, color: 'text.secondary', mb: 1 }}>{agency.kind}</Box>
        {agency.facts.map(([label, text]) => <Box key={label} sx={{ fontSize: 14, mb: 0.5, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}><strong>{label}:</strong> {text}</Box>)}
      </Box>
      {agency.contacts.length > 0 && <Box sx={{ mt: 1.5 }}><Contacts rows={agency.contacts} /></Box>}
    </Box>)}
  </Sheet>;
}

// ---------- Blank forms ----------
// A row to write in is 7 mm. The row counts fill one page and no more.
const WRITING_ROW_PX = 28;
const LOG_309 = {
  incident_name: '', operational_period_from: null, operational_period_to: null, radio_operator: '', channel: '', prepared_by: '', prepared_at: null,
  entries: Array.from({ length: 25 }, () => ({ time: '', from_station: '', to_station: '', message: '' })),
};
const HEADER_214 = { incident_name: '', period_from: null, period_to: null, unit_name: '\u00a0', leader: '', home_agency: '', prepared_name: '', prepared_position: '' };
const FORM_214 = {
  header: HEADER_214, defaults: HEADER_214, exercise: false,
  // Eight, as on FEMA's form.
  resources: Array.from({ length: 8 }, (_, i) => ({ key: `r${i}`, callsign: '', name: '', default_name: '', position: '', default_position: '', agency: '', hidden: false })),
  lines: Array.from({ length: 17 }, (_, i) => ({ key: `l${i}`, at: null, text: '' })) as Ics214Form['lines'],
};

export function BlankFormView({ form, onReady, width, pageHeight }: { form: BlankForm; onReady: () => void; width?: number; pageHeight?: number }) {
  if (form === '309') return <ICS309PrintView id="binder-309" data={LOG_309} width={width} pageHeight={pageHeight} rowHeight={WRITING_ROW_PX} onReady={onReady} />;
  if (form === '214') return <ICS214PrintView id="binder-214" width={width} pageHeight={pageHeight} preferUtc={false} preparedAt="" form={FORM_214} rowHeight={WRITING_ROW_PX} onReady={onReady} />;
  return <div data-pdf-page ref={(node) => { if (node) onReady(); }}><ICS213PrintView id="binder-213" width={width} form={{ filed_at: '', test_category: null, field_values: {} }} /></div>;
}

// ========== COVER AND CONTENTS ==========
export interface BinderCoverProps {
  teamName: string;
  madeAt: string;
  madeBy: string;
  /** Holds what only the team's leaders read. */
  leaderCopy: boolean;
  /** Where the current copy is, without the scheme. */
  address: string;
  parts: BinderPart[];
  /** Pages in each part printed now, by key. */
  pageCounts: Record<string, number>;
  /** Set when only what changed was printed. */
  changes?: BinderChanges;
  width?: number;
}

export const LEADER_COPY = "Leader's copy";

export function BinderCover({ teamName, madeAt, madeBy, leaderCopy, address, parts, pageCounts, changes, width }: BinderCoverProps) {
  const doing = (key: string) => {
    if (!changes) return undefined;
    if (changes.replace.some((part) => part.key === key)) return 'Replace';
    return changes.add.some((part) => part.key === key) ? 'Add' : 'Keep yours';
  };
  const personal = parts.some((part) => part.section === 'my_pages');
  return <Sheet width={width}>
    <ReportMasthead eyebrow={changes ? 'Team binder, changed pages' : 'Team binder'} title={teamName} when={madeAt} whenDetail={`by ${madeBy}`} />
    {/* A reader who prints their personal record keeps the copy with their private records. */}
    {(leaderCopy || personal) && <Box data-testid={leaderCopy ? 'leader-copy' : undefined} sx={{ border: 2, borderColor: 'text.primary', p: 1.5, mb: 2, fontSize: 16 }}>
      <strong>{leaderCopy ? LEADER_COPY : 'Your own copy'}.</strong>{' '}
      {!leaderCopy ? 'It has your own stations or training. Keep it with your private records.'
        : personal ? "It has your own records, and details only the team's leaders see. Keep it with your private records."
          : "It has details only the team's leaders see, such as addresses and notes. Keep it where only they can read it."}
    </Box>}
    <Box sx={{ fontSize: 16, mb: 1 }}>This is how the team's records read when it was made. The current copy, and what has changed since, is at <strong>{address}</strong>.</Box>
    {changes && <Box sx={{ fontSize: 16, mb: 1 }}>Put this sheet in place of the old cover, then do what the list says for each part.</Box>}
    <ReportSectionTitle sx={{ mt: 2.5, mb: 0.5 }}>Contents</ReportSectionTitle>
    <Box component="table" sx={{ width: '100%', borderCollapse: 'collapse', fontSize: 16, tableLayout: 'fixed' }}><tbody>
      {parts.map((part, i) => {
        const section = sectionLabel(part.section);
        const pages = pageCounts[part.key];
        return <tr key={part.key}>
          <Box component="td" sx={{ ...cell, width: '32%', fontWeight: 700 }}>{parts[i - 1]?.section !== part.section && section}</Box>
          <Box component="td" sx={{ ...cell, width: '46%' }}>{part.title !== section && part.title}</Box>
          <Box component="td" sx={{ ...cell, width: '22%', textAlign: 'right', pr: 0 }}>
            {[doing(part.key), pages && `${pages} ${pages === 1 ? 'page' : 'pages'}`].filter(Boolean).join(', ')}
          </Box>
        </tr>;
      })}
    </tbody></Box>
    {changes && changes.remove.length > 0 && <Box data-pdf-avoid-break="">
      <ReportSectionTitle sx={{ mt: 2.5, mb: 0.5 }}>Take out</ReportSectionTitle>
      {changes.remove.map((part) => <Box key={part.key} sx={{ fontSize: 16, py: 0.75 }}>{part.title}</Box>)}
    </Box>}
  </Sheet>;
}
