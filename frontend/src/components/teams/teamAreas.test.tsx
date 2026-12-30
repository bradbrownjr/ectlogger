import { describe, expect, it } from 'vitest';
import type { TeamActions, TeamDetail } from '../../services/api';
import type { CalloutList } from '../../services/teamCallouts';
import { isCurrentArea, teamAreaAt, teamAreas, type AreaSummaries } from './teamAreas';

const noGrants: TeamActions = {
  see_members_view: false, see_directory: false, see_full_roster: false,
  edit_team: false, change_settings: false, manage_units: false, manage_grants: false,
  review_applications: false, create_member_record: false, see_history: false, export_directory: false,
  export_staff_roster: false, link_section: false, answer_section_link: false, see_section_share: false,
  see_county_sheet: false, see_counties: false, apply: false,
};

const member: Partial<TeamActions> = { see_members_view: true, see_directory: true, see_tag_boards: true, see_hours: true, see_exercises: true };
const administrator: Partial<TeamActions> = { ...member, manage_grants: true, see_setup: true, see_history: true };
const sectionAdmin: Partial<TeamActions> = { ...administrator, see_section_calendar: true, see_counties: true,
  see_section_meeting_attendance: true, see_section_capabilities: true };
const team = (actions: Partial<TeamActions>, kind = 'team'): TeamDetail => ({
  id: 3, name: 'Example County ARES', callsign: null, kind, region: null, country: null, discoverable: true,
  programs: ['ares'], archived: false, description: null, actions: { ...noGrants, ...actions },
});
const deployments: CalloutList = { sees_all: true, callouts: [], may_open: true, timezone: 'UTC' };

const teammateAreas = ['activities', 'announcements', 'exercises', 'roster', 'training', 'hours', 'library', 'equipment', 'agencies', 'open-actions', 'radio-plans', 'post-offices', 'locations', 'coverage', 'binder'];
const paths = (detail: TeamDetail, summaries: AreaSummaries = {}) => [...new Set(teamAreas(detail, summaries, '').flatMap((item) =>
  item.menu ? item.menu.flatMap((entry) => entry ? [entry.to] : []) : [item.to],
).map((path) => path?.split('#')[0].replace(/^\/teams\/3\/?/, '')))].sort();

describe('team area offers', () => {
  // These destinations came from the cards and the small action bar. Compare both
  // directions so the new menu cannot lose a destination or widen its audience.
  it.each([
    { viewer: 'visitor', detail: team({ apply: true }), data: {}, expected: ['library'] },
    { viewer: 'member', detail: team(member), data: { myRecord: 7 }, expected: [...teammateAreas, 'members/7'] },
    { viewer: 'administrator', detail: team(administrator), data: { myRecord: 7, callouts: deployments },
      expected: [...teammateAreas, 'deployments', 'manage', 'members/7'] },
    { viewer: 'section administrator', detail: team(sectionAdmin, 'section'), data: { myRecord: 7, callouts: deployments },
      expected: [...teammateAreas, 'calendar', 'counties', 'section-report', 'meeting-attendance', 'capabilities', 'deployments', 'manage', 'members/7'] },
  ])('offers exactly the permitted destinations for a $viewer', ({ detail, data, expected }) => {
    expect(paths(detail, data)).toEqual(['', ...expected].sort());
  });

  it('uses the dedicated section capabilities permission', () => {
    expect(paths(team({ see_counties: true }, 'section'))).not.toContain('capabilities');
    expect(paths(team({ see_section_capabilities: true }, 'section'))).toContain('capabilities');
    expect(paths(team({ see_section_capabilities: true }))).not.toContain('capabilities');
  });

  it('uses the directory grant even without member access and offers Decisions only where it was available', () => {
    expect(paths(team({ see_directory: true }))).toEqual(['', 'library', 'roster']);
    expect(paths({ ...team({ ...member, see_decisions: true }), has_decisions: true })).toContain('setup');
    expect(paths({ ...team(administrator), has_decisions: true })).not.toContain('setup');
  });

  it('offers Deployments to a named member, and hides it when their list is empty', () => {
    const summary = { ...deployments, sees_all: false, may_open: false };
    expect(paths(team(member), { callouts: summary })).not.toContain('deployments');
    expect(paths(team(member), { callouts: { ...summary, callouts: [{
      id: 10, title: 'Shelter', stage: 'closed', closed_at: '2026-12-24T18:00:00Z', opened_at: '2026-12-24T08:00:00Z',
      exercise: false, program: null, number: 1, asked_number: 1, answer_by: null, valid_until: null, included: true,
      my_answer: null, counts: null,
    }] } })).toContain('deployments');
  });

  it('puts section areas first and marks only the selected menu row current', () => {
    const current = teamAreaAt('/teams/3/activities', '', '#past-activities');
    const items = teamAreas(team(sectionAdmin, 'section'), { past: '3 past' }, current);
    expect(items.slice(0, 4).map(({ label }) => label)).toEqual(['Overview', 'Calendar', 'Counties', 'Section report']);
    const activities = items.find(({ label }) => label === 'Activities');
    expect(activities?.menu?.filter((item) => item && item.current)).toMatchObject([{ label: 'Past activities', status: '3 past' }]);
    expect(isCurrentArea(items)).toBe(true);
  });

  it('keeps activity details, member records, and management forms out of the bar', () => {
    for (const [path, search] of [['activities/8', ''], ['members/7', ''], ['manage', '?tab=settings']]) {
      expect(teamAreaAt(`/teams/3/${path}`, search, '')).toBeUndefined();
    }
    expect(teamAreaAt('/teams/3/activities', '', '')).toBe('activities#open-now');
  });
});
