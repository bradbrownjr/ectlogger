import { useRef } from 'react';

// ========== HANDLERS WITH A FIXED IDENTITY ==========
// The page's action handlers are made again on every render, because they read
// that render's state. Passed as they are to a memoized list, they'd look
// changed every time and every row would redraw on every key (GitHub #26).
//
// Call the returned function once per render with that render's handlers. It
// gives back functions that never change and always call the newest ones, so
// use it only for handlers run by an event. A helper called while drawing
// must not go through here: nothing would redraw when its answer changed
// (those are memoized on their data in useCheckInListData.ts).
// eslint-disable-next-line @typescript-eslint/no-unsafe-function-type
export function useLatestHandlers<T extends { [K in keyof T]: Function }>(): (handlers: T) => T {
  const latest = useRef<T | null>(null);
  const fixed = useRef<Partial<T>>({});
  const update = useRef((handlers: T): T => {
    latest.current = handlers;
    (Object.keys(handlers) as (keyof T)[]).forEach((name) => {
      if (!fixed.current[name]) {
        fixed.current[name] = ((...args: unknown[]) => (latest.current as T)[name](...args)) as unknown as T[keyof T];
      }
    });
    return fixed.current as T;
  });
  return update.current;
}
