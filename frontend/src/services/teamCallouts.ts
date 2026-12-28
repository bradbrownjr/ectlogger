import type { CountyLeaders, MemberGroup } from './teamIncidents';
import api, { BACKGROUND_REQUEST_CONFIG, type TeamIdentity } from './api';

// ========== TEAM CALLOUTS (backend app/teams/callouts.py) ==========
// A call list and a record. People with an account are also emailed (app/teams/callout_emails.py), and texted when asked. Each fact has its own field. Being reached,
// answering, being available, being assigned, being there and the response being authorized never
// stand in for one another.
export type CalloutStage = 'normal' | 'advisory' | 'standby' | 'activated' | 'demobilizing' | 'closed';
export type CalloutAnswerKind = 'acknowledged' | 'available' | 'unavailable' | 'needs_call';
export type CalloutVoice = 'phone' | 'radio';
export type AudienceKind = 'team' | 'units' | 'people';

// ---------- Who asked for the team (backend app/teams/service_requests.py) ----------
// On a callout or an activity. A null field reads "Not recorded".
export type RequestMethod = 'phone' | 'radio' | 'in_person' | 'written';
export interface ServiceRequestFields {
  agency_id: number | null;
  requested_by: string | null;
  requested_at: string | null;
  method: RequestMethod | null;
  authorized_by: string | null;
  authorized_at: string | null;
  incident_number: string | null;
  limits: string | null;
}
export interface ServiceRequest extends ServiceRequestFields {
  agency: string | null;
  recorded_at: string;
  recorded_by: string | null;
  version: number;
}
/** version is the saved record's, or null for the first. */
export type ServiceRequestInput = ServiceRequestFields & { version: number | null };

export interface CalloutPerson {
  membership_id: number;
  name: string | null;
  callsign: string | null;
  /** A county leader's county, on a section's own. */
  county?: string | null;
}
export interface CalloutRadioPlan {
  plan_id: number;
  version_id: number;
  number: number;
  name: string;
  /** The version in force now, when that is another one. */
  current_number: number | null;
  may_open: boolean;
}
export interface CalloutContent {
  title: string;
  stage: CalloutStage;
  program: string | null;
  instructions: string;
  answer_by: string | null;
  valid_until: string | null;
  next_update_at: string | null;
}
export interface CalloutRevision extends CalloutContent {
  number: number;
  radio_plan: CalloutRadioPlan | null;
  created_at: string;
  created_by: string | null;
  /** When the next version replaced it. */
  replaced_at: string | null;
  /** Staff only. people is null on the version in force, whose people are Callout.people. */
  audience: { kind: AudienceKind; unit_ids: number[]; groups: MemberGroup[]; units: string[]; count: number; people: CalloutPerson[] | null } | null;
}
export interface CalloutAttempt {
  id: number;
  channel: CalloutVoice;
  reached: boolean;
  at: string;
  /** null when this viewer may not read staff notes on the person, as well as when there is none. */
  note: string | null;
  recorded_at: string;
  recorded_by: string | null;
}
export interface CalloutAnswer {
  id: number;
  /** The version they answered. */
  revision: number;
  answer: CalloutAnswerKind;
  available_from: string | null;
  available_until: string | null;
  note: string | null;
  /** app and text: they answered for themselves. */
  channel: 'app' | 'text' | CalloutVoice;
  at: string;
  recorded_at: string;
  /** null when they answered for themselves. */
  recorded_by: string | null;
}
export interface CalloutListedPerson extends CalloutPerson {
  left_team: boolean;
  added_at: string | null;
  added_by: string | null;
  /** When an email about it last went out. It isn't being reached, or an answer. */
  emailed_at: string | null;
  /** The latest text about it. delivered: the phone got it, whether or not it was read. stopped: they no longer take texts. */
  text: { status: 'sending' | 'sent' | 'delivered' | 'failed' | 'unknown' | 'not_sent'; at: string; revision: number; stopped: boolean } | null;
  /** Texts they sent back that weren't an answer. note is null when this viewer may not read it. */
  replies: { id: number; at: string; note: string | null }[];
  /** null when this viewer may not see their contact details. */
  phones: { kind: 'cell' | 'home'; number: string }[] | null;
  ok_to_call: boolean | null;
  /** Newest first, as are answers; the first answer counts. */
  attempts: CalloutAttempt[];
  answers: CalloutAnswer[];
  to_call: 'asked' | 'no_answer' | 'earlier' | null;
  may_record: boolean;
}
export interface CalloutCounts {
  people: number;
  reached: number;
  no_answer: number;
  acknowledged: number;
  available: number;
  unavailable: number;
  needs_call: number;
  earlier: number;
  left_team: number;
}
export interface LinkedActivity { id: number; name: string; closed: boolean }
export interface CalloutListItem {
  id: number;
  exercise: boolean;
  title: string;
  stage: CalloutStage;
  program: string | null;
  number: number;
  asked_number: number;
  answer_by: string | null;
  valid_until: string | null;
  opened_at: string;
  closed_at: string | null;
  /** Whether the viewer is on the version in force. */
  included: boolean;
  my_answer: CalloutAnswer | null;
  counts: CalloutCounts | null;
}
export interface CalloutList {
  callouts: CalloutListItem[];
  /** The section's, for a leader of this team that they name. */
  from_section?: (CalloutListItem & { section: TeamIdentity })[];
  may_open: boolean;
  sees_all: boolean;
  timezone: string;
}
export interface Callout {
  id: number;
  /** Whose it is, for a county leader who isn't on that section's team. */
  section?: string | null;
  exercise: boolean;
  version: number;
  timezone: string;
  opened_at: string;
  opened_by: string | null;
  closed_at: string | null;
  revision: CalloutRevision;
  /** The newest version that asked for an answer. One to an earlier version is out of date. */
  asked_number: number;
  earlier: CalloutRevision[];
  included: boolean;
  my_answers: CalloutAnswer[];
  request: ServiceRequest | null;
  activity: LinkedActivity | null;
  net: TeamIdentity | null;
  actions: { change: boolean; reopen: boolean; answer: boolean; print: boolean; text: boolean };
  /** Staff only, as is people. */
  counts: CalloutCounts | null;
  people: CalloutListedPerson[] | null;
}
export interface CalloutOptions {
  whole_team: boolean;
  people: (CalloutPerson & { unit_ids: number[]; group: MemberGroup })[];
  units: TeamIdentity[];
  /** Each unit with the units under it. */
  unit_covers: Record<string, number[]>;
  /** Roster records a callout leaves out, by stage. */
  left_out: Record<string, number>;
  /** On a section's team only. */
  county_leaders: CountyLeaders | null;
  radio_plans: { version_id: number; name: string; number: number }[];
  activities: LinkedActivity[];
  nets: TeamIdentity[];
  programs: string[];
  timezone: string;
  /** This person may also text the people on it, now. */
  may_text: boolean;
}

// ---------- Also text people (backend app/teams/callout_texts.py) ----------
export interface TextPreviewInput {
  callout_id: number | null;
  exercise: boolean;
  title: string;
  stage: CalloutStage;
  answer_by: string | null;
  /** null: the people already on it. */
  audience: AudienceInput | null;
  /** They are being added to the version in force, so a phone it went to already gets nothing. */
  adding?: boolean;
}
export interface TextPreview {
  body: string;
  segments: number;
  count: number;
  /** Dollars, about. */
  cost: number;
  left: number;
  /** The site has a Support page to mention. */
  support_open: boolean;
  without: (CalloutPerson & { reason: 'no_account' | 'not_signed_up' | 'same_phone' | 'other_team' })[];
}

export interface AudienceInput { kind: AudienceKind; unit_ids: number[]; membership_ids: number[]; groups?: MemberGroup[] }
export type ContentInput = CalloutContent & { radio_plan_version_id: number | null };
export interface LinksInput { activity_id: number | null; net_id: number | null }
export interface AnswerInput {
  answer: CalloutAnswerKind;
  available_from: string | null;
  available_until: string | null;
  note: string | null;
}

export const teamCalloutApi = (teamId: number) => {
  const base = `/teams/${teamId}/callouts`;
  const person = (id: number, membershipId: number) => `${base}/${id}/people/${membershipId}`;
  return {
    list: () => api.get<CalloutList>(base),
    options: () => api.get<CalloutOptions>(`${base}/options`),
    /** background: a repeat read while the page is open, which is not the person doing something. */
    get: (id: number, background = false) => api.get<Callout>(`${base}/${id}`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
    open: (data: ContentInput & LinksInput & { exercise: boolean; audience: AudienceInput; request: ServiceRequestInput | null; also_text: boolean }) =>
      api.post<Callout>(base, data),
    /** audience null keeps the people already on it. */
    revise: (id: number, data: ContentInput & { version: number; audience: AudienceInput | null; also_text: boolean }) =>
      api.post<Callout>(`${base}/${id}/revisions`, data),
    addPeople: (id: number, version: number, ids: number[], alsoText: boolean) =>
      api.post<Callout>(`${base}/${id}/people`, { version, membership_ids: ids, also_text: alsoText }),
    previewText: (data: TextPreviewInput) => api.post<TextPreview>(`${base}/text-preview`, data),
    link: (id: number, version: number, links: LinksInput) => api.put<Callout>(`${base}/${id}/links`, { version, ...links }),
    request: (id: number, data: ServiceRequestInput) => api.put<Callout>(`${base}/${id}/request`, data),
    printed: (id: number) => api.post(`${base}/${id}/printed`),
    attempt: (id: number, membershipId: number, data: {
      revision: number; channel: CalloutVoice; reached: boolean; at: string | null; note: string | null; answer: AnswerInput | null;
    }) => api.post<Callout>(`${person(id, membershipId)}/attempts`, data),
    recordAnswer: (id: number, membershipId: number, data: AnswerInput & { revision: number; channel: CalloutVoice; at: string | null }) =>
      api.post<Callout>(`${person(id, membershipId)}/answers`, data),
    answer: (id: number, data: AnswerInput & { revision: number }) => api.post<Callout>(`${base}/${id}/answer`, data),
  };
};
