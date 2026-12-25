import { renderToStaticMarkup } from 'react-dom/server';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import type { Callout, CalloutListedPerson } from '../../../services/teamCallouts';
import CallListPrint, { callListPages } from './CallListPrint';

const people = (count: number): CalloutListedPerson[] => Array.from({ length: count }, (_, i) => ({
  membership_id: i + 1, name: `Person ${i + 1}`, callsign: null, left_team: false, added_at: null, added_by: null, emailed_at: null, text: null, replies: [],
  phones: i ? null : [{ kind: 'cell', number: '207-555-0101' }], ok_to_call: null, to_call: 'no_answer', may_record: true, answers: [],
  attempts: i ? [] : [{ id: 1, channel: 'phone', reached: true, at: '2026-12-23T22:10:00Z', note: 'private-note', recorded_at: '', recorded_by: null }],
}));
const callout = (exercise: boolean, count = 30) => ({
  id: 1, exercise, version: 1, timezone: 'America/New_York', opened_at: '2026-12-23T22:00:00Z', opened_by: null, closed_at: null,
  revision: { number: 1, title: 'Storm', stage: 'standby', program: 'skywarn', instructions: 'Say if you can come', answer_by: null, valid_until: null, next_update_at: null,
    radio_plan: null, created_at: '2026-12-23T22:00:00Z', created_by: null, replaced_at: null, audience: null },
  earlier: [], included: false, my_answers: [], request: null, activity: null, net: null, counts: null, people: people(count),
  actions: { change: true, reopen: false, answer: false, print: true },
}) as unknown as Callout;
const draw = (exercise: boolean) => renderToStaticMarkup(<CallListPrint id="x" teamName="County ARES" callout={callout(exercise)} printedAt="2026-12-23T23:00:00Z" />);

describe('printed call list', () => {
  // The footer names the site it came from.
  beforeAll(() => { vi.stubGlobal('window', { location: { host: 'ectlogger.example' } }); });
  afterAll(() => { vi.unstubAllGlobals(); });

  it('says EXERCISE in words on every sheet, and never on a real one', () => {
    const html = draw(true);
    const sheets = html.split('data-pdf-page').slice(1);
    expect(sheets.length).toBe(2);
    expect(sheets.every((sheet) => sheet.includes('EXERCISE') && sheet.includes('for practice'))).toBe(true);
    expect(draw(false)).not.toMatch(/exercise/i);
  });

  it('puts everyone on one sheet or another, with numbers and no notes', () => {
    const pages = callListPages(callout(false, 55));
    expect(pages.flat().length).toBe(55);
    const html = draw(false);
    expect(html).toContain('207-555-0101');
    expect(html).toContain('No answer yet');
    expect(html).not.toContain('private-note');
    expect(html).toContain('Not recorded');
  });
});
