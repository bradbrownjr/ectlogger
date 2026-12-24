import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { CoveragePath, TeamCoverageData } from '../../../services/api';
import CoveragePrintView from './CoveragePrintView';

vi.mock('./TeamCoverageMap', () => ({
  default: ({ approximate, print, showNotReached }: { approximate: boolean; print: boolean; showNotReached: boolean }) =>
    <div data-map={print} data-approximate={approximate} data-show-not-reached={showNotReached} />,
}));

const newest: CoveragePath = {
  to_kind: 'outside', to_location_id: null, to_name: 'Station A', channel: '2 m FM', result: 'heard_by',
  tested_on: '2026-12-24', net_id: 1, net_name: 'Winter drill', entry_id: null, source: null,
  radios: [{ callsign: 'W1ABC', radio_model: 'FT-891', radio_placement: 'mobile', power: '20W' }], note: 'Staff note',
};
const member: TeamCoverageData = {
  may_see_details: false, may_manage: false, has_hub: true,
  locations: [{
    id: 1, name: 'High School', location_type: 'shelter', is_supported: true, status: 'relay', last_tested: '2026-12-24',
    paths: [newest, { ...newest, tested_on: '2026-12-11', net_name: 'Older drill', note: 'Older staff note' }],
    relays: [], coordinates: null, position: null,
  }],
};

beforeEach(() => { vi.stubGlobal('window', { location: { host: 'logger.example.org' } }); });
afterEach(() => { vi.unstubAllGlobals(); });

const print = (data: TeamCoverageData) => renderToStaticMarkup(<CoveragePrintView
  id="coverage-print" teamName="County ARES" data={data} generatedAt="12/24/2026" showNotReached />);

it('prints a members’ copy without a map, with repeating headings and the newest results', () => {
  const html = print(member);
  expect(html).toContain('Members&#x27; copy');
  expect(html).not.toContain('data-map');
  expect(html).not.toContain('Not on the map');
  expect(html).toContain('By relay');
  expect(html).not.toContain('Can relay');
  expect(html).toContain('<thead>');
  expect(html).toContain('Net or source');
  expect(html).toContain('Winter drill');
  expect(html).toContain('FT-891');
  expect(html).not.toMatch(/Older drill|Staff note|Older staff note/);
  expect(html.indexOf('County ARES')).toBeLessThan(html.indexOf('Radio coverage'));
  expect(html.indexOf('Radio coverage')).toBeLessThan(html.indexOf('12/24/2026'));
});

it('prints the map before the gaps and includes notes in the staff copy', () => {
  const [school] = member.locations;
  const position = { lat: 43.1342, lon: -70.2398, approximate: false };
  const html = print({
    ...member, may_see_details: true,
    locations: [
      { ...school, position, relays: ['County EOC'] },
      { ...school, id: 2, name: 'County EOC', paths: [], status: 'hub', position: { ...position, lat: 43.2 } },
    ],
  });
  expect(html).toContain('Staff copy: not for posting');
  expect(html).toContain('data-map="true" data-approximate="false" data-show-not-reached="true"');
  expect(html.indexOf('data-map')).toBeLessThan(html.indexOf('What&#x27;s missing'));
  expect(html).toContain('Can relay:');
  expect(html).toContain('Staff note');
  expect(html).not.toContain('Older staff note');
});
