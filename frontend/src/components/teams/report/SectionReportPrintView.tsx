import { Box } from '@mui/material';
import ReportFooter from '../../report/ReportFooter';
import ReportMasthead from '../../report/ReportMasthead';
import ReportPaper from '../../report/ReportPaper';
import ReportSectionTitle from '../../report/ReportSectionTitle';
import { table, Text } from './reportPrint';
import type { SectionReportData } from '../../../services/sectionReport';
import { formatValue, monthLabel } from '../../../utils/monthlyReport';
import { eventLines, incompleteText, nameList, netLines, STATUS_LABELS } from '../../../utils/sectionReport';

// ========== THE PRINTED SECTION REPORT ==========
// Drawn off screen for utils/pdfExport.ts. Each county's figures are in the CSV.
export default function SectionReportPrintView({ id, data, generatedAt }: { id: string; data: SectionReportData; generatedAt: string }) {
  const notices = [incompleteText(data), data.submitted ? '' : 'Not marked as submitted. The figures may change.'].filter(Boolean);
  const cell = (key: Parameters<typeof formatValue>[0]) => <td className="figure">{formatValue(key, data.totals[key].value) || '-'}</td>;
  // A sum that lacks a county's figure says so on paper too.
  const lacking = [...netLines, ...eventLines(data.categories)].flatMap(({ item, keys }) => keys.flatMap((key, index) =>
    data.totals[key].not_stated.length ? [`Item ${item}${keys.length === 2 ? [' events', ' person-hours'][index] : ''}: not given by ${nameList(data.totals[key].not_stated)}.`] : []));
  return <ReportPaper id={id}>
    <ReportMasthead eyebrow="ARRL ARES Form 4, monthly SEC report" title={data.section_name} when={monthLabel(data.month)}
      draftNotice={notices.join(' ') || undefined} />
    <Box component="table" sx={table}>
      <tbody>
        <tr><td>1</td><td>Section</td><td className="figure">{data.section_name}</td></tr>
        <tr><td>2</td><td>Month and year</td><td className="figure">{monthLabel(data.month)}</td></tr>
        <tr><td>3</td><td>DECs and ECs appointed</td><td className="figure">{data.positions ?? '-'}</td></tr>
        {netLines.map(({ item, label, keys }) => <tr key={item}><td>{item}</td><td>{label}</td>{cell(keys[0])}</tr>)}
      </tbody>
    </Box>
    <ReportSectionTitle>Events this month</ReportSectionTitle>
    <Box component="table" sx={table}>
      <thead><tr><th>Item</th><th>Category</th><th className="figure">Events</th><th className="figure">Person-hours</th></tr></thead>
      <tbody>
        {eventLines(data.categories).map(({ item, keys }) => <tr key={item}>
          <td>{item}</td><td>{data.categories[item]}</td>{cell(keys[0])}{cell(keys[1])}
        </tr>)}
      </tbody>
    </Box>
    {lacking.length > 0 && <Text title="Figures not given" text={lacking.join('\n')} />}
    <Text title={`DECs and ECs reporting: ${data.reporters}`} text={data.reporter_callsigns.join(', ')} />
    <Text title="Activity details" text={data.texts.activity_details.value} />
    <Text title="Administrative and other comments" text={data.texts.comments.value} />
    <ReportSectionTitle>Counties</ReportSectionTitle>
    <Box component="table" sx={table}>
      <tbody>
        {data.counties.map((county) => <tr key={`${county.county_id}-${county.team_id}`}>
          <td>{county.name}</td><td>{STATUS_LABELS[county.status]}</td><td>{county.reporter}</td>
        </tr>)}
      </tbody>
    </Box>
    <ReportFooter generatedAt={generatedAt} />
  </ReportPaper>;
}
