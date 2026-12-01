import { describe, expect, it } from 'vitest';
import { splitIcs309Pages } from './ics309';

describe('splitIcs309Pages', () => {
  it('fills each page with whole rows and leaves the rest as blank log space', () => {
    expect(splitIcs309Pages([40, 40, 40, 40, 40], 100)).toEqual([
      { rows: [0, 1], filler: 20 },
      { rows: [2, 3], filler: 20 },
      { rows: [4], filler: 60 },
    ]);
  });

  it('prints one blank form for an empty log', () => {
    expect(splitIcs309Pages([], 300)).toEqual([{ rows: [], filler: 300 }]);
  });

  it('moves a row that would not fit to the next page rather than splitting it', () => {
    expect(splitIcs309Pages([60, 50], 100).map((p) => p.rows)).toEqual([[0], [1]]);
  });

  it('gives a row taller than a page a page of its own', () => {
    expect(splitIcs309Pages([30, 150, 30], 100)).toEqual([
      { rows: [0], filler: 70 },
      { rows: [1], filler: 0 },
      { rows: [2], filler: 70 },
    ]);
  });
});
