import { describe, expect, it } from 'vitest';
import app from '../App.tsx?raw';
import { teamTrail } from './teamTrail';

describe('the links back from a page under a team', () => {
  it('gives the team and the area', () => {
    expect(teamTrail('/teams/3/activities/12')).toEqual({ teamId: 3, area: { path: '/teams/3/activities', label: 'Activities' } });
    expect(teamTrail('/teams/3/members/9')?.area).toEqual({ path: '/teams/3/roster', label: 'Roster' });
    expect(teamTrail('/teams/3/report')?.area).toEqual({ path: '/teams/3/hours', label: 'Hours' });
    expect(teamTrail('/teams/3/equipment/8/ownership/2/letter')?.area?.label).toBe('Equipment');
  });
  it('gives only the team for imports, which serve several areas', () => {
    expect(teamTrail('/teams/3/roster/import/4')).toEqual({ teamId: 3 });
  });
  it('is absent where the back arrow already goes to the team, and outside a team', () => {
    for (const path of ['/teams', '/teams/3', '/teams/3/activities', '/teams/3/roster/', '/teams/library', '/teams/invite/abc', '/nets/3/report']) {
      expect(teamTrail(path), path).toBeUndefined();
    }
  });
  it('covers one section of Manage team', () => {
    expect(teamTrail('/teams/3/manage')).toBeUndefined();
    expect(teamTrail('/teams/3/manage', '?tab=settings')?.area?.label).toBe('Manage team');
  });
  it('finds a named area for every deeper page in App.tsx', () => {
    const deeper = [...app.matchAll(/path="\/teams\/:teamId\/([^"]*\/[^"]*)"/g)].map((match) => match[1]);
    expect(deeper.length).toBeGreaterThan(10);
    for (const path of deeper) {
      const trail = teamTrail(`/teams/3/${path.replace(/:\w+/g, '7')}`);
      expect(trail?.teamId, path).toBe(3);
      if (!path.startsWith('roster/import')) expect(trail?.area, path).toBeDefined();
    }
  });
});
