import type { TeamBackgroundCheckInfo, TeamBackgroundCheckStep, TeamMemberResponse } from '../services/api';

// ========== BACKGROUND CHECK STEPS ==========
// Mirrors backend/app/teams/background_check.py. The app records a step, each step's date and the agency
// that checked, never the form, a date of birth or any result (the agency keeps those). There is no
// "not approved" step. A step never blocks a check-in, a deployment, a net role or a callout.
export const BACKGROUND_STEP_LABELS: Record<TeamBackgroundCheckStep, string> = {
  unknown: 'Unknown', not_started: 'Not started', sent: 'Sent', submitted: 'Submitted', approved: 'Approved',
};

/** The steps in the order the record's select lists them. */
export const BACKGROUND_STEP_CHOICES: Readonly<Record<string, string>> = BACKGROUND_STEP_LABELS;

/** The step as a roster reason chip reads: the step's own words, or "Renewal due" for an approved record past its date. */
export function backgroundReasonLabel(reason: string): string {
  if (reason === 'renewal') return 'Renewal due';
  return BACKGROUND_STEP_LABELS[reason as TeamBackgroundCheckStep] ?? reason;
}

/** The roster's reason chip: "Background check: Not started". Empty when the record needs none. */
export function backgroundChip(member: Pick<TeamMemberResponse, 'background_check_needed'>): string {
  return member.background_check_needed ? `Background check: ${backgroundReasonLabel(member.background_check_needed)}` : '';
}

/** Whether the roster carries the background check flag (roster staff, on a team that asks for one). */
export const rosterHasBackground = (members: readonly Pick<TeamMemberResponse, 'background_check_needed'>[]) =>
  members.some((member) => member.background_check_needed !== undefined);

/** The step's date field on the record: each step keeps its own. The approved date is background_check_on. */
export const STEP_DATE_KEYS = {
  sent: 'background_check_sent_on', submitted: 'background_check_submitted_on', approved: 'background_check_on',
} as const;

/** The dates a record shows, in step order, each with its words: [["Sent", "2026-11-02"], ...]. */
export function backgroundDates(member: Pick<TeamMemberResponse, 'background_check_sent_on' | 'background_check_submitted_on' | 'background_check_on'>): [string, string][] {
  const pairs: [string, string | null | undefined][] = [
    ['Sent', member.background_check_sent_on], ['Submitted', member.background_check_submitted_on], ['Approved', member.background_check_on],
  ];
  return pairs.flatMap(([label, day]) => (day ? [[label, day] as [string, string]] : []));
}

// ========== THE MEMBER'S ACTION ITEM ==========
/** What to tell a member who still has a background check to do, from the page's info for their record.
 * "unknown", "not_started", "sent" and "renewal" are things to do; "submitted" is waiting on the agency and
 * is shown quietly. null when there is nothing to say. */
export function backgroundActionText(step: string | null | undefined, agency: string | null | undefined, hasForm: boolean): string | null {
  if (!step) return null;
  const sendTo = agency ?? 'your team';
  if (step === 'submitted') return `Waiting for ${agency ?? 'the agency'} to approve your background check`;
  const getForm = hasForm ? 'download the form, sign it and send it to' : 'get the form from your team, sign it and send it to';
  return `${step === 'renewal' ? 'Background check due again' : 'Background check'}: ${getForm} ${sendTo}`;
}

/** The record's own summary line for the member: the action item, or "Approved" when the check is done. */
export function backgroundRecordText(info: TeamBackgroundCheckInfo | null | undefined, step: string | null | undefined): string | null {
  if (!info?.required) return null;
  if (!info.needed) return step === 'approved' ? 'Your background check is approved.' : null;
  return backgroundActionText(info.needed, info.agency, Boolean(info.form));
}

// ========== STAFF COUNT ==========
const counted = (count: number, text: string) => `${count} ${text}`;

/** The Needs attention row for staff: counts by why, in the order a check moves: "3 not started, 2 waiting on the agency". */
export function backgroundCountsText(steps: Readonly<Record<string, number>> | null | undefined): string {
  const s = steps ?? {};
  const parts = [
    s.unknown ? counted(s.unknown, 'not recorded') : '',
    s.not_started ? counted(s.not_started, 'not started') : '',
    s.sent ? counted(s.sent, 'with the form') : '',
    s.submitted ? counted(s.submitted, 'waiting on the agency') : '',
    s.renewal ? counted(s.renewal, s.renewal === 1 ? 'renewal due' : 'renewals due') : '',
  ].filter(Boolean);
  return parts.join(', ');
}
