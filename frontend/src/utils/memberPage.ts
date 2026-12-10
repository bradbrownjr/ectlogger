import type { TeamDisposition, TeamMemberResponse, TeamMembershipUpdate, TeamStage } from '../services/api';

// ========== MEMBER PAGE: STAFF FIELDS SAVED BY THE PAGE'S ONE SAVE ==========
// Stage, membership dates and the staff note are edited on the Staff tab and saved by the page's
// footer Save with the profile. They are separate routes on the server (membership and staff note
// check the record's version, the profile its profile version), so the page calls them in turn.

export const MEMBERSHIP_KEYS = ['stage', 'historical_disposition', 'historical_on', 'joined_on'] as const;
export type StaffKey = typeof MEMBERSHIP_KEYS[number] | 'staff_note';
/** Unsaved staff field values, as typed. A key is present only while it differs from the record. */
export type StaffDraft = Partial<Record<StaffKey, string>>;

type Saved = Pick<TeamMemberResponse, StaffKey>;

/** A staff field with its unsaved change applied, as the text a field shows ('' for none). */
export function staffValue(member: Saved, draft: StaffDraft, key: StaffKey): string {
  return key in draft ? draft[key] ?? '' : member[key] ?? '';
}

/** The draft after a change to one field; a value back at the saved one leaves the draft. */
export function setStaffDraft(member: Saved, draft: StaffDraft, key: StaffKey, value: string): StaffDraft {
  const next = { ...draft };
  if (value === (member[key] ?? '')) delete next[key]; else next[key] = value;
  return next;
}

const membershipDrafted = (draft: StaffDraft) => MEMBERSHIP_KEYS.some((key) => key in draft);

/** True while a stage change to Former lacks its reason or date, which the server requires. */
export function membershipIncomplete(member: Saved, draft: StaffDraft): boolean {
  if (!membershipDrafted(draft) || staffValue(member, draft, 'stage') !== 'historical') return false;
  return !staffValue(member, draft, 'historical_disposition') || !staffValue(member, draft, 'historical_on');
}

/** The membership request body (without its version), or null when nothing on it changed. */
export function membershipUpdate(member: Saved, draft: StaffDraft): Omit<TeamMembershipUpdate, 'version'> | null {
  if (!membershipDrafted(draft)) return null;
  const stage = staffValue(member, draft, 'stage') as TeamStage;
  return {
    stage,
    // The reason and date belong only to a former member.
    ...(stage === 'historical' ? {
      historical_disposition: (staffValue(member, draft, 'historical_disposition') || null) as TeamDisposition | null,
      historical_on: staffValue(member, draft, 'historical_on') || null,
    } : {}),
    joined_on: staffValue(member, draft, 'joined_on') || null,
  };
}

/** The staff note request body (without its version), or null when the note did not change. */
export function staffNoteUpdate(draft: StaffDraft): { staff_note: string | null } | null {
  if (!('staff_note' in draft)) return null;
  const note = draft.staff_note ?? '';
  return { staff_note: note.trim() ? note : null };
}

// ========== HEADER SUMMARY ==========
/** Joined date, unit number and current titles, for the one summary line under the name. Each
 * appears only when the API sent it and it holds a value. */
export function headerFacts(
  member: Pick<TeamMemberResponse, 'joined_on' | 'unit_number' | 'titles'>, formatDate: (value: string) => string,
): string[] {
  const facts: string[] = [];
  if (member.joined_on) facts.push(`Joined ${formatDate(member.joined_on)}`);
  if (member.unit_number != null) facts.push(`Unit ${member.unit_number}`);
  if (member.titles?.length) facts.push(member.titles.join(', '));
  return facts;
}
