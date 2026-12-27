import { PAGE_TITLES } from './pageTitle';

// ========== WHERE A TEAM'S PAGE SITS ==========
// A page two or more levels under a team's page (one activity, one item, one person) shows links to the
// team and to the area it is in, above its title (components/teams/TeamTrail.tsx). An area's own page has
// none: its back arrow already goes to the team.
export interface TeamTrailPlace { teamId: number; area?: { path: string; label: string } }

/** Pages whose address doesn't start with their area's. */
const KEPT_UNDER: Record<string, string> = { members: 'roster', report: 'hours', 'cert-report': 'hours' };

export function teamTrail(pathname: string, search = ''): TeamTrailPlace | undefined {
  const [, root, id, first, ...rest] = pathname.replace(/\/+$/, '').split('/');
  if (root !== 'teams' || !/^[1-9]\d*$/.test(id ?? '') || !first) return undefined;
  const deeper = rest.length > 0 || first in KEPT_UNDER
    // One section of Manage team is ?tab=settings on the same address.
    || (first === 'manage' && Boolean(new URLSearchParams(search).get('tab')));
  if (!deeper) return undefined;
  const teamId = Number(id);
  // Imports are for the roster, equipment or radio plans, whatever the address says. The back arrow knows which.
  if (first === 'roster' && rest[0] === 'import') return { teamId };
  const area = KEPT_UNDER[first] ?? first;
  const page = PAGE_TITLES.find(({ path }) => path === `/teams/:teamId/${area}`);
  return { teamId, area: page && { path: `/teams/${teamId}/${area}`, label: page.title } };
}
