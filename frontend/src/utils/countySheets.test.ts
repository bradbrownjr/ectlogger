import { describe, expect, it } from 'vitest';
import type { SectionCountyRow, TeamSectionPerson } from '../services/api';
import { badLink, countiesTileText, countyMatches, ecText, EMPTY_COUNTY, EMPTY_SHEET, missingText } from './countySheets';

const person = (name: string, title: string): TeamSectionPerson => ({ name, callsign: 'W1PINE', titles: [title] });
const row = (extra: Partial<SectionCountyRow> = {}): SectionCountyRow => ({
  id: 1, version: 1, name: 'Example County', vacant: false, team_id: null, team_name: null, source: 'section',
  section_fields: EMPTY_COUNTY, sheet: null, confirmed_at: null, missing: [], typed_months: 0, ...extra,
});
const team = (leaders: TeamSectionPerson[] | null) => row({ source: 'team', section_fields: null, sheet: {
  team_id: 2, team_name: 'Example ARES', leaders, agencies: [], nets: [{ id: 1, name: 'Monday net', when: 'Mondays', frequencies: [] }],
  eocs: [], fields: EMPTY_SHEET, confirmed_at: null, missing: [], version: 0 } });

describe('county sheets', () => {
  it('says who the EC is, or why that is not known', () => {
    expect(ecText(team([person('Alex', 'AEC'), person('Priya', ' Ec ')]))).toBe('EC: Priya, W1PINE');
    expect(ecText(team([person('Alex', 'AEC')]))).toBe('EC: not stated');
    expect(ecText(team(null))).toBe('EC: not shared');
    expect(ecText(row({ vacant: true }))).toBe('EC: vacant');
    expect(ecText(row({ section_fields: { ...EMPTY_COUNTY, ec: 'Dana, K1COVE' } }))).toBe('EC: Dana, K1COVE');
    expect(ecText(row({ source: 'not_shared', section_fields: null }))).toContain("doesn't share");
  });
  it('lists what is missing, and not a vacancy that is known', () => {
    expect(missingText(row({ missing: ['ec', 'nets', 'confirmed'] }))).toBe('Not stated: EC, nets');
    expect(missingText(row({ missing: ['ec'], vacant: true }))).toBe('');
  });
  it('searches nets and people', () => {
    expect(countyMatches(team([person('Alex', 'EC')]), 'monday')).toBe(true);
    expect(countyMatches(team([person('Alex', 'AEC')]), 'alex')).toBe(true);
    expect(countyMatches(row(), 'alex')).toBe(false);
  });
  it('counts them for the tile', () => {
    expect(countiesTileText([row(), row({ missing: ['nets'] })])).toBe('2 counties, 1 with something missing');
    expect(countiesTileText([row()])).toBe('1 county');
  });
  it('takes only web addresses as links', () => {
    expect(['', 'https://example.com', 'example.com', 'javascript:alert(1)'].map(badLink)).toEqual([false, false, true, true]);
  });
});
