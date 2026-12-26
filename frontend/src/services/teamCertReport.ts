import api from './api';

// ========== MAINE'S ANNUAL CERT REPORT (backend app/teams/cert_report.py) ==========
export interface CertReportData {
  team_name: string;
  timezone: string;
  ending: string;
  first_day: string;
  last_day: string;
  next_first_day: string;
  next_last_day: string;
  summary: {
    members: number;
    exercises: number;
    deployments: number;
    training_events: number;
    nets: number;
    person_hours: number;
    courses: number;
  };
  /** Entries whose time isn't recorded, so not in the person-hours. */
  unrecorded: number;
  activities: { key: string; date: string; name: string; type: string; people: number; person_hours: number; details: string }[];
  completed: { membership_id: number; name: string; callsign: string; course: string; completed_on: string; checked: boolean }[];
  scheduled: { id: number; date: string; name: string; place: string; courses: string; repeats: string }[];
  /** No addresses: only the spreadsheet has them. */
  roster: { membership_id: number; name: string; callsign: string; status: string; certifications: string; unit: string; duties: string }[];
}

// An empty date is left off the request: the server reads it as today.
const endingParams = (ending: string) => (ending ? { ending } : {});
const path = (teamId: number) => `/teams/${teamId}/cert-report`;

export const teamCertReportApi = {
  get: (teamId: number, ending: string) => api.get<CertReportData>(path(teamId), { params: endingParams(ending) }),
  xlsx: (teamId: number, ending: string) =>
    api.get<Blob>(`${path(teamId)}.xlsx`, { params: endingParams(ending), responseType: 'blob' }),
};
