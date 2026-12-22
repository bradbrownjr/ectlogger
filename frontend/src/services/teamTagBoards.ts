import api, { BACKGROUND_REQUEST_CONFIG } from './api';

export interface Person {
  membership_id: number;
  name: string | null;
  callsign: string | null;
}
export type Channel = 'self' | 'radio' | 'phone' | 'in_person' | 'paper';
export interface Entry {
  id: number;
  kind: string;
  at: string;
  recorded_at: string;
  recorded_by: string | null;
  /** 'board' marks an entry the board wrote itself, such as no answer to a roll call. */
  channel: Channel | 'board';
  note: string | null;
  travel_minutes: number | null;
}
export type HeardSource = Channel | 'net_check_in' | 'net_recheck' | 'net_chat';
export interface Visit extends Person {
  id: number;
  version: number;
  state: 'in' | 'out' | 'en_route';
  place: string | null;
  location_id: number | null;
  place_text: string | null;
  mobile: boolean;
  task_label: string | null;
  expected_out_at: string | null;
  en_route_at: string | null;
  in_at: string | null;
  out_at: string | null;
  voided_at: string | null;
  open_at_close: boolean;
  /** Past the expected departure. */
  overdue: boolean;
  last_heard_at: string | null;
  last_heard_source: HeardSource | null;
  /** Longer than the board's check interval since last heard. */
  not_heard: boolean;
  /** Has not answered the open roll call. */
  unanswered: boolean;
  travel_minutes: number | null;
  held_equipment: string[];
  equipment_note: string | null;
  events: Entry[];
  actions: Record<'tag_in' | 'move' | 'tag_out' | 'assisted_in' | 'assisted_move' | 'assisted_out' | 'edit' | 'void' | 'im_ok' | 'heard', boolean>;
}
export interface Opening {
  name: string;
  net_id?: number | null;
  incident_label?: string | null;
  authorized_by_name?: string | null;
  authorized_by_role?: string | null;
  authorized_by_agency?: string | null;
  /** Minutes without contact before someone is overdue; 0 is off. */
  check_minutes?: number;
}
export interface Header extends Opening {
  id: number;
  opened_by: string | null;
  keeper: string | null;
  opened_at: string;
  closed_at: string | null;
  timezone: string;
  in_count: number;
  en_route_count?: number;
  overdue_count?: number;
  roll_call_started_at?: string | null;
  unanswered_count?: number;
  my_membership_id: number;
  actions: Record<'see_people' | 'tag_in' | 'tag_others' | 'en_route' | 'assisted_en_route' |
    'add_guest' | 'add_guest_without_unit' | 'handover' | 'close' |
    'start_roll_call' | 'end_roll_call' | 'export', boolean>;
}
export interface Board extends Header {
  tags: Visit[];
  handovers: Entry[];
  tag_choices: Person[];
  keeper_choices: Person[];
  guest_unit_ids: number[];
}
export type Update =
  | { type: 'tag_board_changed'; data: Header; handover?: Entry }
  | { type: 'member_tag_changed'; data: Visit; header: Header };

export interface Fields {
  channel: Channel;
  note?: string | null;
  place?: { mobile: true } | { location_id: number } | { place_text: string };
  task_label?: string | null;
  expected_out_at?: string | null;
  travel_minutes?: number | null;
}
interface Change extends Fields {
  kind: Visit['state'] | 'moved';
  membership_id: number;
  at: string | null;
  member_tag_id?: number;
  version?: number;
}
interface Guest {
  name: string;
  agency: string | null;
  title: string | null;
  phone: string | null;
  email: string | null;
  unit_id: number | null;
}

// ========== SIGN-IN SHEET AND ITS LAYOUTS ==========
export const SHEET_HEADINGS = ['occasion', 'date', 'start', 'end', 'name', 'title', 'agency', 'phone', 'email',
  'travel', 'time_in', 'time_out'] as const;
export type SheetHeading = typeof SHEET_HEADINGS[number];
export interface RosterLayoutFields {
  title: string;
  agency_id: number | null;
  labels: Partial<Record<SheetHeading, string>>;
  footer_text: string | null;
  source: string | null;
  revision_date: string | null;
  published: boolean;
}
export interface RosterLayout extends RosterLayoutFields {
  id: number;
  version: number;
  agency: string | null;
  is_default: boolean;
}
export interface SheetOptions {
  people: Person[];
  last_ids: number[];
  last_date: string | null;
  templates: RosterLayout[];
  default_template_id: number | null;
}
export interface SheetRequest {
  board_id?: number;
  blank: boolean;
  name?: string;
  on?: string | null;
  membership_ids?: number[];
  template_id: number | null;
}
export interface SheetRow extends Person {
  title: string | null;
  agency: string | null;
  phone: string | null;
  email: string | null;
  travel_minutes: number | null;
  time_in: string | null;
  time_out: string | null;
}
export interface Sheet {
  occasion: string;
  date: string | null;
  start: string | null;
  end: string | null;
  timezone: string;
  team_name: string;
  blank: boolean;
  layout: {
    title: string;
    agency: string | null;
    labels: Record<SheetHeading, string>;
    footer_text: string | null;
    source: string | null;
    revision_date: string | null;
  };
  rows: SheetRow[];
}
export function rosterLayouts(team: number) {
  const root = `/teams/${team}/roster-templates`;
  return {
    list: () => api.get<{ templates: RosterLayout[]; actions: { manage: boolean } }>(root),
    add: (data: RosterLayoutFields) => api.post<RosterLayout>(root, data),
    change: (id: number, data: RosterLayoutFields & { version: number }) => api.put<RosterLayout>(`${root}/${id}`, data),
    remove: (id: number, version: number) => api.delete(`${root}/${id}`, { params: { version } }),
  };
}

// ========== TAG BOARD REST CALLS ==========
export function tagBoards(team: number) {
  const root = `/teams/${team}/tag-boards`;
  return {
    list: () => api.get<{ boards: Header[]; check_minutes: number;
      actions: { open: boolean; sheet: boolean; manage_templates: boolean } }>(root),
    // A POST: the server records each export.
    exportCsv: (id: number) => api.post<Blob>(`${root}/${id}/export`, undefined, { responseType: 'blob' }),
    sheetOptions: (board_id?: number, name?: string) =>
      api.get<SheetOptions>(`${root}/sheet-options`, { params: { board_id, name } }),
    sheet: (data: SheetRequest) => api.post<Sheet>(`${root}/sheet`, data),
    header: (id: number) => api.get<Header>(`${root}/${id}/header`, BACKGROUND_REQUEST_CONFIG),
    read: (id: number, background = false) => api.get<Board>(`${root}/${id}`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    open: (data: Opening) => api.post<Header>(root, data),
    close: (id: number, ids: number[]) => api.post<Header>(`${root}/${id}/close`, { acknowledged_membership_ids: ids }),
    startRollCall: (id: number) => api.post<Header>(`${root}/${id}/roll-call`),
    endRollCall: (id: number) => api.post<Header>(`${root}/${id}/roll-call/end`),
    heard: (id: number, row: number, data: { channel: Channel; at?: string | null; note?: string | null }) =>
      api.post<Visit>(`${root}/${id}/tags/${row}/heard`, data),
    guest: (id: number, data: Guest) => api.post<Person>(`${root}/${id}/guests`, data),
    handover: (id: number, data: { membership_id: number; briefing: string; effective_at: string | null }) =>
      api.post<Header>(`${root}/${id}/handover`, data),
    change: (id: number, data: Change) => api.post<Visit>(`${root}/${id}/tags`, data),
    edit: (id: number, row: number, data: Fields & { version: number; in_at?: string; out_at?: string; en_route_at?: string }) =>
      api.patch<Visit>(`${root}/${id}/tags/${row}`, data),
    void: (id: number, row: number, data: { version: number; channel: Channel; reason: string }) =>
      api.post<Visit>(`${root}/${id}/tags/${row}/void`, data),
  };
}
