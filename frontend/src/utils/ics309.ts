// ========== ICS-309 PAGES ==========
// The ICS 309 Communications Log (community form, rev. Dec 2017) is printed
// one full page per sheet: blocks 1-4 at the top, block 5's log, blocks 6-8
// at the foot, on every page (components/traffic/print/ICS309PrintView.tsx).
// The rows are split with the ICS-214's splitPages, so a row is never cut
// in two, and each page's empty space is drawn as the form's blank log lines.

import { splitPages } from './ics214';

export interface Ics309Page {
  /** Indexes of the log rows on this page */
  rows: number[];
  /** px of empty log left under the rows, drawn as blank form space */
  filler: number;
}

/**
 * Split log rows of the given heights into pages that each hold `capacity`
 * px of rows. There is always at least one page (an empty log still prints
 * a blank form), and a row taller than a page gets a page of its own.
 */
export const splitIcs309Pages = (rowHeights: number[], capacity: number): Ics309Page[] =>
  splitPages(rowHeights.map((height) => ({ section: 'lines' as const, height })), () => capacity, { resources: 0, lines: 0 })
    .map((rows) => ({
      rows,
      filler: Math.max(0, capacity - rows.reduce((sum, i) => sum + rowHeights[i], 0)),
    }));
