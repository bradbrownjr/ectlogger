/** One value's "show for a while, then hide again" timer, kept out of React so
 *  it can be tested with fake timers. Used by components/shared/Sensitive.tsx. */
export function createRevealTimer(setRevealed: (revealed: boolean) => void, ms: number) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const hide = () => {
    clearTimeout(timer);
    timer = undefined;
    setRevealed(false);
  };
  return {
    // A second click while showing does not extend the time.
    reveal() {
      if (timer !== undefined) return;
      setRevealed(true);
      timer = setTimeout(hide, ms);
    },
    hide,
    dispose() {
      clearTimeout(timer);
      timer = undefined;
    },
  };
}
