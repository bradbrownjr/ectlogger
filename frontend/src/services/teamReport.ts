import api from './api';
import type { HoursIdentity, HoursIssue } from './teamHours';

// ========== MONTHLY REPORT, ARRL FORM 2 (backend app/teams/monthly_report.py) ==========
/** Where an activity is counted: a net session (items 5 and 7), one of items 8 to 15, or nowhere. */
export type ReportRow = 'net' | '8' | '9' | '10' | '11' | '12' | '13' | '14' | '15' | 'off';
export type ReportValueKey =
  | 'members' | 'net_sessions' | 'nts_sessions' | 'net_participants'
  | `count_${Exclude<ReportRow, 'net' | 'off'>}` | `hours_${Exclude<ReportRow, 'net' | 'off'>}`;
export type ReportTextKey = 'activity_details' | 'comments';
export type ReportHeaderKey = 'section' | 'jurisdiction' | 'ec_name';

/** value is typed when somebody typed one, otherwise drafted. */
export interface ReportText {
  drafted: string;
  typed: string | null;
  value: string;
}
export interface ReportValue {
  /** null for an item ECTLogger can't count. */
  computed: number | null;
  typed: number | null;
  value: number | null;
  /** The exact figure behind person-hours. */
  minutes: number | null;
}
export type ReportAttendee = HoursIdentity & { minutes: number };
export interface ReportActivity {
  key: string;
  name: string;
  date: string;
  started_at: string;
  open: boolean;
  net_id: number | null;
  board_ids: number[];
  row: ReportRow;
  /** Counted in items 5 and 7, alone or beside its row. */
  net_session: boolean;
  default_row: ReportRow;
  why: string;
  moved: boolean;
  reason: string | null;
  minutes: number;
  people: ReportAttendee[];
  guests: ReportAttendee[];
  stations: string[];
  missing: HoursIssue[];
  /** In the hours, awaiting a check-out time. Absent on months submitted earlier. */
  unconfirmed?: HoursIssue[];
  unresolved: HoursIssue[];
}
export interface ReportChange {
  key: string;
  item: string;
  label: string;
  was: number | null;
  now: number | null;
}
export interface MonthlyReportData {
  month: string;
  categories: Record<string, string>;
  first_day: string;
  last_day: string;
  timezone: string;
  team_name: string;
  as_of: string;
  over: boolean;
  mapping_version: string;
  header: Record<ReportHeaderKey, ReportText>;
  values: Record<ReportValueKey, ReportValue>;
  texts: Record<ReportTextKey, ReportText>;
  activities: ReportActivity[];
  members: (HoursIdentity & { stage: string })[];
  unknown_members: (HoursIdentity & { reason: string; message: string })[];
  attention_count: number;
  submitted: { at: string; by: string | null } | null;
  /** Once submitted: the items the records now count differently. */
  changed: ReportChange[];
  /** The section whose leaders read the month once it is submitted, or null. */
  section_reads: string | null;
  fingerprint: string;
  actions: { edit: boolean; submit: boolean; reopen: boolean; export_csv: boolean };
}
/** Only what is sent changes. null goes back to what ECTLogger works out. */
export interface ReportEdit {
  values?: Partial<Record<ReportValueKey, number | null>>;
  texts?: Partial<Record<ReportTextKey, string | null>>;
  header?: Partial<Record<ReportHeaderKey, string | null>>;
  placements?: Record<string, { row: ReportRow; reason?: string } | null>;
}

// An empty month is left off the request: the server reads it as last month.
const monthParams = (month: string) => (month ? { month } : {});
const path = (teamId: number) => `/teams/${teamId}/monthly-report`;

export const teamReportApi = {
  get: (teamId: number, month: string) => api.get<MonthlyReportData>(path(teamId), { params: monthParams(month) }),
  change: (teamId: number, month: string, edit: ReportEdit) =>
    api.patch<MonthlyReportData>(path(teamId), edit, { params: monthParams(month) }),
  submit: (teamId: number, month: string, body: { fingerprint: string; confirmed_attention: number }) =>
    api.post<MonthlyReportData>(`${path(teamId)}/submit`, body, { params: monthParams(month) }),
  reopen: (teamId: number, month: string) =>
    api.post<MonthlyReportData>(`${path(teamId)}/reopen`, null, { params: monthParams(month) }),
  csv: (teamId: number, month: string) =>
    api.get<Blob>(`${path(teamId)}.csv`, { params: monthParams(month), responseType: 'blob' }),
};
