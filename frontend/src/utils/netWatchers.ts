// ========== WHO'S WATCHING (NCS ONLY) ==========
// Shapes GET /nets/{id}/watchers (backend services/net_watchers.py) for the
// Online chip's popover in the net header (components/netview/WatchersChip.tsx).
// The server decides who may see the list (permissions.py::may_see_watchers,
// sent as actions.see_watchers); nothing here hides anything.

export interface NetWatcher {
  user_id: number;
  callsign: string;
  name?: string | null;
}

export interface NetWatchers {
  // Signed in, watching, not checked in, and not hiding their callsign.
  watchers: NetWatcher[];
  // Signed in and watching, not checked in, hiding their callsign.
  hidden_count: number;
  // Watching without signing in.
  guest_count: number;
}

const countLine = (n: number, one: string, many: string): string =>
  `${n} ${n === 1 ? one : many}`;

// The unnamed lines under the callsigns: "2 others", "1 guest".
export function watcherCountLines(data: NetWatchers): string[] {
  const lines: string[] = [];
  if (data.hidden_count > 0) lines.push(countLine(data.hidden_count, 'other', 'others'));
  if (data.guest_count > 0) lines.push(countLine(data.guest_count, 'guest', 'guests'));
  return lines;
}

export function hasWatchers(data: NetWatchers): boolean {
  return data.watchers.length > 0 || data.hidden_count > 0 || data.guest_count > 0;
}
