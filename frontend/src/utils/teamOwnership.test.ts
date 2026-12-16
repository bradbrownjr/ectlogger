import { describe, expect, it } from 'vitest';
import type { TeamAssetAcquisition, TeamAssetDonation, TeamAssetOwner, TeamOwnershipEvent } from '../services/api';
import {
  acquisitionFacts, centsToInput, donationStatusLines, emptyOwnerDraft, eventDetail, eventSource, eventTitle, inputToCents, mayAddDonation,
  moneyText, ownerDraftFrom, ownerDraftProblem, ownerFields, ownerLine, ownerPatch,
} from './teamOwnership';

const event = (extra: Partial<TeamOwnershipEvent> = {}): TeamOwnershipEvent => ({
  id: 1, kind: 'acquired', corrects_event_id: null, corrected_by_event_id: null, from_owner: null,
  to_owner: { id: 2, name: 'Example County EMA', kind: 'agency', archived: false }, happened_on: '2026-03-04',
  recorded_at: '2026-12-01T00:00:00+00:00', recorded_by: 'N1ABC', note: null, disposal_reason: null, sale_price_cents: null,
  document: null, from_register: false, donation: null, ...extra,
});
const donation = (extra: Partial<TeamAssetDonation> = {}): TeamAssetDonation => ({
  id: 1, event_id: 1, asset: { id: 1, name: 'Radio' }, donor: { membership_id: null, name: 'Dora Donor', address: null },
  received_on: '2026-03-04', description: 'Handheld', condition: null, stated_value_cents: null, owner: null,
  acknowledgment_sent_on: null, section_b_signed: false, stated_500_or_less: false, form_8282_due_on: null,
  form_8282_filed_on: null, letter_available: false, version: 1, ...extra,
});

describe('money', () => {
  it('reads dollars as whole cents', () => {
    expect(inputToCents('125')).toBe(12500);
    expect(inputToCents('$1,234.50')).toBe(123450);
    expect(inputToCents('  ')).toBeNull();
    expect(inputToCents('0.1')).toBe(10);
  });
  it('refuses anything that is not a plain amount', () => {
    expect(Number.isNaN(inputToCents('12.345'))).toBe(true);
    expect(Number.isNaN(inputToCents('-5'))).toBe(true);
    expect(Number.isNaN(inputToCents('abc'))).toBe(true);
  });
  it('shows cents back as dollars', () => {
    expect(centsToInput(12550)).toBe('125.50');
    expect(centsToInput(null)).toBe('');
    expect(moneyText(123450)).toBe('$1,234.50');
    expect(moneyText(null)).toBe('');
  });
});

describe('owner form', () => {
  it('needs a name and a well-formed EIN', () => {
    expect(ownerDraftProblem(emptyOwnerDraft())).toBe('Enter a name.');
    expect(ownerDraftProblem({ ...emptyOwnerDraft(), name: 'Club', ein: '123456789' })).toMatch(/EIN/);
    expect(ownerDraftProblem({ ...emptyOwnerDraft(), name: 'Club', ein: '00-0000000' })).toBe('');
  });
  it('sends the nonprofit details only for a nonprofit organization', () => {
    const club = { ...emptyOwnerDraft(), name: 'Club', is_nonprofit: true, exempt_501c3: 'yes' as const, ein: '00-0000000', address: '1 Example Road' };
    expect(ownerFields(club)).toMatchObject({ is_nonprofit: true, exempt_501c3: 'yes', ein: '00-0000000', address: '1 Example Road' });
    // Changing the type to an agency clears them, so a stale EIN is never kept on an agency.
    expect(ownerFields({ ...club, kind: 'agency' })).toMatchObject({ is_nonprofit: false, exempt_501c3: null, ein: null, address: null });
    // A viewer who was not shown the details never sends them, so saving cannot clear them.
    expect('ein' in ownerFields(club, false)).toBe(false);
  });
  it('patches only what changed', () => {
    const saved: TeamAssetOwner = { id: 1, name: 'Club', kind: 'organization', archived: false, is_nonprofit: false, version: 3 };
    expect(ownerPatch(saved, { ...ownerDraftFrom(saved), name: 'Example Club' })).toEqual({ name: 'Example Club' });
  });
});

describe('the ownership history in words', () => {
  it('titles each kind of row', () => {
    expect(eventTitle(event())).toBe('Acquired by Example County EMA');
    expect(eventTitle(event({ kind: 'transferred' }))).toBe('Transferred to Example County EMA');
    expect(eventTitle(event({ kind: 'disposed', to_owner: null, disposal_reason: 'sold' }))).toBe('Disposed of: sold');
  });
  it('says where a row with no date came from, and what was corrected', () => {
    expect(eventDetail(event({ happened_on: null, from_register: true }))).toBe('Date not recorded');
    expect(eventDetail(event({ kind: 'transferred', from_owner: { id: 1, name: 'Example Radio Club', kind: 'organization', archived: false } })))
      .toBe('From Example Radio Club · Mar 4, 2026');
    expect(eventDetail(event({ kind: 'disposed', sale_price_cents: 2575 }))).toBe('Mar 4, 2026 · Sold for $25.75');
    expect(eventSource(event({ from_register: true }))).toBe('From the register before ownership history');
    expect(eventSource(event({ corrected_by_event_id: 9 }))).toBe('Recorded by N1ABC · Corrected later');
  });
});

describe('the Ownership and value facts', () => {
  const base: TeamAssetAcquisition = {
    acquired_how: null, acquired_on: null, acquired_from: null, cost_cents: null, replacement_value_cents: null, insured: null,
    insured_note: null, funding_source: null, award_number: null, federal_share_percent: null, last_inventory_on: null,
    disposed_on: null, disposal_reason: null, inventory_overdue: false,
  };
  it('leaves out what is not recorded', () => {
    expect(acquisitionFacts(base)).toEqual([]);
    expect(acquisitionFacts({ ...base, acquired_how: 'purchased', acquired_on: '2026-01-02', acquired_from: 'Example Radio Shop', cost_cents: 45000 }))
      .toEqual([{ label: 'Acquired', value: 'Purchased, Jan 2, 2026, from Example Radio Shop' }, { label: 'Cost', value: '$450.00' }]);
  });
  it('shows the grant details', () => {
    const facts = acquisitionFacts({ ...base, acquired_how: 'grant_funded', funding_source: 'Example Grant', award_number: 'EX-1', federal_share_percent: 62.5 });
    expect(facts.map((f) => f.label)).toEqual(['Acquired', 'Funding source', 'Award number', 'Federal share']);
    expect(facts[facts.length - 1]?.value).toBe('62.5%');
  });
});

describe('donations', () => {
  it('reports the letter and the Form 8282 state', () => {
    expect(donationStatusLines(donation())).toEqual([]);
    expect(donationStatusLines(donation({ letter_available: true }))).toEqual([{ text: 'Acknowledgment letter not sent yet', warn: true }]);
    expect(donationStatusLines(donation({ letter_available: true, acknowledgment_sent_on: '2026-04-01', form_8282_due_on: '2026-09-01' })))
      .toEqual([{ text: 'Acknowledgment letter sent Apr 1, 2026' }, { text: 'Form 8282 due by Sep 1, 2026', warn: true }]);
    expect(donationStatusLines(donation({ form_8282_due_on: '2026-09-01', form_8282_filed_on: '2026-08-01' })))
      .toEqual([{ text: 'Form 8282 filed Aug 1, 2026' }]);
  });
  it('offers donation details only on a live acquired row of an item that was donated or not known', () => {
    expect(mayAddDonation(event(), 'donated')).toBe(true);
    expect(mayAddDonation(event(), null)).toBe(true);
    expect(mayAddDonation(event(), 'purchased')).toBe(false);
    expect(mayAddDonation(event({ kind: 'transferred' }), 'donated')).toBe(false);
    expect(mayAddDonation(event({ donation: donation() }), 'donated')).toBe(false);
    expect(mayAddDonation(event({ corrected_by_event_id: 5 }), 'donated')).toBe(false);
  });
});

describe('ownerLine', () => {
  it('names the owner, or says a retired item has none', () => {
    expect(ownerLine({ owner: { name: 'Example County EMA' }, retired: false })).toBe('Owner: Example County EMA');
    expect(ownerLine({ owner: null, retired: false })).toBe('Owner not recorded');
    expect(ownerLine({ owner: null, retired: true })).toBe('No current owner');
  });
});
