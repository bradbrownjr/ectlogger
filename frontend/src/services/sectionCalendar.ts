import api from './api';
import type { ActivityKind } from './teamTagBoards';

export interface SectionCalendarEntry {
  /** null: a team that isn't listed on the Teams page, unless you are on it or lead the section. */
  team: string | null;
  kind: 'net' | ActivityKind;
  name: string;
  start: string;
  end: string;
  cancelled: boolean;
  path?: string;
}

export interface SectionCalendarFeed {
  enabled: boolean;
  url: string | null;
  last_fetched_at: string | null;
}

interface SectionCalendarData {
  /** The section's name. */
  section: string;
  entries: SectionCalendarEntry[];
  feed: SectionCalendarFeed;
  actions: { manage_feed: boolean };
}

export function sectionCalendarApi(section: number) {
  const root = `/teams/${section}/calendar`;
  return {
    read: (start: Date, end: Date) => api.get<SectionCalendarData>(root, { params: { start, end } }),
    download: (start: Date, end: Date) => api.get<Blob>(`${root}/download.ics`, { params: { start, end }, responseType: 'blob' }),
    issue: () => api.post<SectionCalendarFeed>(`${root}/feed`),
    revoke: () => api.delete(`${root}/feed`),
  };
}
