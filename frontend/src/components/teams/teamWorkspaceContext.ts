import { createContext, useContext } from 'react';
import type { TeamDetail, TeamIdentity } from '../../services/api';
import type { Header } from '../../services/teamTagBoards';
import type { Planned } from '../../services/teamPlanned';
import type { CalloutList } from '../../services/teamCallouts';

export interface TeamWorkspaceData {
  team?: TeamDetail;
  error?: unknown;
  readTeam: (refresh?: boolean) => Promise<{ data: TeamDetail }>;
  updateTeam: (team: TeamDetail) => void;
  boards?: Header[];
  locations: TeamIdentity[];
  plans?: Planned[];
  plansError?: unknown;
  callouts?: CalloutList;
  reloadCallouts: () => void;
  reloadActivities: () => void;
  hasBar: boolean;
}

export const TeamWorkspaceContext = createContext<TeamWorkspaceData | null>(null);

export function useTeamWorkspace() {
  return useContext(TeamWorkspaceContext)!;
}
