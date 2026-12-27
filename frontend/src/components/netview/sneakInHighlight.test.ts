import { describe, expect, it } from 'vitest';
import { rowsToFlash } from './sneakInHighlight';

const row = (id: number, status = 'checked_in', extra: object = {}) => ({ id, status, user_id: id, checked_in_by_id: 99, ...extra });
const seen = (...rows: any[]) => new Map(rows.map((r) => [r.id, r.status]));

describe('rowsToFlash', () => {
  it('leaves the first load alone', () => {
    expect(rowsToFlash(null, [row(1)], 5)).toEqual([]);
    expect(rowsToFlash(new Map(), [row(1)], 5)).toEqual([]);
  });
  it('flashes a new station, but not your own check-in', () => {
    const before = seen(row(1));
    expect(rowsToFlash(before, [row(1), row(2)], 5)).toEqual([2]);
    expect(rowsToFlash(before, [row(1), row(2, 'checked_in', { user_id: 5, checked_in_by_id: 5 })], 5)).toEqual([]);
  });
  it('flashes a station back from Away, whichever status it returns with', () => {
    const before = seen(row(1, 'away'), row(2, 'away'), row(3));
    expect(rowsToFlash(before, [row(1), row(2, 'mobile'), row(3, 'listening')], 5)).toEqual([1, 2]);
    expect(rowsToFlash(before, [row(1)], undefined)).toEqual([1]);
  });
  it('does not flash one that is still away, leaves, or is you', () => {
    const before = seen(row(1, 'away'), row(2, 'away'), row(5, 'away'), row(6));
    expect(rowsToFlash(before, [row(1, 'away'), row(2, 'checked_out'), row(5), row(6, 'away')], 5)).toEqual([]);
  });
});
