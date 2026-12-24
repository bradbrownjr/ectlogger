export interface FitItem {
  /** Its drawn width in pixels. */
  width: number;
  /** The last to go into More has the highest. */
  keep: number;
}

/** Which of a toolbar's items stay on it, in one row, and which go into More.
 * Everything stays when it fits. Otherwise the lowest `keep` goes first, and
 * the last of several with the same `keep`. */
export function fitToolbar(items: readonly FitItem[], available: number, moreWidth: number, gap: number): boolean[] {
  const shown = items.map(() => true);
  const total = () => {
    const widths = items.filter((_, index) => shown[index]).map(({ width }) => width);
    if (shown.includes(false)) widths.push(moreWidth);
    return widths.reduce((sum, width) => sum + width, 0) + gap * Math.max(0, widths.length - 1);
  };
  const order = items.map((_, index) => index).sort((a, b) => items[a].keep - items[b].keep || b - a);
  for (const index of order) {
    // Half a pixel of rounding is not a reason to move a button.
    if (total() <= available + 0.5) break;
    shown[index] = false;
  }
  return shown;
}
