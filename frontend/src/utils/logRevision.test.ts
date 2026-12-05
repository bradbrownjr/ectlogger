import { describe, expect, it } from 'vitest';
import { revisionFooter } from './logRevision';

describe('revisionFooter', () => {
  it('leaves unsent logs unchanged', () => {
    expect(revisionFooter(null, null, String)).toBe('');
  });
  it('uses the document date formatter for sent logs', () => {
    expect(revisionFooter(3, '2026-12-06', (date) => `date ${date}`)).toBe('Revision 3, date 2026-12-06');
  });
});

import { revisionPair } from './logRevision';

describe('revisionPair', () => {
  it('returns only changed fields from revision one', () => {
    const row = { corrected: true, callsign: 'NEW', name: 'Same', revision_1_values: { callsign: 'OLD', name: 'Same' } };
    expect(revisionPair(row, ['callsign'])).toEqual({ current: 'NEW', original: 'OLD' });
    expect(revisionPair(row, ['name'])).toEqual({ current: 'Same', original: undefined });
  });
  it('compares nested fields and preserves an empty original', () => {
    const row = { corrected: true, custom_fields: { x: 'yes' }, revision_1_values: { custom_fields: {} } };
    expect(revisionPair(row, ['custom_fields', 'x'])).toEqual({ current: 'yes', original: '' });
  });
  it('does not pair deleted or unchanged rows', () => {
    expect(revisionPair({ deleted: true, corrected: true, name: 'B', revision_1_values: { name: 'A' } }, ['name']).original).toBeUndefined();
    expect(revisionPair({ name: 'B' }, ['name']).original).toBeUndefined();
  });
});

import { removedChannels } from './logRevision';

describe('removedChannels', () => {
  it('compares all members of a station group', () => {
    expect(removedChannels([
      { frequency_id: 2, revision_1_values: { frequency_id: 1, available_frequencies: [3] } },
      { frequency_id: 3 },
    ])).toEqual([1]);
  });
});

import { changedRevisionFields } from './logRevision';

describe('changedRevisionFields', () => {
  it('finds changed nested and ordinary values on an earlier group member', () => {
    expect(changedRevisionFields({ corrected: true, name: 'B', custom_fields: { post: '2' }, revision_1_values: { name: 'A', custom_fields: { post: '1' } } }).map((item) => item.path))
      .toEqual([['name'], ['custom_fields', 'post']]);
  });
});

import { revisionProjection } from './logRevision';

describe('revisionProjection', () => {
  it('compares the displayed value when more than one field contributes', () => {
    const row = { corrected: true, hidden: 'new', shown: 'same', revision_1_values: { hidden: 'old', shown: 'same' } };
    expect(revisionProjection(row, (value) => value.shown).original).toBeUndefined();
    expect(revisionProjection(row, (value) => value.hidden).original).toBe('old');
  });
});
