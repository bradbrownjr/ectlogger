import { describe, expect, it } from 'vitest';
import type { CoverageLocation, CoverageNet, CoveragePath, TeamLocation } from '../services/api';
import { describeRadio, radioChanges, radioDraftFrom, radioPayload } from './radioSetup';
import { draftsToPayload, locationToDraft } from './siteDrafts';
import { changedMatches, coverageDay, coverageGaps, coverageTileText, filterCoverage, groupResults, matchChoices, repeatedChoice } from './teamCoverage';

const place = (name: string, status: CoverageLocation['status'], extra: Partial<CoverageLocation> = {}): CoverageLocation => ({
  id: 1, name, location_type: 'shelter', is_supported: true, status, last_tested: null, relays: [], paths: [], coordinates: null, position: null, ...extra,
});

describe("what's missing", () => {
  it('names only supported locations, untested first', () => {
    const gaps = coverageGaps([place('A', 'two_way'), place('B', 'one_way'), place('C', 'untested'), place('D', 'untested', { is_supported: false }), place('E', 'no_path')]);
    expect(gaps.map((g) => [g.status, g.names])).toEqual([['untested', ['C']], ['no_path', ['E']], ['one_way', ['B']]]);
  });
  it('finds a location by what it reached', () => {
    const path = { to_name: 'County EOC' } as CoveragePath;
    expect(filterCoverage([place('Gym', 'two_way', { paths: [path] }), place('Barn', 'untested')], 'eoc', '').map((l) => l.name)).toEqual(['Gym']);
    expect(filterCoverage([place('Gym', 'two_way'), place('Barn', 'untested')], '', 'untested').map((l) => l.name)).toEqual(['Barn']);
  });
  it('sums up for the team page', () => {
    expect(coverageTileText(undefined)).toBe('Which locations reach each other');
    expect(coverageTileText({ has_hub: true, locations: [place('E', 'hub'), place('A', 'untested')] })).toBe('Nothing tested yet');
    expect(coverageTileText({ has_hub: true, locations: [place('E', 'hub'), place('A', 'relay'), place('B', 'untested')] })).toBe('1 of 2 reach the EOC');
    expect(coverageTileText({ has_hub: false, locations: [place('A', 'tested')] })).toBe('1 tested');
  });
  it('sends only the radio fields that were changed', () => {
    const before = radioDraftFrom({ radio_model: 'FT-891', power: '5W' });
    expect(radioChanges(before, { ...before })).toEqual({});
    expect(radioChanges(before, { ...before, radio_model: 'FT-991A ' })).toEqual({ radio_model: 'FT-991A' });
    expect(radioChanges(before, { ...before, power: ' ' })).toEqual({ power: null });
  });

  it('says a net, its date and its radio once, and lists who was reached', () => {
    const radios = [{ callsign: 'N0ABC', radio_placement: 'portable', radio_model: 'FT-891', power: '25W' }];
    const path = (to_name: string, extra: Partial<CoveragePath> = {}): CoveragePath => ({
      to_kind: 'location', to_location_id: 1, to_name, channel: '146.550 FM', result: 'two_way', tested_on: '2026-10-24',
      net_id: 5, net_name: 'SET', entry_id: null, source: null, radios, note: null, ...extra });
    const groups = groupResults([path('Gym', { net_id: null, entry_id: 9, tested_on: '2026-11-30', result: 'heard', radios: [] }),
      path('EOC'), path('Barn'), path('Pat', { channel: null, radios: [] }), path('Repeater', { to_kind: 'repeater', channel: null, result: 'not_reached', note: 'No tone' })]);
    expect(coverageDay(groups[0].first.tested_on)).toBe('Nov 30, 2026');
    expect(groups.map((g) => [g.lines.map((l) => `${l.label}: ${l.names.join(', ')}`), g.radios, g.notes])).toEqual([
      [['Hears them, one way, 146.550 FM: Gym'], [], []],
      [['Both ways, 146.550 FM: EOC, Barn', 'Both ways, channel not recorded: Pat', 'Tried, not reached: Repeater'], ['N0ABC: FT-891, 25W, set up for the day'], ['Repeater: No tone']]]);
  });
});

describe('matching a net', () => {
  const site = { location: null, site_type: 'shelter' };
  const net: CoverageNet = { id: 1, name: 'SET', date: '2026-10-24', sites: [
    { ...site, id: 1, name: 'A', team_location_id: 10, suggested_location_id: null },
    { ...site, id: 2, name: 'B', team_location_id: null, suggested_location_id: 11 },
    { ...site, id: 3, name: 'C', team_location_id: null, suggested_location_id: null }] };
  it('starts from saved matches and suggestions, and sends only what changed', () => {
    const choices = matchChoices(net);
    expect(choices).toEqual({ 1: 10, 2: 11, 3: '' });
    expect(changedMatches(net, choices)).toEqual([{ site_id: 2, location_id: 11 }]);
    expect(changedMatches(net, { 1: '', 2: '', 3: 'add' })).toEqual([{ site_id: 1, location_id: null }, { site_id: 3, add: true }]);
  });
  it('spots one location chosen twice, but not two new ones', () => {
    expect(repeatedChoice({ 1: 10, 2: 10 })).toBe(10);
    expect(repeatedChoice({ 1: 'add', 2: 'add', 3: '', 4: '' })).toBeUndefined();
  });
});

describe('the radio', () => {
  it('reads as one line and saves blanks as not recorded', () => {
    expect(describeRadio({ radio_model: 'FT-991A', power: '50W', radio_placement: 'installed' })).toBe('FT-991A, 50W, installed there');
    expect(describeRadio({ radio_placement: 'handheld' })).toBe('Handheld');
    expect(describeRadio({})).toBe('');
    expect(radioPayload({ ...radioDraftFrom({}), power: ' 5W ' })).toEqual({ radio_placement: null, radio_model: null, power: '5W' });
  });
});

describe("a team's location on a net", () => {
  const location = { id: 7, name: 'Bonny Eagle High School', location_type: 'shelter', is_supported: false, address: '700 Saco Rd, Standish, ME 04084',
    coordinates: '43.7, -70.5', notes: 'Key at the office' } as TeamLocation;
  it('keeps its tie and place, and never its notes', () => {
    const [sent] = draftsToPayload([locationToDraft(location, 3)], 3);
    expect(sent).toMatchObject({ name: 'Bonny Eagle High School', location: 'Standish, ME', site_type: 'shelter', is_supported: false,
      latitude: 43.7, longitude: -70.5, notes: null, team_location_id: 7 });
  });
  it('loses the tie when the net is saved with another team', () => {
    expect(draftsToPayload([locationToDraft(location, 3)], 4)[0].team_location_id).toBeNull();
    expect(draftsToPayload([locationToDraft(location, 3)], null)[0].team_location_id).toBeNull();
  });
});
