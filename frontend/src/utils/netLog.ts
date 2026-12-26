import { parseUtc } from './dateUtils';
// ========== FINISHING A NET'S LOG ==========
// A net can close without its log being sent ("finish the log later",
// POST /nets/{id}/close with hold_log). Until net control sends it
// (POST /nets/{id}/send-log) the server keeps log_held_since set: net control
// can still add and fix check-ins, chat is closed, the report is a draft and
// the net can't be archived. These rules are the app's copy of that.

interface NetLogState {
  status?: string;
  log_held_since?: string | null;
  log_due_at?: string | null;
}

/** Closed, with its log still waiting to be sent. */
export const isLogHeld = (net: NetLogState | null | undefined): boolean =>
  net?.status === 'closed' && !!net?.log_held_since;

/**
 * Closed a few minutes ago, its log not emailed yet (backend
 * services/net_log_due.py): the close can be undone with nobody told. Unlike a
 * held log nothing else is different, and archiving the net sends it.
 */
export const isLogDue = (net: NetLogState | null | undefined): boolean =>
  net?.status === 'closed' && !!net?.log_due_at;

/** "10:45 PM EST", when the log goes out. */
export const logDueTime = (dueAt: string, preferUtc = false): string =>
  parseUtc(dueAt).toLocaleTimeString(undefined, {
    hour: 'numeric', minute: '2-digit', timeZoneName: 'short', ...(preferUtc && { timeZone: 'UTC' }),
  });

/** How long after now to look at the net again: the server sends within 15 seconds of the time. */
export const logDueRecheckDelay = (dueAt: string, now = new Date()): number =>
  Math.max(0, parseUtc(dueAt).getTime() - now.getTime()) + 20_000;

/**
 * Net control can still work on the log: the net is running, or it closed to
 * finish its log. Gates the check-in form, Bulk add and coverage entry.
 */
export const isLogOpen = (net: NetLogState | null | undefined): boolean =>
  net?.status === 'active' || net?.status === 'lobby' || isLogHeld(net);

/**
 * Whether "who can this station hear?" is offered on a station's row. While
 * the net runs, only for stations still on it; while its log is being
 * finished every station has checked out, and what they heard and the radio
 * they used can still be filled in from their notes.
 */
export const canRecordHeard = (net: NetLogState | null | undefined, status: string | undefined): boolean =>
  isLogHeld(net) || (isLogOpen(net) && status !== 'checked_out');

/** Archive is offered on a closed net whose log has gone out. */
export const canArchiveNet = (net: NetLogState | null | undefined): boolean =>
  net?.status === 'closed' && !net?.log_held_since;

/**
 * Reopen is offered for 24 hours after a net closes (backend
 * services/net_reopen.py::reopen_until), once its log has gone. Until then the
 * banner's Undo does the same thing in one click.
 */
export const canReopenNet = (net: (NetLogState & { reopen_until?: string | null }) | null | undefined, now = new Date()): boolean =>
  net?.status === 'closed' && !isLogDue(net) && !!net.reopen_until && now <= parseUtc(net.reopen_until);

/** What to say once a net has closed: a reopened net whose log didn't change sends no second one. */
export const closedAsBefore = (net: { reopened_at?: string | null; log_sent_at?: string | null } | null | undefined): boolean =>
  !!net?.reopened_at && !!net.log_sent_at && parseUtc(net.log_sent_at) < parseUtc(net.reopened_at);

/** The "Keep chat open after closing" window, which a held log doesn't get. */
export const chatGraceMinutes = (
  net: (NetLogState & { chat_grace_period_minutes?: number | null }) | null | undefined,
): number | undefined => (isLogHeld(net) ? undefined : net?.chat_grace_period_minutes ?? undefined);

/** The note on a held net's page, report and statistics, after "Draft copy". */
export const DRAFT_LOG_NOTICE =
  "This net's log may change before net control approves and sends it.";

// ========== STATIONS FROM A PAPER LOG ==========
// A check-in added to a held log is logged at the time written down, or as
// "Not recorded" (backend CheckIn.time_not_recorded), never at the moment it
// was typed in after the net.

/** What a check-in with no recorded time shows in place of its time. */
export const TIME_NOT_RECORDED = 'Not recorded';

interface NetTimes {
  started_at?: string | null;
  closed_at?: string | null;
}

const asUtc = parseUtc;

/**
 * The moment a time of day ("HH:MM") typed for a held log refers to: that
 * time on the net's last day that isn't after its close, so a net running
 * past midnight reads 23:30 as the first evening and 00:30 as the morning
 * after. In the viewer's own zone, or UTC when they prefer it. Null for a
 * blank or malformed time, or a net with no close. The server refuses a time
 * before the net started.
 */
export const heldLogTimeToIso = (hhmm: string, net: NetTimes, preferUtc: boolean): string | null => {
  const match = /^(\d{1,2}):(\d{2})$/.exec(hhmm.trim());
  if (!match || !net.closed_at) return null;
  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  if (hours > 23 || minutes > 59) return null;
  const closed = asUtc(net.closed_at);
  const started = net.started_at ? asUtc(net.started_at) : null;
  // Each day back from the close, as far as the start (or one day).
  for (let back = 0; back <= 7; back += 1) {
    const day = new Date(closed.getTime() - back * 86400000);
    const at = preferUtc
      ? new Date(Date.UTC(day.getUTCFullYear(), day.getUTCMonth(), day.getUTCDate(), hours, minutes))
      : new Date(day.getFullYear(), day.getMonth(), day.getDate(), hours, minutes);
    if (at.getTime() <= closed.getTime()) return at.toISOString();
    if (started && day.getTime() < started.getTime()) break;
  }
  return null;
};

/** A check-in's time as the check-in list shows it. */
export const checkInTimeText = (
  checkIn: { checked_in_at: string; time_not_recorded?: boolean },
  format: (value: string) => string,
): string => (checkIn.time_not_recorded ? TIME_NOT_RECORDED : format(checkIn.checked_in_at));

// ========== WHO RAN THE NET ==========
// The server credits an NCS on an ended net only if they took part
// (backend services/ncs_attribution.py), and closing or sending a held log
// asks who ran it when that leaves nobody (GET /nets/{id}/ncs-needed).

/** The server's refusal when a close or send needs to say who ran the net. */
export const NCS_NEEDED_DETAIL = 'Choose who ran this net before closing it or sending its log.';

/** What an ended net with no credited NCS shows, as the ICS-309 and email do. */
export const NCS_NOT_RECORDED = 'Not recorded';

/**
 * The NCS line for a net's report: its credited callsigns, "Not recorded"
 * once it has ended without one, and null while it hasn't.
 */
export const ncsCreditLine = (
  net: (NetLogState & { ncs_callsign?: string | null }) | null | undefined,
): string | null => {
  if (net?.ncs_callsign) return net.ncs_callsign;
  return net?.status === 'closed' || net?.status === 'archived' ? NCS_NOT_RECORDED : null;
};

/** One choice per station in the check-in list, for "Who ran this net?". */
export const whoRanChoices = <T extends { id: number; callsign: string; name?: string | null }>(
  checkIns: T[],
): T[] => {
  const seen = new Set<string>();
  return checkIns.filter((c) => {
    const key = (c.callsign || '').toUpperCase();
    if (!key || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
};
