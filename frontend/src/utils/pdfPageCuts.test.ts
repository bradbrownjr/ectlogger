import { describe, expect, it } from 'vitest';
import { computeSmartBoundaries, groupTableColumns, planPageSlices } from './pdfExport';

// Lines of text 20 px tall every 30 px, as measureAvoidRanges reports them.
const lines = (count: number) =>
  Array.from({ length: count }, (_, i) => ({ top: i * 30 + 5, bottom: i * 30 + 25 }));

describe('computeSmartBoundaries', () => {
  it('moves a cut that would split a line of text to just above that line', () => {
    // The natural cut at 100 falls inside the line at 95-115
    expect(computeSmartBoundaries(300, 100, lines(10))).toEqual([0, 95, 185, 275, 300]);
  });

  it('keeps the natural cut when it falls between lines', () => {
    expect(computeSmartBoundaries(200, 90, lines(6))).toEqual([0, 90, 180, 200]);
  });

  it('ignores something taller than a page instead of leaving a near-empty page', () => {
    const tall = [{ top: 0, bottom: 250 }];
    expect(computeSmartBoundaries(250, 100, tall)).toEqual([0, 100, 200, 250]);
  });
});

describe('planPageSlices', () => {
  it('ends a page at a forced break even with room left, and starts the next there', () => {
    // A sheet (data-pdf-page) runs 150-240
    const pages = planPageSlices(400, 100, [], [150, 240]);
    expect(pages.map((p) => [p.top, p.bottom])).toEqual([[0, 100], [100, 150], [150, 240], [240, 340], [340, 400]]);
  });

  it('repeats a table heading on each page its body runs on to, and fits fewer rows there', () => {
    // Heading 0-20, then 20 px rows to 200
    const rows = Array.from({ length: 9 }, (_, i) => ({ top: 20 + i * 20, bottom: 40 + i * 20 }));
    const pages = planPageSlices(200, 100, rows, [], [{ top: 0, headBottom: 20, bottom: 200 }]);
    expect(pages[0]).toEqual({ top: 0, bottom: 100 });
    // The next page shows the heading (20 px) and then 80 px of rows, cut between rows
    expect(pages[1]).toEqual({ top: 100, bottom: 180, head: { top: 0, bottom: 20 } });
    expect(pages[2]).toEqual({ top: 180, bottom: 200, head: { top: 0, bottom: 20 } });
  });

  it('does not repeat a heading once the table has ended', () => {
    const pages = planPageSlices(250, 100, [], [], [{ top: 0, headBottom: 20, bottom: 90 }]);
    expect(pages.every((p) => !p.head)).toBe(true);
  });

  it('moves a heading that would be left at the foot of a page onto the next', () => {
    // Heading 85-95 with its first row 95-115 kept together (measureLayout adds this range)
    const pages = planPageSlices(300, 100, [{ top: 85, bottom: 115 }], [], [{ top: 85, headBottom: 95, bottom: 300 }]);
    expect(pages[0]).toEqual({ top: 0, bottom: 85 });
    expect(pages[1].head).toBeUndefined();
  });
});

describe('groupTableColumns', () => {
  it('splits columns into groups that fit, each repeating the first column', () => {
    expect(groupTableColumns([100, 80, 80, 80, 80], 300)).toEqual([[0, 1, 2], [0, 3, 4]]);
  });

  it('keeps a table that fits as one group', () => {
    expect(groupTableColumns([100, 50, 50], 300)).toEqual([[0, 1, 2]]);
  });

  it('gives a column wider than the page a group of its own', () => {
    expect(groupTableColumns([100, 400, 50], 300)).toEqual([[0, 1], [0, 2]]);
  });
});
