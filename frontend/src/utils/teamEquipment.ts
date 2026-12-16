import type {
  TeamAcquiredHow, TeamAsset, TeamAssetCategory, TeamAssetCondition, TeamAssetEditFields, TeamAssetFields, TeamAssetStatus,
  TeamLibraryPerson,
} from '../services/api';

// ========== TEAM EQUIPMENT: LABELS, NESTING, AND THE ITEM FORM ==========
// Pure helpers for pages/teams/TeamEquipment.tsx. The values match
// backend/app/teams/constants.py; what a viewer may read is the server's call.

export const CATEGORY_LABELS: Record<TeamAssetCategory, string> = {
  radio: 'Radio',
  antenna: 'Antenna',
  power: 'Power',
  kit: 'Kit or case',
  computer: 'Computer',
  cable: 'Cable or accessory',
  other: 'Other',
};
export const CATEGORIES = Object.keys(CATEGORY_LABELS) as TeamAssetCategory[];

export const CONDITION_LABELS: Record<TeamAssetCondition, string> = {
  good: 'Good',
  fair: 'Fair',
  needs_repair: 'Needs repair',
  out_of_service: 'Out of service',
  unknown: 'Condition unknown',
};
export const CONDITIONS = Object.keys(CONDITION_LABELS) as TeamAssetCondition[];

export const STATUS_LABELS: Record<TeamAssetStatus, string> = {
  in_service: 'In service',
  out_for_repair: 'Out for repair',
  missing: 'Missing',
};
export const STATUSES = Object.keys(STATUS_LABELS) as TeamAssetStatus[];

/** Theme palette name for a condition chip. Good is the only green; unknown is never shown as good. */
export function conditionColor(condition: TeamAssetCondition): 'success' | 'warning' | 'error' | 'default' {
  if (condition === 'good') return 'success';
  if (condition === 'needs_repair') return 'warning';
  if (condition === 'out_of_service') return 'error';
  return 'default';
}

export function statusColor(status: TeamAssetStatus): 'warning' | 'error' | 'default' {
  if (status === 'missing') return 'error';
  if (status === 'out_for_repair') return 'warning';
  return 'default';
}

export function personLabel(person: Pick<TeamLibraryPerson, 'name' | 'callsign'>): string {
  return [person.name, person.callsign].filter(Boolean).join(' · ') || 'Unnamed member';
}

/** One line about the item's own identity: make, model and the team's tag. */
export function makeModelLine(asset: Pick<TeamAsset, 'make' | 'model' | 'asset_tag'>): string {
  const makeModel = [asset.make, asset.model].filter(Boolean).join(' ');
  return [makeModel, asset.asset_tag && `Tag ${asset.asset_tag}`].filter(Boolean).join(' · ');
}

/** Where the item is usually kept: the location picked from the team's list, else the free text. An archived location
 * says so, so staff see why it is not on the list any more. Empty when neither is recorded or the viewer may not read it. */
export function placeText(asset: Pick<TeamAsset, 'usual_location' | 'usual_location_name' | 'usual_location_archived'>): string {
  if (asset.usual_location_name) return asset.usual_location_archived ? `${asset.usual_location_name} (archived)` : asset.usual_location_name;
  return asset.usual_location ?? '';
}

export interface EquipmentRow {
  asset: TeamAsset;
  /** The items inside it that are in this list. */
  children: EquipmentRow[];
}

/**
 * Nest the list: an item goes under its kit when the kit is in the list too,
 * and stands on its own otherwise (a filter can match a radio but not its kit).
 * Keeps the order the server sent. A parent loop, which the server refuses,
 * still cannot hide an item: anything not reached from a top-level row is
 * added as one.
 */
export function buildEquipmentTree(items: TeamAsset[]): EquipmentRow[] {
  const rows = new Map(items.map((asset) => [asset.id, { asset, children: [] as EquipmentRow[] }]));
  const tops: EquipmentRow[] = [];
  for (const row of rows.values()) {
    const parent = row.asset.parent ? rows.get(row.asset.parent.id) : undefined;
    if (parent && parent !== row) parent.children.push(row);
    else tops.push(row);
  }
  const reached = new Set<number>();
  const walk = (row: EquipmentRow) => {
    if (reached.has(row.asset.id)) return;
    reached.add(row.asset.id);
    row.children.forEach(walk);
  };
  tops.forEach(walk);
  for (const row of rows.values()) {
    if (!reached.has(row.asset.id)) { row.children = []; tops.push(row); reached.add(row.asset.id); }
  }
  return tops;
}

export interface FlatEquipmentRow {
  asset: TeamAsset;
  /** 0 for a top-level item, 1 for something inside a kit, and so on. */
  depth: number;
  /** How many items sit directly inside it in this list. */
  inside: number;
  open: boolean;
}

/**
 * The tree as one list of rows, in display order. A kit's contents follow it only while it is open;
 * a folded kit still reports how many are inside.
 */
export function flattenEquipment(tree: EquipmentRow[], isOpen: (assetId: number) => boolean, depth = 0): FlatEquipmentRow[] {
  return tree.flatMap((row) => {
    const open = row.children.length > 0 && isOpen(row.asset.id);
    return [{ asset: row.asset, depth, inside: row.children.length, open }, ...(open ? flattenEquipment(row.children, isOpen, depth + 1) : [])];
  });
}

// ---------- The item form ----------
export interface AssetDraft {
  name: string;
  category: TeamAssetCategory;
  make: string;
  model: string;
  serial_number: string;
  asset_tag: string;
  /** Adding only: the first owner, and how and when it came in. After that the owner changes by transfer. */
  owner_id: number | null;
  acquired_how: TeamAcquiredHow | '';
  acquired_on: string;
  parent_id: number | null;
  condition: TeamAssetCondition;
  status: TeamAssetStatus;
  held_by_membership_id: number | null;
  held_since: string;
  held_note: string;
  /** The free text, the "Other place". Empty when a location from the list is chosen. */
  usual_location: string;
  usual_location_id: number | null;
  notes: string;
}

export function emptyAssetDraft(parentId: number | null = null): AssetDraft {
  return {
    name: '', category: 'radio', make: '', model: '', serial_number: '', asset_tag: '', owner_id: null,
    acquired_how: '', acquired_on: '', parent_id: parentId, condition: 'unknown', status: 'in_service', held_by_membership_id: null, held_since: '',
    held_note: '', usual_location: '', usual_location_id: null, notes: '',
  };
}

export function assetDraftFrom(asset: TeamAsset): AssetDraft {
  return {
    name: asset.name, category: asset.category, make: asset.make ?? '', model: asset.model ?? '',
    serial_number: asset.serial_number ?? '', asset_tag: asset.asset_tag ?? '',
    owner_id: asset.owner?.id ?? null, acquired_how: asset.acquisition?.acquired_how ?? '', acquired_on: asset.acquisition?.acquired_on ?? '',
    parent_id: asset.parent?.id ?? null, condition: asset.condition, status: asset.status,
    held_by_membership_id: asset.held_by_membership_id, held_since: asset.parent ? '' : asset.held_since ?? '',
    held_note: asset.held_note ?? '', usual_location: asset.usual_location ?? '', usual_location_id: asset.usual_location_id,
    notes: asset.notes ?? '',
  };
}

const text = (value: string) => value.trim() || null;

/**
 * What the form sends. An item inside a kit is held with the kit, so its own
 * holder fields go out empty; no holder means no holder date or note either.
 * withDetails false leaves out the fields this viewer cannot read, so saving
 * never clears a serial number or note they were not shown.
 */
export function assetFields(draft: AssetDraft, withDetails = true): TeamAssetFields {
  const holder = draft.parent_id == null ? draft.held_by_membership_id : null;
  const fields: TeamAssetFields = {
    name: draft.name.trim(), category: draft.category, make: text(draft.make), model: text(draft.model),
    serial_number: text(draft.serial_number), asset_tag: text(draft.asset_tag),
    parent_id: draft.parent_id, condition: draft.condition, status: draft.status, held_by_membership_id: holder,
    held_since: holder == null ? null : draft.held_since || null, held_note: holder == null ? null : text(draft.held_note),
    // A place from the team's list or free text, never both: the server clears the other one too.
    usual_location: draft.usual_location_id == null ? text(draft.usual_location) : null,
    usual_location_id: draft.usual_location_id, notes: text(draft.notes),
  };
  // The first owner and how it came in are sent only when one is chosen: an item with no owner stays without one.
  if (draft.owner_id != null) fields.owner_id = draft.owner_id;
  if (draft.acquired_how) fields.acquired_how = draft.acquired_how;
  if (draft.acquired_on) fields.acquired_on = draft.acquired_on;
  if (!withDetails) {
    const { serial_number: _s, notes: _n, held_note: _h, ...rest } = fields;
    return rest as TeamAssetFields;
  }
  return fields;
}

// Where an item is and who has it change only through custody (Check out, Transfer, Return...), never the edit
// form: the server refuses these in a PATCH (backend routers/teams_assets.py CUSTODY_FIELDS).
const CUSTODY_KEYS = ['parent_id', 'status', 'held_by_membership_id', 'held_since', 'held_note',
  // The owner changes by a transfer, and the acquisition facts have their own dialog on the item's page.
  'owner_id', 'acquired_how', 'acquired_on'] as const;

/** Only the fields that differ from the saved item, so two editors changing different fields don't undo each other.
 * Never the custody fields. */
export function assetPatch(asset: TeamAsset, draft: AssetDraft, withDetails = true): Partial<TeamAssetEditFields> {
  const before = assetFields(assetDraftFrom(asset), withDetails);
  const after = assetFields(draft, withDetails);
  const patch: Partial<TeamAssetEditFields> = {};
  for (const key of Object.keys(after) as (keyof TeamAssetFields)[]) {
    if ((CUSTODY_KEYS as readonly string[]).includes(key)) continue;
    if (before[key] !== after[key]) (patch as Record<string, unknown>)[key] = after[key];
  }
  return patch;
}

export function assetDraftProblem(draft: AssetDraft): string {
  return draft.name.trim() ? '' : 'Enter a name.';
}

// ---------- Filtering the register ----------
/** The quick filter chips. Retired asks the server for the retired items instead. */
export type EquipmentChip = 'all' | 'held_by_me' | 'overdue' | 'needs_repair' | 'out_for_repair' | 'missing' | 'to_recover' | 'inventory_due' | 'retired';
export const CHIP_LABELS: Record<EquipmentChip, string> = {
  all: 'All',
  held_by_me: 'Held by me',
  overdue: 'Overdue',
  needs_repair: 'Needs repair',
  out_for_repair: 'Out for repair',
  missing: 'Missing',
  to_recover: 'To recover',
  inventory_due: 'Inventory due',
  retired: 'Retired',
};
/** Shown only when they would match something: a member holding nothing has no "Held by me", and so on. */
export const OPTIONAL_CHIPS: EquipmentChip[] = ['held_by_me', 'overdue', 'to_recover', 'inventory_due'];
/** What a chip's name means, shown under the row while it is selected. */
export const CHIP_CAPTIONS: Partial<Record<EquipmentChip, string>> = {
  overdue: 'Past the due or review date of their handoff. Nothing changes until someone records a return or transfer.',
  to_recover: 'With someone who is no longer an active member, reserve or trainee.',
  inventory_due: 'Grant-funded items not counted in the last two years, or never.',
};

/** Needs repair covers both conditions that say something is wrong with it. Overdue and To recover are the server's
 * own answers (custody terms and holder_left), so they only match what this viewer may see. */
export function matchesChip(asset: TeamAsset, chip: EquipmentChip): boolean {
  if (chip === 'needs_repair') return asset.condition === 'needs_repair' || asset.condition === 'out_of_service';
  if (chip === 'out_for_repair' || chip === 'missing') return asset.status === chip;
  if (chip === 'held_by_me') return asset.held_by_me;
  if (chip === 'overdue') return Boolean(asset.custody?.overdue_since);
  if (chip === 'to_recover') return asset.holder_left;
  if (chip === 'inventory_due') return Boolean(asset.acquisition?.inventory_overdue);
  return true;
}

/** A chip name from the page's ?filter= (a Needs attention link), or 'all'. */
export function chipFromQuery(value: string | null): EquipmentChip {
  return value && value in CHIP_LABELS ? value as EquipmentChip : 'all';
}

/** Search words all appear in the name, make, model, tag, owner, place, holder or (if sent) serial number. */
export function matchesSearch(asset: TeamAsset, query: string): boolean {
  const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const haystack = [asset.name, asset.make, asset.model, asset.asset_tag, asset.owner?.name, placeText(asset),
    asset.serial_number, asset.holder?.name, asset.holder?.callsign, asset.assignment?.member?.name,
    asset.assignment?.member?.callsign].filter(Boolean).join(' ').toLocaleLowerCase();
  return words.every((word) => haystack.includes(word));
}

export function filterEquipment(items: TeamAsset[], { query, category, chip }: { query: string; category: string; chip: EquipmentChip }): TeamAsset[] {
  return items.filter((asset) => (!category || asset.category === category) && matchesChip(asset, chip) && matchesSearch(asset, query));
}
