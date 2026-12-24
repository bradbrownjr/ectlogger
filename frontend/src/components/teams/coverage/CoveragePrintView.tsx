import { Box } from '@mui/material';
import type { CoverageLocation, TeamCoverageData } from '../../../services/api';
import { coverageChannel, coverageRadio, coverageSource, newestCoveragePaths } from '../../../utils/coverageMap';
import { coverageDay, coverageGaps, RESULT_LABELS, STATUS_LABELS } from '../../../utils/teamCoverage';
import { locationTypeLabel } from '../../../utils/teamLocations';
import ReportFooter from '../../report/ReportFooter';
import ReportMasthead from '../../report/ReportMasthead';
import ReportPaper from '../../report/ReportPaper';
import ReportSectionTitle from '../../report/ReportSectionTitle';
import { table } from '../report/reportPrint';
import TeamCoverageMap from './TeamCoverageMap';

const columns = ['Other end', 'Result', 'Channel', 'Date', 'Net or source', 'Radio'];

function LocationTable({ location, staff }: { location: CoverageLocation; staff: boolean }) {
  const paths = newestCoveragePaths(location.paths);
  return <Box component="table" sx={{ ...table, mt: 1.5, overflowWrap: 'anywhere' }}>
    {/* The location and column headings repeat when the exporter breaks the table. */}
    <thead>
      <tr><th colSpan={columns.length}>
        <Box component="span" sx={{ fontSize: 14 }}>{location.name}</Box>
        <Box sx={{ fontWeight: 'normal' }}>
          {[locationTypeLabel(location.location_type), STATUS_LABELS[location.status],
            location.last_tested && `Last tested ${coverageDay(location.last_tested)}`].filter(Boolean).join(' · ')}
          {location.relays.length > 0 && <div>Can relay: {location.relays.join(', ')}</div>}
        </Box>
      </th></tr>
      {paths.length > 0 && <tr>{columns.map((label) => <th scope="col" key={label}>{label}</th>)}</tr>}
    </thead>
    <tbody>
      {paths.length === 0 && <tr><td colSpan={columns.length}>No results listed.</td></tr>}
      {paths.map((path, index) => <tr key={index}>
        <td>{path.to_name}
          {staff && path.note && <Box sx={{ fontSize: 11, whiteSpace: 'pre-wrap' }}>{path.note}</Box>}
        </td>
        <td>{RESULT_LABELS[path.result]}</td><td>{coverageChannel(path)}</td>
        <td>{coverageDay(path.tested_on)}</td><td>{coverageSource(path)}</td><td>{coverageRadio(path)}</td>
      </tr>)}
    </tbody>
  </Box>;
}

export const coverageCopyLabel = (staff: boolean) => staff ? 'Staff copy: not for posting' : "Members' copy";

// ========== PRINTED COVERAGE ==========
export default function CoveragePrintView({ id, teamName, data, generatedAt, showNotReached }: {
  id: string; teamName: string; data: TeamCoverageData; generatedAt: string; showNotReached: boolean;
}) {
  const { locations, may_see_details: staff } = data;
  const gaps = data.has_hub ? coverageGaps(locations) : [];
  const unmapped = locations.filter((location) => !location.position);
  return <ReportPaper id={id}>
    <ReportMasthead eyebrow={teamName} title="Radio coverage" when={generatedAt} whenDetail={coverageCopyLabel(staff)} />
    {/* The map and its legend stay together on paper. */}
    {locations.length - unmapped.length >= 2 && <Box data-pdf-avoid-break="true">
      <TeamCoverageMap locations={locations} showNotReached={showNotReached} approximate={!staff} print />
    </Box>}
    {unmapped.length > 0 && <Box sx={{ mt: 1, fontSize: 12, overflowWrap: 'anywhere' }}>
      <strong>Not on the map:</strong> {unmapped.map(({ name }) => name).join(', ')}
    </Box>}
    <Box data-pdf-avoid-break="true">
      <ReportSectionTitle>What&apos;s missing</ReportSectionTitle>
      {gaps.length > 0 ? <Box component="ul" sx={{ m: 0, pl: 2.5, fontSize: 12, overflowWrap: 'anywhere' }}>
        {gaps.map(({ status, label, names }) => <li key={status}><strong>{label}:</strong> {names.join(', ')}</li>)}
      </Box> : <Box sx={{ fontSize: 12 }}>{data.has_hub ? 'None listed.' : 'Add an EOC to measure which locations can reach it.'}</Box>}
    </Box>
    <ReportSectionTitle>Locations</ReportSectionTitle>
    {locations.length === 0 && <Box sx={{ fontSize: 12 }}>No locations listed.</Box>}
    {locations.map((location) => <LocationTable key={location.id} location={location} staff={staff} />)}
    <ReportFooter generatedAt={generatedAt} credit="Made with ECTLogger" />
  </ReportPaper>;
}
