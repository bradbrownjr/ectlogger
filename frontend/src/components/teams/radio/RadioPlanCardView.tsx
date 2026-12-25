import type { ReactNode } from 'react';
import { Box } from '@mui/material';
import ReportPaper from '../../report/ReportPaper';
import ReportMasthead from '../../report/ReportMasthead';
import ReportSectionTitle from '../../report/ReportSectionTitle';
import ReportFooter from '../../report/ReportFooter';
import { PRINT_PAGE_WIDTH } from '../../traffic/print/printStyles';
import { recordDate } from '../MemberFields';
import type { RadioPlanVersion } from '../../../services/teamRadioPlans';
import { approvalLine, byRole, channelLine, channelTitle, PLAN_KINDS, sharedNotes, versionLine, windowText, withZone, zoneCode, zoneSentence } from '../../../utils/radioPlan';

// ========== RADIO PLAN CARD ==========
// The plan on one Letter page, to carry without internet: everything is printed in words and figures,
// with no address or code to look the rest up. Drawn on the report parts and captured off screen by
// utils/radioPlanPdf.tsx, so it is light whatever the theme; a page too tall for the paper is laid
// out wider and scaled down to fit (utils/pdfExport.ts::exportPagesToPdf, widenTallPages). A draft says so across the top.

export interface RadioPlanCardProps {
  id: string;
  teamName: string;
  version: RadioPlanVersion;
  /** When the card was made, an ISO time. */
  printedAt: string;
  width?: number;
}

const cell = { p: '5px 8px 5px 0', verticalAlign: 'top', textAlign: 'left', borderBottom: 1, borderColor: 'divider', overflowWrap: 'anywhere' } as const;
const COLUMNS = [['Role', '16%'], ['Channel or method', '31%'], ['Switch to it when', '24%'], ['Depends on', '15%'], ['Last test', '14%']] as const;

const Row = ({ label, children }: { label: string; children: ReactNode }) => <Box component="tr">
  <Box component="th" scope="row" sx={{ ...cell, width: '24%', fontWeight: 700 }}>{label}</Box>
  <Box component="td" sx={{ ...cell, whiteSpace: 'pre-wrap' }}>{children}</Box>
</Box>;

export default function RadioPlanCardView({ id, teamName, version, printedAt, width = PRINT_PAGE_WIDTH }: RadioPlanCardProps) {
  const zone = version.timezone;
  const adopted = version.state === 'adopted';
  const notes = sharedNotes(version.entries);
  const text = (value: string) => withZone(value, zone);
  const printed = `${new Date(printedAt).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone: zone })} ${zoneCode(zone)}`;
  const table = { width: '100%', borderCollapse: 'collapse', fontSize: 13, lineHeight: 1.35 } as const;

  return <div id={id} style={{ width, backgroundColor: '#ffffff' }}>
    <div data-pdf-page>
      <ReportPaper id={`${id}-page`}>
        {/* ---------- Across the header of anything not in force ---------- */}
        {!adopted && <Box data-testid="radio-plan-draft" sx={{ mb: 2, py: 1, border: 3, borderColor: 'text.primary', textAlign: 'center', fontSize: 24, fontWeight: 800, letterSpacing: '0.04em' }}>
          DRAFT, not adopted
        </Box>}
        <ReportMasthead compact eyebrow={`${teamName} radio plan`} title={version.name}
          when={adopted ? versionLine(version, zone) : undefined} whenDetail={adopted ? approvalLine(version) : undefined} />
        <Box sx={{ fontSize: 14, fontWeight: 700, mb: 1 }}>{zoneSentence(zone)}</Box>

        {/* ---------- When it is used ---------- */}
        <Box component="table" sx={table}><tbody>
          {version.purpose && <Row label="For">{text(version.purpose)}</Row>}
          {version.start_when && <Row label="Start listening">{text(version.start_when)}</Row>}
          {version.windows.length > 0 && <Row label="Listen">{version.windows.map((window) => windowText(window, zone)).join('\n')}</Row>}
          {version.if_unheard && <Row label="If nobody is heard">{text(version.if_unheard)}</Row>}
          {version.switch_authority && <Row label="Who may order a switch">{text(version.switch_authority)}</Row>}
        </tbody></Box>

        {/* ---------- The lines, in PACE order ---------- */}
        <ReportSectionTitle sx={{ mt: 2.5, mb: 0.5 }}>Channels, in the order to try them</ReportSectionTitle>
        <Box component="table" sx={{ ...table, tableLayout: 'fixed' }}>
          <thead><tr>{COLUMNS.map(([heading, width]) => <Box key={heading} component="th" scope="col" sx={{ ...cell, width, fontSize: 11, fontWeight: 700 }}>{heading}</Box>)}</tr></thead>
          <tbody>
            {byRole(version.entries).flatMap((group) => group.entries.map((entry, index) => <tr key={entry.id}>
              <Box component="td" sx={{ ...cell, fontWeight: 700 }}>{group.entries.length > 1 ? `${group.label} ${index + 1}` : group.label}</Box>
              <Box component="td" sx={cell}>
                <Box sx={{ fontSize: 16, fontWeight: 700 }}>{entry.channel ? channelTitle(entry.channel) : `${PLAN_KINDS[entry.kind]}: ${entry.detail}`}</Box>
                {entry.channel && channelLine(entry.channel)}
              </Box>
              <Box component="td" sx={cell}>{entry.switch_when && text(entry.switch_when)}</Box>
              <Box component="td" sx={cell}>{entry.depends_on.join(', ')}</Box>
              <Box component="td" sx={cell}>{[entry.tested_on && recordDate(entry.tested_on), entry.test_result && text(entry.test_result)].filter(Boolean).join(', ')}</Box>
            </tr>))}
          </tbody>
        </Box>
        {/* Lines that would fail together */}
        {notes.length > 0 && <Box sx={{ mt: 1.5, fontSize: 13 }}>{notes.map((note) => <Box key={note}>{note}</Box>)}</Box>}
        <ReportFooter generatedAt={printed} credit="From ECTLogger" />
      </ReportPaper>
    </div>
  </div>;
}
