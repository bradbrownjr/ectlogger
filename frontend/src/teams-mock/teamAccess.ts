import { leadMemberId, regularMemberId, type Team } from './fixtures';
import type { TeamsView } from './TeamsMockLayout';

export function getTeamAccess(team: Team, view: TeamsView) {
  const viewerId = view === 'lead' ? leadMemberId : view === 'member' ? regularMemberId : undefined;
  const member = team.members.find(({ id }) => id === viewerId);
  const section = view === 'section' ? team.section : undefined;

  return {
    member,
    section,
    canOpen: Boolean(member || section || team.discoverable),
    canApply: !member && view !== 'section' && team.discoverable,
    canSeeRoster: Boolean(member || section?.shareRoster),
  };
}
