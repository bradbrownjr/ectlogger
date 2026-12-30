import { keyframes } from '@mui/system';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ListOrder } from '../../hooks/useCheckInListData';
import { scrollBehavior } from '../../utils/motion';

// ========== SNEAK-IN HIGHLIGHT ==========
// Draws a brief attention flash on a check-in row when it arrives, so
// whoever is watching the list sees where the new station landed. Started
// for stations who check themselves in through the web app while the net is
// run by voice (ME Dirigo Net's NCS, Brian Wall, 2026-09-06, asked for a way
// to catch stations who "sneak in"). Widened 2026-11-08 (Brad) to check-ins
// NCS/Logger type in too: the list's sort can move a new row (a Mobile
// station, say) away from where the operator is looking, and the flash and
// off-screen arrow show where it went.
//
// The one row that never flashes is a station checking *itself* in from the
// viewer's own screen (`user_id` set, equal to `checked_in_by_id`, and equal
// to the viewer) -- there's no point flashing "you checked in" back at the
// person who just did it. A row the viewer typed in for someone else does
// flash for them, since that is exactly the case where the sort moves it.
//
// A station back from Away flashes too (Brad, 2026-12-26), so net control sees
// who can be called again.

export const SNEAK_IN_HIGHLIGHT_MS = 2500;

// Single-shot fade (transparent -> peak -> transparent), not a looping
// shimmer -- the row should settle back to its normal styling once the flash
// has had its moment, matching the "fades in and back out" request. Reuses
// the same yellow accent NetViewHeader.tsx already uses for "needs
// attention" (shimmerYellow), so the hue reads consistently across the app.
export const sneakInFade = keyframes`
  0% { background-color: transparent; }
  15% { background-color: rgba(255, 193, 7, 0.55); }
  100% { background-color: transparent; }
`;

const isOwnSelfCheckIn = (checkIn: any, viewerUserId: number | undefined) =>
  viewerUserId != null &&
  checkIn.user_id === viewerUserId &&
  checkIn.checked_in_by_id === viewerUserId;

// Which rows to flash, given each row's status from last time (null before the
// first load): one that wasn't there, and one back from Away. The first load
// is never flashed, or every station would flash on each reload. Somebody who
// steps back in themselves doesn't need to be shown; everybody else is, net
// control included, since the sort moves the row as its status changes.
export function rowsToFlash(
  before: Map<number, string> | null, checkIns: any[], viewerUserId: number | undefined,
): number[] {
  if (!before?.size) return [];
  return checkIns.filter((checkIn) => {
    if (!before.has(checkIn.id)) return !isOwnSelfCheckIn(checkIn, viewerUserId);
    return before.get(checkIn.id) === 'away' && !['away', 'checked_out'].includes(checkIn.status)
      && (viewerUserId == null || checkIn.user_id !== viewerUserId);
  }).map((checkIn) => checkIn.id);
}

// The check-in ids currently mid-flash; each clears itself after
// SNEAK_IN_HIGHLIGHT_MS.
export function useSneakInHighlight(checkIns: any[], viewerUserId: number | undefined): Set<number> {
  const [highlightedIds, setHighlightedIds] = useState<Set<number>>(new Set());
  const statuses = useRef<Map<number, string> | null>(null);
  const timers = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());

  useEffect(() => {
    const flashing = rowsToFlash(statuses.current, checkIns, viewerUserId);
    statuses.current = new Map(checkIns.map((checkIn) => [checkIn.id, checkIn.status]));
    if (flashing.length === 0) return;

    setHighlightedIds((prev) => new Set([...prev, ...flashing]));

    flashing.forEach((id) => {
      const existingTimer = timers.current.get(id);
      if (existingTimer) clearTimeout(existingTimer);
      const timer = setTimeout(() => {
        setHighlightedIds((prev) => {
          if (!prev.has(id)) return prev;
          const next = new Set(prev);
          next.delete(id);
          return next;
        });
        timers.current.delete(id);
      }, SNEAK_IN_HIGHLIGHT_MS);
      timers.current.set(id, timer);
    });
  }, [checkIns, viewerUserId]);

  useEffect(() => {
    const timersMap = timers.current;
    return () => {
      timersMap.forEach((timer) => clearTimeout(timer));
    };
  }, []);

  return highlightedIds;
}

// Shared by the off-screen arrival indicator below: given the table's scroll
// container and the DOM node for a row, which direction (if any) the reader
// would need to scroll to bring that row into view.
export function getOffscreenDirection(container: HTMLElement, row: HTMLElement): 'above' | 'below' | null {
  const containerRect = container.getBoundingClientRect();
  const rowRect = row.getBoundingClientRect();
  if (rowRect.top < containerRect.top) return 'above';
  if (rowRect.bottom > containerRect.bottom) return 'below';
  return null;
}

// How long an unacknowledged off-screen arrival stays announced before it
// auto-dismisses on its own. This is a fallback only -- the primary
// dismissal is an IntersectionObserver noticing the row has actually scrolled
// into view (see useOffscreenArrivalIndicator below), which is the real
// "the operator has now seen it" signal. A timer alone would clear the arrow
// on a fixed schedule regardless of whether anyone looked; kept here only so
// a row that's scrolled to some other way (net closes, list re-sorts out from
// under it) doesn't leave the indicator stuck.
const OFFSCREEN_ARRIVAL_TIMEOUT_MS = 8000;

export interface OffscreenArrivalIndicator {
  visible: boolean;
  direction: 'above' | 'below';
  onClick: () => void;
}

// Drives the small floating button that says "a station just landed
// outside the visible area of this table". Deliberately does NOT reuse
// `highlightedCheckInIds`'s own lifetime for the indicator's visibility --
// that set expires each id on its own independent timer (see
// useSneakInHighlight above), and an earlier version that keyed the arrow's
// dismissal timer directly off changes to that set had its timer cancelled
// by React's cleanup every time an id expired, with no replacement
// scheduled, so the arrow never disappeared again for the life of the page.
// This hook tracks its own `pending` arrivals, independent per-id timers,
// and an IntersectionObserver-based dismissal, so shrinking the highlight
// set elsewhere can't cancel an indicator that's still owed a dismissal.
export function useOffscreenArrivalIndicator<T extends HTMLElement>(
  containerRef: React.RefObject<HTMLElement | null>,
  rowElRefs: React.MutableRefObject<Map<number, T>>,
  highlightedCheckInIds: Set<number> | undefined,
): OffscreenArrivalIndicator {
  const [pending, setPending] = useState<Array<{ id: number; direction: 'above' | 'below' }>>([]);
  const seenRef = useRef<Set<number>>(new Set());
  const timersRef = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());
  const observerRef = useRef<IntersectionObserver | null>(null);

  const dismiss = (id: number) => {
    setPending((prev) => (prev.some((p) => p.id === id) ? prev.filter((p) => p.id !== id) : prev));
    const timer = timersRef.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timersRef.current.delete(id);
    }
    const el = rowElRefs.current.get(id);
    if (el) observerRef.current?.unobserve(el);
  };

  useEffect(() => {
    const container = containerRef.current;
    const current = highlightedCheckInIds ?? new Set<number>();
    const justArrived = [...current].filter((id) => !seenRef.current.has(id));
    // Only what is flashing now: a station that checked in earlier is
    // announced again when it returns from Away.
    seenRef.current = new Set(current);
    if (!container || justArrived.length === 0) return;

    if (!observerRef.current) {
      observerRef.current = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            const idAttr = (entry.target as HTMLElement).dataset.arrivalRowId;
            const id = idAttr ? Number(idAttr) : NaN;
            if (!Number.isNaN(id)) dismiss(id);
          });
        },
        // Seen means seen top to bottom. The side margin keeps a table wider
        // than its container from counting: such a row is never 95% in view.
        { root: container, rootMargin: '0px 10000px', threshold: 0.95 },
      );
    }

    justArrived.forEach((id) => {
      dismiss(id); // one still announced from a moment ago starts over
      const rowEl = rowElRefs.current.get(id);
      const direction = rowEl ? getOffscreenDirection(container, rowEl) : 'below';
      if (!direction) return; // already visible -- nothing to announce
      setPending((prev) => [...prev, { id, direction }]);
      if (rowEl) {
        rowEl.dataset.arrivalRowId = String(id);
        observerRef.current!.observe(rowEl);
      }
      const timer = setTimeout(() => dismiss(id), OFFSCREEN_ARRIVAL_TIMEOUT_MS);
      timersRef.current.set(id, timer);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [highlightedCheckInIds]);

  useEffect(() => {
    const timersMap = timersRef.current;
    return () => {
      timersMap.forEach((timer) => clearTimeout(timer));
      // Read fresh at cleanup time, not captured at mount: the observer is
      // created lazily (on the first off-screen arrival), well after this
      // effect's setup already ran.
      observerRef.current?.disconnect();
    };
  }, []);

  const latest = pending[pending.length - 1];
  return {
    visible: !!latest,
    direction: latest?.direction ?? 'below',
    onClick: () => {
      if (!latest) return;
      rowElRefs.current.get(latest.id)?.scrollIntoView({ block: 'nearest', behavior: scrollBehavior() });
      dismiss(latest.id);
    },
  };
}

// ========== FOLLOWING NEW CHECK-INS ==========
// Keeps a list that is scrolled to its end at its end as stations check in,
// the way chat does, so nobody has to keep scrolling to see the newest one
// (GitHub #28, realkinetix). Scrolled anywhere else, the list stays put and
// the arrow above says where the new station went; scrolling back to the end
// picks it up again. A list short enough to need no scrolling is at its end,
// so a net followed from the start stays followed.
//
// It never moves the list while a row is being edited, while a menu opened
// from a row is up, or just after the pointer moved over the list, since the
// row about to be clicked would slide out from under it. It does nothing in
// a list sorted by a heading, where the newest station isn't at the end.

// Within about a row of the end counts as the end.
const END_MARGIN_PX = 40;
const POINTER_QUIET_MS = 1500;

export const isAtEnd = (el: { scrollHeight: number; scrollTop: number; clientHeight: number }): boolean =>
  el.scrollHeight - el.scrollTop - el.clientHeight <= END_MARGIN_PX;

export function useFollowArrivals(
  containerRef: React.RefObject<HTMLElement | null>,
  { stationRows, listOrder, paused }: { stationRows: unknown[]; listOrder: ListOrder; paused: boolean },
): void {
  const { newestCheckInId } = listOrder;
  const sorted = listOrder.sort !== null;
  // Whether the viewer was at the end before the list last grew, and how far
  // down that was.
  const atEnd = useRef(false);
  const endTop = useRef(0);
  // An arrival that wasn't followed for one of the reasons above. The viewer
  // didn't scroll away, so the next one is still followed.
  const held = useRef(false);
  const newestSeen = useRef(0);
  const rowsSeen = useRef(stationRows);
  const pointerMovedAt = useRef(-Infinity);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const onScroll = () => {
      if (isAtEnd(el)) {
        atEnd.current = true;
        endTop.current = el.scrollTop;
        held.current = false;
      } else if (el.scrollTop < endTop.current - END_MARGIN_PX) {
        // More than a row back up is the viewer leaving the end. Less is the
        // browser making room for a row being edited.
        atEnd.current = false;
        held.current = false;
      }
    };
    const onPointer = () => { pointerMovedAt.current = performance.now(); };
    el.addEventListener('scroll', onScroll, { passive: true });
    el.addEventListener('pointermove', onPointer, { passive: true });
    el.addEventListener('pointerdown', onPointer, { passive: true });
    return () => {
      el.removeEventListener('scroll', onScroll);
      el.removeEventListener('pointermove', onPointer);
      el.removeEventListener('pointerdown', onPointer);
    };
  }, [containerRef]);

  // Before the browser paints, so the new row is never seen below the edge
  // and the arrow has nothing to announce.
  useLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    // The first load isn't an arrival: a net opens at the top of its list.
    const arrived = newestSeen.current > 0 && newestCheckInId > newestSeen.current;
    newestSeen.current = newestCheckInId;
    const rowsChanged = rowsSeen.current !== stationRows;
    rowsSeen.current = stationRows;
    if (!arrived || sorted) {
      // Other rows now, from a search or a filter: look again. Not while a
      // row is being edited: its editor makes the list longer, and the viewer
      // hasn't moved.
      if (sorted || (rowsChanged && !paused && !held.current)) {
        atEnd.current = isAtEnd(el);
        endTop.current = el.scrollTop;
        held.current = false;
      }
      return;
    }
    if (!atEnd.current) return;
    held.current = paused || performance.now() - pointerMovedAt.current < POINTER_QUIET_MS
      || el.querySelector('[aria-expanded="true"]') !== null;
    if (!held.current) el.scrollTop = el.scrollHeight;
  }, [containerRef, stationRows, newestCheckInId, sorted, paused]);
}
