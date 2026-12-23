import { describe, expect, it } from 'vitest';
import {
  agencyFields, agreementLine, changedFields, contactFields, contactHeading, emailProblem, emptyAgencyDraft, emptyContactDraft,
  nameProblem, telHref,
} from './teamAgencies';
import { describeTeamHistory, historyCategory } from './teamHistory';

describe('served agencies', () => {
  it('words the agreement line for staff', () => {
    expect(agreementLine({ agreement: 'MOU 2024', agreement_review_on: '2027-03-01' }, '2026-12-15'))
      .toEqual({ text: 'MOU 2024, review by Mar 1, 2027', due: false });
    expect(agreementLine({ agreement: null, agreement_review_on: '2027-03-01' }, '2026-12-15'))
      .toEqual({ text: 'Review by Mar 1, 2027', due: false });
    expect(agreementLine({ agreement: 'MOU 2024', agreement_review_on: '2026-03-01' }, '2026-12-15'))
      .toEqual({ text: 'MOU 2024, review was due Mar 1, 2026', due: true });
    expect(agreementLine({ agreement: 'Shelter procedure', agreement_review_on: null }).text).toBe('Shelter procedure');
    // A member is sent neither, so the line is empty.
    expect(agreementLine({ agreement: null, agreement_review_on: null }).text).toBe('');
  });

  it('heads a contact with the name and title', () => {
    expect(contactHeading({ name: 'Dana Smith', title: 'Director' })).toBe('Dana Smith, Director');
    expect(contactHeading({ name: 'Dana Smith', title: null })).toBe('Dana Smith');
  });

  it('dials the number only', () => {
    expect(telHref('(207) 555-0142')).toBe('tel:2075550142');
    expect(telHref('+1 207 555 0142 x12')).toBe('tel:+12075550142');
    expect(telHref('207-555-0142 ext. 4')).toBe('tel:2075550142');
  });

  it('sends notes and the agreement only for staff, and blanks as null', () => {
    const draft = { ...emptyAgencyDraft(), name: ' County EMA ', agreement: ' ', notes: 'Side door' };
    // Who may activate the team is on the list every member reads, so it is not a staff field.
    const unsaid = { activation_by: null, mission_scope: null, reporting_chain: null, acceptor_ids: [] };
    expect(agencyFields(draft, false)).toEqual({ name: 'County EMA', kind: 'emergency_management', ...unsaid });
    expect(agencyFields(draft, true)).toEqual({ name: 'County EMA', kind: 'emergency_management', ...unsaid, agreement: null, agreement_review_on: null, notes: 'Side door' });
    const contact = { ...emptyContactDraft(), name: 'Dana', contact_role: 'primary' as const, phone: '207-555-0142', notes: 'n' };
    expect(contactFields(contact, false)).toEqual({ name: 'Dana', title: null, contact_role: 'primary', may_activate: false, phone: '207-555-0142', phone_alt: null, email: null });
    expect(contactFields(contact, true).notes).toBe('n');
  });

  it('sends only what changed', () => {
    expect(changedFields<{ name: string; notes: string | null }>({ name: 'A', notes: null }, { name: 'A', notes: 'x' })).toEqual({ notes: 'x' });
    expect(changedFields({ name: 'A' }, { name: 'A' })).toEqual({});
    expect(changedFields({ ids: [1, 2] }, { ids: [1, 2] })).toEqual({});
    expect(changedFields({ ids: [1, 2] }, { ids: [1] })).toEqual({ ids: [1] });
  });

  it('checks the name and the email lightly', () => {
    expect(nameProblem('  ')).toBe('Enter a name.');
    expect(nameProblem('EMA')).toBeNull();
    expect(emailProblem('')).toBeNull();
    expect(emailProblem('dana@ema.example.com')).toBeNull();
    expect(emailProblem('not an address')).toBe('Enter one email address.');
  });

  it('words the history with names only, under the Agencies chip', () => {
    expect(describeTeamHistory({ action: 'agency.added', details: { agency_id: 1, name: 'County EMA' } })).toBe('Added an agency: County EMA');
    expect(describeTeamHistory({ action: 'agency.changed', details: { name: 'County EMA', fields: ['agreement_review_on', 'notes'] } }))
      .toBe('Changed an agency: County EMA (agreement review date, notes)');
    expect(describeTeamHistory({ action: 'agency.contact_changed', details: { name: 'Dana', agency: 'County EMA', fields: ['phone_alt'] } }))
      .toBe('Changed an agency contact: Dana at County EMA (second phone)');
    expect(describeTeamHistory({ action: 'agency.contact_removed', details: { name: 'Dana', agency: 'County EMA' } }))
      .toBe('Removed an agency contact: Dana at County EMA');
    expect(historyCategory('agency.contact_added')).toBe('agencies');
  });
});
