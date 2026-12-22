import type { Board, Person, Update, Visit } from '../services/teamTagBoards';

export function personLabel(person: Person) {
  return [person.name, person.callsign].filter(Boolean).join(' · ') || `Member #${person.membership_id}`;
}

/** Everyone still on the board: in or en route, and not voided. */
export function isOpen(row: Visit) {
  return !row.voided_at && row.state !== 'out';
}

// Groups the people still on the board by place, overdue first, so nobody who
// has left is listed at a site. Departed and voided visits have their own section.
export function byPlace(rows: Visit[]) {
  const groups = new Map<string, Visit[]>();
  const open = rows.filter(isOpen).sort((a, b) => Number(b.overdue) - Number(a.overdue));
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
  return row.events.length === 1 || latest?.kind === 'out' || latest?.kind === 'voided';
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
  if (existing && existing.version > row.version) return board;
  const tags = existing ? board.tags.map(item => item.id === row.id ? row : item) : [...board.tags, row];
  return { ...board, ...message.header, tags };
}

// API timestamps already carry the team offset. Preserve the displayed minute
// when populating an input, even when the browser is in another time zone.
export function teamTime(value: string | null, timeZone: string) {
  return value ? new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short', timeZone }) : '';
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
  throw new Error(`Choose a valid time in ${timeZone}.`);
}
