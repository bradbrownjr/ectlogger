import { describe, expect, it } from 'vitest';
import { fitToolbar } from './toolbarFit';

const items = [{ width: 100, keep: 3 }, { width: 80, keep: 3 }, { width: 60, keep: 1 }, { width: 60, keep: 1 }, { width: 90, keep: 2 }];

describe('fitToolbar', () => {
  it('keeps everything, with no More, when it fits', () => {
    expect(fitToolbar(items, 406, 50, 4)).toEqual([true, true, true, true, true]);
  });
  it('makes room for More as soon as one item moves', () => {
    // 100 + 80 + 60 + 90 + More 50 and four gaps is 396.
    expect(fitToolbar(items, 396, 50, 4)).toEqual([true, true, true, false, true]);
    expect(fitToolbar(items, 395, 50, 4)).toEqual([true, true, false, false, true]);
  });
  it('moves the least needed first and the most needed last', () => {
    expect(fitToolbar(items, 240, 50, 4)).toEqual([true, true, false, false, false]);
    expect(fitToolbar(items, 60, 50, 4)).toEqual([false, false, false, false, false]);
  });
});
