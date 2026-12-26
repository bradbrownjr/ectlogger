// The text rules, run on the same file as the server's
// (backend/tests/fixtures/nts_text_vectors.json), so the live preview and the
// stored text agree.

import { describe, it, expect } from 'vitest';
import { countNtsCheck, formatNtsCheck, formatText5Words, normalizeAndCount, normalizeNtsText } from './ntsText';
import vectors from '../../../backend/tests/fixtures/nts_text_vectors.json';

describe('normalizeNtsText', () => {
  it.each(vectors)('normalizes "$raw"', ({ raw, expected_normalized }) => {
    expect(normalizeNtsText(raw)).toBe(expected_normalized);
    expect(normalizeNtsText(expected_normalized)).toBe(expected_normalized);
  });
});

describe('the check', () => {
  it('counts groups, whatever their length', () => {
    expect(countNtsCheck('123456')).toBe(1);
    expect(countNtsCheck('301 555 3456')).toBe(3);
    expect(countNtsCheck('')).toBe(0);
  });

  it('counts what is sent, punctuation words included', () => {
    expect(normalizeAndCount('Wow! Great, right.')).toEqual(['WOW EXCLAMATION GREAT COMMA RIGHT', 5]);
  });

  it('says ARL when the text holds a numbered text', () => {
    expect(formatNtsCheck(5, 'ARL FORTY SIX LOVE MOM')).toBe('ARL 5');
    expect(formatNtsCheck(2, 'HELLO EARL')).toBe('2');
  });
});

describe('formatText5Words', () => {
  it('puts five groups on a line', () => {
    expect(formatText5Words('A B C D E F')).toBe('A B C D E\nF');
  });
});
