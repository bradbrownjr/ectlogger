import type { TeamAskReason, TeamAskUpdateResult, TeamMemberResponse } from '../services/api';
import { formatDate } from './dateUtils';

// Keep in sync with TeamAskSkipped in backend/app/schemas.py.
export const ASK_REASONS: Record<TeamAskReason, string> = {
  no_email: 'No email address on the record',
  recent: 'Asked in the last day',
  held: 'Account waiting for your review',
  stage: 'Not a trainee, active or reserve member',
  email_off: 'Turned off email from ECTLogger',
  blocked: 'Their mail server refused an earlier email',
  address_limit: 'Their address has had several invites today',
  daily_limit: 'Over the number you can email in one day',
  self: 'Your own record',
};

const people = (count: number) => `${count} ${count === 1 ? 'person' : 'people'}`;

/** What will be sent, one line for each kind of email. */
export function askLines({ invites, asks }: Pick<TeamAskUpdateResult, 'invites' | 'asks'>): string[] {
  return [
    invites ? `${people(invites)} without an account: an invite to create one and join the team.` : '',
    asks ? `${people(asks)} with an account: a request to check their status, availability and equipment.` : '',
  ].filter(Boolean);
}

/** The skipped members by reason, in the order above, each with their names. */
export function skippedGroups(skipped: TeamAskUpdateResult['skipped'], nameFor: (id: number) => string) {
  return (Object.keys(ASK_REASONS) as TeamAskReason[]).map((reason) => ({
    reason, label: ASK_REASONS[reason],
    names: skipped.filter((row) => row.reason === reason).map((row) => nameFor(row.membership_id)),
  })).filter((group) => group.names.length);
}

export const emailsText = (count: number) => `${count} ${count === 1 ? 'email' : 'emails'}`;

/** "Asked Dec 30, 2026", or '' when there is no unanswered request. */
export function askedText(member: Pick<TeamMemberResponse, 'update_asked_at' | 'update_ask_status'>, preferUtc?: boolean): string {
  if (!member.update_asked_at || !member.update_ask_status) return '';
  if (member.update_ask_status === 'not_sent') return 'Request email not sent';
  return `Asked ${formatDate(member.update_asked_at, preferUtc)}`;
}
