import api, { BACKGROUND_REQUEST_CONFIG, type TeamIdentity } from './api';

// ========== INCIDENTS AND SECTION NET TOTALS (backend routers/teams_incidents.py, teams_section_nets.py) ==========

export type IncidentKind = 'real' | 'drill' | 'exercise' | 'event';
export type MemberGroup = 'active' | 'iss' | 'reserve' | 'trainee';

export interface ParticipationLine {
  name: string; county_id: number | null; listed: boolean; check_ins: number; nets: number; rechecks: number; remote: number;
  kinds: Record<'agency' | 'member' | 'iss' | 'general', number>; stations: string[];
}
export interface ParticipationNet { id: number; name: string; started_at: string; check_ins: number }
export interface Participation {
  check_ins: number; stations: number; rechecks: number; counties_heard: number; counties: number;
  lines: ParticipationLine[]; nets: ParticipationNet[];
}
export interface SectionNetCheckIns extends Participation {
  section_name: string; timezone: string; first: string; last: string; available: ParticipationNet[];
}
export interface CountyNet {
  id: number; name: string; started_at: string;
  check_ins: { callsign: string; kind: 'agency' | 'member' | 'iss' | 'general' | null; remote: boolean | null }[];
}
export interface CountyNetCheckIns { section_name: string | null; timezone: string; first: string; last: string; nets: CountyNet[] }

export interface IncidentSummary {
  id: number; name: string; kind: IncidentKind; opened_at: string; closed_at: string | null; team: TeamIdentity; nets: number;
}
export interface IncidentFields { name: string; kind: IncidentKind; agency: string | null; agency_reference: string | null }
export interface IncidentPeriod { id: number; starts_at: string; ends_at: string }
export interface IncidentNet {
  id: number; name: string; status: string; starts_at: string | null; team: TeamIdentity; period_id: number | null; check_ins: number;
}
export interface IncidentRecord { kind: 'net' | 'activity' | 'deployment'; id: number; name: string; closed: boolean; starts_at: string | null }
export interface StatusQuestion { question: string; choices: string[] }
export interface StatusReport {
  id: number; answers: { question: string; answer: string }[]; reported_by: string | null; reported_at: string; entered_by: string | null;
}
export interface StatusBoardData { period_id: number | null; counties: { county_id: number; name: string; reports: StatusReport[] }[] }
export interface IncidentReminders { version: number; minutes: number | null; groups: MemberGroup[]; unit_ids: number[]; people: number | null }
export interface Incident extends IncidentFields {
  id: number; team: TeamIdentity; timezone: string; opened_at: string; opened_by: string | null; closed_at: string | null; version: number;
  periods: IncidentPeriod[]; nets: IncidentNet[]; records: IncidentRecord[]; teams: TeamIdentity[];
  participation: Participation | null; own_check_ins: CountyNet[] | null;
  status: StatusBoardData[] | null; questions: StatusQuestion[] | null; own_county_id: number | null;
  reminders: IncidentReminders | null; team_minutes: number | null; own_minutes: number | null;
  actions: { manage: boolean; attach: boolean; report_status: boolean };
}
export interface IncidentOptions { records: IncidentRecord[]; schedules: TeamIdentity[]; units: TeamIdentity[] }
export interface NetDue { net_id: number; name: string; incident: string; starts_at: string }

export const incidentApi = (teamId: number) => {
  const base = `/teams/${teamId}/incidents`;
  return {
    list: () => api.get<{ incidents: IncidentSummary[]; timezone: string; may_open: boolean }>(base),
    open: (data: IncidentFields) => api.post<Incident>(base, data),
    get: (id: number, background = false) => api.get<Incident>(`${base}/${id}`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    update: (id: number, data: IncidentFields & { version: number; closed: boolean }) => api.put<Incident>(`${base}/${id}`, data),
    options: (id: number) => api.get<IncidentOptions>(`${base}/${id}/options`),
    periods: (id: number, version: number, periods: { id: number | null; starts_at: string; ends_at: string }[]) =>
      api.put<Incident>(`${base}/${id}/periods`, { version, periods }),
    link: (id: number, record: Pick<IncidentRecord, 'kind' | 'id'>, attached: boolean) =>
      api.post<Incident>(`${base}/${id}/links`, { kind: record.kind, id: record.id, attached }),
    createNets: (id: number, templateId: number, starts: string[]) => api.post<Incident>(`${base}/${id}/nets`, { template_id: templateId, starts }),
    reminders: (id: number, data: { version: number; minutes: number | null; groups: MemberGroup[]; unit_ids: number[] }) =>
      api.put<Incident>(`${base}/${id}/reminders`, data),
    ownReminder: (id: number, minutes: number | null) => api.put<Incident>(`${base}/${id}/my-reminder`, { minutes }),
    reportStatus: (id: number, data: { period_id: number | null; county_id: number; answers: { question: string; answer: string }[]; reported_by: string | null }) =>
      api.post<Incident>(`${base}/${id}/status`, data),
    questions: () => api.get<{ questions: StatusQuestion[]; version: number }>(`/teams/${teamId}/status-questions`),
    saveQuestions: (version: number, questions: StatusQuestion[]) =>
      api.put<{ questions: StatusQuestion[]; version: number }>(`/teams/${teamId}/status-questions`, { version, questions }),
  };
};

export const netsDue = () => api.get<NetDue[]>('/teams/nets-due', BACKGROUND_REQUEST_CONFIG);

export interface TotalsQuery { first?: string; last?: string; net_id?: number[] }
// FastAPI reads a list as a repeated name: net_id=1&net_id=2.
const totalsParams = ({ first, last, net_id }: TotalsQuery) => {
  const params = new URLSearchParams();
  if (first) params.set('first', first);
  if (last) params.set('last', last);
  net_id?.forEach((id) => params.append('net_id', String(id)));
  return params;
};
export const sectionNetsApi = (teamId: number) => ({
  totals: (query: TotalsQuery) => api.get<SectionNetCheckIns>(`/teams/${teamId}/net-check-ins`, { params: totalsParams(query) }),
  csv: (query: TotalsQuery) => api.get<Blob>(`/teams/${teamId}/net-check-ins.csv`, { params: totalsParams(query), responseType: 'blob' }),
  text: (query: TotalsQuery) => api.get<string>(`/teams/${teamId}/net-check-ins.txt`, { params: totalsParams(query), responseType: 'text' }),
  county: (query: TotalsQuery) => api.get<CountyNetCheckIns>(`/teams/${teamId}/section-net-check-ins`, { params: totalsParams(query) }),
});
