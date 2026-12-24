import { describe, expect, it } from 'vitest';
import type { CoverageLocation, CoveragePath } from '../services/api';
import { coverageCsv, coverageCsvRows, coverageLines, coverageMarkers, coverageResultWords, newestCoveragePaths } from './coverageMap';

const path = (overrides: Partial<CoveragePath> = {}): CoveragePath => ({
  to_kind: 'location', to_location_id: 2, to_name: 'Shelter', channel: 'Simplex', result: 'two_way',
  tested_on: '2026-12-24', net_id: 1, net_name: 'Winter drill', entry_id: null, source: null, radios: [], note: null, ...overrides,
});

const location = (overrides: Partial<CoverageLocation> = {}): CoverageLocation => ({
  id: 1, name: 'County EOC', location_type: 'eoc', status: 'hub', is_supported: true,
  last_tested: '2026-12-24', coordinates: null, position: { lat: 43.14, lon: -70.52, approximate: true }, relays: [], paths: [],
  ...overrides,
});

const shelter = (overrides: Partial<CoverageLocation> = {}): CoverageLocation => location({
  id: 2, name: 'Shelter', location_type: 'shelter', status: 'one_way', position: { lat: 43.2, lon: -70.6, approximate: true },
  ...overrides,
});

describe('coverage map', () => {
  it('groups every location at the same rounded point and leaves unmapped locations out', () => {
    const eoc = location();
    const markers = coverageMarkers([eoc, shelter({ position: eoc.position }), location({ id: 3, position: null })]);
    expect(markers).toHaveLength(1);
    expect(markers[0].locations.map(({ name }) => name)).toEqual(['County EOC', 'Shelter']);
    expect(markers[0].point).toEqual([43.14, -70.52]);
  });

  it('draws one pair with its newest result on each channel, ranking results only after picking the newest', () => {
    const markers = coverageMarkers([
      location({ paths: [
        path({ tested_on: '2025-04-19' }), path({ result: 'heard', channel: 'SIMPLEX' }),
        path({ channel: 'Repeater A', result: 'not_reached' }),
      ] }),
      shelter({ paths: [path({ to_location_id: 1, to_name: 'County EOC', result: 'heard_by' })] }),
    ]);
    const lines = coverageLines(markers, false);
    expect(lines).toHaveLength(1);
    expect(lines[0].kind).toBe('one_way');
    expect(lines[0].points).toEqual([[43.14, -70.52], [43.2, -70.6]]);
    expect(lines[0].results.map(({ path: result }) => [result.channel, result.result])).toEqual([
      ['SIMPLEX', 'heard'], ['Repeater A', 'not_reached'],
    ]);
  });

  it('uses the stronger result for a tie on the same day, and for the line across channels', () => {
    const paths = [path({ result: 'heard' }), path(), path({ channel: 'VHF', result: 'heard_by' })];
    expect(newestCoveragePaths(paths)).toEqual(paths.slice(1));
    const lines = coverageLines(coverageMarkers([location({ paths }), shelter()]), false);
    expect(lines[0].kind).toBe('two_way');
  });

  it('uses the server’s channel grouping when lowercase alone gives different keys', () => {
    const old = path({ channel: 'Straße', channel_key: 'strasse', tested_on: '2026-12-21' });
    const latest = path({ channel: 'STRASSE', channel_key: 'strasse', result: 'heard' });
    expect(newestCoveragePaths([old, latest])).toEqual([latest]);
  });

  it('requires two mapped location IDs and shows an unsuccessful pair only on request', () => {
    const eoc = location({ status: 'relay', paths: [
      path({ result: 'not_reached' }), path({ to_location_id: 3, to_name: 'Annex' }),
      path({ to_location_id: 4, to_name: 'Another place' }), path({ to_location_id: null, to_kind: 'outside' }),
      path({ to_location_id: null, to_kind: 'repeater' }), path({ to_location_id: null, to_kind: 'station' }),
    ] });
    const markers = coverageMarkers([eoc, shelter(), location({ id: 3, position: null })]);
    expect(coverageLines(markers, false)).toEqual([]);
    expect(coverageLines(markers, true).map(({ key, kind }) => [key, kind])).toEqual([['1:2', 'not_reached']]);
  });

  it('preserves a recorded result between locations at the same point', () => {
    const eoc = location({ paths: [path()] });
    const lines = coverageLines(coverageMarkers([eoc, shelter({ position: eoc.position })]), false);
    expect(lines).toHaveLength(1);
    expect(lines[0].points[0]).toEqual(lines[0].points[1]);
  });

  it('says explicitly which end heard the other', () => {
    expect(coverageResultWords('County EOC', path({ result: 'heard' }))).toBe('County EOC heard Shelter (one way)');
    expect(coverageResultWords('County EOC', path({ result: 'heard_by' }))).toBe('Shelter heard County EOC (one way)');
  });
});

describe('coverage CSV', () => {
  it('writes newest results and a row for a location with no results, with only the supplied positions', () => {
    const rows = coverageCsvRows([
      location({ paths: [path({ tested_on: '2026-12-10' }), path({ radios: [
        { callsign: 'W1XYZ', radio_model: 'FT-891', power: '25W', radio_placement: 'portable' },
      ] })] }),
      shelter({ status: 'untested', last_tested: null, position: null }),
    ]);
    expect(rows).toEqual([
      ['Location', 'Type', 'Status', 'Last tested', 'Other end', 'Channel', 'Result', 'Date', 'Net or source', 'Radio',
        'Supported', 'Latitude', 'Longitude', 'Position'],
      ['County EOC', 'EOC', 'EOC', '2026-12-24', 'Shelter', 'Simplex', 'Both ways', '2026-12-24',
        'Winter drill', 'W1XYZ: FT-891, 25W, set up for the day', 'Yes', 43.14, -70.52, 'Approximate'],
      ['Shelter', 'Shelter', 'Not tested', null, null, null, null, null, null, null, 'Yes', null, null, null],
    ]);
  });

  it('quotes text and guards formula starts without changing numeric coordinates', () => {
    const csv = coverageCsv([location({
      name: '=1+2', coordinates: '43.1400123, -70.5200456', paths: [path({
        channel: '+Repeater', net_id: null, net_name: null, source: '@"Agency", report', note: 'Unprinted note',
      })],
    })]);
    expect(csv).toContain(`"'=1+2"`);
    expect(csv).toContain(`"'+Repeater"`);
    expect(csv).toContain(`"'@""Agency"", report"`);
    expect(csv).toContain(',43.14,-70.52,"Approximate"');
    expect(csv).not.toMatch(/43\.1400123|Unprinted note/);
  });
});
