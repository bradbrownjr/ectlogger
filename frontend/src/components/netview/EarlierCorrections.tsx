import { changedRevisionFields } from '../../utils/logRevision';
import { fieldLabel } from '../../utils/checkInFields';
import { KIND_LABELS, type RepresentsAs } from '../../utils/sectionNet';
import { StationRow } from '../../utils/stationRows';
import { formatTimeWithDate } from '../../utils/dateUtils';

const LABELS: Record<string, string> = {
  grid_square: 'Grid', status: 'Status', frequency_id: 'Channel', available_frequencies: 'Reachable channels',
  operating_position: 'Position', coverage_site_id: 'Site', checked_in_at: 'Check-in time',
  checked_out_at: 'Check-out time', time_not_recorded: 'Time not recorded', in_person: 'In person',
  represents: 'For', represents_as: 'Checking in as', represents_remote: 'Remote', topic_response: 'Topic', poll_response: 'Poll',
};

// A grouped station shows its newest check-in in the main row. Keep changes
// to earlier members visible alongside that row rather than losing them.
export default function EarlierCorrections({ group, enabled, preferUtc = false, frequency, site }: { group: StationRow<any>; enabled: boolean; preferUtc?: boolean; frequency?: (id: number) => string; site?: (id: number) => string }) {
  if (!enabled) return null;
  const earlier = group.rows.slice(0, -1).flatMap((row) => changedRevisionFields(row).map((field) => ({ ...field, id: row.id })));
  if (!earlier.length) return null;
  const text = (path: string[], value: any): string => {
    if (value == null || value === '') return ' ';
    if (path[0] === 'represents_as') return KIND_LABELS[value as RepresentsAs] ?? String(value);
    if (typeof value === 'boolean') return value ? 'Yes' : 'No';
    // Dated when it isn't the day the station first checked in
    if (path[0] === 'checked_in_at' || path[0] === 'checked_out_at') return formatTimeWithDate(value, preferUtc, group.rows[0].checked_in_at);
    if (site && path[0] === 'coverage_site_id') return site(value);
    if (frequency && path[0] === 'frequency_id') return frequency(value);
    if (frequency && path[0] === 'available_frequencies') return value.map(frequency).join(', ');
    return typeof value === 'object' ? JSON.stringify(value) : String(value);
  };
  return <span style={{ display: 'block' }}>{earlier.map(({ id, path, original, current }) => (
    <span style={{ display: 'block' }} key={`${id}-${path.join('.')}`}><small>{LABELS[path[path.length - 1]] || fieldLabel(null, path[path.length - 1])}: <del>{text(path, original)}</del> {text(path, current)}</small></span>
  ))}</span>;
}
