import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { Sheet } from '../services/teamTagBoards';
import { WALK_IN_LINES, paginateSheet, sheetFilename, sheetName, sheetTime } from './signInSheet';
import { SheetFoot, SheetHead, SheetTable } from '../components/teams/boards/SignInSheetPrint';

// The footer's logo needs the app's theme context, which a static render has none of.
vi.mock('../components/AppLogo', () => ({ default: () => null }));
vi.stubGlobal('window', { location: { host: 'example.org' } });

const footer = 'Per diem claims need this sheet.\n\n\tSigned copies go to the County.';
const sheet: Sheet = {
  occasion: 'December meeting', date: '2026-12-22', start: null, end: null, timezone: 'America/New_York',
  team_name: 'County Team', blank: true,
  layout: {
    title: 'Attendance roster', agency: 'County EMA', footer_text: footer, source: 'County EMA office',
    revision_date: '2025-07-01',
    labels: {
      occasion: 'Event', date: 'Date', start: 'Start time', end: 'End time', name: 'Name', title: 'Title / position',
      agency: 'Organization', phone: 'Phone', email: 'Email', travel: 'Travel time round trip', time_in: 'Time in',
      time_out: 'Time out',
    },
  },
  rows: [{
    membership_id: 1, name: 'Gail Guest', callsign: null, title: null, agency: 'Red Cross', phone: null, email: null,
    travel_minutes: 40, time_in: '2026-12-22T18:05:00-05:00', time_out: null,
  }],
};

describe('sign-in sheet', () => {
  it('prints times in the team zone, with the day only when it differs, and leaves a missing one blank', () => {
    expect(sheetTime('2026-12-22T23:05:00Z', sheet)).toBe('18:05');
    expect(sheetTime('2026-12-23T07:00:00Z', sheet)).toBe('12/23 02:00');
    expect(sheetTime(null, sheet)).toBe('');
    expect(sheetName({ name: 'Ann', callsign: 'W1ANN' })).toBe('Ann (W1ANN)');
    expect(sheetName({ name: null, callsign: 'W1ANN' })).toBe('W1ANN');
    expect(sheetFilename(sheet)).toBe('december-meeting-sign-in-sheet-2026-12-22');
  });

  it('shows the agency footer as stored, with its source and revision date, and no signature column', () => {
    const html = renderToStaticMarkup(createElement('div', null,
      createElement(SheetHead, { sheet }), createElement(SheetTable, { sheet, rows: [0, -1] }),
      createElement(SheetFoot, { sheet, page: 1, pages: 1, printedAt: 'now' })));
    expect(html).toContain(footer);
    expect(html).toContain('Source: County EMA office · Revised July 1, 2025');
    expect(html).toContain('Organization');
    expect(html).toContain('40 min');
    expect(html).toContain('Times are in Eastern time.');
    expect(html.toLowerCase()).not.toContain('signature');
    expect(html).not.toContain('ICS');
    expect(html.match(/<th /g)).toHaveLength(8);
  });

  it('keeps walk-in lines and fills the last page', () => {
    expect(paginateSheet([40, 40], 200, 40, false)).toEqual([[0, 1]]);
    expect(paginateSheet([40, 40], 200, 40, true)).toEqual([[0, 1, -1, -1, -1]]);
    // A full first page still gets its walk-in lines, on a second one that is then filled.
    const pages = paginateSheet([40, 40, 40, 40, 40], 200, 40, true);
    expect(pages).toHaveLength(2);
    expect(pages[1].filter(index => index < 0).length).toBeGreaterThanOrEqual(WALK_IN_LINES);
    // A row taller than a page still gets one.
    expect(paginateSheet([500], 200, 40, false)).toEqual([[0]]);
  });
});
