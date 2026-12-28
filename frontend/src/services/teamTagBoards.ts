import api, { BACKGROUND_REQUEST_CONFIG } from './api';
import type { ServiceRequest, ServiceRequestInput } from './teamCallouts';

export interface Person {
  membership_id: number;
  name: string | null;
  callsign: string | null;
}
export interface TrainingCourseRef {
  course_key?: string | null;
  course_id?: number | null;
}
export interface SessionCourse extends TrainingCourseRef { name: string }
export interface TrainingSessionInput {
  courses: TrainingCourseRef[];
  trainer_ids: number[];
  trainer_name?: string | null;
  trainer_organization?: string | null;
}
export interface TrainingSession extends TrainingSessionInput {
  courses: SessionCourse[];
  trainers: Person[];
}
export interface CreditPerson extends Person { confirmed: boolean; taught: boolean }
export interface CreditOptions { courses: SessionCourse[]; people: CreditPerson[] }
export interface CreditSummary { count: number; people: Person[] }

export type Channel = 'self' | 'radio' | 'phone' | 'in_person' | 'paper';
export interface Entry {
  id: number;
  kind: string;
  at: string;
  recorded_at: string;
  /** The person, or the sign-in tablet's name when recorded_at_device. */
  recorded_by: string | null;
  recorded_at_device: boolean;
  /** 'board' marks an entry the board wrote itself, such as no answer to a roll call.
   * 'tablet' was made at a sign-in tablet, by nobody in particular. */
  channel: Channel | 'board' | 'tablet';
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
  /** When someone en route should get there. Means nothing once they're in. */
  expected_in_at: string | null;
  en_route_at: string | null;
  in_at: string | null;
  out_at: string | null;
  voided_at: string | null;
  open_at_close: boolean;
  /** The person's own "I was there", not confirmed. It counts for nothing yet. */
  pending: boolean;
  /** Past the expected departure, or en route past the expected arrival. */
  overdue: boolean;
  /** Still en route past the expected arrival. */
  past_arrival: boolean;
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
  actions: Record<'tag_in' | 'move' | 'tag_out' | 'assisted_in' | 'assisted_move' | 'assisted_out' | 'edit' | 'void' | 'im_ok' | 'heard' |
    'attendee_out' | 'confirm', boolean>;
}
/** What striking a visit does to where the person is. */
export interface AfterVoid {
  /** How they are shown again at the activity they were moved from;
   * 'elsewhere' when this viewer may not see that activity. */
  state: 'in' | 'en_route' | 'elsewhere' | null;
  /** That activity, for someone who may see it. */
  activity: string | null;
  nowhere: boolean;
  training_credit?: { count: number; courses: string[]; may_remove: boolean } | null;
}
// ========== MEETINGS ==========
export type Purpose = 'business_meeting' | 'training' | 'exercise' | 'equipment_maintenance' | 'public_service' |
  'community_service' | 'emergency' | 'skywarn' | 'other';
export type MeetingPlace = { location_id: number } | { place_text: string };
/** The viewer's own "I was there". */
export interface Claim {
  status: 'waiting' | 'declined';
  in_at: string;
  out_at: string;
  travel_minutes: number | null;
}
export interface MeetingOptions {
  name: string;
  timezone: string;
  people: Person[];
  last: { date: string; ids: number[]; location_id: number | null; place_text: string | null; purposes: Purpose[] } | null;
}
/** Times left out are the meeting's own. */
interface AttendanceTimes {
  in_at: string | null;
  out_at: string | null;
  travel_minutes: number | null;
}
export interface MeetingAttendees {
  channel: 'paper' | 'in_person';
  attendees: (AttendanceTimes & { membership_id: number })[];
  guests: (AttendanceTimes & Omit<Guest, 'unit_id' | 'not_on_roster'>)[];
}
export interface MeetingLog extends MeetingAttendees {
  training_session?: TrainingSessionInput | null;
  kind: ActivityKind;
  name: string;
  /** Null only for a drill or activation. */
  place: MeetingPlace | null;
  purposes: Purpose[];
  notes: string | null;
  starts_at: string;
  ends_at: string;
  /** The planned activity this was, when nobody started it here. */
  planned_id?: number;
}

// ========== ACTIVITIES ==========
export type ActivityKind = 'meeting' | 'drill' | 'activation' | 'work_session';
export interface OpenActivity {
  id: number;
  name: string;
  kind: ActivityKind | null;
}
/** Where somebody being tagged in still is. activity and state are null for a recorder who may not know, and
 * who can then move them only at the current time. */
export interface Elsewhere {
  activity: string | null;
  state: 'in' | 'en_route' | null;
  /** Sent back as moving_from. It names that one visit, as it was. */
  reference: string;
  held_equipment: string[];
  equipment_note: string | null;
}

export interface Opening {
  training_session?: TrainingSessionInput | null;
  name: string;
  kind?: ActivityKind | null;
  net_id?: number | null;
  incident_label?: string | null;
  authorized_by_name?: string | null;
  authorized_by_role?: string | null;
  authorized_by_agency?: string | null;
  /** Minutes without contact before someone is overdue; 0 is off. */
  check_minutes?: number;
}
export interface MeetingOpening extends Opening {
  place: MeetingPlace;
  purposes: Purpose[];
}
// ---------- Notes, after-action report and their files ----------
export type RecordSection = 'notes' | 'after_action';
export interface ActivityFile {
  id: number;
  section: RecordSection;
  file_name: string;
  size: number;
  added_by: string | null;
  added_at: string;
}
export interface AfterAction {
  written_on: string | null;
  completed_by: string | null;
  position: string | null;
  objectives: 'met' | 'not_met' | 'none_set' | null;
  went_well: string | null;
  to_improve: string | null;
  not_met_reason: string | null;
  other: string | null;
  follow_up: string | null;
}
export interface Header extends Opening, Partial<AfterAction> {
  training_session?: TrainingSession | null;
  training_credit?: CreditSummary | null;
  id: number;
  opened_by: string | null;
  /** Null on an open one with nobody running it. */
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
  /** Null on one started before there were kinds. */
  kind: ActivityKind | null;
  is_meeting: boolean;
  /** With several meetings open, for someone who may choose: what the sign-in tablets show. */
  tablets?: 'here' | 'elsewhere' | 'choose' | null;
  /** Typed in afterward. */
  logged: boolean;
  my_claim?: Claim | null;
  attended_count?: number | null;
  /** Entries waiting, for someone who may confirm all of them. */
  pending_count?: number | null;
  purposes?: Purpose[] | null;
  place?: string | null;
  /** Whether there is something to read. The rest comes with one activity, not with the list. */
  has_notes?: boolean;
  has_report?: boolean;
  notes?: string | null;
  notes_version?: number | null;
  report_version?: number | null;
  files?: ActivityFile[] | null;
  /** What was written when it was planned. */
  agenda?: string | null;
  actions: Record<'see_people' | 'tag_in' | 'tag_others' | 'en_route' | 'assisted_en_route' |
    'add_guest' | 'add_guest_without_unit' | 'handover' | 'close' |
    'start_roll_call' | 'end_roll_call' | 'export' | 'code' | 'tag_out_attendees' | 'everyone_out' |
    'edit_meeting' | 'write_record' | 'add_attendees' | 'record_request' | 'claim' | 'change_kind' | 'change_line', boolean> & { give_training_credit?: boolean };
}
export interface ActivityList {
  boards: Header[];
  check_minutes: number;
  actions: { open: boolean; log_meeting: boolean; sheet: boolean; manage_templates: boolean };
}
export interface Board extends Header {
  /** Who asked for the team. Null when nobody has recorded it. */
  request: ServiceRequest | null;
  tags: Visit[];
  handovers: Entry[];
  tag_choices: Person[];
  keeper_choices: Person[];
  guest_unit_ids: number[];
}
export type Update =
  /** reload: many rows changed at once, so read the board again. */
  | { type: 'tag_board_changed'; data: Header; handover?: Entry; reload?: boolean }
  | { type: 'member_tag_changed'; data: Visit; header: Header };

export interface Fields {
  channel: Channel;
  note?: string | null;
  place?: { mobile: true } | { location_id: number } | { place_text: string };
  task_label?: string | null;
  expected_out_at?: string | null;
  expected_in_at?: string | null;
  travel_minutes?: number | null;
}
interface Change extends Fields {
  kind: Visit['state'] | 'moved';
  membership_id: number;
  at: string | null;
  member_tag_id?: number;
  version?: number;
  /** Elsewhere.reference, once the person or the recorder has said yes. */
  moving_from?: string;
}
interface Guest {
  name: string;
  agency: string | null;
  title: string | null;
  phone: string | null;
  email: string | null;
  unit_id: number | null;
  /** The answer to "is this the member of that name?" was no. */
  not_on_roster?: boolean;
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
    list: (background = false) => api.get<ActivityList>(root, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    // A POST: the server records each export.
    exportCsv: (id: number) => api.post<Blob>(`${root}/${id}/export`, undefined, { responseType: 'blob' }),
    sheetOptions: (board_id?: number, name?: string) =>
      api.get<SheetOptions>(`${root}/sheet-options`, { params: { board_id, name } }),
    sheet: (data: SheetRequest) => api.post<Sheet>(`${root}/sheet`, data),
    recordRequest: (id: number, data: ServiceRequestInput) => api.put<Board>(`${root}/${id}/request`, data),
    header: (id: number, background = true) => api.get<Header>(`${root}/${id}/header`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    read: (id: number, background = false) => api.get<Board>(`${root}/${id}`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    /** seen: the open activities the person was shown first. */
    open: (data: Opening | MeetingOpening, seen: number[]) => api.post<Header>(root, { ...data, seen_open_ids: seen }),
    changeKind: (id: number, kind: ActivityKind, place?: MeetingPlace) => api.put<Header>(`${root}/${id}/kind`, { kind, place }),
    showOnTablets: (id: number) => api.post<Header>(`${root}/${id}/tablets`),
    meetingOptions: (params: { name?: string; kind?: ActivityKind; board_id?: number }) =>
      api.get<MeetingOptions>(`${root}/meeting-options`, { params }),
    trainingOptions: () => api.get<{ courses: SessionCourse[]; trainers: Person[] }>(`${root}/training-options`),
    creditOptions: (id: number) => api.get<CreditOptions>(`${root}/${id}/training-credit`),
    giveCredit: (id: number, data: { courses: TrainingCourseRef[]; membership_ids: number[] }) =>
      api.post<CreditSummary>(`${root}/${id}/training-credit`, data),
    logMeeting: (data: MeetingLog) => api.post<Header>(`${root}/meetings`, data),
    addAttendees: (id: number, data: MeetingAttendees) => api.post<Header>(`${root}/${id}/attendees`, data),
    editMeeting: (id: number, data: { purposes: Purpose[]; training_session?: TrainingSessionInput | null }) => api.put<Header>(`${root}/${id}/meeting`, data),
    /** version: notes_version as it was read. The server refuses the save if somebody saved since. */
    saveNotes: (id: number, notes: string | null, version: number) => api.put<Header>(`${root}/${id}/notes`, { notes, version }),
    saveReport: (id: number, data: AfterAction, version: number) => api.put<Header>(`${root}/${id}/after-action`, { ...data, version }),
    addFile: (id: number, section: RecordSection, file: File, progress: (percent: number) => void) => {
      const form = new FormData();
      form.append('section', section);
      form.append('file', file);
      return api.post<Header>(`${root}/${id}/files`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: event => { if (event.total) progress(Math.round((event.loaded / event.total) * 100)); },
      });
    },
    file: (id: number, file: number) => api.get<Blob>(`${root}/${id}/files/${file}`, { responseType: 'blob' }),
    removeFile: (id: number, file: number) => api.delete<Header>(`${root}/${id}/files/${file}`),
    code: (id: number) => api.get<{ url: string; image: string }>(`${root}/${id}/code`),
    everyoneOut: (id: number, at: string | null) => api.post<Header>(`${root}/${id}/everyone-out`, { at }),
    attendeeOut: (id: number, row: number, version: number) => api.post<Visit>(`${root}/${id}/tags/${row}/attendee-out`, { version }),
    claim: (id: number, data: { in_at: string; out_at: string; travel_minutes: number | null; note: string | null }) =>
      api.post<Header>(`${root}/${id}/claims`, data),
    confirm: (id: number, row: number, version: number) => api.post<Visit>(`${root}/${id}/tags/${row}/confirm`, { version }),
    close: (id: number, ids: number[]) => api.post<Header>(`${root}/${id}/close`, { acknowledged_membership_ids: ids }),
    startRollCall: (id: number) => api.post<Header>(`${root}/${id}/roll-call`),
    endRollCall: (id: number) => api.post<Header>(`${root}/${id}/roll-call/end`),
    /** Stops it with nothing recorded about whoever hasn't answered. */
    cancelRollCall: (id: number) => api.post<Header>(`${root}/${id}/roll-call/cancel`),
    heard: (id: number, row: number, data: { channel: Channel; at?: string | null; note?: string | null }) =>
      api.post<Visit>(`${root}/${id}/tags/${row}/heard`, data),
    guest: (id: number, data: Guest) => api.post<Person>(`${root}/${id}/guests`, data),
    handover: (id: number, data: { membership_id: number; briefing: string; effective_at: string | null }) =>
      api.post<Header>(`${root}/${id}/handover`, data),
    change: (id: number, data: Change) => api.post<Visit>(`${root}/${id}/tags`, data),
    edit: (id: number, row: number, data: Fields & { version: number; in_at?: string; out_at?: string; en_route_at?: string }) =>
      api.patch<Visit>(`${root}/${id}/tags/${row}`, data),
    afterVoid: (id: number, row: number) => api.get<AfterVoid>(`${root}/${id}/tags/${row}/after-void`),
    void: (id: number, row: number, data: { version: number; channel: Channel; reason: string; remove_training_credit?: boolean }) =>
      api.post<Visit & { after_void: AfterVoid }>(`${root}/${id}/tags/${row}/void`, data),
  };
}
