import axios from 'axios';
import type { TeamChangeResponse, TeamListItem, TeamMemberResponse, TeamProfileUpdate } from '../services/api';
import { getErrorMessage } from './apiErrors';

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
  historical_disposition: 'roster',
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
  background_check: 'background',
  background_check_on: 'background',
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
  historical: 'Historical', external: 'External',
};

export const DISPOSITION_LABELS = {
  left: 'Left', transferred: 'Transferred', silent_key: 'Silent key', other: 'Other',
};

export const DEPLOYMENT_LABELS = {
  willing: 'Willing', unable: 'Unable', not_willing: 'Not willing', conditional: 'Conditional', unknown: 'Unknown',
};

export const PARTICIPATION_LABELS = { home: 'Home', mobile: 'Mobile', field: 'Field', remote: 'Remote' };

export function memberLabel(labels: Readonly<Record<string, string>>, value: string | null | undefined): string {
  return value == null ? 'Unknown' : labels[value] ?? value;
}

export const CHANGE_FIELD_LABELS = { stage: 'Stage', title: 'Title', unit_number: 'Unit number' };

export function proposedChangeLabel({ field, proposed }: TeamChangeResponse): string {
  const value = proposed && typeof proposed === 'object' && field in proposed
    ? (proposed as Record<string, unknown>)[field] : proposed;
  if (field === 'stage' && typeof value === 'string') return memberLabel(STAGE_LABELS, value);
  if (field === 'unit_number' && value === null) return 'Issue next';
  return typeof value === 'string' || typeof value === 'number' ? String(value) : 'Unknown';
}

// ========== SAVED ROSTER VIEWS ==========
type RosterFields = Pick<TeamMemberResponse, 'stage' | 'deployment' | 'participation'>;

export const ROSTER_VIEWS = [
  { id: 'all', label: 'All', caption: 'All roster records' },
  { id: 'deployable', label: 'Deployable', caption: 'Active and willing to deploy' },
  { id: 'unable', label: 'Unable to deploy', caption: 'Active and unable to deploy' },
  { id: 'reserve', label: 'Reserve', caption: 'Reserve members' },
  { id: 'home', label: 'Home-based', caption: 'Active or reserve members supporting from home or remotely' },
  { id: 'trainee', label: 'Trainees', caption: 'Trainees' },
  { id: 'interested', label: 'Interested', caption: 'Interested, not yet in training' },
  { id: 'historical', label: 'Historical', caption: 'Historical records' },
  { id: 'unclassified', label: 'Unclassified', caption: 'Conditional or unknown deployment' },
] as const;

export type RosterView = typeof ROSTER_VIEWS[number]['id'];

export function matchesRosterView(member: RosterFields, view: RosterView): boolean {
  const { stage, deployment, participation } = member;
  switch (view) {
    case 'all': return true;
    case 'deployable': return stage === 'active' && deployment === 'willing';
    case 'unable': return stage === 'active' && deployment === 'unable';
    case 'home': return (stage === 'active' || stage === 'reserve')
      && Boolean(participation?.some((place) => place === 'home' || place === 'remote'));
    case 'unclassified': return stage !== 'historical' && (deployment === 'unknown' || deployment === 'conditional');
    default: return stage === view;
  }
}

// ========== API ERRORS ==========
export const STALE_MEMBER_MESSAGE = 'This record was changed by someone else. Reload and try again.';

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
}

// Appointments whose end date has passed are history; they are never deleted.
export function splitAppointments(records: Record<string, unknown>[] | null | undefined, today: string) {
  const all = (records ?? []) as unknown as AppointmentRecord[];
  const past = all.filter((item) => item.ends_on != null && item.ends_on < today);
  return { current: all.filter((item) => !past.includes(item)), past };
}

// Local calendar day as YYYY-MM-DD, for comparing with the API's date-only fields.
export function localDate(now = new Date()): string {
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}
