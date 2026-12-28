import { describe, expect, it } from 'vitest';
import { announcedTo, emailedText } from './announcements';
import { chosenIds } from './callouts';
import { isEcTitle } from './countySheets';
import { countyLeadersText } from './incidents';
import type { CalloutOptions } from '../services/teamCallouts';

describe('announcements', () => {
  it('says who it went to and how many emails went out', () => {
    expect(announcedTo({ kind: 'units', groups: ['Active', 'County leaders'], people: 14 })).toBe('Active, County leaders, 14 people');
    expect(announcedTo({ kind: 'team', groups: [], people: 1 })).toBe('The whole team, 1 person');
    expect(emailedText({ people: 14, emailed: 12, sending: 0 })).toBe('Emailed 12 of 14.');
    expect(emailedText({ people: 14, emailed: 3, sending: 11 })).toBe('Emailed 3 of 14. 11 still sending.');
  });
});

describe('county leaders', () => {
  const options = {
    people: [{ membership_id: 1, group: 'active', unit_ids: [] }, { membership_id: 2, group: 'iss', unit_ids: [5] }],
    unit_covers: { 5: [5] }, county_leaders: { membership_ids: [2, 40, 41], counties: 2, left_out: [] },
  } as unknown as CalloutOptions;
  it('adds them once, beside the team', () => {
    expect(chosenIds(options, 'units', [5], [], ['county_leaders'])).toEqual([2, 40, 41]);
    expect(chosenIds(options, 'units', [], [], ['active'])).toEqual([1]);
    expect(chosenIds(options, 'team', [], [])).toEqual([1, 2]);
    expect(chosenIds({ ...options, county_leaders: null }, 'units', [], [], ['county_leaders'])).toEqual([]);
  });
  it('names each county left out, with the reason', () => {
    expect(countyLeadersText({ membership_ids: [1, 2], counties: 1, left_out: [{ name: 'Franklin County', reason: 'no_team' }, { name: 'Knox County', reason: 'no_team' }, { name: 'York', reason: 'not_shared' }] }))
      .toBe('2 people in 1 county. Not included: York (not shared); Franklin, Knox (no team linked).');
    expect(countyLeadersText({ membership_ids: [], counties: 0, left_out: [] })).toBe('Nobody yet.');
  });
});

// The same table as backend/tests/test_teams_county_leaders.py.
describe('which titles are the county EC', () => {
  it.each(['EC', 'ec ', 'Emergency Coordinator', 'Emergency Coordinator (EC)', 'County EC', 'County Emergency Coordinator', 'Acting EC', 'EC, Cumberland',
    'ARES EC/CERT Comm Lead', 'ARES Emergency Coordinator'])('%s is', (title) => expect(isEcTitle(title)).toBe(true));
  it.each(['AEC', 'Assistant Emergency Coordinator (AEC)', 'AEC, Digital', 'Asst. EC', 'Deputy EC', 'Alternate Emergency Coordinator', 'DEC',
    'District Emergency Coordinator (DEC)', 'SEC', 'Section Emergency Coordinator (SEC)', 'Assistant District Emergency Coordinator',
    'Assistant Section Emergency Coordinator (ASEC)', 'OES', 'Official Emergency Station', 'Treasurer', 'Executive Secretary', 'Former EC', 'EC Emeritus',
    'Net manager', 'Backup leader'])('%s is not', (title) => expect(isEcTitle(title)).toBe(false));
});
