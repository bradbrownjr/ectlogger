import { describe, expect, it } from 'vitest';
import type { TeamCustomField } from '../services/api';
import {
  changedFieldSettings, choiceCodeFrom, customValueToSend, draftFromField, emptyFieldDraft, fieldDraftIssues, fieldSummary,
  moveId, newFieldBody, sameCustomValue, splitFields, withChoiceCodes,
} from './teamFields';

const field = (overrides: Partial<TeamCustomField> = {}): TeamCustomField => ({
  id: 1, key: 'shirt_size', label: 'Shirt size', help: null, kind: 'choice',
  choices: [{ code: 'm', label: 'Medium' }, { code: 'l', label: 'Large' }],
  audience: 'team', editors: 'member', sort_order: 0, exportable: true, contact_detail: false,
  archived: false, version: 3, in_use: true, ...overrides,
});

describe('choice codes', () => {
  it('makes a code from a label', () => {
    expect(choiceCodeFrom('Extra Large (XL)')).toBe('extra_large_xl');
    expect(choiceCodeFrom('***')).toBe('choice');
    expect(choiceCodeFrom('x'.repeat(60))).toHaveLength(40);
  });

  it('keeps saved codes, gives new choices a free one, and drops blank rows', () => {
    expect(withChoiceCodes([{ code: 'large', label: ' Large ' }, { label: 'Large' }, { label: '  ' }, { label: 'Large' }]))
      .toEqual([{ code: 'large', label: 'Large' }, { code: 'large_2', label: 'Large' }, { code: 'large_3', label: 'Large' }]);
  });
});

describe('field form', () => {
  it('lists what stops a save', () => {
    expect(fieldDraftIssues(emptyFieldDraft())).toEqual(['Enter a label.']);
    expect(fieldDraftIssues({ ...emptyFieldDraft(), label: 'Size', kind: 'choice', choices: [{ label: ' ' }] }))
      .toEqual(['Add at least one choice.']);
    expect(fieldDraftIssues({ ...emptyFieldDraft(), label: 'Size', kind: 'choice', choices: [{ label: 'M' }, { label: 'm ' }] }))
      .toEqual(['Give each choice its own name.']);
    expect(fieldDraftIssues({ ...emptyFieldDraft(), label: 'Card', audience: 'staff', editors: 'member' }))
      .toEqual(['A field the member changes must be one the member can see.']);
    expect(fieldDraftIssues({ ...emptyFieldDraft(), label: 'Card' })).toEqual([]);
  });

  it('sends a new field with trimmed text, codes, and staff as editors of a staff-only field', () => {
    expect(newFieldBody({
      ...emptyFieldDraft(), label: ' Card ', help: '  ', kind: 'text', choices: [{ label: 'left over' }], editors: 'member',
    })).toEqual({
      label: 'Card', help: null, kind: 'text', choices: [], audience: 'staff', editors: 'staff',
      exportable: true, contact_detail: false,
    });
  });

  it('sends only what changed when editing', () => {
    const saved = field();
    expect(changedFieldSettings(saved, draftFromField(saved))).toEqual({});
    const draft = draftFromField(saved);
    draft.choices = [...draft.choices, { label: 'Small' }];
    draft.contact_detail = true;
    expect(changedFieldSettings(saved, draft)).toEqual({
      choices: [{ code: 'm', label: 'Medium' }, { code: 'l', label: 'Large' }, { code: 'small', label: 'Small' }],
      contact_detail: true,
    });
  });
});

describe('field list', () => {
  it('splits active from archived, each in order', () => {
    const fields = [field({ id: 3, sort_order: 2 }), field({ id: 2, archived: true, sort_order: 0 }), field({ id: 1, sort_order: 0 })];
    const { active, archived } = splitFields(fields);
    expect(active.map(({ id }) => id)).toEqual([1, 3]);
    expect(archived.map(({ id }) => id)).toEqual([2]);
  });

  it('moves one id up or down, and stays put at either end', () => {
    expect(moveId([1, 2, 3], 1, -1)).toEqual([2, 1, 3]);
    expect(moveId([1, 2, 3], 1, 1)).toEqual([1, 3, 2]);
    expect(moveId([1, 2, 3], 0, -1)).toEqual([1, 2, 3]);
    expect(moveId([1, 2, 3], 2, 1)).toEqual([1, 2, 3]);
  });

  it('sums up a field in one line', () => {
    expect(fieldSummary(field())).toBe('Choice from a list · Seen by: Everyone on the team · Changed by: Staff and the member');
    expect(fieldSummary(field({ kind: 'text', audience: 'staff', editors: 'member' })))
      .toBe('Text · Seen by: Staff only · Changed by: Staff');
  });
});

describe('values on a record', () => {
  it('sends blank as unknown and compares trimmed text', () => {
    expect(customValueToSend('  ')).toBeNull();
    expect(customValueToSend(undefined)).toBeNull();
    expect(customValueToSend(' 12 ')).toBe('12');
    expect(sameCustomValue(null, '')).toBe(true);
    expect(sameCustomValue('yes', 'no')).toBe(false);
  });
});
