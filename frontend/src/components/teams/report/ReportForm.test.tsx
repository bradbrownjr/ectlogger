import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import ReportActivities from './ReportActivities';
import ReportForm from './ReportForm';
import type { MonthlyReportData, ReportActivity, ReportValue, ReportValueKey } from '../../../services/teamReport';

const value = (computed: number | null, typed: number | null = null): ReportValue =>
  ({ computed, typed, value: typed ?? computed, minutes: null });
const text = (drafted: string, typed: string | null = null) => ({ drafted, typed, value: typed ?? drafted });
const categories = Object.fromEntries(['8', '9', '10', '11', '12', '13', '14', '15'].map((row) => [row, `Row ${row} events`]));
const keys = ['members', 'net_sessions', 'nts_sessions', 'net_participants',
  ...Object.keys(categories).flatMap((row) => [`count_${row}`, `hours_${row}`])] as ReportValueKey[];

const activity: ReportActivity = {
  key: 'board-3', name: 'Work night', date: '2026-11-18', started_at: '2026-11-18T18:00:00-05:00', open: false,
  net_id: null, board_ids: [3], row: 'off', net_session: false, default_row: '15', why: 'No purpose set', moved: true, reason: 'Test board',
  minutes: 50, people: [], guests: [], stations: [], missing: [], unresolved: [],
};
const data: MonthlyReportData = {
  month: '2026-11', categories, first_day: '2026-11-01', last_day: '2026-11-30', timezone: 'America/New_York',
  team_name: 'County', as_of: '2026-12-02T10:00:00-05:00', over: true, mapping_version: 'test',
  header: { section: text('Maine'), jurisdiction: text(''), ec_name: text('') },
  values: Object.fromEntries(keys.map((key) => [key, value(key === 'nts_sessions' ? null : 0)])) as MonthlyReportData['values'],
  texts: { activity_details: text('Nov 1: Drill'), comments: text('Drill', 'Hoot Owl Patrol') },
  activities: [activity], members: [], unknown_members: [], attention_count: 0, submitted: null, changed: [],
  section_reads: null, fingerprint: '', actions: { edit: true, submit: true, reopen: false, export_csv: true },
};
data.values.hours_8 = value(5, 5.5);

const save = async () => true;
const form = (report: MonthlyReportData) => renderToStaticMarkup(
  <MemoryRouter><ReportForm teamId={2} data={report} busy={false} save={save} /></MemoryRouter>);

describe('ReportForm', () => {
  it('lists the items in the form\'s order, with the text blocks where ARRL puts them', () => {
    const html = form(data);
    const order = ['>Section<', '>Jurisdiction<', 'Total ARES members', 'Participants in nets', 'Activity details',
      'Row 8<', 'Row 15<', 'Administrative and other comments'].map((part) => html.indexOf(part));
    expect(Math.min(...order)).toBeGreaterThan(0);
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(html).toContain('Copy item 8 person-hours');
  });

  it('shows a typed figure beside what was counted, and edited text', () => {
    const html = form(data);
    expect(html).toContain('5.5');
    expect(html).toContain('person-hours: typed over 5.0');
    expect(html).toContain('Hoot Owl Patrol');
    expect(html).toContain('Edited. The drafted text is different.');
  });

  it('offers no way to change a month the viewer cannot edit', () => {
    const readOnly = { ...data, actions: { ...data.actions, edit: false } };
    expect(form(readOnly)).not.toContain('>Edit<');
    const activities = (report: MonthlyReportData) => renderToStaticMarkup(
      <MemoryRouter><ReportActivities teamId={2} data={report} busy={false} save={save} /></MemoryRouter>);
    expect(activities(data)).toContain('role="combobox"');
    expect(activities(readOnly)).not.toContain('role="combobox"');
    expect(activities(readOnly)).toContain('Left off: Test board');
  });
});
