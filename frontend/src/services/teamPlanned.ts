import api, { BACKGROUND_REQUEST_CONFIG } from './api';
import type { ActivityKind, Header, MeetingPlace, Purpose } from './teamTagBoards';

// ========== ACTIVITIES PLANNED AHEAD ==========
// backend/app/routers/teams_planned.py. Not started, so none of these is a tag board.
export type Repeat = 'weekly' | 'two_weeks' | 'monthly' | 'quarterly' | 'yearly';
export type PlanScope = 'one' | 'all';
export interface Planned {
  id: number;
  version: number;
  kind: ActivityKind;
  name: string;
  starts_at: string;
  ends_at: string;
  timezone: string;
  place: string | null;
  location_id: number | null;
  place_text: string | null;
  purposes: Purpose[];
  details: string | null;
  repeat: Repeat | null;
  /** The day the repeat is counted from. It stays when one date is moved. */
  repeat_from: string;
  repeat_last: boolean;
  cancelled: boolean;
  /** Its end has passed and nobody started it. */
  past: boolean;
  planned_by: string | null;
  board_id: number | null;
  actions: Record<'start' | 'change' | 'cancel' | 'restore' | 'remove' | 'record' | 'code', boolean>;
}
export interface PlannedDetail extends Planned {
  /** The open activity this address leads to: its own, or another date's of the same series. */
  open_board_id: number | null;
  next: { id: number; starts_at: string } | null;
  last: { id: number; name: string; kind: ActivityKind | null; date: string } | null;
}
export interface PlannedList { planned: Planned[]; actions: { plan: boolean } }
export interface PlannedInput {
  kind: ActivityKind;
  name: string;
  starts_at: string;
  ends_at: string;
  place: MeetingPlace | null;
  purposes: Purpose[];
  details: string | null;
  repeat: Repeat | null;
  repeat_last: boolean;
}

export function plannedApi(team: number) {
  const root = `/teams/${team}/planned-activities`;
  return {
    list: (background = false) => api.get<PlannedList>(root, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    read: (id: number, background = false) => api.get<PlannedDetail>(`${root}/${id}`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    code: (id: number) => api.get<{ url: string; image: string }>(`${root}/${id}/code`),
    add: (data: PlannedInput) => api.post<Planned>(root, data),
    change: (id: number, data: PlannedInput & { version: number; scope: PlanScope }) => api.put<Planned>(`${root}/${id}`, data),
    cancel: (id: number, version: number, scope: PlanScope) => api.post<Planned>(`${root}/${id}/cancel`, { version, scope }),
    restore: (id: number, version: number) => api.post<Planned>(`${root}/${id}/restore`, { version }),
    remove: (id: number, version: number) => api.delete(`${root}/${id}`, { params: { version } }),
    /** seen: the open activities the person was shown first. */
    start: (id: number, seen: number[]) => api.post<Header>(`${root}/${id}/start`, { seen_open_ids: seen }),
  };
}
