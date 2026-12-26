import { describe, expect, it } from 'vitest';
import { completeDate } from './certReport';

describe('the date the annual CERT report ends on', () => {
  it('takes a whole date up to today', () => {
    expect(completeDate('2026-06-30', '2026-12-26')).toBe(true);
    expect(completeDate('2026-12-26', '2026-12-26')).toBe(true);
  });
  it('waits while the year is being typed, and refuses a later or empty date', () => {
    for (const value of ['0002-06-30', '0202-06-30', '2027-06-30', '', '20260-06-30']) {
      expect(completeDate(value, '2026-12-26'), value).toBe(false);
    }
  });
});
