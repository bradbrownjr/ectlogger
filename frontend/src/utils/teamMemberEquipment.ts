// ========== A MEMBER'S OWN EQUIPMENT, AND HOW STATIONS USE IT (roadmap M3-3) ==========
// The fixed lists mirror backend app/teams/equipment.py. Not the team's own register
// (utils/teamEquipment.ts): these items belong to the member, always. What deploying costs
// ("Taken from", "Used by", "Also used by") is derived by the server from the shared items;
// these helpers only word it.
import type {
  TeamEquipmentCategory, TeamEquipmentFields, TeamEquipmentResponse, TeamEquipmentStatus, TeamStationResponse,
  TeamStationSharedLine,
} from '../services/api';

export const EQUIPMENT_CATEGORIES: { id: TeamEquipmentCategory; label: string }[] = [
  { id: 'radio', label: 'Radio' },
  { id: 'computer', label: 'Computer' },
  { id: 'interface', label: 'Interface' },
  { id: 'antenna', label: 'Antenna' },
  { id: 'mast', label: 'Mast' },
  { id: 'feed_line', label: 'Feed line' },
  { id: 'battery', label: 'Battery' },
  { id: 'power_supply', label: 'Power supply' },
  { id: 'other', label: 'Other' },
];
export const EQUIPMENT_STATUSES: { id: TeamEquipmentStatus; label: string }[] = [
  { id: 'in_service', label: 'In service' },
  { id: 'out_of_service', label: 'Out of service' },
];
export const categoryLabel = (id: string) => EQUIPMENT_CATEGORIES.find((item) => item.id === id)?.label ?? id;

// ========== STATION SECTIONS ==========
// The Stations tab groups the stations as Home, Vehicles and Deployable (portable and deployable
// both go under Deployable); the card's own chip still says which.
export const STATION_SECTIONS: { id: string; label: string; kinds: string[] }[] = [
  { id: 'home', label: 'Home', kinds: ['home'] },
  { id: 'vehicle', label: 'Vehicles', kinds: ['vehicle'] },
  { id: 'deployable', label: 'Deployable', kinds: ['portable', 'deployable'] },
];

/** The sections that hold at least one station, each with its stations in the order given. */
export function stationSections(stations: TeamStationResponse[]) {
  return STATION_SECTIONS
    .map((section) => ({ ...section, stations: stations.filter((station) => section.kinds.includes(station.kind)) }))
    .filter((section) => section.stations.length);
}

// ========== THE EQUIPMENT LIST ==========
/** "Radio · Yaesu FT-991A". */
export const itemTitle = (item: Pick<TeamEquipmentResponse, 'category' | 'make_model'>) =>
  `${categoryLabel(item.category)} · ${item.make_model}`;

/** "Radio · Yaesu FT-991A · used by Home station, Go kit". No station, no "used by". */
export function itemLine(item: Pick<TeamEquipmentResponse, 'category' | 'make_model' | 'used_by'>): string {
  const names = item.used_by.map((station) => station.name);
  return names.length ? `${itemTitle(item)} · used by ${names.join(', ')}` : itemTitle(item);
}

export const isOutOfService = (item: { status: TeamEquipmentStatus }) => item.status === 'out_of_service';

/** A blank item for the Add dialog. */
export const emptyItem = () => ({
  category: 'radio' as TeamEquipmentCategory, make_model: '', serial: '', note: '',
  status: 'in_service' as TeamEquipmentStatus, out_of_service_reason: '',
});
export type ItemDraft = ReturnType<typeof emptyItem>;

/** The dialog's draft for an existing item. */
export const draftFromItem = (item: TeamEquipmentResponse): ItemDraft => ({
  category: item.category, make_model: item.make_model, serial: item.serial ?? '', note: item.note ?? '',
  status: item.status, out_of_service_reason: item.out_of_service_reason ?? '',
});

/**
 * What to send: texts trimmed, blank ones null, and no reason on an item that is in service (the
 * server refuses one). A serial the viewer cannot read (`serial` left out of the item) is not sent.
 */
export function itemToSend(draft: ItemDraft, canSetSerial = true): TeamEquipmentFields & { category: TeamEquipmentCategory; make_model: string } {
  const text = (value: string) => value.trim() || null;
  return {
    category: draft.category, make_model: draft.make_model.trim(), note: text(draft.note), status: draft.status,
    out_of_service_reason: draft.status === 'out_of_service' ? text(draft.out_of_service_reason) : null,
    ...(canSetSerial ? { serial: text(draft.serial) } : {}),
  };
}

/** The dialog can save: a make and model, and nothing too long. */
export const itemIsValid = (draft: ItemDraft) => draft.make_model.trim() !== '';

/** Names a list in words: "A", "A and B", "A, B and C". */
export function joinNames(names: string[]): string {
  if (names.length < 2) return names.join('');
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

/** The confirm text for removing an item: which stations it comes off, and that tests may need repeating. */
export function removeItemMessage(item: Pick<TeamEquipmentResponse, 'used_by'>): string {
  const names = item.used_by.map((station) => station.name);
  if (!names.length) return 'It comes off your equipment list.';
  return `It is used by ${joinNames(names)}. It comes off ${names.length === 1 ? 'that station' : 'those stations'} too, and their tests may need repeating.`;
}

// ========== ON A STATION CARD ==========
/** "Taken from Home station: Yaesu FT-991A, Laptop". */
export const takenFromText = (line: TeamStationSharedLine) => `Taken from ${line.station}: ${line.items.join(', ')}`;
/** "Used by Go kit: Yaesu FT-991A. When Go kit is deployed, this station is without it." */
export const usedByText = (line: TeamStationSharedLine) =>
  `Used by ${line.station}: ${line.items.join(', ')}. When ${line.station} is deployed, this station is without ${line.items.length === 1 ? 'it' : 'them'}.`;
/** "Also used by Truck: Yaesu FT-991A". */
export const alsoUsedByText = (line: TeamStationSharedLine) => `Also used by ${line.station}: ${line.items.join(', ')}`;

/** Every derived line a station card shows, in this order: taken from, used by, also used by. */
export function sharedTexts(station: Pick<TeamStationResponse, 'shared'>): { key: string; text: string }[] {
  const shared = station.shared;
  if (!shared) return [];
  return [
    ...shared.taken_from.map((line) => ({ key: `taken-${line.station_id}`, text: takenFromText(line) })),
    ...shared.used_by.map((line) => ({ key: `used-${line.station_id}`, text: usedByText(line) })),
    ...shared.also_used_by.map((line) => ({ key: `also-${line.station_id}`, text: alsoUsedByText(line) })),
  ];
}

/** "Needs repair: Yaesu FT-991A, Laptop" for the out-of-service items a station uses, or null. */
export function needsRepairText(station: Pick<TeamStationResponse, 'equipment'>): string | null {
  const broken = (station.equipment ?? []).filter(isOutOfService).map((item) => item.make_model);
  return broken.length ? `Needs repair: ${broken.join(', ')}` : null;
}

/** The ids of the items a station uses. */
export const stationItemIds = (station: Pick<TeamStationResponse, 'equipment'> | null) => (station?.equipment ?? []).map((item) => item.id);

/** Two id lists hold the same items, in any order. */
export const sameItems = (a: number[], b: number[]) => a.length === b.length && a.every((id) => b.includes(id));

/** The search's reason for an out-of-service item: "equipment out of service: Yaesu FT-991A". */
export const equipmentReason = (names: string[] | undefined) => (names?.length ? `equipment out of service: ${names.join(', ')}` : '');
