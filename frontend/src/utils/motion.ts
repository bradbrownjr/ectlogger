// ========== LESS MOTION ==========
// For someone whose device asks for less motion. MUI's own menus and dialogs
// follow the theme's `motion` setting; these cover what the app animates itself.
// Never use them for a one-time color flash, which tells the reader something.

/** An animation that repeats to draw the eye, and the look that stands in for it when it can't move. */
export const attention = (animation: string, still: Record<string, unknown>) => ({
  animation,
  '@media (prefers-reduced-motion: reduce)': { animation: 'none', ...still },
});

/** How far-off rows scroll into view: smoothly, or at once. */
export const scrollBehavior = (): ScrollBehavior =>
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
