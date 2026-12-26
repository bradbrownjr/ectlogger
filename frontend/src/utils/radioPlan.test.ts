import { describe, expect, it } from 'vitest';
import type { RadioPlan, RadioPlanChannel, RadioPlanEntry } from '../services/teamRadioPlans';
import { filterFrequencies, sortFrequencies } from './communicationPlanTable';
import {
  approvalLine, byRole, channelChanges, channelLine, channelTitle, newEntry, planChannelsFirst, planDraft, planPayload, planProblem,
  planUses, radioPlansTileText, sharedNotes, versionLine, windowText, withZone, zoneSentence,
} from './radioPlan';
import { describeTeamHistory, historyCategory } from './teamHistory';

const EASTERN = 'America/New_York';
const channel = (frequency: string, extra: Partial<RadioPlanChannel> = {}): RadioPlanChannel => ({
  frequency, mode: 'FM', network: null, talkgroup: null, description: null, offset: null, tx_tone: null, rx_tone: null, bandwidth: null, ...extra,
});
const line = (id: number, extra: Partial<RadioPlanEntry> = {}): RadioPlanEntry => ({
  id, role: 'primary', kind: 'radio', frequency_id: id, channel: channel(`146.${id}00`), shared_now: null, not_shared: false,
  detail: null, depends_on: [], switch_when: null, tested_on: null, test_result: null, ...extra,
});

describe('channels', () => {
  it('names a channel and its settings', () => {
    expect(channelTitle(channel('146.940'))).toBe('146.940 FM');
    expect(channelTitle(channel('', { network: 'NEDECN', mode: 'DMR', talkgroup: '3123' }))).toBe('NEDECN DMR TG 3123');
    expect(channelLine(channel('146.940', { offset: '-0.6', tx_tone: '100.0', description: 'Club repeater' }))).toBe('−0.600 PL 100.0, Club repeater');
    expect(channelLine(channel('146.520'))).toBe('');
  });

  it('says what the shared list has that the plan does not', () => {
    expect(channelChanges(channel('146.940', { tx_tone: '100.0' }), channel('146.940', { tx_tone: '141.3', bandwidth: 'N' })))
      .toEqual(['TX tone is PL 141.3 (PL 100.0 in this plan)', 'N/W is N (blank in this plan)']);
    expect(channelChanges(channel('146.940'), channel('146.940', { tx_tone: '' }))).toEqual([]);
    expect(channelChanges(channel('146.940', { offset: '-0.6' }), channel('146.940', { offset: '-0.600' }))).toEqual([]);
  });
});

describe('lines that would fail together', () => {
  it('compares names trimmed and ignoring case, once a line', () => {
    expect(sharedNotes([
      line(1, { depends_on: ['Mount Hope', ' mount hope '] }),
      line(2, { depends_on: ['MOUNT HOPE', 'Internet'] }),
    ])).toEqual(['Both depend on Mount Hope: 146.100 FM and 146.200 FM.']);
  });

  it('counts three or more, and names other methods without their number', () => {
    expect(sharedNotes([
      line(1, { depends_on: ['Internet'] }), line(2, { depends_on: ['Internet'] }),
      line(3, { kind: 'telephone', frequency_id: null, channel: null, detail: '207-555-0101', depends_on: ['internet'] }),
    ])).toEqual(['Every line depends on Internet.']);
    expect(sharedNotes([line(1, { depends_on: ['Internet'] }), line(2, { depends_on: ['Internet'] }), line(4),
      line(3, { kind: 'telephone', frequency_id: null, channel: null, detail: '207-555-0101', depends_on: ['internet'] }),
    ])).toEqual(['All 3 depend on Internet: 146.100 FM, 146.200 FM and telephone.']);
  });

  it('notes one frequency listed twice, also after its shared entry is deleted', () => {
    const gone = { frequency_id: null, channel: channel('146.940') };
    expect(sharedNotes([line(1), line(1, { role: 'alternate' })])).toEqual(['146.100 FM is listed twice, as primary and alternate.']);
    expect(sharedNotes([line(1, gone), line(2, { ...gone, role: 'emergency' })])).toEqual(['146.940 FM is listed twice, as primary and emergency.']);
  });

  it('says nothing about lines that share nothing', () => {
    expect(sharedNotes([line(1, { depends_on: ['Mount Hope'] }), line(2, { depends_on: ['Bald Hill', ' '] }), line(3)])).toEqual([]);
  });
});

describe('times', () => {
  it.each([
    ['Call at 18:00', 'Call at 18:00 (ET)'],
    ['Every day at 6 pm', 'Every day at 6 pm (ET)'],
    ['Start at noon', 'Start at noon (ET)'],
    ['Net opens 1800 hours', 'Net opens 1800 hours (ET)'],
    ['At 18:00\nthen wait', 'At 18:00 (ET)\nthen wait'],
    ['At 2300 UTC, 18:00 ET', 'At 2300 UTC, 18:00 ET'],
    ['At 18:00 Eastern time', 'At 18:00 Eastern time'],
    ['After 15 minutes', 'After 15 minutes'],
    ['Go to 146.520, then 147.090', 'Go to 146.520, then 147.090'],
    ['Call 3 am sites', 'Call 3 am sites (ET)'],
  ])('%s', (text, shown) => expect(withZone(text, EASTERN)).toBe(shown));

  it('puts the zone on a listening window', () => {
    expect(windowText({ when: 'First ten minutes of each hour', start: '18:00', end: '22:00' }, EASTERN))
      .toBe('First ten minutes of each hour, 18:00 to 22:00 ET');
    expect(windowText({ when: null, start: '08:00', end: null }, 'UTC')).toBe('from 08:00 UTC');
    expect(windowText({ when: 'At 09:00', start: null, end: null }, EASTERN)).toBe('At 09:00 (ET)');
    expect(zoneSentence(EASTERN)).toBe('All times are Eastern time.');
  });

  it("dates an adoption by the plan's own day", () => {
    expect(versionLine({ number: 2, adopted_at: '2026-12-24T02:00:00Z' }, EASTERN)).toBe('Version 2, adopted Dec 23, 2026');
    expect(versionLine({ number: 3, adopted_at: null }, EASTERN)).toBe('Version 3, draft');
    expect(approvalLine({ approved_by: 'Dana, County EMA' })).toBe('Approved by Dana, County EMA');
    expect(approvalLine({ approved_by: null })).toBe('Approval not recorded');
  });
});

describe('the editor', () => {
  it('groups by role in PACE order and keeps the order inside one', () => {
    expect(byRole([line(3, { role: 'emergency' }), line(2), line(1)]).map((group) => [group.label, group.entries.map((entry) => entry.id)]))
      .toEqual([['Primary', [2, 1]], ['Emergency', [3]]]);
  });

  it('says what is missing', () => {
    const draft = { ...planDraft(), name: 'Storm' };
    expect(planProblem(planDraft())).toMatch(/name/);
    expect(planProblem({ ...draft, entries: [newEntry(-1, 'primary')] })).toMatch(/frequency/);
    expect(planProblem({ ...draft, entries: [newEntry(-1, 'primary', 'telephone')] })).toMatch(/number/);
    expect(planProblem({ ...draft, windows: [{ when: ' ', start: null, end: null }] })).toMatch(/window/);
    expect(planProblem(draft)).toBeNull();
  });

  it('sends blanks as null and only what a line of its kind has', () => {
    const phone = { ...newEntry(-1, 'contingency', 'telephone'), detail: ' 207-555-0101 ', frequency_id: 7, depends_on: [' Internet ', ''] };
    const payload = planPayload({ ...planDraft(), name: ' Storm ', purpose: '  ', windows: [{ when: 'Hourly', start: null, end: '10:00' }], entries: [phone] });
    expect(payload).toMatchObject({ name: 'Storm', purpose: null, windows: [{ when: 'Hourly', start: null, end: null }] });
    expect(payload.entries).toEqual([{ id: null, role: 'contingency', kind: 'telephone', frequency_id: null, detail: '207-555-0101',
      depends_on: ['Internet'], switch_when: null, tested_on: null, test_result: null }]);
  });

  it('keeps a line whose shared entry was deleted by its id', () => {
    const version = { ...planDraft(), number: 1, entries: [line(5, { frequency_id: null, not_shared: true })] } as never;
    const draft = planDraft(version);
    expect(planProblem({ ...draft, name: 'Storm' })).toBeNull();
    expect(planPayload(draft).entries[0]).toMatchObject({ id: 5, frequency_id: null });
  });
});

describe('the team page and history', () => {
  it('counts plans in force and drafts', () => {
    const plan = (adopted: boolean, draft: boolean) => (({
      adopted: adopted ? {} : null,
      draft: draft ? {} : null
    }) as RadioPlan);
    expect(radioPlansTileText(undefined)).toBe('Channels and backups');
    expect(radioPlansTileText([])).toBe('None yet');
    expect(radioPlansTileText([plan(true, true), plan(true, false)])).toBe('2 plans, 1 draft');
    expect(radioPlansTileText([plan(false, true)])).toBe('1 draft');
  });

  it('names the plan and version in history', () => {
    expect(describeTeamHistory({ action: 'radio_plan.adopted', details: { plan_id: 1, name: 'Storm', number: 2 } } as never)).toBe('Adopted a radio plan: Storm, version 2');
    expect(historyCategory('radio_plan.adopted')).toBe('radio');
  });
});

describe("a net's frequency list", () => {
  const rows = [
    { id: 1, frequency: '146.940', mode: 'FM' }, { id: 2, frequency: '147.090', mode: 'FM' },
    { id: 3, frequency: '3.940', mode: 'SSB' }, { id: 4, frequency: '146.520', mode: 'FM', description: 'Simplex' },
  ];
  const sorted = (filter = '') => sortFrequencies(filterFrequencies(rows, filter, false, []), 'mode', 'asc', [3]);

  it('is the very same list with no plan', () => {
    const list = sorted();
    expect(planChannelsFirst(list, []).rows).toBe(list);
    expect(planChannelsFirst(list, [])).toEqual({ rows: list, planned: 0 });
  });

  it("puts the plan's channels first in the plan's order, once, and leaves the rest as they were", () => {
    const { rows: listed, planned } = planChannelsFirst(sorted(), [4, 2]);
    expect(planned).toBe(2);
    expect(listed.map((row) => row.id)).toEqual([4, 2, ...sorted().map((row) => row.id).filter((id) => id !== 4 && id !== 2)]);
    expect(listed).toHaveLength(rows.length);
  });

  it('keeps matching plan channels first in a search', () => {
    expect(planChannelsFirst(sorted('146'), [4, 2])).toMatchObject({ planned: 1, rows: [{ id: 4 }, { id: 1 }] });
    expect(planChannelsFirst(sorted('3.940'), [4, 2])).toMatchObject({ planned: 0, rows: [{ id: 3 }] });
  });

  it('labels a channel with every plan and role', () => {
    expect(planUses({ uses: [{ plan: 'Storm', role: 'primary' }, { plan: 'SKYWARN', role: 'contingency' }] })).toBe('Primary, Storm; Contingency, SKYWARN');
  });
});
