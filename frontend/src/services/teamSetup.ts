import api from './api';

// ========== GUIDED SETUP, HINTS AND DECISIONS (backend app/teams/setup.py, hints.py, decisions.py) ==========
export type SetupStepKey = 'backup_leader' | 'appointment' | 'programs' | 'names' | 'access' | 'training';
export type SetupStepStatus = 'done' | 'skipped';

export interface TeamSetupState {
  steps: { key: SetupStepKey; status: SetupStepStatus | null }[];
  finished: boolean;
  dismissed: boolean;
  /** False on an archived team. */
  may_change: boolean;
  my_membership_id: number | null;
  backup: { membership_id: number; appointment_id: number; name: string | null; callsign: string | null } | null;
  /** The title that marks the backup leader. */
  backup_title: string;
}

export type HintStrength = 'requirement' | 'recommendation' | 'delegated' | 'local_example';
/** A hint as it read when a decision was made beside it. */
export interface DecisionHint {
  key: string;
  strength: HintStrength;
  text: string;
  source_title: string;
  edition: string;
  url: string;
}
export interface TeamHint extends DecisionHint {
  /** A setting's key, or a setup step. */
  attaches_to: string;
  reviewed: string;
  /** Reviewed more than a year ago. */
  stale: boolean;
  /** Where another source disagrees. */
  conflict: string | null;
}
export interface TeamDecision {
  id: number;
  created_at: string;
  actor_label: string | null;
  setting: string;
  label: string;
  previous: unknown;
  value: unknown;
  hint: DecisionHint | null;
  reason: string | null;
}
export interface TeamDecisionPage {
  entries: TeamDecision[];
  next_before_id: number | null;
}

const path = (teamId: number) => `/teams/${teamId}`;
export const teamSetupApi = {
  get: (teamId: number) => api.get<TeamSetupState>(`${path(teamId)}/setup`),
  /** Records progress only; the step's values are saved by their own calls. */
  markStep: (teamId: number, step: SetupStepKey, status: SetupStepStatus) =>
    api.put<TeamSetupState>(`${path(teamId)}/setup/steps/${step}`, { status }),
  dismiss: (teamId: number) => api.post<void>(`${path(teamId)}/setup/dismiss`),
  hints: (teamId: number) => api.get<{ catalog_version: string; hints: TeamHint[] }>(`${path(teamId)}/hints`),
  decisions: (teamId: number, beforeId?: number) =>
    api.get<TeamDecisionPage>(`${path(teamId)}/decisions`, { params: { before_id: beforeId } }),
};
