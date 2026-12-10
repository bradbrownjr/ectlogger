import type { TeamIssuedItem, TeamIssuedItemKind } from '../services/api';

// ========== ISSUED ITEMS ==========
// Pure helpers for the Issued items section of a member's record (backend/app/teams/issued_items.py
// holds the same lists and rules).

export const ISSUED_KIND_LABELS: Record<TeamIssuedItemKind, string> = {
  id_badge: 'ID badge',
  uniform_shirt: 'Uniform shirt',
  vest: 'Safety vest',
  helmet: 'Helmet',
  door_access: 'Door access',
  kit: 'Team kit',
  other: 'Other',
};

/** Kinds that take a size, and kinds that take a badge or card number. */
export const SIZED_KINDS: readonly TeamIssuedItemKind[] = ['uniform_shirt', 'vest', 'helmet'];
export const NUMBERED_KINDS: readonly TeamIssuedItemKind[] = ['id_badge', 'door_access'];
/** Sizes offered on the form. Any other short text is accepted too. */
export const SIZES = ['XS', 'S', 'M', 'L', 'XL', '2XL', '3XL', '4XL'] as const;

export const issuedKindLabel = (kind: string) => ISSUED_KIND_LABELS[kind as TeamIssuedItemKind] ?? kind;

/** One line for an item: "Uniform shirt · L · issued Mar 4, 2026" or "Door access · EOC side door ·
 * returned Jun 1, 2026". A returned item names its return date; an unknown issue date says so. */
export function issuedItemLine(item: Pick<TeamIssuedItem, 'kind' | 'name' | 'size' | 'number' | 'issued_on' | 'returned_on'>,
  formatDate: (value: string) => string): string {
  const parts = [item.kind === 'other' && item.name ? item.name : issuedKindLabel(item.kind)];
  if (item.kind !== 'other' && item.name) parts.push(item.name);
  if (item.size) parts.push(item.size);
  if (item.number) parts.push(`No. ${item.number}`);
  if (item.returned_on) parts.push(`returned ${formatDate(item.returned_on)}`);
  else parts.push(item.issued_on ? `issued ${formatDate(item.issued_on)}` : 'issue date unknown');
  return parts.join(' · ');
}

/** Items still out first (oldest first), then returned ones. */
export function sortIssuedItems<T extends Pick<TeamIssuedItem, 'id' | 'returned_on'>>(items: readonly T[]): T[] {
  return [...items].sort((a, b) => Number(Boolean(a.returned_on)) - Number(Boolean(b.returned_on)) || a.id - b.id);
}

export interface IssuedItemDraft {
  kind: TeamIssuedItemKind | '';
  name: string;
  size: string;
  number: string;
  issued_on: string;
  returned_on: string;
  note: string;
}

export const emptyIssuedItemDraft = (): IssuedItemDraft => ({
  kind: '', name: '', size: '', number: '', issued_on: '', returned_on: '', note: '',
});

export function issuedItemDraft(item: TeamIssuedItem): IssuedItemDraft {
  return {
    kind: item.kind as TeamIssuedItemKind, name: item.name ?? '', size: item.size ?? '', number: item.number ?? '',
    issued_on: item.issued_on ?? '', returned_on: item.returned_on ?? '', note: item.note ?? '',
  };
}

/** What blocks saving the draft, in words, or null. Mirrors issued_items.item_problem. */
export function issuedItemProblem(draft: IssuedItemDraft): string | null {
  if (!draft.kind) return 'Choose the item.';
  if (draft.kind === 'other' && !draft.name.trim()) return 'Enter what the item is.';
  if (draft.issued_on && draft.returned_on && draft.returned_on < draft.issued_on) return 'The return date is before the issue date.';
  return null;
}

/** The request body for the draft (without version or kind): fields the kind doesn't take are left
 * out, and a blank is null, so an unknown issue date stays unknown. */
export function issuedItemBody(draft: IssuedItemDraft) {
  const kind = draft.kind as TeamIssuedItemKind;
  const text = (value: string) => value.trim() || null;
  return {
    name: text(draft.name),
    size: SIZED_KINDS.includes(kind) ? text(draft.size) : null,
    number: NUMBERED_KINDS.includes(kind) ? text(draft.number) : null,
    issued_on: draft.issued_on || null,
    returned_on: draft.returned_on || null,
    note: text(draft.note),
  };
}
