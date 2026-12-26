import api from './api';
import type { Purpose } from './teamTagBoards';

// ========== TEAM HOURS (backend app/teams/hours.py) ==========
export interface HoursFigures {
  /** board_minutes + net_minutes + reported_minutes. The other figures are never part of it. */
  minutes: number;
  board_minutes: number;
  net_minutes: number;
  /** Time members logged themselves. */
  reported_minutes: number;
  overlap_here_minutes: number;
  overlap_elsewhere_minutes: number;
  travel_minutes: number;
}
export interface HoursTotals extends HoursFigures {
  people: number;
}
export interface HoursIdentity {
  membership_id: number;
  name: string | null;
  callsign: string | null;
}
export type HoursRow = HoursFigures & HoursIdentity;
export type HoursPerson = HoursRow & { activities: number };
/** Somebody whose time is not in the hours, and why. */
export interface HoursIssue extends HoursIdentity {
  source: 'board' | 'net' | 'reported';
  reason: string;
  message: string;
}
/** Time a member logged. Either start and end, "HH:MM:SS" by the team's clock, or only minutes. */
export interface HoursEntry {
  id: number;
  membership_id: number;
  what: string;
  purpose: Purpose;
  day: string;
  start: string | null;
  end: string | null;
  minutes: number;
  travel_minutes: number;
  version: number;
  may_change: boolean;
}
export type HoursEntryFields = Pick<HoursEntry, 'what' | 'purpose' | 'day' | 'travel_minutes'>
  & ({ start: string; end: string } | { minutes: number });
export interface HoursActivity {
  key: string;
  name: string;
  net_id: number | null;
  board_ids: number[];
  started_at: string;
  date: string;
  open: boolean;
  people: HoursRow[];
  missing: HoursIssue[];
  /** In the hours, awaiting a check-out time. Absent on months submitted earlier. */
  unconfirmed?: HoursIssue[];
  unresolved: HoursIssue[];
  not_counted: HoursIssue[];
  /** Not empty when this is time members logged, not a net or an activity. */
  entries: HoursEntry[];
  // Sent only with the whole team's result.
  totals?: HoursTotals;
  externals?: HoursRow[];
}
export interface HoursReportData {
  period: string;
  first_day: string;
  last_day: string;
  timezone: string;
  as_of: string;
  team_name: string;
  /** False: the team's totals, and only the viewer's own rows. */
  whole_team: boolean;
  actions: { export_csv: boolean; monthly_report: boolean; log_time: boolean; cert_report?: boolean };
  totals: HoursTotals & { activities: number };
  people: HoursPerson[];
  activities: HoursActivity[];
  external_totals?: HoursTotals;
  externals?: HoursPerson[];
}

// An empty period is left off the request: the server reads it as this month.
const periodParams = (period: string) => (period ? { period } : {});

export const teamHoursApi = {
  get: (teamId: number, period: string) =>
    api.get<HoursReportData>(`/teams/${teamId}/hours`, { params: periodParams(period) }),
  csv: (teamId: number, period: string) =>
    api.get<Blob>(`/teams/${teamId}/hours.csv`, { params: periodParams(period), responseType: 'blob' }),
  logTime: (teamId: number, fields: HoursEntryFields) => api.post<void>(`/teams/${teamId}/hours/entries`, fields),
  changeTime: (teamId: number, entryId: number, fields: HoursEntryFields & { version: number }) =>
    api.put<void>(`/teams/${teamId}/hours/entries/${entryId}`, fields),
  removeTime: (teamId: number, entryId: number, version: number) =>
    api.delete<void>(`/teams/${teamId}/hours/entries/${entryId}`, { params: { version } }),
};
