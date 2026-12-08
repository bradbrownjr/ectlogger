import type { TeamListItem } from '../services/api';

// Keep these codes and labels in sync with backend/app/teams/constants.py.
export const PROGRAMS: Record<string, string> = {
  ares: 'ARES',
  races: 'RACES',
  cert: 'CERT',
  skywarn: 'SKYWARN',
  canwarn: 'CANWARN',
  acs: 'ACS',
  auxcomm: 'AUXCOMM',
  mars: 'MARS',
  shares: 'SHARES',
  club: 'Club',
  other: 'Other',
};

export type TeamSortOrder = 'name' | 'size' | 'region';

export function sortTeams<T extends Pick<TeamListItem, 'name' | 'member_count' | 'region'>>(teams: readonly T[], sort: TeamSortOrder): T[] {
  return [...teams].sort((a, b) => {
    const nameOrder = a.name.localeCompare(b.name);
    if (sort === 'size') return b.member_count - a.member_count || nameOrder;
    if (sort === 'region') {
      const aRegion = a.region?.trim();
      const bRegion = b.region?.trim();
      if (!aRegion && bRegion) return 1;
      if (aRegion && !bRegion) return -1;
      return (aRegion ?? '').localeCompare(bRegion ?? '') || nameOrder;
    }
    return nameOrder;
  });
}
