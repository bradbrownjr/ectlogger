import { Box } from '@mui/material';
import ReportFooter from '../../report/ReportFooter';
import ReportMasthead from '../../report/ReportMasthead';
import ReportPaper from '../../report/ReportPaper';
import ReportSectionTitle from '../../report/ReportSectionTitle';
import { table, Text } from './reportPrint';
import type { MonthlyReportData } from '../../../services/teamReport';
import { categoryRows, formLines, formatValue, monthLabel } from '../../../utils/monthlyReport';

// ========== THE PRINTED REPORT ==========
// The form's items and text, drawn off screen for utils/pdfExport.ts. The
// records behind them stay in the app and the CSV.
export default function ReportPrintView({ id, data, generatedAt }: { id: string; data: MonthlyReportData; generatedAt: string }) {
  return <ReportPaper id={id}>
    <ReportMasthead eyebrow="ARRL ARES Form 2, monthly EC report" title={data.team_name} when={monthLabel(data.month)}
      draftNotice={data.submitted ? undefined : 'Not marked as submitted. The figures may change.'} />
    <Box component="table" sx={table}>
      <tbody>
        {formLines(data).map((line) => <tr key={line.label}>
          <td>{line.item}</td>
          <td>{line.label}</td>
          <td className="figure">{line.value}</td>
        </tr>)}
      </tbody>
    </Box>
    <Text title="Activity details" text={data.texts.activity_details.value} />
    <ReportSectionTitle>Events this month</ReportSectionTitle>
    <Box component="table" sx={table}>
      <thead><tr><th>Item</th><th>Category</th><th className="figure">Events</th><th className="figure">Person-hours</th></tr></thead>
      <tbody>
        {categoryRows(data.categories).map((row) => <tr key={row}>
          <td>{row}</td>
          <td>{data.categories[row]}</td>
          <td className="figure">{formatValue(`count_${row}`, data.values[`count_${row}`].value)}</td>
          <td className="figure">{formatValue(`hours_${row}`, data.values[`hours_${row}`].value)}</td>
        </tr>)}
      </tbody>
    </Box>
    <Text title="Administrative and other comments" text={data.texts.comments.value} />
    <ReportFooter generatedAt={generatedAt} />
  </ReportPaper>;
}
