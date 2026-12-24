import api from './api';
import type { ReportText, ReportTextKey, ReportValueKey } from './teamReport';

// ========== SECTION REPORT, ARRL FORM 4 (backend app/teams/section_report.py) ==========
/** reported: its team submitted. entered: the section typed it in. waiting: the team hasn't
 * submitted. not_shared: the team keeps it. no_report: no team here. vacant: no EC. */
export type CountyStatus = 'reported' | 'entered' | 'waiting' | 'not_shared' | 'no_report' | 'vacant';
export interface SectionCounty {
  /** null for a linked team that isn't on the section's list. */
  county_id: number | null;
  team_id: number | null;
  name: string;
  status: CountyStatus;
  at: string | null;
  values: Record<ReportValueKey, number | null>;
  reporter: string;
  activity_details: string;
  comments: string;
  /** 0 when the section typed nothing in. */
  entry_version: number;
}
export interface SectionTotal {
  /** null when no county gave the figure. */
  value: number | null;
  /** Counties that reported and left this figure out. */
  not_stated: string[];
}
export interface SectionReportData {
  month: string;
  categories: Record<string, string>;
  timezone: string;
  section_name: string;
  over: boolean;
  counties: SectionCounty[];
  totals: Record<ReportValueKey, SectionTotal>;
  /** Counties whose report is awaited, and those with no EC to send one. */
  missing: string[];
  vacant: string[];
  positions: number | null;
  /** Typed for an earlier month and still standing. */
  positions_carried: boolean;
  dec_callsigns: string;
  reporters: number;
  reporter_callsigns: string[];
  no_callsign: string[];
  texts: Record<ReportTextKey, ReportText>;
  version: number;
  fingerprint: string;
  submitted: { at: string; by: string | null } | null;
  changed: { name: string; what: 'added' | 'changed' | 'removed' }[];
  actions: { edit: boolean; submit: boolean; reopen: boolean };
}
/** Only what is sent changes. null on a text goes back to the drafted one. */
export interface SectionReportEdit {
  positions?: number | null;
  dec_callsigns?: string | null;
  activity_details?: string | null;
  comments?: string | null;
}
/** What a county reported some other way. A figure left out is one it didn't give. */
export interface SectionCountyEntry {
  county_id: number | null;
  team_id: number | null;
  version: number;
  values: Partial<Record<ReportValueKey, number>>;
  reporter: string;
  activity_details: string;
  comments: string;
}

const path = (sectionId: number) => `/teams/${sectionId}/section-report`;

/** One section's month. An empty month is left off: the server reads it as last month. */
export function sectionReportApi(sectionId: number, month: string) {
  const params = month ? { month } : {};
  return {
    get: () => api.get<SectionReportData>(path(sectionId), { params }),
    change: (version: number, edit: SectionReportEdit) => api.patch<SectionReportData>(path(sectionId), { version, ...edit }, { params }),
    enter: (entry: SectionCountyEntry) => api.put<SectionReportData>(`${path(sectionId)}/counties`, entry, { params }),
    remove: (countyId: number, version: number) =>
      api.delete<SectionReportData>(`${path(sectionId)}/counties/${countyId}`, { params: { ...params, version } }),
    submit: (fingerprint: string, missing: number) =>
      api.post<SectionReportData>(`${path(sectionId)}/submit`, { fingerprint, confirmed_missing: missing }, { params }),
    reopen: () => api.post<SectionReportData>(`${path(sectionId)}/reopen`, null, { params }),
    csv: () => api.get<Blob>(`${path(sectionId)}.csv`, { params, responseType: 'blob' }),
  };
}
