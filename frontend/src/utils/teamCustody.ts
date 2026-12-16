import type {
  TeamAckMethod, TeamAsset, TeamAssetAssignment, TeamAssetCustodyTerms, TeamCustodyEvent, TeamCustodyEventKind,
  TeamCustodyPlace, TeamLibraryPerson,
} from '../services/api';
import { parseUtc } from './dateUtils';
import { libraryDate } from './teamLibrary';

// ========== TEAM EQUIPMENT CUSTODY: WORDS AND FORM VALUES ==========
// Pure helpers for the equipment pages. The rules (who may do what, which move is allowed from where) are
// the server's: backend/app/teams/custody.py and access.py. A button shows only when the item's `actions`
// says so.

/** Callsign first, then name: how a holder is named on a handoff. */
export function personShort(person: Pick<TeamLibraryPerson, 'name' | 'callsign'> | null | undefined): string {
  if (!person) return '';
  return person.callsign || person.name || 'a member';
}

/** A handoff time in the viewer's own time zone: "Dec 9, 2026, 7:30 PM". */
export function handoffTime(value: string | null | undefined): string {
  if (!value) return '';
  const date = parseUtc(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

/** Where a place assignment points: the team location, else the typed place. */
function placeName(a: TeamAssetAssignment): string {
  if (a.location_name) return a.location_archived ? `${a.location_name} (archived)` : a.location_name;
  return a.place ?? '';
}

/**
 * One assignment in words. For an item in a kit, pass the kit's own assignment as `kitAssignment` and the
 * outermost kit as `outerKit`: "In Go-kit 2, with N1ABC". A name the viewer may not read was left out by the
 * server, so the words fall back to the kind ("With a member").
 */
export function assignmentText(a: TeamAssetAssignment | null | undefined, kitAssignment?: TeamAssetAssignment | null,
  outerKit?: { name: string } | null): string {
  if (!a) return '';
  switch (a.kind) {
    case 'member':
      return a.member ? `With ${personShort(a.member)}` : 'With a member';
    case 'location': {
      const name = placeName(a);
      if (name) return `At ${name}`;
      return a.place_hidden ? 'At a team place' : 'Place not recorded';
    }
    case 'in_kit': {
      const kit = outerKit?.name ?? a.kit?.name ?? 'a kit';
      const inner = kitAssignment ? assignmentText(kitAssignment) : '';
      const lower = inner && !['Place not recorded', 'At a team place'].includes(inner) ? inner.charAt(0).toLowerCase() + inner.slice(1) : '';
      return lower ? `In ${kit}, ${lower}` : `In ${kit}`;
    }
    case 'out_for_repair':
      return a.place ? `Out for repair at ${a.place}` : 'Out for repair';
    case 'missing':
      return 'Missing';
    default:
      return '';
  }
}

/** The assignment line for a register row or card. */
export function assetAssignmentText(asset: Pick<TeamAsset, 'assignment' | 'kit_assignment' | 'outer_kit'>): string {
  return assignmentText(asset.assignment, asset.kit_assignment, asset.outer_kit);
}

/** "Due Dec 20, 2026", "Ongoing, review Jan 5, 2027", or '' when there is neither. */
export function dueText(terms: TeamAssetCustodyTerms | null | undefined): string {
  if (!terms) return '';
  if (terms.due_on) return `Due ${libraryDate(terms.due_on)}`;
  if (terms.ongoing) return terms.review_on ? `Ongoing, review ${libraryDate(terms.review_on)}` : 'Ongoing';
  return '';
}

export const ACK_LABELS: Record<TeamAckMethod, string> = {
  in_app: 'in the app',
  phone: 'by phone',
  in_person: 'in person',
  paper: 'on paper',
};
/** The ways staff record an acknowledgment for someone (the holder's own is always in the app). */
export const STAFF_ACK_METHODS: Exclude<TeamAckMethod, 'in_app'>[] = ['phone', 'in_person', 'paper'];
export const STAFF_ACK_LABELS: Record<Exclude<TeamAckMethod, 'in_app'>, string> = {
  phone: 'By phone', in_person: 'In person', paper: 'On paper',
};

/** "Acknowledged in the app, Dec 9, 2026", "Not acknowledged yet", or '' when the handoff asks for none. */
export function ackText(terms: Pick<TeamAssetCustodyTerms, 'acknowledgment' | 'acknowledged_at' | 'acknowledgment_pending'> | null | undefined): string {
  if (!terms) return '';
  if (terms.acknowledgment) {
    const when = terms.acknowledged_at ? `, ${libraryDate(terms.acknowledged_at)}` : '';
    return `Acknowledged ${ACK_LABELS[terms.acknowledgment]}${when}`;
  }
  return terms.acknowledgment_pending ? 'Not acknowledged yet' : '';
}

export const EVENT_KIND_LABELS: Record<TeamCustodyEventKind, string> = {
  initial: 'Registered',
  checkout: 'Checked out',
  transfer: 'Transferred',
  return: 'Returned',
  to_repair: 'Sent for repair',
  from_repair: 'Back from repair',
  missing: 'Marked missing',
  found: 'Found',
  correction: 'Record corrected',
  problem: 'Problem reported',
};

/** The heading of one timeline row: "Checked out" (or "Registered, from the register before custody history"). */
export function eventTitle(event: Pick<TeamCustodyEvent, 'kind' | 'from_register' | 'via_kit'>): string {
  const base = event.from_register ? 'From the register before custody history' : EVENT_KIND_LABELS[event.kind];
  return event.via_kit ? `${base} with ${event.via_kit.name}` : base;
}

/** "From At EMA office to With N1ABC" in plain words: "EMA office → N1ABC". */
export function eventMove(event: Pick<TeamCustodyEvent, 'from_assignment' | 'to_assignment' | 'kind'>): string {
  if (event.kind === 'problem') return '';
  const from = assignmentText(event.from_assignment);
  const to = assignmentText(event.to_assignment);
  return [from, to].filter(Boolean).join(' → ');
}

/** The kit's expected items that were already away, leaving out what this return recorded as not back. */
export function awayNotReturned(manifest: NonNullable<TeamCustodyEvent['manifest']>) {
  return manifest.away.filter((item) => !manifest.not_back.includes(item.id));
}

/** "4 items", or "4 items, 1 away" for a kit's handoff. */
export function manifestSummary(event: Pick<TeamCustodyEvent, 'manifest'>): string {
  const manifest = event.manifest;
  if (!manifest) return '';
  const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  const parts = [count(manifest.present.length, 'item', 'items')];
  // On a return, what did not come back is also away (recorded missing); count it once, as not back.
  const away = awayNotReturned(manifest);
  if (away.length) parts.push(`${away.length} away`);
  if (manifest.not_back.length) parts.push(`${manifest.not_back.length} not back`);
  return parts.join(', ');
}

/** A retry key for one dialog: a new one each time the dialog opens, the same on every retry from it. */
export function newRequestId(): string {
  const bytes = new Uint8Array(16);
  globalThis.crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

/** The value for a datetime-local box: now, in the viewer's own time, to the minute. */
export function localNowInput(now: Date = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

/** A datetime-local value as the server wants it (a UTC instant), or null when left empty. */
export function inputToInstant(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

// ---------- Where an item goes ----------
export type PlaceChoice = 'location' | 'member' | 'in_kit';
export interface PlaceDraft {
  kind: PlaceChoice;
  membershipId: number | null;
  /** A team location's id, or 'other' for typed text. */
  locationId: number | 'other' | null;
  place: string;
  kitId: number | null;
}
export const emptyPlace = (kind: PlaceChoice = 'location'): PlaceDraft => ({ kind, membershipId: null, locationId: null, place: '', kitId: null });

/** What is missing from a destination before it can be sent, or ''. */
export function placeProblem(draft: PlaceDraft): string {
  if (draft.kind === 'member' && draft.membershipId == null) return 'Choose the member.';
  if (draft.kind === 'in_kit' && draft.kitId == null) return 'Choose the kit.';
  if (draft.kind === 'location') {
    if (draft.locationId == null) return 'Choose a location or Other place.';
    if (draft.locationId === 'other' && !draft.place.trim()) return 'Type the place.';
  }
  return '';
}

export function placeTarget(draft: PlaceDraft): TeamCustodyPlace {
  if (draft.kind === 'member') return { kind: 'member', membership_id: draft.membershipId };
  if (draft.kind === 'in_kit') return { kind: 'in_kit', kit_id: draft.kitId };
  return draft.locationId === 'other' || draft.locationId == null
    ? { kind: 'location', place: draft.place.trim() || null }
    : { kind: 'location', location_id: draft.locationId };
}

// ---------- Due or ongoing ----------
export interface TermsDraft { purpose: string; mode: 'none' | 'due' | 'ongoing'; dueOn: string; reviewOn: string }
export const emptyTerms = (): TermsDraft => ({ purpose: '', mode: 'none', dueOn: '', reviewOn: '' });

export function termsFields(draft: TermsDraft) {
  return {
    purpose: draft.purpose.trim() || null,
    due_on: draft.mode === 'due' && draft.dueOn ? draft.dueOn : null,
    ongoing: draft.mode === 'ongoing',
    review_on: draft.mode === 'ongoing' && draft.reviewOn ? draft.reviewOn : null,
  };
}

// ---------- A kit's return ----------
/** Every item inside the kit at any depth, from the item list (each names its parent). Outermost first. */
export function kitContents<T extends { id: number; parent: { id: number } | null }>(items: T[], kitId: number): T[] {
  const out: T[] = [];
  let level = [kitId];
  const seen = new Set(level);
  while (level.length) {
    const next: number[] = [];
    for (const item of items) {
      if (item.parent && level.includes(item.parent.id) && !seen.has(item.id)) {
        seen.add(item.id);
        out.push(item);
        next.push(item.id);
      }
    }
    level = next;
  }
  return out;
}

/** Unticking a kit's box unticks everything inside it: it cannot come back without the kit it is in. */
export function toggleCameBack<T extends { id: number; parent: { id: number } | null }>(
  items: T[], cameBack: Set<number>, id: number,
): Set<number> {
  const next = new Set(cameBack);
  if (next.has(id)) {
    next.delete(id);
    for (const inside of kitContents(items, id)) next.delete(inside.id);
  } else {
    next.add(id);
    // Ticking something inside a kit ticks the kits it is in.
    const byId = new Map(items.map((i) => [i.id, i]));
    let parent = byId.get(id)?.parent;
    while (parent && byId.has(parent.id) && !next.has(parent.id)) {
      next.add(parent.id);
      parent = byId.get(parent.id)?.parent;
    }
  }
  return next;
}
