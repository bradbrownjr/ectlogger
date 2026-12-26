// ========== KEEP WHAT DIDN'T CHANGE ==========
// Every live event re-reads a net's whole check-in list, so one new station
// used to hand every row a new object and redraw all of them (GitHub #26).
// This keeps the object a row already had when the server sent the same
// values again, so only the rows that changed redraw. The whole list is kept
// too when nothing in it changed.
export function reuseUnchanged<T extends { id: number }>(previous: T[], next: T[]): T[] {
  const byId = new Map(previous.map((item) => [item.id, item]));
  const merged = next.map((item) => {
    const old = byId.get(item.id);
    return old && JSON.stringify(old) === JSON.stringify(item) ? old : item;
  });
  return merged.length === previous.length && merged.every((item, i) => item === previous[i]) ? previous : merged;
}
