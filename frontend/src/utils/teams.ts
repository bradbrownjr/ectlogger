import axios from 'axios';
import type { TeamActions, TeamAttentionItem, TeamAnswerSection, TeamApplicationApprove, TeamApplicationSummary, TeamChangeResponse, TeamListItem, TeamMemberResponse, TeamProfileUpdate, TeamSettingResponse, TeamUnitResponse } from '../services/api';
import { getErrorMessage } from './apiErrors';
import { backgroundActionText, backgroundCountsText } from './teamBackgroundCheck';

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

// ========== MEMBER FIELDS ==========
// Mirrors backend/app/teams/fields.py. The backend parity test checks every key.
export const MEMBER_FIELD_GROUPS = {
  id: 'identity',
  version: 'identity',
  profile_version: 'contact',
  name: 'identity',
  first_name: 'identity',
  last_name: 'identity',
  callsign: 'identity',
  gmrs_callsign: 'identity',
  titles: 'identity',
  unit_number: 'identity',
  appointments: 'identity',
  stage: 'roster',
  historical_disposition: 'restricted',
  historical_on: 'roster',
  joined_on: 'roster',
  stage_changed_at: 'roster',
  last_confirmed_at: 'roster',
  last_confirmed_by_id: 'roster',
  unit_assignments: 'roster',
  deployment: 'roster',
  participation: 'roster',
  email: 'contact',
  email_mode: 'contact',
  phone_cell: 'contact',
  phone_home: 'contact',
  ok_to_text: 'contact',
  ok_to_call: 'contact',
  ham_extensions: 'contact',
  address: 'address',
  town: 'address',
  county: 'address',
  share_with_team: 'sharing',
  share_with_section: 'sharing',
  share_changed_at: 'sharing',
  share_changed_by_id: 'sharing',
  share_changed_reason: 'sharing',
  skills: 'skills',
  other_memberships: 'skills',
  license_class: 'skills',
  winlink_address: 'skills',
  packet_address: 'skills',
  post_offices: 'skills',
  background_check: 'background',
  background_check_on: 'background',
  background_check_sent_on: 'background',
  background_check_submitted_on: 'background',
  background_check_agency_id: 'background',
  staff_note: 'restricted',
} as const;

export type MemberField = keyof typeof MEMBER_FIELD_GROUPS;

export function canEditMemberField(member: TeamMemberResponse, field: MemberField): boolean {
  if (member[field] === undefined) return false;
  const groups = member.write_groups ?? [];
  // The API grants these two roster fields individually to the member.
  return groups.includes(MEMBER_FIELD_GROUPS[field])
    || ((field === 'deployment' || field === 'participation') && groups.includes(field));
}

export const STAGE_LABELS = {
  interested: 'Interested', trainee: 'Trainee', active: 'Active', reserve: 'Reserve',
  historical: 'Former', external: 'External',
};

/** The largest unit number a team can use (backend teams/constants.py). */
export const MAX_UNIT_NUMBER = 999999;

const TEAMMATE_STAGES: readonly string[] = ['trainee', 'active', 'reserve'];

/** The stages the viewer may choose for a record. With actions.stage_needs_admin, only the ones that
 * neither start nor stop the person's permissions (backend teams/access.py::may_change_stage). */
export function stageChoices(member: Pick<TeamMemberResponse, 'stage' | 'actions'>): Partial<typeof STAGE_LABELS> {
  if (!member.actions.stage_needs_admin) return STAGE_LABELS;
  const working = TEAMMATE_STAGES.includes(member.stage ?? '');
  return Object.fromEntries(Object.entries(STAGE_LABELS).filter(([stage]) => TEAMMATE_STAGES.includes(stage) === working));
}

export const DISPOSITION_LABELS = {
  left: 'Left', transferred: 'Transferred', silent_key: 'Silent key', other: 'Other',
};

export const DEPLOYMENT_LABELS = {
  willing: 'Willing', unable: 'Unable', not_willing: 'Not willing', conditional: 'Conditional', unknown: 'Unknown',
};

export const PARTICIPATION_LABELS = { home: 'Home', mobile: 'Mobile', field: 'Field', remote: 'Remote' };

/** True while the record still holds any contact detail (what "Remove contact details" would clear),
 * including the address an invite was sent to and team fields marked as contact details
 * (backend teams/retention.py::clear_contact_details). */
export function hasContactDetails(member: Pick<TeamMemberResponse, 'email' | 'phone_cell' | 'phone_home' | 'ok_to_text' | 'ok_to_call' | 'address' | 'town' | 'county' | 'invite' | 'custom_fields'>): boolean {
  const text = [member.email, member.phone_cell, member.phone_home, member.address, member.town, member.county, member.invite?.email];
  return text.some((value) => Boolean(value)) || member.ok_to_text != null || member.ok_to_call != null
    || Boolean(member.custom_fields?.some((field) => field.contact_detail && field.value != null));
}

export function memberLabel(labels: Readonly<Record<string, string>>, value: string | null | undefined): string {
  return value == null ? 'Unknown' : labels[value] ?? value;
}

// ========== WHO A TEAM PAGE WAS LOADED FOR ==========
/** The key a team page remounts on. Its loaded record, roster, drafts and staff editors belong to one
 * team, one record, one signed-in account and one admin mode; when any of them changes, the page
 * starts empty instead of showing what the previous viewer could see. */
export function teamViewKey({ teamId, memberId, userId, adminMode }: {
  teamId?: string; memberId?: string; userId?: number | null; adminMode: boolean;
}): string {
  return [teamId ?? '', memberId ?? '', userId ?? 'signed-out', adminMode ? 'admin' : 'member'].join(':');
}

export const CHANGE_FIELD_LABELS = { stage: 'Member status', title: 'Title', unit_number: 'Unit number' };

// Shows every value approving the request writes (backend teams/members.py::change_proposal):
// a historical stage also carries its disposition and date.
export function proposedChangeLabel({ field, proposed }: TeamChangeResponse): string {
  const values = proposed && typeof proposed === 'object' ? proposed as Record<string, unknown> : null;
  const value = values && field in values ? values[field] : proposed;
  if (field === 'stage' && value === 'historical' && values?.historical_disposition && values?.historical_on) {
    return `${memberLabel(STAGE_LABELS, value)} (${memberLabel(DISPOSITION_LABELS, String(values.historical_disposition))}, ${String(values.historical_on)})`;
  }
  if (field === 'stage' && typeof value === 'string') return memberLabel(STAGE_LABELS, value);
  if (field === 'unit_number' && value === null) return 'Issue next';
  return typeof value === 'string' || typeof value === 'number' ? String(value) : 'Unknown';
}

// ========== SAVED ROSTER VIEWS ==========
type RosterFields = Pick<TeamMemberResponse, 'stage' | 'deployment' | 'participation' | 'review_status' | 'update_ask_status' | 'has_account'
  | 'training_missing' | 'training_due_soon' | 'background_check_needed'>;

export const ROSTER_VIEWS = [
  { id: 'all', label: 'All', caption: 'All roster records' },
  { id: 'deployable', label: 'Deployable', caption: 'Active and willing to deploy' },
  { id: 'unable', label: 'Unable to deploy', caption: 'Active and unable to deploy' },
  { id: 'reserve', label: 'Reserve', caption: 'Reserve members' },
  { id: 'home', label: 'Home-based', caption: 'Active or reserve members supporting from home or remotely' },
  { id: 'trainee', label: 'Trainees', caption: 'Trainees' },
  { id: 'interested', label: 'Interested', caption: 'Interested, not yet in training' },
  { id: 'historical', label: 'Former', caption: 'Former members' },
  { id: 'unclassified', label: 'Deployment unclear', caption: 'Deployment is conditional or not known' },
  { id: 'asked', label: 'Asked to update', caption: 'Asked to check their record, and not confirmed since' },
  { id: 'no_account', label: 'No account', caption: 'Trainee, active and reserve members who have not linked an account' },
  // Offered only once the team has a review period (rosterViews below).
  { id: 'review_overdue', label: 'Review overdue', caption: 'Records past their review date' },
  { id: 'review_due', label: 'Review due soon', caption: 'Records whose review date is coming up' },
  // Offered only once the team has chosen its training (the roster then sends training counts).
  { id: 'training', label: 'Training needed', caption: 'Missing a required course, or a renewal is due soon' },
  // Offered only once the team asks for a background check (the roster then sends background_check_needed).
  { id: 'background', label: 'Background check needed', caption: 'Active, reserve and trainee members whose background check is not approved, or is due again' },
] as const;

export type RosterView = typeof ROSTER_VIEWS[number]['id'];

const REVIEW_VIEWS: readonly RosterView[] = ['review_overdue', 'review_due'];

/** The saved views this roster offers: the review filters only when the API sent a review period
 * (TeamRosterResponse.review_period_days, roster staff of a team that set one), Training needed
 * only when the roster carries training counts (utils/teamTraining.ts::rosterHasTraining), and
 * Background check needed only when it carries the background flag (utils/teamBackgroundCheck.ts::rosterHasBackground). */
export function rosterViews(reviewPeriodDays: number | null | undefined, training = false, background = false) {
  return ROSTER_VIEWS.filter((view) => (reviewPeriodDays != null || !REVIEW_VIEWS.includes(view.id))
    && (training || view.id !== 'training') && (background || view.id !== 'background'));
}

/** A view named in the page address (?view=review_overdue, from Needs attention), if this roster offers it. */
export function rosterViewFromParam(value: string | null, reviewPeriodDays: number | null | undefined, training = false, background = false): RosterView {
  return rosterViews(reviewPeriodDays, training, background).find((view) => view.id === value)?.id ?? 'all';
}

export function matchesRosterView(member: RosterFields, view: RosterView): boolean {
  const { stage, deployment, participation } = member;
  switch (view) {
    case 'all': return true;
    case 'deployable': return stage === 'active' && deployment === 'willing';
    case 'unable': return stage === 'active' && deployment === 'unable';
    case 'home': return (stage === 'active' || stage === 'reserve')
      && Boolean(participation?.some((place) => place === 'home' || place === 'remote'));
    case 'unclassified': return stage !== 'historical' && (deployment === 'unknown' || deployment === 'conditional');
    case 'asked': return Boolean(member.update_ask_status);
    case 'no_account': return member.has_account === false && (stage === 'trainee' || stage === 'active' || stage === 'reserve');
    case 'review_overdue': return member.review_status === 'overdue';
    case 'review_due': return member.review_status === 'due';
    case 'training': return Boolean(member.training_missing || member.training_due_soon);
    case 'background': return Boolean(member.background_check_needed);
    default: return stage === view;
  }
}

// ========== RECORD REVIEW (5.11) ==========
// Keep in sync with FOLLOW_UP_METHODS and FOLLOW_UP_OUTCOMES in backend/app/teams/constants.py.
export const FOLLOW_UP_METHOD_LABELS = { phone: 'Phone', paper: 'Paper', in_person: 'In person', other: 'Other' };
export const FOLLOW_UP_OUTCOME_LABELS = {
  confirmed: 'Confirmed', updated: 'Updated', no_answer: 'No answer', wrong_number: 'Wrong number', left_message: 'Left message',
};
// Mirrors REVIEW_PERIOD_MIN and REVIEW_PERIOD_MAX in backend/app/teams/policy.py.
export const REVIEW_PERIOD_MIN = 30;
export const REVIEW_PERIOD_MAX = 1095;

/** A calendar day (YYYY-MM-DD, or the date part of a UTC timestamp) as "Dec 9, 2026", the same in
 * every time zone: the review rule counts UTC days (backend/app/teams/review.py). */
export function reviewDate(value: string | null | undefined): string {
  if (!value) return '';
  const day = new Date(`${value.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(day.getTime())) return value;
  return day.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
}

/** "Confirmed Dec 9, 2026 by the member", "... by KC1ABC", or "Never confirmed". */
export function confirmedText(member: Pick<TeamMemberResponse, 'last_confirmed_at' | 'last_confirmed_by_self' | 'last_confirmed_by'>): string {
  if (!member.last_confirmed_at) return 'Never confirmed';
  const when = `Confirmed ${reviewDate(member.last_confirmed_at)}`;
  if (member.last_confirmed_by_self) return `${when} by the member`;
  return member.last_confirmed_by ? `${when} by ${member.last_confirmed_by}` : when;
}

/** The review line on a record, or '' when the team set no review period (nothing is judged). */
export function reviewText(member: Pick<TeamMemberResponse, 'review_status' | 'review_due_on'>): string {
  if (!member.review_due_on) return '';
  if (member.review_status === 'overdue') return `Review overdue since ${reviewDate(member.review_due_on)}`;
  if (member.review_status === 'due') return `Review due ${reviewDate(member.review_due_on)}`;
  return `Next review ${reviewDate(member.review_due_on)}`;
}

// ========== NEEDS ATTENTION (5.1) ==========
export interface AttentionRow { key: string; text: string; to: string; overdue: boolean; /** Nothing for the viewer to do: shown with less emphasis. */ quiet?: boolean }

const counted = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`;

/** Words and a link for each row the API sent, in the API's order (soonest first). */
export function attentionRows(teamId: number, items: readonly TeamAttentionItem[]): AttentionRow[] {
  return items.map((item, index) => {
    const key = `${item.kind}:${item.task_id ?? item.item_id ?? item.membership_id ?? index}`;
    const count = item.count ?? 0;
    switch (item.kind) {
      case 'second_admin':
        return { key, overdue: false, to: `/teams/${teamId}/manage?tab=permissions`, text: 'Add a second administrator, in case you are away' };
      case 'applications':
        return { key, overdue: false, to: `/teams/${teamId}/roster?tab=applications`,
          text: `${counted(count, 'application', 'applications')} waiting for a decision` };
      case 'change_requests':
        return { key, overdue: false, to: `/teams/${teamId}/roster`,
          text: `${counted(count, 'change request', 'change requests')} waiting for review` };
      case 'claims':
        return { key, overdue: false, to: `/teams/${teamId}/roster`,
          text: `${counted(count, 'account', 'accounts')} to confirm` };
      case 'reviews': {
        const overdue = item.overdue ?? 0;
        const soon = item.due_soon ?? 0;
        const parts = [overdue && `${counted(overdue, 'record', 'records')} overdue for review`,
          soon && `${counted(soon, 'record', 'records')} due soon`].filter(Boolean);
        return { key, overdue: overdue > 0, to: `/teams/${teamId}/roster?view=${overdue ? 'review_overdue' : 'review_due'}`,
          text: parts.join(', ') };
      }
      case 'training': {
        const missing = item.missing ?? 0;
        const soon = item.due_soon ?? 0;
        const parts = [missing && `${counted(missing, 'member', 'members')} missing required training`,
          soon && `${counted(soon, 'member', 'members')} with a renewal due soon`].filter(Boolean);
        return { key, overdue: false, to: `/teams/${teamId}/roster?view=training`, text: parts.join(', ') };
      }
      case 'background_checks':
        return { key, overdue: false, to: `/teams/${teamId}/roster?view=background`, text: `Background checks: ${backgroundCountsText(item.steps)}` };
      case 'own_background_check': {
        // Opens the member's own record, where "Get the form" (when the team set one) and "I sent the form" are. A
        // submitted check is waiting on the agency, so there is nothing to do and the row reads quietly.
        return { key, overdue: false, quiet: item.step === 'submitted', to: `/teams/${teamId}/members/${item.membership_id}?tab=contact`,
          text: backgroundActionText(item.step, item.agency, item.item_id != null)
            + (item.step === 'renewal' && item.on ? ` (due ${reviewDate(item.on)})` : '') };
      }
      case 'own_asked':
        return { key, overdue: false, to: `/teams/${teamId}/members/${item.membership_id}`,
          text: 'Your team asked you to check your record' };
      case 'own_review':
        return { key, overdue: item.status === 'overdue', to: `/teams/${teamId}/members/${item.membership_id}`,
          text: item.status === 'overdue' ? 'Your team record is overdue for review' : 'Your team record is due for review' };
      // ---------- Equipment custody (backend teams/custody.py): shown, never acted on ----------
      case 'equipment_acknowledge':
        return { key, overdue: false, to: `/teams/${teamId}/equipment/${item.item_id}`,
          text: `${item.title ?? 'An equipment item'}: acknowledge you have it` };
      case 'own_equipment_overdue':
        return { key, overdue: true, to: `/teams/${teamId}/equipment/${item.item_id}`,
          text: item.item_kind === 'review'
            ? `${item.title ?? 'An equipment item'}: your loan was due for review ${reviewDate(item.on)}`
            : `${item.title ?? 'An equipment item'}: was due back ${reviewDate(item.on)}` };
      case 'equipment_overdue':
        return { key, overdue: true, to: `/teams/${teamId}/equipment?filter=overdue`,
          text: `${counted(count, 'equipment item', 'equipment items')} past the due or review date` };
      case 'equipment_to_recover':
        return { key, overdue: false, to: `/teams/${teamId}/equipment?filter=to_recover`,
          text: `${counted(count, 'equipment item', 'equipment items')} to recover from people who left the team` };
      // ---------- Owners and donations (backend teams/ownership.py): reminders for equipment staff ----------
      case 'form_8282':
        return { key, overdue: item.status === 'overdue', to: `/teams/${teamId}/equipment/${item.item_id}`,
          text: `${item.title ?? 'A donated item'}: Form 8282 ${item.status === 'overdue' ? 'was due' : 'due by'} ${reviewDate(item.on)}` };
      case 'own_maintenance':
        return { key, overdue: item.status === 'overdue', to: `/teams/${teamId}/equipment/${item.item_id}#maintenance`,
          text: `${item.title}: ${item.status === 'overdue' ? 'overdue since' : 'due'} ${reviewDate(item.on)}` };
      case 'kit_guide_review':
        return { key, overdue: false, to: `/teams/${teamId}/equipment`,
          text: `${counted(count, 'kit guide needs', 'kit guides need')} review` };
      case 'kit_guide_problems':
        return { key, overdue: false, to: item.item_id ? `/teams/${teamId}/equipment/${item.item_id}` : `/teams/${teamId}/equipment`,
          text: counted(count, 'open kit guide problem', 'open kit guide problems') };
      case 'antenna_sweep_needed':
        return { key, overdue: false, to: `/teams/${teamId}/equipment`,
          text: `${counted(count, 'antenna system needs', 'antenna systems need')} a new sweep` };
      case 'antenna_sweep_review':
        return { key, overdue: false, to: `/teams/${teamId}/equipment`,
          text: `${counted(count, 'antenna sweep', 'antenna sweeps')} awaiting review` };
      case 'maintenance_overdue':
      case 'maintenance_failed_blocking': {
        const failed = item.kind === 'maintenance_failed_blocking';
        return { key, overdue: true, to: `/teams/${teamId}/equipment/maintenance?status=${failed ? 'failed_blocking' : 'overdue'}`,
          text: `${counted(count, 'maintenance task', 'maintenance tasks')} ${failed ? 'blocking return to service' : 'overdue'}` };
      }
      case 'grant_inventory':
        return { key, overdue: false, to: `/teams/${teamId}/equipment?filter=inventory_due`,
          text: `${counted(count, 'grant-funded item', 'grant-funded items')} to count: not inventoried in the last two years` };
      // ---------- Procedures and open actions ----------
      case 'library_confirm':
        return { key, overdue: false, to: `/teams/${teamId}/library/${item.item_id}`,
          text: `${item.title ?? 'A library item'}: confirm you have read it` };
      case 'own_action_overdue':
        return { key, overdue: true, to: `/teams/${teamId}/open-actions`,
          text: `${item.title ?? 'An open action'}: was due ${reviewDate(item.on)}` };
      case 'actions_overdue':
        return { key, overdue: true, to: `/teams/${teamId}/open-actions`,
          text: `${counted(count, 'open action', 'open actions')} past the due date` };
      case 'library_review':
      default:
        return { key, overdue: item.status === 'overdue',
          // Only a page has a page of its own; anything else opens in the library list.
          to: item.item_kind === 'page' ? `/teams/${teamId}/library/${item.item_id}` : `/teams/${teamId}/library`,
          text: `${item.title ?? 'A library item'}: review ${item.status === 'overdue' ? 'overdue since' : 'due'} ${reviewDate(item.on)}` };
    }
  });
}

// ========== ROSTER IMPORT ACCESS ==========
/** May this viewer use the roster import screens? Mirrors backend teams/access.py::may_import: a team
 * administrator, or a roster manager over the whole team, on a team that is not archived. The roster
 * response sends `manages_whole_team` to roster staff only, true for exactly those two roles, and M2-1
 * added no TeamActions flag, so the rule is derived here and nowhere else. The server checks it again
 * on every import call. */
export function mayImportRoster(roster: { manages_whole_team?: boolean | null }, team: { archived: boolean }): boolean {
  return roster.manages_whole_team === true && !team.archived;
}

// ========== API ERRORS ==========
export const STALE_MEMBER_MESSAGE = 'Someone else changed this. Reload to see their change.';

export function memberError(error: unknown, fallback: string, mapConflict = false) {
  const status = axios.isAxiosError(error) ? error.response?.status : undefined;
  const message = getErrorMessage(error, fallback);
  const reload = status === 409 && (mapConflict || message === STALE_MEMBER_MESSAGE);
  return { message: reload ? STALE_MEMBER_MESSAGE : message, reload };
}

export function isCurrentUnit(assignment: Record<string, unknown>, today: string): boolean {
  return (typeof assignment.starts_on !== 'string' || assignment.starts_on <= today)
    && (typeof assignment.ends_on !== 'string' || assignment.ends_on >= today);
}

// ========== MEMBER RECORD HELPERS ==========
export type ProfileKey = Exclude<keyof TeamProfileUpdate, 'version' | 'at_member_request'>;

// Staff editing a record that is not their own may change a sharing choice only at the
// member's request. actions.request_change is true only on the viewer's own record.
export function needsMemberRequest(member: Pick<TeamMemberResponse, 'actions'>): boolean {
  return member.actions.manage && !member.actions.request_change;
}

// A staged value equals the stored one. An empty text box and null are the same, and a
// switch that was never set is off.
export function sameFieldValue(stored: unknown, next: unknown): boolean {
  if (typeof next === 'boolean') return Boolean(stored) === next;
  const clean = (value: unknown) => (value === '' || value === undefined ? null : value);
  return JSON.stringify(clean(stored)) === JSON.stringify(clean(next));
}

export function matchesRosterSearch(member: Pick<TeamMemberResponse, 'name' | 'callsign'>, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return `${member.name ?? ''} ${member.callsign ?? ''}`.toLowerCase().includes(needle);
}

export interface AppointmentRecord {
  id: number;
  title: string;
  unit_id: number | null;
  appointed_by: string | null;
  starts_on: string | null;
  ends_on: string | null;
  /** Set on a title an import added, until a team administrator approves or declines it. Only staff receive these. */
  pending_since?: string | null;
}

// Appointments whose end date has passed are history; they are never deleted. A title an import added
// waits for review and is neither current nor past until it is approved.
export function splitAppointments(records: Record<string, unknown>[] | null | undefined, today: string) {
  const all = (records ?? []) as unknown as AppointmentRecord[];
  const pending = all.filter((item) => item.pending_since != null);
  const past = all.filter((item) => !pending.includes(item) && item.ends_on != null && item.ends_on < today);
  return { current: all.filter((item) => !pending.includes(item) && !past.includes(item)), past, pending };
}

// Local calendar day as YYYY-MM-DD, for comparing with the API's date-only fields.
export function localDate(now = new Date()): string {
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

// ========== APPLICATIONS ==========
export const APPLICATION_SECTIONS = [
  { id: 'about', label: 'About you' },
  { id: 'contact', label: 'Contact' },
  { id: 'participation', label: 'Participation' },
  { id: 'training', label: 'Training' },
  { id: 'stations', label: 'Stations and equipment' },
] as const;

export type ApplicationSectionId = typeof APPLICATION_SECTIONS[number]['id'];

export const APPLICATION_STATE_LABELS = {
  answered: 'Answered',
  skipped: 'Skipped',
  private: 'Prefer not to say',
};

export const TRAINING_CHOICES = {
  not_sure: 'Not sure', have_training: 'I have training to share', want_training: 'I would like training',
};

export const STATION_CHOICES = {
  not_sure: 'Not sure', home: 'Home station', mobile: 'Mobile station', portable: 'Portable station',
};

// Matches NEXT_STEP_TEXT in backend/app/email/team_applications.py
// (tests/test_team_programs.py). "other" is the reviewer's own wording.
export const NEXT_STEPS = {
  meeting: 'attending a team meeting',
  coordinator_call: 'a call with the coordinator',
  orientation: 'an orientation session',
  mentor: 'meeting your mentor',
  training: 'training',
  introductory_net: 'checking in to an introductory net',
  other: 'something else',
} satisfies Record<TeamApplicationApprove['next_step'], string>;

export function buildApplicationAnswers(sections: Record<string, TeamAnswerSection>): Record<string, TeamAnswerSection> {
  return Object.fromEntries(Object.entries(sections).map(([id, section]) => [
    id, { state: section.state, values: section.state === 'answered' ? { ...section.values } : {} },
  ]));
}

export function applicationSubmitIssues(answers: Record<string, TeamAnswerSection>, accountEmail: string, accepted: boolean) {
  const about = answers.about?.state === 'answered' ? answers.about.values : undefined;
  const contact = answers.contact?.state === 'answered' ? answers.contact.values : undefined;
  const hasText = (value: unknown) => typeof value === 'string' && Boolean(value.trim());
  const issues: { section: ApplicationSectionId; message: string }[] = [];
  // Same checks and order as the API. The account email can supply the contact method.
  if (!hasText(about?.first_name) && !hasText(about?.last_name)) issues.push({ section: 'about', message: 'Enter a name.' });
  if (!contact?.email && !contact?.phone && !accountEmail) issues.push({ section: 'contact', message: 'Enter a way to reach you.' });
  if (!hasText(about?.interests)) issues.push({ section: 'about', message: 'Enter your interests.' });
  if (!accepted) issues.push({ section: 'contact', message: 'Accept the data use statement.' });
  return issues;
}

export function applicationSectionChips(sections: TeamApplicationSummary['sections']) {
  return APPLICATION_SECTIONS.map(({ id, label }) => {
    const state = sections[id];
    return { id, label: `${label}: ${APPLICATION_STATE_LABELS[state] ?? 'Unanswered'}`, state };
  });
}


// ========== TEAM MANAGEMENT ==========
const MANAGEMENT_TABS = [
  { id: 'team', label: 'Team details', about: 'Name, callsign, description, region, programs and whether the team is listed.', actions: ['edit_team'] },
  { id: 'units', label: 'Units', about: 'Districts, towns or groups inside the team.', actions: ['manage_units'] },
  { id: 'permissions', label: 'Permissions', about: 'Who can manage the team, the roster, the library and equipment.', actions: ['manage_grants'] },
  { id: 'settings', label: 'Settings', about: 'Time zone, activities, record reviews and reminder emails.', actions: ['change_settings'] },
  { id: 'history', label: 'History', about: 'What changed on the team, when, and who changed it.', actions: ['see_history'] },
  // Team fields, the advanced option after the built-in details (contact, stations, issued items).
  // Same rule as settings: a team administrator, while the team is open.
  { id: 'fields', label: 'More fields', about: "Extra details your team keeps on each person's record.", actions: ['change_settings'] },
  // The team's training list: team administrators and whole-team roster managers.
  { id: 'training', label: 'Training', about: 'The courses your team asks for.', actions: ['manage_training'] },
  // Team administrators pair and revoke the tablets people tag in on.
  { id: 'tablets', label: 'Sign-in tablets', about: 'Tablets at the door that people tag in on.', actions: ['manage_tag_devices'] },
  { id: 'section', label: 'Section', about: 'The section your team reports to.', actions: ['link_section', 'answer_section_link'] },
] as const;

type ManagementAction = typeof MANAGEMENT_TABS[number]['actions'][number];

export function managementTabs(actions: Partial<Pick<TeamActions, ManagementAction>>) {
  return MANAGEMENT_TABS.filter((tab) => tab.actions.some((action) => actions[action]));
}

export function mayManageTeam(actions: Partial<Pick<TeamActions, ManagementAction>>) {
  return managementTabs(actions).length > 0;
}

// Settings in the register that nothing reads yet. Each is shown once the work that reads it
// ships, so a lead never changes a setting that has no effect.
const HIDDEN_SETTINGS = new Set([
  'doctrine_profile', // M2: once choosing a profile changes something.
  'unit_number_label', // Once the roster names the unit number with it.
  // Section shares with no data behind them yet (teams_core.py::get_section_share).
  'section_share.deputy_named', // M1B: guided setup records a deputy.
  'section_share.net_participation', // M4
  // Chosen on Manage > Training, the only place they change (the API refuses them here).
  'training.start',
  'training.task_book_edition',
]);

// The three retention settings (days, or null to keep) have their own group on the Settings tab.
export const RETENTION_PREFIX = 'retention.';
// Mirrors RETENTION_DAYS_MIN and RETENTION_DAYS_MAX in backend/app/teams/policy.py.
export const RETENTION_DAYS_MIN = 30;
export const RETENTION_DAYS_MAX = 3650;

// Mirrors CHECK_MINUTES_MAX in backend/app/teams/policy.py.
export const CHECK_MINUTES_MAX = 1440;
// Mirrors EXERCISE_GOAL_MAX in backend/app/teams/policy.py.
export const EXERCISE_GOAL_MAX = 365;

export function settingsForTab<T extends Pick<TeamSettingResponse, 'key'>>(settings: readonly T[], tab: 'settings' | 'section'): T[] {
  return settings.filter(({ key }) => !HIDDEN_SETTINGS.has(key) && !key.startsWith(RETENTION_PREFIX)
    && key.startsWith('section_share.') === (tab === 'section'));
}

export function retentionSettings<T extends Pick<TeamSettingResponse, 'key'>>(settings: readonly T[]): T[] {
  return settings.filter(({ key }) => key.startsWith(RETENTION_PREFIX));
}

// ========== SETTINGS TAB SECTIONS ==========
// The Settings tab folds its rows into four sections (DESIGN.md "Folding Form Sections"). A key
// listed nowhere stays outside every section, so a new setting is never hidden.
export type SettingSectionId = 'calendar' | 'board' | 'units' | 'members' | 'reviews' | 'report' | 'background' | 'records' | 'binder' | 'exercises';

// The team's background check setting (backend teams/background_check.py): off by default.
export const BACKGROUND_SETTING_KEYS = ['background_check.required', 'background_check.agency_id', 'background_check.form_id', 'background_check.renew_months'];
// Mirrors RENEW_MONTHS_MIN and RENEW_MONTHS_MAX in backend/app/teams/background_check.py.
export const RENEW_MONTHS_MIN = 1;
export const RENEW_MONTHS_MAX = 120;

export const SETTING_SECTIONS: { id: SettingSectionId; title: string; caption: string; keys: string[] }[] = [
  { id: 'calendar', title: 'Team calendar', caption: 'The time zone for activities and maintenance dates.', keys: ['timezone'] },
  { id: 'board', title: 'Activities', caption: 'Who can start one, reporting en route, when someone is overdue, and the sign-in sheet.', keys: ['tag_board.who_may_open', 'tag_board.en_route', 'tag_board.check_minutes', 'tag_board.tablet_search', 'tag_board.roster_template'] },
  { id: 'exercises', title: 'Exercises', caption: 'Goals for the year, shown on the Exercises page.', keys: ['exercises.team_goal', 'exercises.member_goal'] },
  { id: 'units', title: 'Units', caption: 'What your levels of organization are called.', keys: ['unit_level_names'] },
  { id: 'members', title: 'Members', caption: 'Where unit numbers start.', keys: ['unit_number_start'] },
  { id: 'reviews', title: 'Record reviews', caption: 'When a record is due for review, and the reminders.', keys: ['needs_attention_days', 'review_period_days', 'review_reminders'] },
  { id: 'report', title: 'Monthly report', caption: 'The email to team administrators.', keys: ['report.reminders'] },
  { id: 'background', title: 'Background check', caption: 'Whether members need one, who runs it, and the blank form.', keys: BACKGROUND_SETTING_KEYS },
  { id: 'binder', title: 'Binder', caption: 'Paper for the binder and pocket notebook.', keys: ['binder.paper_size'] },
  { id: 'records', title: 'Keeping records', caption: 'How long old records are kept. Team history is always kept.', keys: [] },
];

type SettingLike = Pick<TeamSettingResponse, 'key' | 'value' | 'default'>;

export const settingDiffers = (setting: SettingLike) => JSON.stringify(setting.value) !== JSON.stringify(setting.default);

/** The settings that belong in a section; retention keys fill 'records'. */
export function settingsInSection<T extends Pick<TeamSettingResponse, 'key'>>(id: SettingSectionId, settings: readonly T[]): T[] {
  const section = SETTING_SECTIONS.find((item) => item.id === id);
  if (!section) return [];
  return id === 'records' ? settings.filter(({ key }) => key.startsWith(RETENTION_PREFIX))
    : section.keys.flatMap((key) => settings.filter((setting) => setting.key === key));
}

/** Settings shown outside every section. */
export function ungroupedSettings<T extends Pick<TeamSettingResponse, 'key'>>(settings: readonly T[]): T[] {
  const grouped = new Set(SETTING_SECTIONS.flatMap((section) => section.keys));
  return settings.filter(({ key }) => !grouped.has(key) && !key.startsWith(RETENTION_PREFIX));
}

/** A section starts open when any setting in it differs from its default. */
export function settingSectionStartsOpen(id: SettingSectionId, settings: readonly SettingLike[]): boolean {
  return settingsInSection(id, settings).some(settingDiffers);
}

const CHIP_TEXT: Record<string, (value: unknown) => string> = {
  timezone: String,
  'tag_board.who_may_open': v => v === 'staff' ? 'Staff only' : 'Members',
  'tag_board.en_route': v => v ? 'En route on' : 'En route off',
  'tag_board.check_minutes': v => v ? `Overdue after ${String(v)} min` : 'Check interval off',
  'tag_board.roster_template': () => 'Sheet layout chosen',
  unit_level_names: () => 'Custom unit levels',
  'exercises.team_goal': (v) => `Team: ${String(v)} a year`,
  'exercises.member_goal': (v) => `Each member: ${String(v)} a year`,
  'tag_board.tablet_search': (v) => (v ? 'Tablet name search on' : 'Tablet name search off'),
  unit_number_start: (v) => `Unit numbers start at ${String(v)}`,
  needs_attention_days: (v) => `Due soon: ${String(v)} days`,
  review_period_days: (v) => `Review every ${String(v)} days`,
  review_reminders: (v) => (v ? 'Reminders on' : 'Reminders off'),
  'report.reminders': (v) => (v ? 'Report emails on' : 'Report emails off'),
  'background_check.required': (v) => (v ? 'Background check needed' : 'Background check not needed'),
  'background_check.agency_id': () => 'Agency chosen',
  'background_check.form_id': () => 'Form chosen',
  'background_check.renew_months': (v) => `Renew every ${String(v)} months`,
  'retention.closed_application_days': () => 'Closed applications',
  'retention.draft_application_days': () => 'Application drafts',
  'retention.former_contact_days': () => 'Former members',
  'retention.import_source_days': () => 'Import rows',
  'retention.tag_whereabouts_days': () => 'Places, tasks and notes',
};

/** One short chip per setting in the section that is not at its default, for the folded row. */
export function settingChips(id: SettingSectionId, settings: readonly SettingLike[]): string[] {
  return settingsInSection(id, settings).filter(settingDiffers).map((setting) => CHIP_TEXT[setting.key]?.(setting.value) ?? setting.key);
}

export function buildUnitTree(units: readonly TeamUnitResponse[]) {
  const sortUnits = (a: TeamUnitResponse, b: TeamUnitResponse) =>
    a.sort_order - b.sort_order || a.name.localeCompare(b.name) || a.id - b.id;
  const children = new Map<number, TeamUnitResponse[]>();
  const open = units.filter((unit) => !unit.archived_at).sort(sortUnits);
  const openIds = new Set(open.map((unit) => unit.id));
  const roots: TeamUnitResponse[] = [];
  for (const unit of open) {
    if (unit.parent_id == null || !openIds.has(unit.parent_id)) {
      roots.push(unit);
    } else {
      const siblings = children.get(unit.parent_id) ?? [];
      siblings.push(unit);
      children.set(unit.parent_id, siblings);
    }
  }

  // Walk each branch before moving to its next sibling. The server owns level.
  const active: TeamUnitResponse[] = [];
  const append = (unit: TeamUnitResponse) => {
    active.push(unit);
    children.get(unit.id)?.forEach(append);
  };
  roots.forEach(append);
  const archived = units.filter((unit) => unit.archived_at).sort(sortUnits);
  return {
    active: active.map((unit) => ({ unit, indent: unit.level })),
    archived: archived.map((unit) => ({ unit, indent: 0 })),
  };
}
