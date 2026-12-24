import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import SectionReportCounties from './SectionReportCounties';
import SectionReportForm from './SectionReportForm';
import type { SectionCounty, SectionReportData, SectionTotal } from '../../../services/sectionReport';
import type { ReportValueKey } from '../../../services/teamReport';

const categories = Object.fromEntries(['8', '9', '10', '11', '12', '13', '14', '15'].map((row) => [row, `Row ${row} events`]));
const keys = ['members', 'net_sessions', 'nts_sessions', 'net_participants',
  ...Object.keys(categories).flatMap((row) => [`count_${row}`, `hours_${row}`])] as ReportValueKey[];
const county = (id: number, name: string, status: SectionCounty['status']): SectionCounty => ({
  county_id: id, team_id: null, name, status, at: null, reporter: '', activity_details: '', comments: '', entry_version: 0,
  values: Object.fromEntries(keys.map((key) => [key, null])) as SectionCounty['values'],
});
const text = { drafted: '', typed: null, value: '' };
const data: SectionReportData = {
  month: '2026-11', categories, timezone: 'America/New_York', section_name: 'Maine', over: true,
  counties: [county(1, 'Oxford', 'reported'), county(2, 'York', 'entered'), county(3, 'Waldo', 'waiting')],
  totals: Object.fromEntries(keys.map((key) => [key, { value: null, not_stated: [] }])) as unknown as Record<ReportValueKey, SectionTotal>,
  missing: ['Waldo'], vacant: [], positions: 9, positions_carried: true, dec_callsigns: '', reporters: 2,
  reporter_callsigns: ['W1PINE'], no_callsign: ['York'], texts: { activity_details: text, comments: text },
  version: 1, fingerprint: '', submitted: null, changed: [], actions: { edit: true, submit: true, reopen: false },
};
data.totals.members = { value: 31, not_stated: ['York'] };

const form = (report: SectionReportData) => renderToStaticMarkup(
  <MemoryRouter><SectionReportForm data={report} busy={false} save={async () => true} /></MemoryRouter>);
const list = (report: SectionReportData) => renderToStaticMarkup(
  <MemoryRouter><SectionReportCounties sectionId={2} data={report} onSaved={() => undefined} /></MemoryRouter>);

describe('SectionReportForm', () => {
  it('lists the items in Form 4\'s order', () => {
    const order = ['>Section<', 'DECs and ECs appointed', 'Total ARES members', 'Participants in nets', 'Row 8<', 'Row 15<',
      'DECs and ECs reporting', 'W1PINE', 'Activity details', 'Administrative and other comments'].map((part) => form(data).indexOf(part));
    expect(Math.min(...order)).toBeGreaterThan(0);
    expect(order).toEqual([...order].sort((a, b) => a - b));
  });

  it('names a county that left a figure out, and shows an empty sum as a dash', () => {
    const html = form(data);
    expect(html).toContain('Not given by York');
    expect(html).toContain('Counted with no callsign: York');
    expect(html).toContain('>-<');
    expect(html).toContain('From an earlier month');
  });
});

describe('SectionReportCounties', () => {
  it('lets the section type in a county, but never over a team\'s own report', () => {
    const html = list(data);
    expect(html).toContain('Edit figures for York');
    expect(html).toContain('Enter figures for Waldo');
    expect(html).not.toContain('figures for Oxford');
    expect(html).toContain('2 of 3 in the figures');
  });

  it('offers no way to change a month the viewer cannot edit', () => {
    const readOnly = { ...data, actions: { edit: false, submit: false, reopen: false } };
    expect(list(readOnly)).not.toContain('figures for York');
    expect(form(readOnly)).not.toContain('>Edit<');
  });
});
