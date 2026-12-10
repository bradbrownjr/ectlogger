import type { TeamHistoryEntry } from '../services/api';
import { issuedKindLabel } from './issuedItems';
import { FOLLOW_UP_METHOD_LABELS, FOLLOW_UP_OUTCOME_LABELS, memberLabel } from './teams';

// ========== TEAM HISTORY WORDING ==========
// One plain sentence for every action the backend writes to the team history.
// backend/tests/test_team_history_labels.py fails when an action has no entry
// here, and when an entry names an action nothing writes. A key not found here
// shows as the raw key, which tells the reader something is missing rather than
// hiding the row.
export const TEAM_HISTORY_LABELS: Record<string, string> = {
  'activity.linked': 'Linked a net or schedule',
  'activity.unlinked': 'Unlinked a net or schedule',
  'application.approved': 'Approved an application',
  'application.declined': 'Declined an application',
  'application.submitted': 'Sent an application',
  'application.withdrawn': 'Withdrew an application',
  'asset.added': 'Added an equipment item',
  'asset.changed': 'Changed an equipment item',
  'asset.holder_changed': 'Recorded who holds an equipment item',
  'asset.restored': 'Restored an equipment item',
  'asset.retired': 'Retired an equipment item',
  'custom_field.added': 'Added a team field',
  'custom_field.archived': 'Archived a team field',
  'custom_field.changed': 'Changed a team field',
  'custom_field.removed': 'Removed a team field',
  'custom_field.reordered': 'Changed the order of the team fields',
  'custom_field.restored': 'Restored a team field',
  'import.committed': 'Imported a roster file',
  'import.keys_exported': 'Downloaded the record keys for an import',
  'import.reversed': 'Reversed a roster import',
  'invite.claim_decided': 'Decided an account link',
  'invite.claim_held': 'Held an account for confirmation',
  'invite.claim_refused': 'Refused an account link',
  'invite.revoked': 'Cancelled an invite',
  'invite.sent': 'Sent an invite',
  'library.file_replaced': 'Replaced a library file',
  'library.item_added': 'Added a library item',
  'library.item_changed': 'Changed a library item',
  'library.item_removed': 'Removed a library item',
  'member.contact_cleared': "Removed a former member's contact details",
  'member.import_reversed': 'Undid an import on a record',
  'member.imported': 'Added a roster record by import',
  'member.self_exported': 'Downloaded their own record',
  'member.updated': "Changed a member's details by import",
  'membership.account_deleted': "Unlinked a member's deleted account",
  'membership.appointment_approved': 'Approved an imported title',
  'membership.appointment_created': 'Added a title',
  'membership.appointment_declined': 'Declined an imported title',
  'membership.appointment_ended': 'Ended a title',
  'membership.change_decided': 'Decided a change request',
  'membership.change_requested': 'Asked for a change',
  'membership.change_withdrawn': 'Withdrew a change request',
  'membership.claimed': 'Linked an account by invite',
  'membership.confirmed': 'Confirmed a record is still correct',
  'membership.follow_up_recorded': 'Recorded a follow-up',
  'membership.item_changed': 'Changed an issued item',
  'membership.item_issued': 'Recorded an issued item',
  'membership.item_removed': 'Removed an issued item',
  'membership.item_returned': 'Marked an issued item returned',
  'membership.created': 'Added a roster record',
  'membership.profile_updated': "Changed a member's details",
  'membership.review_reminded': 'Emailed a review reminder',
  'membership.staff_note_updated': 'Changed a staff note',
  'membership.station_added': 'Added a station',
  'membership.station_removed': 'Removed a station',
  'membership.station_updated': 'Changed a station',
  'membership.unit_assigned': 'Added a member to a unit',
  'membership.unit_number_changed': 'Issued a unit number',
  'membership.unit_number_cleared': 'Cleared a unit number',
  'membership.unit_primary_changed': "Changed a member's primary unit",
  'membership.unit_removed': 'Removed a member from a unit',
  'membership.unlinked_by_merge': 'Unlinked an account merged into another',
  'membership.updated': "Changed a member's stage or dates",
  'retention.applied': 'Removed records under the retention settings',
  'roster.exported': 'Exported the roster',
  'team.archived': 'Archived the team',
  'team.created': 'Started the team',
  'team.grant_given': 'Gave a permission',
  'team.grant_revoked': 'Took back a permission',
  'team.restored': 'Restored the team',
  'team.section_linked': 'Linked the team to a section',
  'team.section_unlinked': 'Ended a section link',
  'team.setting_changed': 'Changed a setting',
  'team.unit_archived': 'Archived a unit',
  'team.unit_created': 'Added a unit',
  'team.unit_updated': 'Changed a unit',
  'team.updated': 'Changed the team details',
};

const GRANT_KIND_LABELS: Record<string, string> = {
  team_admin: 'team administrator',
  roster_manager: 'roster manager',
  library_editor: 'library editor',
  equipment_manager: 'equipment manager',
};

const EXPORT_KIND_NAMES: Record<string, string> = { directory: 'directory', staff: 'full roster' };

// The record's own labels for its fields, so history reads like the form
// ("Cell phone", not "phone cell"). Same wording as the roster export.
const FIELD_LABELS: Record<string, string> = {
  first_name: 'first name', last_name: 'last name', gmrs_callsign: 'GMRS callsign',
  email: 'email', email_mode: 'email source', phone_cell: 'cell phone', phone_home: 'home phone',
  ok_to_text: 'okay to text', ok_to_call: 'okay to call', address: 'street address',
  share_with_team: 'sharing with the team', share_with_section: 'sharing with the section',
  other_memberships: 'other memberships', background_check: 'background check',
  background_check_on: 'background check date', joined_on: 'date joined', historical_on: 'date left',
  historical_disposition: 'why they left', unit_number: 'unit number', staff_note: 'staff note',
  // Library item fields.
  owner_membership_id: 'owner', deputy_membership_id: 'deputy', superseded_by_id: 'superseded by',
  reference_id: 'shared reference', effective_on: 'effective date', review_on: 'review date',
  sort_order: 'order', body: 'page text', url: 'web address',
  // Equipment fields.
  serial_number: 'serial number', asset_tag: 'asset tag', legal_owner: 'owner', parent_id: 'kit',
  held_since: 'holder since', held_note: 'holder note', usual_location: 'usually kept at',
  // Station fields.
  max_power_watts: 'power', power_sources: 'power sources', backup_hours: 'hours on backup power',
  // Team field settings.
  help: 'help text', exportable: 'export', contact_detail: 'contact detail',
};

// A stored field or setting name, as words: "phone_cell" becomes "cell phone".
const words = (name: string) => FIELD_LABELS[name] ?? name.replace(/[._]+/g, ' ');

const plural = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`;

function asRecord(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function names(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];
}

const count = (value: unknown) => typeof value === 'number' && Number.isFinite(value) ? value : 0;

/**
 * The sentence for one history row. Adds only what is safe to show: field and
 * setting names, activity names, counts, and fixed choices. It never shows a value that was
 * changed, and never reads an address, a note or profile text out of the details.
 */
export function describeTeamHistory(entry: Pick<TeamHistoryEntry, 'action' | 'details'>): string {
  const base = TEAM_HISTORY_LABELS[entry.action] ?? entry.action;
  const details = asRecord(entry.details);
  let extra = '';

  switch (entry.action) {
    case 'activity.linked':
    case 'activity.unlinked':
      if ((details.kind === 'net' || details.kind === 'schedule') && typeof details.name === 'string') {
        extra = `${details.kind} ${details.name}`;
      }
      break;
    case 'roster.exported': {
      const kind = typeof details.kind === 'string' ? EXPORT_KIND_NAMES[details.kind] ?? details.kind : '';
      const rows = typeof details.rows === 'number' ? plural(details.rows, 'row', 'rows') : '';
      extra = [kind, rows].filter(Boolean).join(', ');
      break;
    }
    case 'membership.updated':
    case 'member.updated':
    case 'membership.profile_updated':
    case 'membership.station_updated':
    case 'membership.staff_note_updated': {
      // A staff note names its field but is not worth repeating. Team fields
      // are named by their labels, which the history keeps (never a value).
      if (entry.action !== 'membership.staff_note_updated') {
        extra = [...names(details.fields).map(words), ...names(details.custom_fields)].join(', ');
      }
      break;
    }
    case 'custom_field.added':
    case 'custom_field.archived':
    case 'custom_field.restored':
    case 'custom_field.removed':
      extra = typeof details.label === 'string' ? details.label : '';
      break;
    case 'custom_field.changed': {
      const label = typeof details.label === 'string' ? details.label : '';
      const fields = names(details.fields).map(words).join(', ');
      extra = [label, fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'team.updated':
    case 'team.setting_changed':
    case 'team.unit_updated':
      extra = Object.keys(asRecord(details.changes)).map(words).join(', ');
      break;
    case 'team.grant_given':
    case 'team.grant_revoked':
      extra = typeof details.kind === 'string' ? GRANT_KIND_LABELS[details.kind] ?? words(details.kind) : '';
      break;
    case 'library.item_added':
    case 'library.item_removed':
    case 'library.file_replaced':
    case 'asset.added':
    case 'asset.holder_changed':
    case 'asset.retired':
    case 'asset.restored':
      extra = typeof details.title === 'string' ? details.title : typeof details.name === 'string' ? details.name : '';
      break;
    case 'library.item_changed':
    case 'asset.changed': {
      const title = typeof details.title === 'string' ? details.title : typeof details.name === 'string' ? details.name : '';
      const fields = names(details.fields).map(words).join(', ');
      extra = [title, fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'membership.change_requested':
    case 'membership.change_withdrawn':
      extra = typeof details.field === 'string' ? words(details.field) : '';
      break;
    case 'membership.change_decided':
      extra = details.status === 'approved' || details.status === 'declined' ? details.status : '';
      break;
    case 'invite.claim_decided':
      extra = details.decision === 'approved' || details.decision === 'declined' ? details.decision : '';
      break;
    case 'membership.claimed':
      if (details.how === 'reviewed') return 'Linked an account after review';
      break;
    case 'membership.appointment_created':
      // An imported title waits for a team administrator's review.
      if (details.pending === true) return 'Added a title by import, pending review';
      break;
    case 'membership.follow_up_recorded': {
      // Method and outcome are fixed choices; the note is never in the history.
      const how = typeof details.method === 'string' ? memberLabel(FOLLOW_UP_METHOD_LABELS, details.method).toLowerCase() : '';
      const result = typeof details.outcome === 'string' ? memberLabel(FOLLOW_UP_OUTCOME_LABELS, details.outcome).toLowerCase() : '';
      extra = [how, result].filter(Boolean).join(', ');
      break;
    }
    case 'membership.item_issued':
    case 'membership.item_changed':
    case 'membership.item_returned':
    case 'membership.item_removed':
      // The kind only: the size, number and note are never in the history.
      extra = typeof details.kind === 'string' ? issuedKindLabel(details.kind) : '';
      if (details.how === 'import') extra = [extra, 'by import'].filter(Boolean).join(', ');
      break;
    case 'membership.confirmed':
      if (details.via === 'follow_up') return 'Confirmed a record after a follow-up';
      break;
    case 'member.contact_cleared':
      extra = details.how === 'retention' ? 'retention settings' : details.how === 'staff' ? 'by staff' : '';
      break;
    case 'import.committed': {
      // Counts only: an import's history never holds a value from the file.
      const counts = asRecord(details.counts);
      extra = [
        count(counts.created) > 0 && `${count(counts.created)} added`,
        count(counts.updated) > 0 && `${count(counts.updated)} updated`,
        count(counts.unchanged) > 0 && `${count(counts.unchanged)} unchanged`,
        count(counts.error) + count(counts.conflict) > 0 && `${count(counts.error) + count(counts.conflict)} not applied`,
      ].filter(Boolean).join(', ');
      break;
    }
    case 'import.reversed':
      extra = [
        count(details.restored) > 0 && `${count(details.restored)} undone`,
        count(details.conflicts) > 0 && `${count(details.conflicts)} kept`,
      ].filter(Boolean).join(', ');
      break;
    case 'import.keys_exported':
      extra = typeof details.rows === 'number' ? plural(details.rows, 'row', 'rows') : '';
      break;
    case 'member.import_reversed':
      if (details.removed === true) return 'Removed a record an import had added';
      extra = [...names(details.fields).map(words), ...names(details.custom_fields)].join(', ');
      break;
    case 'retention.applied': {
      const parts = [
        count(details.applications_deleted) > 0 && `${plural(count(details.applications_deleted), 'closed application', 'closed applications')} deleted`,
        count(details.drafts_deleted) > 0 && `${plural(count(details.drafts_deleted), 'draft', 'drafts')} deleted`,
        count(details.contacts_cleared) > 0 && `contact details removed for ${plural(count(details.contacts_cleared), 'former member', 'former members')}`,
        count(details.imports_purged) > 0 && `original rows deleted for ${plural(count(details.imports_purged), 'import', 'imports')}`,
      ].filter(Boolean);
      extra = parts.join(', ');
      break;
    }
    default:
      break;
  }
  return extra ? `${base}: ${extra}` : base;
}
