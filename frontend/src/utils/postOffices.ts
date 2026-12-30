import type { SectionCountyRow } from '../services/api';
import type { PostOffice, PostOfficeKind, TeamOwnStation } from '../services/teamPostOffices';
import { reviewDate } from './teams';

export const POST_OFFICE_KINDS: Record<PostOfficeKind, string> = {
  winlink: 'Winlink post office',
  pickup: 'Winlink radio-only pickup station',
  bbs: 'Packet BBS',
};
export const MAX_POST_OFFICES = 10;

export const emptyPostOffice = (): PostOffice => ({
  callsign: '', kind: 'winlink', reach: '', place: '', check: '',
  no_internet_on: null, no_internet_by: '', tested_on: null,
});

export function postOfficeConfirmation(node: PostOffice): string {
  if (!node.no_internet_on) return 'Not confirmed to work without internet';
  return `Works without internet, confirmed ${reviewDate(node.no_internet_on)}${node.no_internet_by ? ` by ${node.no_internet_by}` : ''}`;
}

/** Where it is, how to reach it and when it is checked, skipping what isn't stated. */
export const postOfficeDetails = (node: PostOffice): string =>
  [node.reach, node.place, node.check && `Checked ${node.check}`].filter(Boolean).join(' · ').replace(/\s+/g, ' ');

export const postOfficeStatus = (node: PostOffice): string =>
  [postOfficeConfirmation(node), node.tested_on && `Tested ${reviewDate(node.tested_on)}`].filter(Boolean).join(' · ');

export function movePostOffice(nodes: PostOffice[], index: number, direction: -1 | 1): PostOffice[] {
  const target = index + direction;
  if (index < 0 || index >= nodes.length || target < 0 || target >= nodes.length) return nodes;
  const moved = [...nodes];
  [moved[index], moved[target]] = [moved[target], moved[index]];
  return moved;
}

export function postOfficeProblem(nodes: PostOffice[]): string {
  if (nodes.length > MAX_POST_OFFICES) return 'List up to 10 nodes.';
  if (nodes.some(({ callsign }) => !/^[A-Z0-9/]{3,10}(-\d{1,2})?$/i.test(callsign.trim()))) {
    return 'Enter a callsign for each node, such as W1AW or W1AW-1.';
  }
  const keys = nodes.map(({ callsign, kind }) => `${callsign.trim().toUpperCase()}:${kind}`);
  return new Set(keys).size < nodes.length ? 'List each callsign and type once.' : '';
}

// ========== THE TEAM'S OWN STATIONS ==========
export const MAX_STATIONS = 10;
export const emptyStation = (): TeamOwnStation => ({ callsign: '', use: '', winlink_address: '', packet_address: '' });

// The server's rules (schemas.py StationCallsign and PacketAddress).
const STATION_CALLSIGN = /^[A-Z0-9]{3,10}(\/[A-Z0-9]{1,8})*$/i;
const PACKET_ADDRESS = /^[A-Z0-9]+(-\d{1,2})?@[A-Z0-9]+(-\d{1,2})?(\.#?[A-Z0-9]+)*$/i;
export const isStationCallsign = (value: string): boolean => value.trim().length <= 20 && STATION_CALLSIGN.test(value.trim());

export function stationProblem(stations: TeamOwnStation[]): string {
  if (stations.some(({ callsign }) => !isStationCallsign(callsign))) return 'Enter a callsign for each station, such as W1AW or W1AW/HF.';
  if (stations.some(({ packet_address: address }) => address.trim() && !PACKET_ADDRESS.test(address.replace(/\s+/g, '')))) {
    return 'Enter a packet address such as W1AW@W1AW.#AREA.CT.USA.NOAM.';
  }
  return new Set(stations.map(({ callsign }) => callsign.trim().toUpperCase())).size < stations.length ? 'List each station once.' : '';
}

export const countyStations = (row: SectionCountyRow): TeamOwnStation[] =>
  (row.source === 'section' ? row.section_fields?.stations : row.source === 'team' ? row.sheet?.stations : undefined) ?? [];

export const countyPostOffices = (row: SectionCountyRow): PostOffice[] =>
  (row.source === 'section' ? row.section_fields?.post_offices : row.source === 'team' ? row.sheet?.post_offices : undefined) ?? [];

/** One entry per shared callsign. Different kinds on one county's list count as one. */
export function sharedPostOffices<T extends { nodes: readonly PostOffice[] }>(counties: readonly T[]): Map<string, T[]> {
  const byCall = new Map<string, T[]>();
  for (const county of counties) {
    for (const call of new Set(county.nodes.map(({ callsign }) => callsign.toUpperCase()))) {
      const previous = byCall.get(call) ?? [];
      byCall.set(call, [...previous, county]);
    }
  }
  return new Map([...byCall].filter(([, owners]) => owners.length > 1));
}
