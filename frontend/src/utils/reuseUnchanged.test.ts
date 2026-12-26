import { describe, expect, it } from 'vitest';
import { reuseUnchanged } from './reuseUnchanged';
import { groupStationRows, sameRowProps } from './stationRows';

const row = (id: number, extra: object = {}) => ({
  id, callsign: `N${id}AAA`, checked_in_at: `2026-12-25T12:0${id}:00`, status: 'checked_in', custom_fields: { shirt: 'M' }, ...extra,
});
const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value));

describe('reuseUnchanged', () => {
  it('keeps the list itself when nothing changed', () => {
    const before = [row(1), row(2)];
    expect(reuseUnchanged(before, copy(before))).toBe(before);
  });

  it('keeps every row but the one that changed, however deep the change', () => {
    const before = [row(1), row(2), row(3)];
    const after = reuseUnchanged(before, copy([row(1), row(2, { custom_fields: { shirt: 'L' } }), row(3)]));
    expect(after[0]).toBe(before[0]);
    expect(after[1]).not.toBe(before[1]);
    expect(after[1].custom_fields).toEqual({ shirt: 'L' });
    expect(after[2]).toBe(before[2]);
  });

  it('follows the new list for added, removed and reordered rows', () => {
    const before = [row(1), row(2), row(3)];
    expect(reuseUnchanged(before, copy([...before, row(4)])).map((r) => r.id)).toEqual([1, 2, 3, 4]);
    expect(reuseUnchanged(before, copy([row(1), row(3)])).map((r) => r.id)).toEqual([1, 3]);
    expect(reuseUnchanged(before, copy([row(3), row(1), row(2)])).map((r) => r.id)).toEqual([3, 1, 2]);
  });
});

describe('sameRowProps', () => {
  const props = (rows: any[], extra: object = {}) => ({ group: groupStationRows<any>(rows)[0], isOnline: false, ...extra });

  it('is the same for a group built again from the same check-ins', () => {
    const rows = [row(1)];
    expect(sameRowProps(props(rows), props(rows))).toBe(true);
  });

  it('differs when a check-in in the group changed, was added, or anything else did', () => {
    const rows = [row(1)];
    expect(sameRowProps(props(rows), props([row(1, { status: 'away' })]))).toBe(false);
    expect(sameRowProps(props(rows), props([...rows, { ...row(2), callsign: 'N1AAA' }]))).toBe(false);
    expect(sameRowProps(props(rows), props(rows, { isOnline: true }))).toBe(false);
    expect(sameRowProps(props(rows), props(rows, { sites: [] }) as any)).toBe(false);
  });

  it('differs when a channel is marked offline or comes back', () => {
    const rows = [row(1)];
    const key = groupStationRows<any>(rows)[0].key;
    const mark = { id: 1, station_key: key, frequency_id: 3, offline_at: '2026-12-25T12:30:00' };
    const marked = { ...props(rows), group: groupStationRows<any>(rows, [mark])[0] };
    const restored = { ...props(rows), group: groupStationRows<any>(rows, [{ ...mark, restored_at: '2026-12-25T12:40:00' }])[0] };
    expect(sameRowProps(props(rows), marked)).toBe(false);
    expect(sameRowProps(marked, restored)).toBe(false);
  });
});
