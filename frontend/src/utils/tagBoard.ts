import type { AfterVoid, Board, Header, HeardSource, Person, Update, Visit } from '../services/teamTagBoards';

export function personLabel(person: Person) {
  return [person.name, person.callsign].filter(Boolean).join(' · ') || `Member #${person.membership_id}`;
}

/** Everyone still on the board: in or en route, and not voided. */
export function isOpen(row: Visit) {
  return !row.voided_at && row.state !== 'out';
}

/** The person's own "I was there" that nobody has confirmed or declined. */
export function isWaiting(row: Visit) {
  return row.pending && !row.voided_at;
}

/** Overdue either way: past an expected arrival or departure, or not heard from within the check interval. */
export function isOverdue(row: Visit) {
  return isOpen(row) && Boolean(row.overdue || row.not_heard);
}

/** The people who became overdue since the last look. The first look at a board reports nobody. */
export function newlyOverdue(seen: ReadonlySet<number> | undefined, rows: Visit[]) {
  return seen ? rows.filter(row => isOverdue(row) && !seen.has(row.id)) : [];
}

export const heardSources: Record<HeardSource, string> = {
  self: 'In the app', radio: 'Radio', phone: 'Phone', in_person: 'In person', paper: 'Paper',
  net_check_in: 'Net check-in', net_recheck: 'Net recheck', net_chat: 'Net chat',
};

/** Whether time alone can change this board, so it needs refreshing with nobody touching it. */
export function hasTimer(board: Board) {
  return !board.closed_at && board.tags.some(isOpen)
    && Boolean(board.check_minutes || board.roll_call_started_at || board.net_id
      || board.tags.some(row => row.expected_out_at || (row.state === 'en_route' && row.expected_in_at)));
}

// Groups the people still on the board by place, overdue first, so nobody who
// has left is listed at a site. Departed and voided visits have their own section.
export function byPlace(rows: Visit[]) {
  const groups = new Map<string, Visit[]>();
  const open = rows.filter(isOpen).sort((a, b) => Number(isOverdue(b)) - Number(isOverdue(a)));
  for (const row of open) {
    const key = row.place || 'No place recorded';
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(row);
  }
  return [...groups].sort(([a], [b]) => a.localeCompare(b));
}

// The server omits open visits from tag_choices. Moving or correcting a
// visit leaves that picker alone, as does arriving after En route.
export function changesPicker(row: Visit) {
  const latest = row.events[row.events.length - 1];
  return row.events.length === 1 || ['out', 'voided', 'restored'].includes(latest?.kind);
}

export function applyUpdate(board: Board, message: Update): Board {
  if (message.type === 'tag_board_changed') {
    const handover = message.handover;
    const handovers = handover && !board.handovers.some(item => item.id === handover.id)
      ? [...board.handovers, handover] : board.handovers;
    return { ...board, ...message.data, handovers };
  }
  const row = message.data;
  const existing = board.tags.find(item => item.id === row.id);
  // Being heard from adds an entry without changing the visit's version.
  if (existing && (existing.version > row.version
    || (existing.version === row.version && existing.events.length > row.events.length))) return board;
  const tags = existing ? board.tags.map(item => item.id === row.id ? row : item) : [...board.tags, row];
  return { ...board, ...message.header, tags };
}

// API timestamps already carry the team offset. Preserve the displayed minute
// when populating an input, even when the browser is in another time zone.
// The date is left off a time that is today in that zone.
export function teamTime(value: string | null, timeZone: string, now = new Date()) {
  if (!value) return '';
  const time = new Date(value);
  const day = (date: Date) => date.toLocaleDateString('en-CA', { timeZone });
  return time.toLocaleString(undefined, { dateStyle: day(time) === day(now) ? undefined : 'medium', timeStyle: 'short', timeZone });
}

/** "Jan 8, 2026, 7:00 PM to 9:00 PM", with the second date only when the day changes. */
export function span(from: string, to: string | null, timeZone: string, now = new Date()) {
  const day = (value: string) => new Date(value).toLocaleDateString('en-CA', { timeZone });
  // teamTime leaves the date off a time on the day given as "now".
  return `${teamTime(from, timeZone, now)} to ${teamTime(to, timeZone, to && day(to) === day(from) ? new Date(to) : now)}`;
}

/** The zone in plain words, "Eastern time" for America/New_York. Intl's "longGeneric" name is the CLDR
 * one that holds all year (MDN, Intl.DateTimeFormat timeZoneName); a zone with no such name keeps what
 * the browser gives. */
export function zoneName(timeZone: string) {
  if (timeZone === 'UTC' || timeZone === 'Etc/UTC') return 'UTC';
  const options = { timeZone, timeZoneName: 'longGeneric' } as unknown as Intl.DateTimeFormatOptions;
  const name = new Intl.DateTimeFormat('en-US', options).formatToParts(new Date())
    .find(part => part.type === 'timeZoneName')?.value;
  // "(Canada)" is dropped: a team knows which country its own zone is in.
  return name?.replace(/ Time( \(Canada\))?$/, ' time') ?? timeZone;
}

// Find the UTC instant for the entered wall time using the offset on that
// date. Round-trip to reject a missing hour at the spring clock change.
export function instant(value: string, timeZone: string) {
  if (!value) return null;
  const wall = Date.parse(value + 'Z');
  const format = new Intl.DateTimeFormat('sv-SE', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  let candidate = wall;
  for (let step = 0; step < 3; step++) {
    const displayed = format.format(candidate).replace(' ', 'T');
    if (displayed === value) return new Date(candidate).toISOString();
    candidate += wall - Date.parse(displayed + 'Z');
  }
  throw new Error(`Choose a valid time in ${zoneName(timeZone)}.`);
}

/** What striking a visit that began as a move does to the person, before it is struck or after.
 * Nothing for any other visit. person is a name. */
export function afterVoidText(result: AfterVoid, person: string, done = false) {
  if (result.nowhere) return done ? `${person} isn't tagged in anywhere now.` : `${person} won't be tagged in anywhere.`;
  if (!result.state) return undefined;
  // The viewer may not see that activity, so not what the person was doing there.
  if (result.state === 'elsewhere') return `${person} ${done ? 'is back at' : 'goes back to'} the activity they were moved from.`;
  const state = result.state === 'in' ? 'in at' : 'en route to';
  return `${person} ${done ? 'is back to being' : 'goes back to being'} ${state} ${result.activity}.`;
}

/** Who is in, or who came once it is over. Nothing when no attendance was recorded, or when this viewer may
 * not see a finished activity's people. A drill or activation may close with people still in the field. */
export function attendance(board: Header) {
  if (!board.closed_at) return `${board.in_count} in`;
  return [board.attended_count && `${board.attended_count} attended`, !board.is_meeting && board.in_count && `${board.in_count} still in`]
    .filter(Boolean).join(', ') || undefined;
}
