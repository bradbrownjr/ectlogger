import type {
  TeamAcquiredHow, TeamAssetAcquisition, TeamAssetDonation, TeamAssetOwner, TeamAssetOwnerFields, TeamAssetOwnerRef,
  TeamDisposalReason, TeamExemptStatus, TeamInsured, TeamOwnerKind, TeamOwnershipEvent,
} from '../services/api';
import { libraryDate } from './teamLibrary';

// ========== TEAM EQUIPMENT OWNERS, OWNERSHIP AND DONATIONS: WORDS AND FORM VALUES ==========
// Pure helpers for the owners page, the item page's Ownership and value section and the letter page. The
// rules (who may read or record what, which chain of rows is legal, when Form 8282 is due) are the
// server's: backend app/teams/ownership.py and access.py. Money is whole cents everywhere.

export const OWNER_KIND_LABELS: Record<TeamOwnerKind, string> = {
  agency: 'Agency',
  organization: 'Organization',
  member: 'Member',
  other: 'Other',
};
export const OWNER_KINDS = Object.keys(OWNER_KIND_LABELS) as TeamOwnerKind[];

export const EXEMPT_LABELS: Record<TeamExemptStatus, string> = {
  yes: 'Yes, 501(c)(3)',
  pending: 'Applied for',
  no: 'No',
};

export const ACQUIRED_LABELS: Record<TeamAcquiredHow, string> = {
  purchased: 'Purchased',
  donated: 'Donated',
  grant_funded: 'Grant-funded',
  on_loan: 'On loan',
  transferred_in: 'Transferred in',
  unknown: 'Not known',
};
export const ACQUIRED_HOWS = Object.keys(ACQUIRED_LABELS) as TeamAcquiredHow[];

export const INSURED_LABELS: Record<TeamInsured, string> = { yes: 'Yes', no: 'No', unknown: 'Not known' };

export const DISPOSAL_LABELS: Record<TeamDisposalReason, string> = {
  sold: 'Sold',
  scrapped: 'Scrapped',
  returned: 'Returned',
  given_away: 'Given away',
  consumed_distributed: 'Used up or handed out for the team\'s purpose',
};
export const DISPOSAL_REASONS = Object.keys(DISPOSAL_LABELS) as TeamDisposalReason[];

// ---------- Money ----------
/** "$1,234.50", or "" when there is no amount. */
export function moneyText(cents: number | null | undefined): string {
  if (cents == null) return '';
  return (cents / 100).toLocaleString('en-US', { style: 'currency', currency: 'USD' });
}

/** What the form shows for an amount: "1234.50", or "" for none. */
export function centsToInput(cents: number | null | undefined): string {
  return cents == null ? '' : (cents / 100).toFixed(2);
}

/** A typed amount in dollars as whole cents. Blank is null (not recorded); anything else that is not a
 * plain amount with at most two decimals is NaN, which the form reports as a problem. */
export function inputToCents(value: string): number | null {
  const text = value.trim().replace(/^\$/, '').replace(/,/g, '');
  if (!text) return null;
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return Number.NaN;
  return Math.round(Number(text) * 100);
}

export const MONEY_PROBLEM = 'Enter an amount in dollars, such as 125.50.';

// ---------- Owners ----------
/** The owner's line in a list: its type, and "nonprofit" when it is one. */
export function ownerKindText(owner: Pick<TeamAssetOwnerRef, 'kind'> & { is_nonprofit?: boolean | null }): string {
  return owner.is_nonprofit ? `${OWNER_KIND_LABELS[owner.kind]}, nonprofit` : OWNER_KIND_LABELS[owner.kind];
}

export interface OwnerDraft {
  name: string;
  kind: TeamOwnerKind;
  agency_id: number | null;
  membership_id: number | null;
  is_nonprofit: boolean;
  exempt_501c3: TeamExemptStatus | '';
  exempt_effective_on: string;
  ein: string;
  address: string;
  notes: string;
}

export const emptyOwnerDraft = (): OwnerDraft => ({
  name: '', kind: 'organization', agency_id: null, membership_id: null, is_nonprofit: false, exempt_501c3: '',
  exempt_effective_on: '', ein: '', address: '', notes: '',
});

export function ownerDraftFrom(owner: TeamAssetOwner): OwnerDraft {
  return {
    name: owner.name, kind: owner.kind, agency_id: owner.agency_id ?? null, membership_id: owner.membership_id ?? null,
    is_nonprofit: Boolean(owner.is_nonprofit), exempt_501c3: owner.exempt_501c3 ?? '',
    exempt_effective_on: owner.exempt_effective_on ?? '', ein: owner.ein ?? '', address: owner.address ?? '', notes: owner.notes ?? '',
  };
}

const text = (value: string) => value.trim() || null;
export const EIN_PATTERN = /^\d{2}-\d{7}$/;

/** What is wrong with the owner form, or "". The server checks every rule again. */
export function ownerDraftProblem(draft: OwnerDraft): string {
  if (!draft.name.trim()) return 'Enter a name.';
  if (draft.ein.trim() && !EIN_PATTERN.test(draft.ein.trim())) return 'An EIN is two digits, a dash and seven digits, such as 12-3456789.';
  return '';
}

/** What the form sends. Nonprofit details go only with an organization, so another type sends them empty. */
export function ownerFields(draft: OwnerDraft, withDetails = true): Partial<TeamAssetOwnerFields> & Pick<TeamAssetOwnerFields, 'name' | 'kind'> {
  const organization = draft.kind === 'organization';
  const fields: Partial<TeamAssetOwnerFields> & Pick<TeamAssetOwnerFields, 'name' | 'kind'> = {
    name: draft.name.trim(), kind: draft.kind,
    agency_id: draft.kind === 'agency' ? draft.agency_id : null,
    membership_id: draft.kind === 'member' ? draft.membership_id : null,
  };
  if (withDetails) {
    fields.is_nonprofit = organization && draft.is_nonprofit;
    fields.exempt_501c3 = organization && draft.is_nonprofit ? (draft.exempt_501c3 || null) : null;
    fields.exempt_effective_on = organization && draft.is_nonprofit ? draft.exempt_effective_on || null : null;
    fields.ein = organization ? text(draft.ein) : null;
    fields.address = organization ? text(draft.address) : null;
    fields.notes = text(draft.notes);
  }
  return fields;
}

/** Only what differs from the saved owner, so two editors changing different fields do not undo each other. */
export function ownerPatch(owner: TeamAssetOwner, draft: OwnerDraft, withDetails = true): Partial<TeamAssetOwnerFields> {
  const before = ownerFields(ownerDraftFrom(owner), withDetails);
  const after = ownerFields(draft, withDetails);
  const patch: Record<string, unknown> = {};
  for (const key of Object.keys(after) as (keyof typeof after)[]) {
    if (before[key] !== after[key]) patch[key] = after[key];
  }
  return patch as Partial<TeamAssetOwnerFields>;
}

// ---------- The ownership history in words ----------
/** One row's title: "Acquired by Example County EMA", "Transferred to ...", "Disposed of: sold". */
export function eventTitle(event: TeamOwnershipEvent): string {
  if (event.kind === 'disposed') {
    return event.disposal_reason ? `Disposed of: ${DISPOSAL_LABELS[event.disposal_reason].toLowerCase()}` : 'Disposed of';
  }
  const to = event.to_owner?.name ?? 'an owner no longer listed';
  return event.kind === 'acquired' ? `Acquired by ${to}` : `Transferred to ${to}`;
}

/** The second line of a row: who it came from, the date and any sale price. */
export function eventDetail(event: TeamOwnershipEvent): string {
  return [
    event.kind === 'transferred' && event.from_owner ? `From ${event.from_owner.name}` : '',
    event.happened_on ? libraryDate(event.happened_on) : event.from_register ? 'Date not recorded' : '',
    event.sale_price_cents != null ? `Sold for ${moneyText(event.sale_price_cents)}` : '',
  ].filter(Boolean).join(' · ');
}

/** The small print under a row: where the row came from, and whether it was corrected. */
export function eventSource(event: TeamOwnershipEvent): string {
  return [
    event.from_register ? 'From the register before ownership history' : event.recorded_by ? `Recorded by ${event.recorded_by}` : '',
    event.corrected_by_event_id ? 'Corrected later' : '',
    event.corrects_event_id ? 'Corrects an earlier entry' : '',
  ].filter(Boolean).join(' · ');
}

/** An older row that a later correction replaces: shown struck through, never hidden. */
export const isReplaced = (event: TeamOwnershipEvent) => event.corrected_by_event_id != null;

// ---------- The acquisition facts ----------
/** The "Ownership and value" facts as label and value pairs, leaving out anything not recorded. */
export function acquisitionFacts(a: TeamAssetAcquisition): { label: string; value: string }[] {
  const facts: { label: string; value: string | null | undefined }[] = [
    { label: 'Acquired', value: [a.acquired_how ? ACQUIRED_LABELS[a.acquired_how] : '', a.acquired_on ? libraryDate(a.acquired_on) : '',
      a.acquired_from ? `from ${a.acquired_from}` : ''].filter(Boolean).join(', ') },
    { label: 'Cost', value: moneyText(a.cost_cents) },
    { label: 'Replacement value', value: moneyText(a.replacement_value_cents) },
    { label: 'Insured', value: a.insured ? [INSURED_LABELS[a.insured], a.insured_note].filter(Boolean).join(': ') : '' },
    { label: 'Funding source', value: a.funding_source },
    { label: 'Award number', value: a.award_number },
    { label: 'Federal share', value: a.federal_share_percent != null ? `${a.federal_share_percent}%` : '' },
    { label: 'Last inventory', value: a.last_inventory_on ? libraryDate(a.last_inventory_on) : '' },
  ];
  return facts.filter((f): f is { label: string; value: string } => Boolean(f.value));
}

/** "Inventory due": a grant-funded item with no inventory date, or one over two years old. */
export const INVENTORY_NOTE = 'Grant-funded equipment is counted at least every two years (2 CFR 200.313(d)(2)).';

// ---------- Donations ----------
/** The donor as the record names them. */
export const donorName = (donation: TeamAssetDonation): string => donation.donor.name || 'A donor';

/** Where the letter is, and what to say about its state. */
export function donationStatusLines(donation: TeamAssetDonation): { text: string; warn?: boolean }[] {
  const lines: { text: string; warn?: boolean }[] = [];
  if (donation.letter_available) {
    lines.push(donation.acknowledgment_sent_on
      ? { text: `Acknowledgment letter sent ${libraryDate(donation.acknowledgment_sent_on)}` }
      : { text: 'Acknowledgment letter not sent yet', warn: true });
  }
  if (donation.form_8282_due_on) {
    lines.push(donation.form_8282_filed_on
      ? { text: `Form 8282 filed ${libraryDate(donation.form_8282_filed_on)}` }
      : { text: `Form 8282 due by ${libraryDate(donation.form_8282_due_on)}`, warn: true });
  }
  return lines;
}

/** A donation can be recorded on an acquired row of an item that was donated or whose way in is not known. */
export function mayAddDonation(event: TeamOwnershipEvent, acquiredHow: TeamAcquiredHow | null | undefined): boolean {
  return event.kind === 'acquired' && event.donation == null && event.corrected_by_event_id == null
    && (acquiredHow === 'donated' || acquiredHow == null || acquiredHow === 'unknown');
}

export const todayInput = (): string => {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
};

/** The owner line on an item: its owner, or why it has none (a disposed or retired item has no current owner). */
export function ownerLine(asset: { owner: { name: string } | null; retired: boolean }): string {
  if (asset.owner) return `Owner: ${asset.owner.name}`;
  return asset.retired ? 'No current owner' : 'Owner not recorded';
}
