import type { TeamMemberInviteStatus } from '../services/api';

export const CLAIMS_SECTION_ID = 'account-links-to-review';

const inviteMessages: Record<Exclude<TeamMemberInviteStatus, 'open'>, string> = {
  held: 'Your request to link your account is waiting for review.',
  used: 'This invite has already been used.',
  expired: 'This invite has expired. Ask a team lead to send a new one.',
  revoked: 'This invite was cancelled. Ask a team lead for a new one.',
  declined: "A team lead didn't approve this link. Ask them about it.",
};

export function inviteStatusMessage(status: Exclude<TeamMemberInviteStatus, 'open'>): string {
  return inviteMessages[status];
}
