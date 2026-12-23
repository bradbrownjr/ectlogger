import api, { type TeamAssetRef, type TeamLibraryItemKind, type TeamLibraryPerson, type TeamLibraryStatus, type TeamVersion } from './api';

// ========== OPEN ACTIONS (backend routers/teams_open_actions.py) ==========
export type ActionLinkKind = 'library' | 'activity' | 'callout' | 'kit' | 'radio_plan';
export interface OpenActionLink { kind: ActionLinkKind; id: number; title: string; item_kind: TeamLibraryItemKind | null }
export interface OpenAction extends TeamVersion {
  id: number;
  what: string;
  /** Null with holder_hidden: someone has it, and the viewer may not see the directory. */
  holder: (TeamLibraryPerson & { on_team: boolean }) | null;
  holder_hidden: boolean;
  mine: boolean;
  due_on: string | null;
  overdue: boolean;
  source: string | null;
  link: OpenActionLink | null;
  /** The viewer may change the action but not open what it links to. */
  link_hidden: boolean;
  created_at: string;
  created_by: string | null;
  closed_at: string | null;
  closed_by: string | null;
  closed_how: string | null;
  retest_on: string | null;
  retest_result: string | null;
  actions: { edit: boolean; close: boolean };
}
export interface OpenActionList { open: OpenAction[]; closed: OpenAction[]; may_add: boolean }
export interface OpenActionOptions { people: TeamLibraryPerson[] | null; links: OpenActionLink[] }
export interface OpenActionFields {
  what: string;
  holder_membership_id: number | null;
  due_on: string | null;
  source: string | null;
  link: { kind: ActionLinkKind; id: number } | null;
  retest_on: string | null;
}

const path = (teamId: number) => `/teams/${teamId}/open-actions`;
export const teamOpenActionApi = {
  list: (teamId: number) => api.get<OpenActionList>(path(teamId)),
  options: (teamId: number) => api.get<OpenActionOptions>(`${path(teamId)}/options`),
  add: (teamId: number, data: OpenActionFields) => api.post<OpenAction>(path(teamId), data),
  update: (teamId: number, id: number, data: Partial<OpenActionFields> & TeamVersion & { retest_result?: string | null }) =>
    api.patch<OpenAction>(`${path(teamId)}/${id}`, data),
  close: (teamId: number, id: number, version: number, how: string) => api.post<OpenAction>(`${path(teamId)}/${id}/close`, { version, how }),
};

// ========== HANDING OVER (backend routers/teams_handover.py; team administrators) ==========
export interface MemberHoldings {
  member: TeamLibraryPerson;
  library: { item_id: number; title: string; kind: TeamLibraryItemKind; status: TeamLibraryStatus; role: 'owner' | 'deputy' }[];
  actions: { id: number; what: string; due_on: string | null }[];
  activities: { id: number; name: string }[];
  equipment: TeamAssetRef[];
  permissions: { kind: string; unit: string | null }[];
  /** The teammates it can go to. */
  people: TeamLibraryPerson[];
}
const memberPath = (teamId: number, memberId: number) => `/teams/${teamId}/members/${memberId}`;
export const teamHandoverApi = {
  holdings: (teamId: number, memberId: number) => api.get<MemberHoldings>(`${memberPath(teamId, memberId)}/holdings`),
  /** Sends the list as it was shown; refused (409) when it has changed since. */
  handOver: (teamId: number, memberId: number, to: number, held: MemberHoldings) => api.post<MemberHoldings>(`${memberPath(teamId, memberId)}/hand-over`, {
    to_membership_id: to, library: held.library.map(({ item_id, role }) => ({ item_id, role })), actions: held.actions.map(({ id }) => id),
  }),
};
