import { describe, expect, it } from 'vitest';
import { revisionFooter } from './logRevision';
import { liveCount, liveRowNumbers } from './logRevision';

describe('revisionFooter', () => {
  it('leaves unsent logs unchanged', () => {
    expect(revisionFooter(null, null, String)).toBe('');
  });
  it('prints nothing for the log as sent (revision 0)', () => {
    expect(revisionFooter(0, '2026-12-06', String)).toBe('');
  });
  it('uses the document date formatter for a corrected log', () => {
    expect(revisionFooter(3, '2026-12-06', (date) => `date ${date}`)).toBe('Revision 3, date 2026-12-06');
  });
  it('says which log a reopened net\'s replaces', () => {
    expect(revisionFooter(0, '2026-12-06', String, 'Dec 5')).toBe('Replaces the log sent Dec 5');
    expect(revisionFooter(1, 'Dec 7', String, 'Dec 5')).toBe('Revision 1, Dec 7. Replaces the log sent Dec 5');
  });
});

import { revisionPair } from './logRevision';

describe('revisionPair', () => {
  it('returns only changed fields from revision one', () => {
    const row = { corrected: true, callsign: 'NEW', name: 'Same', original_values: { callsign: 'OLD', name: 'Same' } };
    expect(revisionPair(row, ['callsign'])).toEqual({ current: 'NEW', original: 'OLD' });
    expect(revisionPair(row, ['name'])).toEqual({ current: 'Same', original: undefined });
  });
  it('compares nested fields and preserves an empty original', () => {
    const row = { corrected: true, custom_fields: { x: 'yes' }, original_values: { custom_fields: {} } };
    expect(revisionPair(row, ['custom_fields', 'x'])).toEqual({ current: 'yes', original: '' });
  });
  it('does not pair deleted or unchanged rows', () => {
    expect(revisionPair({ deleted: true, corrected: true, name: 'B', original_values: { name: 'A' } }, ['name']).original).toBeUndefined();
    expect(revisionPair({ name: 'B' }, ['name']).original).toBeUndefined();
  });
});

import { removedChannels } from './logRevision';

describe('removedChannels', () => {
  it('compares all members of a station group', () => {
    expect(removedChannels([
      { frequency_id: 2, original_values: { frequency_id: 1, available_frequencies: [3] } },
      { frequency_id: 3 },
    ])).toEqual([1]);
  });
});

import { changedRevisionFields } from './logRevision';

describe('changedRevisionFields', () => {
  it('finds changed nested and ordinary values on an earlier group member', () => {
    expect(changedRevisionFields({ corrected: true, name: 'B', custom_fields: { post: '2' }, original_values: { name: 'A', custom_fields: { post: '1' } } }).map((item) => item.path))
      .toEqual([['name'], ['custom_fields', 'post']]);
  });
});

import { revisionProjection } from './logRevision';

describe('revisionProjection', () => {
  it('compares the displayed value when more than one field contributes', () => {
    const row = { corrected: true, hidden: 'new', shown: 'same', original_values: { hidden: 'old', shown: 'same' } };
    expect(revisionProjection(row, (value) => value.shown).original).toBeUndefined();
    expect(revisionProjection(row, (value) => value.hidden).original).toBe('old');
  });
});

import { parseRevision } from './logRevision';

describe('parseRevision', () => {
  it('accepts an absent revision, the original (0), or a correction', () => {
    expect(parseRevision(null)).toBeNull();
    expect(parseRevision('0')).toBe(0);
    expect(parseRevision('3')).toBe(3);
  });
  it.each(['00', '-1', '1.5', 'abc', '', '9007199254740992'])('rejects %s', (value) => {
    expect(() => parseRevision(value)).toThrow('Invalid revision');
  });
});

import { revisionDateInput } from './logRevision';

describe('revisionDateInput', () => {
  it('preserves the instant for offset timestamps', () => {
    expect(revisionDateInput('2026-12-05T23:30:00-05:00')).toBe('2026-12-06T04:30:00.000Z');
    expect(revisionDateInput('2026-12-05T12:00:00')).toBe('2026-12-05T12:00:00');
  });
});

describe('liveRowNumbers and liveCount', () => {
  it('skips deleted rows so the numbers match the count', () => {
    const groups = [{ row: {} }, { row: { deleted: true } }, { row: {} }];
    expect(liveRowNumbers(groups)).toEqual([1, null, 2]);
    expect(liveCount(groups.map((g) => g.row))).toBe(2);
  });
});

