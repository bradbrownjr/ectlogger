import { describe, expect, it } from 'vitest';
import { headerFacts, membershipIncomplete, membershipUpdate, setStaffDraft, staffNoteUpdate, staffValue } from './memberPage';

const saved = { stage: 'active', historical_disposition: null, historical_on: null, joined_on: '2020-03-04', staff_note: 'Old note' };

describe('staff draft', () => {
  it('reads the draft over the saved value, and blank for none', () => {
    expect(staffValue(saved, {}, 'stage')).toBe('active');
    expect(staffValue(saved, { stage: 'reserve' }, 'stage')).toBe('reserve');
    expect(staffValue(saved, {}, 'historical_on')).toBe('');
  });

  it('drops a field set back to its saved value', () => {
    const changed = setStaffDraft(saved, {}, 'joined_on', '2021-01-01');
    expect(changed).toEqual({ joined_on: '2021-01-01' });
    expect(setStaffDraft(saved, changed, 'joined_on', '2020-03-04')).toEqual({});
    expect(setStaffDraft(saved, {}, 'historical_on', '')).toEqual({});
  });
});

describe('membershipUpdate', () => {
  it('is null when no membership field changed', () => {
    expect(membershipUpdate(saved, {})).toBeNull();
    expect(membershipUpdate(saved, { staff_note: 'New' })).toBeNull();
  });

  it('sends the stage and joined date, and a cleared date as null', () => {
    expect(membershipUpdate(saved, { joined_on: '' })).toEqual({ stage: 'active', joined_on: null });
  });

  it('sends the reason and date only for a former member', () => {
    const draft = { stage: 'historical', historical_disposition: 'left', historical_on: '2026-12-01' };
    expect(membershipUpdate(saved, draft)).toEqual({
      stage: 'historical', historical_disposition: 'left', historical_on: '2026-12-01', joined_on: '2020-03-04',
    });
    expect(membershipUpdate(saved, { ...draft, stage: 'reserve' })).toEqual({ stage: 'reserve', joined_on: '2020-03-04' });
  });

  it('is incomplete while a former member lacks a reason or date', () => {
    expect(membershipIncomplete(saved, { stage: 'historical' })).toBe(true);
    expect(membershipIncomplete(saved, { stage: 'historical', historical_disposition: 'left' })).toBe(true);
    expect(membershipIncomplete(saved, { stage: 'historical', historical_disposition: 'left', historical_on: '2026-12-01' })).toBe(false);
    expect(membershipIncomplete(saved, { stage: 'reserve' })).toBe(false);
    // A saved former record with nothing changed blocks nothing.
    expect(membershipIncomplete({ ...saved, stage: 'historical' }, {})).toBe(false);
  });
});

describe('staffNoteUpdate', () => {
  it('is null when the note did not change, and null text when cleared', () => {
    expect(staffNoteUpdate({})).toBeNull();
    expect(staffNoteUpdate({ staff_note: 'New' })).toEqual({ staff_note: 'New' });
    expect(staffNoteUpdate({ staff_note: '  ' })).toEqual({ staff_note: null });
  });
});

describe('headerFacts', () => {
  const format = (value: string) => `[${value}]`;
  it('lists joined, unit number and titles that have values', () => {
    expect(headerFacts({ joined_on: '2020-03-04', unit_number: 12, titles: ['EC', 'Net manager'] }, format))
      .toEqual(['Joined [2020-03-04]', 'Unit 12', 'EC, Net manager']);
    expect(headerFacts({ joined_on: null, unit_number: null, titles: [] }, format)).toEqual([]);
    expect(headerFacts({}, format)).toEqual([]);
  });
});
