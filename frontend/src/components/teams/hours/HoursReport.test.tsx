import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import HoursReport from './HoursReport';
import PeriodPicker from './PeriodPicker';
import type { HoursFigures, HoursReportData } from '../../../services/teamHours';

const figures = (minutes: number, over: Partial<HoursFigures> = {}): HoursFigures => ({
  minutes, board_minutes: 0, net_minutes: minutes, reported_minutes: 0, overlap_here_minutes: 0, overlap_elsewhere_minutes: 0, travel_minutes: 0, ...over,
});
const who = (membership_id: number, callsign: string) => ({ membership_id, name: null, callsign });

const data: HoursReportData = {
  period: '2026-03', first_day: '2026-03-01', last_day: '2026-03-31', timezone: 'America/New_York',
  as_of: '2026-03-20T12:00:00-04:00', team_name: 'County', whole_team: true, actions: { export_csv: true, monthly_report: true, log_time: true },
  totals: { ...figures(750, { overlap_here_minutes: 30, travel_minutes: 45 }), people: 2, activities: 1 },
  people: [{ ...figures(750), ...who(1, 'KC1AAAA'), activities: 1 }],
  external_totals: { ...figures(60), people: 1 },
  externals: [{ ...figures(60), ...who(9, 'KC1GGGG'), activities: 1 }],
  activities: [{
    key: 'net-5', name: 'Weekly net', net_id: 5, board_ids: [3], started_at: '2026-03-10T19:00:00-04:00', date: '2026-03-10', open: true,
    people: [{ ...figures(750), ...who(1, 'KC1AAAA') }],
    missing: [{ ...who(2, 'KC1BBBB'), source: 'board', reason: 'still_tagged_in', message: 'Tagged in with no departure time.' },
      { ...who(3, 'KC1CCCC'), source: 'net', reason: 'net_open', message: 'The net has not closed.' }],
    unresolved: [{ ...who(4, 'KC1DDDD'), source: 'net', reason: 'membership_unknown', message: 'The record does not say.' }],
    not_counted: [{ ...who(6, 'KC1EEEE'), source: 'net', reason: 'interested', message: 'Interested, not yet on the team.' }],
    totals: { ...figures(750), people: 1 }, externals: [], entries: [],
  }],
};

const render = (report: HoursReportData) => renderToStaticMarkup(<MemoryRouter><HoursReport teamId={2} data={report} actions={{ onEdit: () => undefined, onRemove: () => undefined }} /></MemoryRouter>);
const links = (html: string) => [...html.matchAll(/href="([^"]+)"/g)].map((match) => match[1]);

describe('HoursReport', () => {
  it('puts what needs attention above the lists, each line with its way to fix it', () => {
    const html = render(data);
    const order = ['Needs attention', '>People</h2>', '>Activities</h2>', '>External guests</h2>', '>Not counted</h2>'].map((text) => html.indexOf(text));
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(order[0]).toBeGreaterThan(0);
    expect(html).toContain('Needs attention (3)');
    expect(links(html)).toEqual(expect.arrayContaining(['/teams/2?tab=activities&amp;activity=3', '/nets/5', '/teams/2/members/4?tab=staff', '/teams/2/members/1']));
    // Someone whose line is fixed on the net or board is named without a record link.
    expect(links(html)).not.toContain('/teams/2/members/2');
  });

  it('shows hours from minutes, travel apart and the overlap line', () => {
    const html = render(data);
    expect(html).toContain('12.5 h');
    expect(html).toContain('Travel, not in the hours');
    expect(html).toContain('0.8 h');
    expect(html).toContain('Left out as already counted: 0.5 h');
    expect(html).toContain('1.0 h from 1 guest, not in the team&#x27;s totals.');
  });

  it('shows no warning or overlap line when there is nothing to say', () => {
    const html = render({ ...data, totals: { ...figures(60), people: 1, activities: 1 }, external_totals: undefined, externals: [],
      activities: [{ ...data.activities[0], missing: [], unresolved: [], not_counted: [] }] });
    for (const text of ['Needs attention', 'Not counted', 'External guests', 'Left out as already counted']) expect(html).not.toContain(text);
  });

  it('marks time members logged', () => {
    const entry = { id: 1, membership_id: 1, what: 'Cleaned the van', purpose: 'equipment_maintenance' as const, day: '2026-03-10', start: null, end: null,
      minutes: 60, travel_minutes: 0, version: 1, may_change: true };
    const html = render({ ...data, activities: [{ ...data.activities[0], name: 'Cleaned the van', net_id: null, board_ids: [], missing: [], unresolved: [], entries: [entry] }] });
    expect(html).toContain('>Reported</span>');
  });

  it('tells a teammate whose figures are whose', () => {
    const html = render({ ...data, whole_team: false, actions: { export_csv: false, monthly_report: false, log_time: true }, externals: undefined, external_totals: undefined });
    for (const text of ['Team totals', 'Your hours', 'Your activities', 'Ask a team lead']) expect(html).toContain(text);
    expect(links(html)).toContain('/teams/2/members/4');
  });
});

describe('PeriodPicker', () => {
  const shown = { first_day: '2026-03-01', last_day: '2026-03-31' };
  const picker = (period: string) => renderToStaticMarkup(<PeriodPicker period={period} shown={shown} thisYear={2026} onChange={() => {}} />);

  it('shows the boxes its period needs', () => {
    expect(picker('')).toContain('This month');
    expect(picker('2026-03')).toContain('>Month<');
    expect(picker('2026-Q1')).toContain('Q1, Jan to Mar');
    expect(picker('2026-01-15..2026-02-03')).toContain('value="2026-01-15"');
    expect(picker('rubbish')).toContain('Period');
  });
});
