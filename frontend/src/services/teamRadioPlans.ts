import api, { type FrequencyFormContext } from './api';
import type { FrequencyItem } from '../components/forms/CommunicationPlanPanel';
import type { PlanFrequency, PlanRole } from '../utils/channelPlan';

// ========== TEAM RADIO PLANS (backend app/teams/radio_plans.py) ==========
export type RadioPlanKind = 'radio' | 'telephone' | 'winlink' | 'other';
/** A frequency's settings as the plan saved them. */
export type RadioPlanChannel = Omit<PlanFrequency, 'id'>;

/** When to listen: words, a time range ("18:00") in the plan's time zone, or both. */
export interface RadioPlanWindow {
  when: string | null;
  start: string | null;
  end: string | null;
}
export interface RadioPlanEntry {
  id: number;
  role: PlanRole;
  kind: RadioPlanKind;
  /** The entry in the shared list, null for another method or once it is deleted. */
  frequency_id: number | null;
  channel: RadioPlanChannel | null;
  /** The shared entry as it reads now, only when it differs from channel. */
  shared_now: RadioPlanChannel | null;
  not_shared: boolean;
  detail: string | null;
  depends_on: string[];
  switch_when: string | null;
  tested_on: string | null;
  test_result: string | null;
}
export interface RadioPlanVersion {
  id: number;
  number: number;
  state: 'draft' | 'adopted' | 'replaced';
  name: string;
  purpose: string | null;
  start_when: string | null;
  windows: RadioPlanWindow[];
  if_unheard: string | null;
  switch_authority: string | null;
  timezone: string;
  approved_by: string | null;
  adopted_at: string | null;
  /** null when the viewer may not see the team's directory. */
  adopted_by: string | null;
  updated_at: string;
  version: number;
  entries: RadioPlanEntry[];
}
export interface RadioPlanVersionSummary {
  id: number;
  number: number;
  name: string;
  approved_by: string | null;
  adopted_at: string | null;
}
export interface RadioPlan {
  id: number;
  archived: boolean;
  version: number;
  adopted: RadioPlanVersion | null;
  /** Staff only, as is earlier. */
  draft: RadioPlanVersion | null;
  earlier: RadioPlanVersionSummary[];
}
export interface RadioPlanList {
  plans: RadioPlan[];
  may_edit: boolean;
  archived_count: number;
  /** The team's setting, which a draft's times are read in. */
  timezone: string;
}

/** What the editor sends for a line. id names a line whose shared entry was deleted. */
export type RadioPlanEntryInput = Omit<RadioPlanEntry, 'id' | 'channel' | 'shared_now' | 'not_shared'> & { id: number | null };
export type RadioPlanContent = Pick<RadioPlanVersion, 'name' | 'purpose' | 'start_when' | 'windows' | 'if_unheard' | 'switch_authority'>
  & { entries: RadioPlanEntryInput[] };

/** A channel for the top of a net's frequency list, and which plans use it as what. */
export interface RadioPlanNetChannel {
  frequency: FrequencyItem & { id: number };
  uses: { plan: string; role: PlanRole }[];
  /** The shared entry has changed since a plan using it was adopted. */
  changed: boolean;
}
/** team is null, and channels empty, for anyone the plans are not for. */
export interface RadioPlanNetChannels {
  team: string | null;
  channels: RadioPlanNetChannel[];
}

const path = (teamId: number, planId?: number) => `/teams/${teamId}/radio-plans${planId === undefined ? '' : `/${planId}`}`;

export const teamRadioPlanApi = {
  list: (teamId: number, includeArchived = false) =>
    api.get<RadioPlanList>(path(teamId), { params: includeArchived ? { include_archived: true } : {} }),
  get: (teamId: number, planId: number) => api.get<RadioPlan>(path(teamId, planId)),
  /** An earlier version, as it was adopted. */
  version: (teamId: number, planId: number, versionId: number) =>
    api.get<RadioPlanVersion>(`${path(teamId, planId)}/versions/${versionId}`),
  add: (teamId: number, content: RadioPlanContent) => api.post<RadioPlan>(path(teamId), content),
  /** version is the draft's, or null to start a draft beside the adopted plan. */
  saveDraft: (teamId: number, planId: number, content: RadioPlanContent, version: number | null) =>
    api.put<RadioPlan>(`${path(teamId, planId)}/draft`, { ...content, version }),
  discardDraft: (teamId: number, planId: number, version: number) =>
    api.delete<RadioPlan | ''>(`${path(teamId, planId)}/draft`, { data: { version } }),
  adopt: (teamId: number, planId: number, version: number, approvedBy: string | null) =>
    api.post<RadioPlan>(`${path(teamId, planId)}/adopt`, { version, approved_by: approvedBy }),
  archive: (teamId: number, planId: number, version: number) => api.post<RadioPlan>(`${path(teamId, planId)}/archive`, { version }),
  restore: (teamId: number, planId: number, version: number) => api.post<RadioPlan>(`${path(teamId, planId)}/restore`, { version }),
  /** The adopted plans' channels, for a net's or schedule's frequency list. */
  channels: (teamId: number, context?: FrequencyFormContext) =>
    api.get<RadioPlanNetChannels>(`${path(teamId)}/channels`, { params: context }),
};
