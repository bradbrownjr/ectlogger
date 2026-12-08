import type { EquipmentRecord, Team, TeamMember } from './fixtures';

type AttentionKind = 'equipment' | 'applications' | 'training' | 'profile' | 'procedure' | 'coverage';

export interface AttentionItem {
  id: string;
  kind: AttentionKind;
  description: string;
  days: number;
  detail: string;
  status?: EquipmentRecord['status'];
  memberId?: string;
}

const dueSoonDays = 30;

// ========== NEEDS ATTENTION FROM THE SAMPLE RECORDS ==========

export function getAttention(team: Team, member: TeamMember): AttentionItem[] {
  const items: AttentionItem[] = [];
  const grants = member.grants ?? [];

  for (const equipment of team.equipment) {
    // Personal gear is visible only to its member, even when the viewer has equipment grants.
    const equipmentStaff = grants.includes('equipment');
    const canMaintain = equipment.personalMemberId
      ? equipment.personalMemberId === member.id
      : equipmentStaff || equipment.custodianId === member.id;
    const canSeeStatus = equipment.personalMemberId
      ? equipment.personalMemberId === member.id
      : equipmentStaff || equipment.holderId === member.id;

    if (canMaintain && equipment.check) {
      items.push({
        id: `${equipment.id}-check`,
        kind: 'equipment',
        description: `${equipment.name}: ${equipment.check.kind.toLowerCase()}`,
        days: equipment.check.dueInDays,
        detail: `Record the ${equipment.check.kind.toLowerCase()} for ${equipment.name.toLowerCase()}.`,
      });
    }
    if (canSeeStatus && equipment.status && equipment.statusSinceDays !== undefined) {
      items.push({
        id: `${equipment.id}-status`,
        kind: 'equipment',
        description: equipment.name,
        days: equipment.statusSinceDays,
        detail: `Review the service status for ${equipment.name.toLowerCase()}.`,
        status: equipment.status,
      });
    }
    if (canSeeStatus && equipment.returnDueInDays !== undefined && equipment.returnDueInDays < 0) {
      items.push({
        id: `${equipment.id}-return`,
        kind: 'equipment',
        description: `${equipment.name}: return`,
        days: equipment.returnDueInDays,
        detail: `Arrange the return of ${equipment.name.toLowerCase()}.`,
      });
    }
  }

  if (grants.includes('applications')) {
    const pending = team.applications.filter(({ status }) => status === 'pending');
    if (pending.length) {
      items.push({
        id: 'applications',
        kind: 'applications',
        description: pending.length === 1 ? '1 application to review' : `${pending.length} applications to review`,
        days: Math.min(...pending.map(({ reviewDueInDays }) => reviewDueInDays)),
        detail: pending.map(({ name }) => name).join(', '),
      });
    }
  }

  if (grants.includes('training')) {
    for (const record of team.training) {
      if (record.status !== 'pending' || record.reviewDueInDays === undefined) continue;
      const trainee = team.members.find(({ id }) => id === record.memberId);
      items.push({
        id: `training-${record.id}`,
        kind: 'training',
        description: `Verify ${record.course.split(':')[0]}`,
        days: record.reviewDueInDays,
        detail: `${trainee?.name ?? 'Team member'} completed ${record.course} on ${record.completedOn}.`,
      });
    }
  }

  for (const person of team.members) {
    const isSelf = person.id === member.id;
    if (!isSelf && !grants.includes('roster')) continue;
    if (person.profileDueInDays === undefined || person.profileDueInDays >= 0) continue;
    items.push({
      id: `profile-${person.id}`,
      kind: 'profile',
      description: isSelf ? 'Confirm your profile' : `Profile unconfirmed: ${person.name}`,
      days: person.profileDueInDays,
      detail: isSelf ? 'Review your team profile and confirm your details.' : 'Ask this member to confirm their team profile.',
      memberId: person.id,
    });
  }

  for (const procedure of team.procedures) {
    if (procedure.responsibleMemberId !== member.id) continue;
    items.push({
      id: `procedure-${procedure.id}`,
      kind: 'procedure',
      description: `${procedure.name}: review`,
      days: procedure.reviewDueInDays,
      detail: `Check whether the ${procedure.name} needs an update.`,
    });
  }

  if (grants.includes('coverage')) {
    for (const site of team.sites) {
      if (site.coverageDueInDays >= 0) continue;
      items.push({
        id: `coverage-${site.id}`,
        kind: 'coverage',
        description: `Retest radio coverage at ${site.name}`,
        days: site.coverageDueInDays,
        detail: `Plan a coverage test for ${site.name}.`,
      });
    }
  }

  return items.filter(({ days }) => days <= dueSoonDays).sort((a, b) => a.days - b.days);
}
