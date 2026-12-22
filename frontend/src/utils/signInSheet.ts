import type { Sheet, SheetRow } from '../services/teamTagBoards';

// ========== SIGN-IN SHEET (TEAM-ACTIVATION-CALLOUTS.md 5.19) ==========

/** Lines left on a blank or open sheet for walk-ins, at least this many. */
export const WALK_IN_LINES = 3;

export function sheetDate(value: string | null) {
  // Noon, so no zone can move a calendar date to its neighbour.
  return value ? new Date(`${value}T12:00:00`).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }) : '';
}

/** 24-hour time in the team's zone, with the day only when it isn't the sheet's own. A missing time stays blank. */
export function sheetTime(value: string | null, sheet: Pick<Sheet, 'date' | 'timezone'>) {
  if (!value) return '';
  const at = new Date(value);
  const zone = { timeZone: sheet.timezone };
  const time = at.toLocaleTimeString('en-US', { ...zone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  if (at.toLocaleDateString('en-CA', zone) === sheet.date) return time;
  return `${at.toLocaleDateString('en-US', { ...zone, month: '2-digit', day: '2-digit' })} ${time}`;
}

export function sheetName(row: Pick<SheetRow, 'name' | 'callsign'>) {
  return row.name && row.callsign ? `${row.name} (${row.callsign})` : row.name ?? row.callsign ?? '';
}

export function sheetFilename(sheet: Pick<Sheet, 'occasion' | 'date'>) {
  const slug = sheet.occasion.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase() || 'tag-board';
  return [slug, 'sign-in-sheet', sheet.date].filter(Boolean).join('-');
}

/** Row indexes for each page, -1 for an empty line. Every page takes at least one row. With fill, the
 * sheet keeps empty lines for walk-ins and runs them to the foot of the last page. */
export function paginateSheet(heights: number[], capacity: number, emptyHeight: number, fill: boolean): number[][] {
  const pages: number[][] = [[]];
  let left = capacity;
  const add = (index: number, height: number) => {
    if (height > left && pages[pages.length - 1].length) {
      pages.push([]);
      left = capacity;
    }
    pages[pages.length - 1].push(index);
    left -= height;
  };
  heights.forEach((height, index) => add(index, height));
  if (fill && emptyHeight > 0) {
    for (let line = 0; line < WALK_IN_LINES; line++) add(-1, emptyHeight);
    while (left >= emptyHeight) add(-1, emptyHeight);
  }
  return pages;
}
