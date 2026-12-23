import type {
  TeamAgency, TeamAgencyContact, TeamAgencyContactFields, TeamAgencyContactRole, TeamAgencyFields, TeamAgencyKind,
} from '../services/api';
import { libraryDate, reviewDue } from './teamLibrary';

// ========== SERVED AGENCIES ==========
// Pure helpers for the Agencies page (pages/teams/TeamAgencies.tsx). backend/app/teams/agencies.py holds the
// same lists; who reads which field is the server's call (notes and the agreement come only to agency staff).

export const AGENCY_KINDS: readonly TeamAgencyKind[] = [
  'emergency_management', 'public_safety', 'health_hospital', 'shelter_relief', 'government', 'other',
];

export const AGENCY_KIND_LABELS: Record<TeamAgencyKind, string> = {
  emergency_management: 'Emergency management',
  public_safety: 'Public safety',
  health_hospital: 'Health or hospital',
  shelter_relief: 'Shelter or relief',
  government: 'Government',
  other: 'Other',
};

export const CONTACT_ROLE_LABELS: Record<TeamAgencyContactRole, string> = { primary: 'Primary', alternate: 'Alternate' };

export const agencyKindLabel = (kind: string) => AGENCY_KIND_LABELS[kind as TeamAgencyKind] ?? kind;

/** The agreement line for staff: "MOU 2024, review by Mar 1, 2027", "review was due Mar 1, 2026" once the date has
 * passed, or "" when neither is recorded. `due` says whether to flag it. */
export function agreementLine(agency: Pick<TeamAgency, 'agreement' | 'agreement_review_on'>, today?: string): { text: string; due: boolean } {
  const due = reviewDue(agency.agreement_review_on, today);
  const review = agency.agreement_review_on
    ? `${due ? 'review was due' : 'review by'} ${libraryDate(agency.agreement_review_on)}` : '';
  const text = [agency.agreement, review].filter(Boolean).join(', ');
  return { text: text.charAt(0).toUpperCase() + text.slice(1), due };
}

/** "Dana Smith, Director": the name, then the title when there is one. */
export const contactHeading = (contact: Pick<TeamAgencyContact, 'name' | 'title'>) =>
  [contact.name, contact.title].filter(Boolean).join(', ');

// ---------- Forms ----------

export type AgencyDraft = {
  name: string; kind: TeamAgencyKind; agreement: string; agreement_review_on: string; activation_by: string; mission_scope: string;
  reporting_chain: string; acceptor_ids: number[]; notes: string;
};
export type ContactDraft = {
  name: string; title: string; contact_role: TeamAgencyContactRole | ''; may_activate: boolean; phone: string; phone_alt: string; email: string; notes: string;
};

export const emptyAgencyDraft = (): AgencyDraft => ({
  name: '', kind: 'emergency_management', agreement: '', agreement_review_on: '', activation_by: '', mission_scope: '', reporting_chain: '',
  acceptor_ids: [], notes: '',
});
export const emptyContactDraft = (): ContactDraft => ({ name: '', title: '', contact_role: '', may_activate: false, phone: '', phone_alt: '', email: '', notes: '' });

export const agencyDraftFrom = (agency: TeamAgency): AgencyDraft => ({
  name: agency.name, kind: agency.kind, agreement: agency.agreement ?? '', agreement_review_on: agency.agreement_review_on ?? '',
  activation_by: agency.activation_by ?? '', mission_scope: agency.mission_scope ?? '', reporting_chain: agency.reporting_chain ?? '',
  acceptor_ids: agency.acceptors?.map((person) => person.membership_id) ?? [], notes: agency.notes ?? '',
});

export const contactDraftFrom = (contact: TeamAgencyContact): ContactDraft => ({
  name: contact.name, title: contact.title ?? '', contact_role: contact.contact_role ?? '', may_activate: contact.may_activate, phone: contact.phone ?? '',
  phone_alt: contact.phone_alt ?? '', email: contact.email ?? '', notes: contact.notes ?? '',
});

const blank = (value: string) => value.trim() || null;

/** The fields to send. Notes and the agreement only when this viewer may see them, so a save never clears what it
 * was not sent. */
export function agencyFields(draft: AgencyDraft, withNotes: boolean): Partial<TeamAgencyFields> & Pick<TeamAgencyFields, 'name'> {
  const fields: Partial<TeamAgencyFields> & Pick<TeamAgencyFields, 'name'> = {
    name: draft.name.trim(), kind: draft.kind, activation_by: blank(draft.activation_by), mission_scope: blank(draft.mission_scope),
    reporting_chain: blank(draft.reporting_chain), acceptor_ids: draft.acceptor_ids,
  };
  if (withNotes) {
    fields.agreement = blank(draft.agreement);
    fields.agreement_review_on = draft.agreement_review_on || null;
    fields.notes = blank(draft.notes);
  }
  return fields;
}

export function contactFields(draft: ContactDraft, withNotes: boolean): Partial<TeamAgencyContactFields> & Pick<TeamAgencyContactFields, 'name'> {
  const fields: Partial<TeamAgencyContactFields> & Pick<TeamAgencyContactFields, 'name'> = {
    name: draft.name.trim(), title: blank(draft.title), contact_role: draft.contact_role || null, may_activate: draft.may_activate,
    phone: blank(draft.phone), phone_alt: blank(draft.phone_alt), email: blank(draft.email),
  };
  if (withNotes) fields.notes = blank(draft.notes);
  return fields;
}

/** Only what changed, for a PATCH. */
export function changedFields<T extends object>(before: Partial<T>, after: Partial<T>): Partial<T> {
  return Object.fromEntries(Object.entries(after).filter(([key, value]) => {
    const was = (before as Record<string, unknown>)[key];
    return Array.isArray(value) ? JSON.stringify(value) !== JSON.stringify(was) : was !== value;
  })) as Partial<T>;
}

export const nameProblem = (name: string) => (name.trim() ? null : 'Enter a name.');

/** A light check before sending; the server checks the address properly. */
export const emailProblem = (email: string) => (!email.trim() || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ? null : 'Enter one email address.');

/** A tel: link keeps only the digits and a leading plus, so "207-555-0142 x12" still dials the number. */
export function telHref(phone: string): string {
  const main = phone.split(/\s*(?:x|ext\.?)\s*\d+$/i)[0];
  const digits = main.replace(/[^\d+]/g, '').replace(/(?!^)\+/g, '');
  return `tel:${digits}`;
}
