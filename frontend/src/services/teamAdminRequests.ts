import api, { type TeamVersion } from './api';
import type { TeamLibraryPerson } from './api';

// ========== ASKING FOR A NEW TEAM ADMINISTRATOR (backend app/teams/admin_requests.py) ==========
export interface AdminRequest {
  id: number;
  team_id: number;
  team_name: string;
  person: TeamLibraryPerson;
  reason: string;
  requested_at: string;
  requested_by: string | null;
  /** Until then a site administrator needs a reason to approve. Null when the team has no administrator who can sign in. */
  waits_until: string | null;
  version: number;
  may_approve: boolean;
  needs_early_reason: boolean;
  may_decline: boolean;
  may_withdraw: boolean;
}
export interface AdminRequestState {
  pending: AdminRequest | null;
  may_request: boolean;
  people: TeamLibraryPerson[];
  has_administrator: boolean;
}

const path = (teamId: number) => `/teams/${teamId}/admin-requests`;
export const teamAdminRequestApi = {
  /** Every team's, for a site administrator in admin mode. */
  all: () => api.get<AdminRequest[]>('/teams/admin-requests'),
  get: (teamId: number) => api.get<AdminRequestState>(path(teamId)),
  ask: (teamId: number, membership_id: number, reason: string) => api.post<void>(path(teamId), { membership_id, reason }),
  approve: (request: AdminRequest, early_reason: string | null) =>
    api.post<void>(`${path(request.team_id)}/${request.id}/approve`, { version: request.version, early_reason }),
  answer: (request: AdminRequest, what: 'decline' | 'withdraw') =>
    api.post<void>(`${path(request.team_id)}/${request.id}/${what}`, { version: request.version } satisfies TeamVersion),
};
