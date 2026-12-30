import type { TeamHistoryEntry } from '../services/api';
import type { ActivityKind } from '../services/teamTagBoards';
import { kindLabel } from './activities';
import { parseUtc } from './dateUtils';
import { issuedKindLabel } from './issuedItems';
import { combinationText, testResultLabel } from './teamStations';
import { BACKGROUND_STEP_LABELS } from './teamBackgroundCheck';
import { FOLLOW_UP_METHOD_LABELS, FOLLOW_UP_OUTCOME_LABELS, memberLabel } from './teams';

// ========== TEAM HISTORY WORDING ==========
// One plain sentence for every action the backend writes to the team history.
// backend/tests/test_team_history_labels.py fails when an action has no entry
// here, and when an entry names an action nothing writes. A key not found here
// shows as the raw key, which tells the reader something is missing rather than
// hiding the row.
export const TEAM_HISTORY_LABELS: Record<string, string> = {
  'activity.linked': 'Linked a net or schedule',
  'agency.added': 'Added an agency',
  'agency.archived': 'Archived an agency',
  'agency.changed': 'Changed an agency',
  'agency.contact_added': 'Added an agency contact',
  'agency.contact_changed': 'Changed an agency contact',
  'agency.contact_removed': 'Removed an agency contact',
  'agency.restored': 'Restored an agency',
  'activity.unlinked': 'Unlinked a net or schedule',
  'application.approved': 'Approved an application',
  'application.declined': 'Declined an application',
  'application.submitted': 'Sent an application',
  'application.withdrawn': 'Withdrew an application',
  'asset.added': 'Added an equipment item',
  'asset.changed': 'Changed an equipment item',
  'asset.donation_acknowledged': 'Recorded an acknowledgment letter as sent',
  'asset.donation_changed': 'Changed a donation record',
  'asset.donation_form_filed': 'Recorded Form 8282 as filed',
  'asset.donation_recorded': 'Recorded a donation',
  'asset.ownership_acquired': 'Recorded who owns an equipment item',
  'asset.ownership_corrected': 'Corrected an equipment item\'s ownership history',
  'asset.ownership_disposed': 'Recorded an equipment item as disposed of',
  'asset.ownership_document_added': 'Attached a document to an equipment item\'s ownership history',
  'asset.ownership_transferred': 'Transferred ownership of an equipment item',
  'asset.custody_acknowledged': 'Recorded an equipment handoff as acknowledged',
  'asset.custody_checkout': 'Checked out an equipment item',
  'asset.custody_correction': 'Corrected where an equipment item is',
  'asset.custody_found': 'Recorded a missing equipment item as found',
  'asset.custody_from_repair': 'Received an equipment item back from repair',
  'asset.custody_missing': 'Marked an equipment item missing',
  'asset.custody_problem': 'Reported a problem with an equipment item',
  'asset.custody_return': 'Recorded an equipment item returned',
  'asset.custody_to_repair': 'Sent an equipment item for repair',
  'asset.maintenance_deferred': 'Deferred a maintenance task',
  'asset.maintenance_document_added': 'Attached a document to a maintenance record',
  'asset.maintenance_plan_changed': 'Changed an equipment item\'s maintenance plan',
  'asset.maintenance_task_archived': 'Archived a maintenance task',
  'asset.maintenance_task_saved': 'Saved a maintenance task',
  'asset.maintenance_template_added': 'Added a maintenance template',
  'asset.maintenance_template_archived': 'Archived a maintenance template',
  'asset.maintenance_template_changed': 'Changed a maintenance template',
  'asset.maintenance_work_corrected': 'Corrected a maintenance record',
  'asset.antenna_system_added': 'Added an antenna system',
  'asset.antenna_system_changed': 'Changed an antenna system',
  'asset.antenna_system_archived': 'Archived an antenna system',
  'asset.guide_linked': 'Linked a kit guide',
  'asset.guide_unlinked': 'Unlinked a kit guide',
  'asset.guide_reviewed': 'Reviewed a kit guide',
  'asset.guide_report_added': 'Reported a kit guide problem',
  'asset.guide_report_resolved': 'Resolved a kit guide problem',
  'asset.sweep_recorded': 'Recorded an antenna sweep',
  'asset.sweep_corrected': 'Corrected an antenna sweep',
  'asset.sweep_reviewed': 'Reviewed an antenna sweep',
  'asset.maintenance_work_recorded': 'Recorded maintenance work',
  'asset.custody_transfer': 'Transferred an equipment item',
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
  'library.adopted': 'Adopted a library item',
  'library.confirmation_recorded': 'Recorded that a member read a library item',
  'library.draft_discarded': "Discarded a library item's draft",
  'library.draft_saved': "Saved a library item's draft",
  'library.file_replaced': 'Replaced a library file',
  'library.item_added': 'Added a library item',
  'library.item_changed': 'Changed a library item',
  'library.item_removed': 'Removed a library item',
  'member.contact_cleared': "Removed a former member's contact details",
  'member.training_deleted': "Deleted a former member's training",
  'member.import_reversed': 'Undid an import on a record',
  'member.imported': 'Added a roster record by import',
  'member.self_exported': 'Downloaded their own record',
  'member.texts_on': 'Signed up for texts',
  'member.texts_off': 'Stopped getting texts',
  'member.updated': "Changed a member's details by import",
  'membership.account_deleted': "Unlinked a member's deleted account",
  'membership.appointment_approved': 'Approved an imported title',
  'membership.appointment_created': 'Added a title',
  'membership.appointment_declined': 'Declined an imported title',
  'membership.appointment_ended': 'Ended a title',
  'membership.background_check_changed': 'Changed a background check step',
  'membership.change_decided': 'Decided a change request',
  'membership.change_requested': 'Asked for a change',
  'membership.change_withdrawn': 'Withdrew a change request',
  'membership.claimed': 'Linked an account by invite',
  'membership.confirmed': 'Confirmed a record is still correct',
  'membership.handed_over': 'Handed over library items and open actions',
  'membership.follow_up_recorded': 'Recorded a follow-up',
  'membership.item_changed': 'Changed an issued item',
  'membership.item_issued': 'Recorded an issued item',
  'membership.item_removed': 'Removed an issued item',
  'membership.item_returned': 'Marked an issued item returned',
  'membership.created': 'Added a roster record',
  'membership.equipment_added': 'Added an equipment item',
  'membership.equipment_changed': 'Changed an equipment item',
  'membership.equipment_removed': 'Removed an equipment item',
  'membership.profile_updated': "Changed a member's details",
  'membership.review_reminded': 'Emailed a review reminder',
  'membership.update_asked': 'Asked a member to check their record',
  'membership.staff_note_updated': 'Changed a staff note',
  'membership.station_added': 'Added a station',
  'membership.station_removed': 'Removed a station',
  'membership.station_test_added': 'Recorded a station test',
  'membership.station_test_changed': 'Changed a station test',
  'membership.station_test_removed': 'Removed a station test',
  'membership.station_test_reviewed': 'Reviewed a station test',
  'membership.station_updated': 'Changed a station',
  'membership.training_added': 'Recorded a training course',
  'membership.training_certificate_added': 'Attached a certificate',
  'membership.training_certificate_removed': 'Removed a certificate',
  'membership.training_certificate_replaced': 'Replaced a certificate',
  'membership.training_changed': 'Changed a training record',
  'membership.training_checked': 'Checked a training record',
  'membership.training_level_changed': 'Changed a level sign-off',
  'membership.training_level_removed': 'Removed a level sign-off',
  'membership.training_level_signed': 'Signed off a level',
  'membership.training_removed': 'Removed a training record',
  'membership.unit_assigned': 'Added a member to a unit',
  'membership.unit_number_changed': 'Issued a unit number',
  'membership.unit_number_cleared': 'Cleared a unit number',
  'membership.unit_primary_changed': "Changed a member's primary unit",
  'membership.unit_removed': 'Removed a member from a unit',
  'membership.unlinked_by_merge': 'Unlinked an account merged into another',
  'membership.updated': "Changed a member's status or dates",
  'binder.changed': 'Changed what goes in the binder',
  'binder.made': 'Made a binder',
  'announcement.deleted': 'Deleted an announcement',
  'announcement.emailed': 'Emailed people an announcement',
  'announcement.sent': 'Sent an announcement',
  'callout.closed': 'Closed a deployment',
  'callout.emailed': 'Emailed people about a deployment',
  'callout.linked': "Changed a deployment's activity or net",
  'callout.list_printed': 'Printed a call list',
  'callout.opened': 'Opened a deployment',
  'callout.person_added': 'Added to a deployment',
  'callout.reopened': 'Reopened a deployment',
  'callout.request_recorded': 'Recorded the request for a deployment',
  'callout.revised': 'Changed a deployment',
  'callout.texted': 'Texted people about a deployment',
  'incident.after_action_saved': 'Saved an incident after-action report',
  'incident.after_action_entered': 'Recorded a report for another group',
  'incident.after_action_sent': 'Sent an after-action report to the section',
  'incident.after_action_removed': 'Removed a report recorded for another group',
  'incident.after_action_file_saved': 'Attached a file to an incident report',
  'incident.after_action_file_removed': 'Removed a file from an incident report',
  'incident.attached': 'Attached a record to an incident',
  'incident.changed': 'Changed an incident',
  'incident.closed': 'Closed an incident',
  'incident.detached': 'Took a record off an incident',
  'incident.nets_made': 'Made nets for an incident',
  'incident.opened': 'Opened an incident',
  'incident.periods_set': "Set an incident's operational periods",
  'incident.questions_changed': 'Changed the status board questions',
  'incident.reminders_set': "Set the reminders before an incident's nets",
  'incident.reopened': 'Reopened an incident',
  'incident.status_reported': "Recorded a county's status",
  'open_action.added': 'Added an open action',
  'open_action.changed': 'Changed an open action',
  'open_action.closed': 'Closed an open action',
  'radio_plan.adopted': 'Adopted a radio plan',
  'radio_plan.archived': 'Archived a radio plan',
  'radio_plan.draft_discarded': "Discarded a radio plan's draft",
  'radio_plan.draft_saved': "Saved a radio plan's draft",
  'radio_plan.restored': 'Restored a radio plan',
  'retention.applied': 'Removed records under the retention settings',
  'roster.exported': 'Exported the roster',
  'team.admin_requested': 'Asked for a new administrator',
  'team.admin_request_approved': 'Approved a new administrator',
  'team.admin_request_declined': 'Declined a new administrator',
  'team.admin_request_withdrawn': 'Withdrew a request for a new administrator',
  'roster.hours_exported': 'Downloaded the hours report',
  'hours.time_changed': 'Changed logged time',
  'hours.time_logged': 'Logged time',
  'hours.time_removed': 'Removed logged time',
  'report.cert_exported': 'Downloaded the annual CERT report',
  'report.monthly_changed': 'Changed the monthly report',
  'report.monthly_exported': 'Downloaded the monthly report',
  'report.monthly_reminded': 'Emailed the administrators about the monthly report',
  'report.monthly_reopened': 'Reopened a submitted monthly report',
  'report.monthly_submitted': 'Marked a monthly report as submitted',
  'section_meeting.county_entered': 'Recorded a county representative at a meeting',
  'section_meeting.county_removed': 'Removed a county representative entered for a meeting',
  'section_report.changed': 'Changed the section report',
  'section_report.county_entered': "Typed in a county's monthly report",
  'section_report.county_removed': "Removed a county's typed-in monthly report",
  'section_report.exported': 'Downloaded the section report',
  'section_report.reopened': 'Reopened a submitted section report',
  'section_report.submitted': 'Marked a section report as submitted',
  'team.archived': 'Archived the team',
  'team.deletion_scheduled': 'Set the team to be deleted',
  'team.asset_owner_added': 'Added an equipment owner',
  'team.asset_owner_archived': 'Archived an equipment owner',
  'team.asset_owner_changed': 'Changed an equipment owner',
  'team.asset_owner_restored': 'Restored an equipment owner',
  'team.asset_report_exported': 'Downloaded an equipment report',
  'team.county_added': 'Added a county',
  'team.county_changed': 'Changed a county',
  'team.county_removed': 'Removed a county',
  'team.county_sheet_changed': 'Changed the county sheet',
  'team.post_offices_changed': 'Changed the team contacts or post offices',
  'team.county_sheet_confirmed': 'Confirmed the county sheet',
  'team.coverage_result_added': 'Added a coverage result',
  'team.coverage_result_changed': 'Changed a coverage result',
  'team.coverage_result_removed': 'Removed a coverage result',
  'team.coverage_sites_matched': "Matched a net's sites to locations",
  'team.created': 'Started the team',
  'team.location_added': 'Added a location',
  'team.location_archived': 'Archived a location',
  'team.location_changed': 'Changed a location',
  'team.location_restored': 'Restored a location',
  'team.locations_imported': 'Imported a site list',
  'team.tag_board_opened': 'Started an activity',
  'team.tag_board_closed': 'Closed an activity',
  'team.tag_board_handover': 'Handed over an activity',
  'team.activity_request_recorded': 'Recorded the request for an activity',
  'team.activity_kind_changed': 'Changed the kind of an activity',
  'team.tag_roll_call_started': 'Started a roll call',
  'team.tag_roll_call_ended': 'Ended a roll call',
  'team.tag_roll_call_cancelled': 'Cancelled a roll call',
  'team.tag_overdue_digest': 'Emailed about overdue people',
  'team.tag_guest_added': 'Added a guest to an activity',
  'team.tag_board_exported': "Exported an activity's attendance",
  'team.tag_sign_in_sheet_printed': 'Made a sign-in sheet',
  'team.roster_template_added': 'Added a sign-in sheet layout',
  'team.roster_template_changed': 'Changed a sign-in sheet layout',
  'team.roster_template_removed': 'Removed a sign-in sheet layout',
  'team.member_tag_voided': 'Struck a tag',
  'team.meeting_logged': 'Added a past activity',
  'team.meeting_attendees_added': 'Added people to a past activity',
  'team.meeting_details_changed': "Changed an activity's purposes",
  'team.activity_notes_saved': "Changed an activity's notes",
  'team.after_action_saved': 'Changed an after-action report',
  'team.exercise_saved': 'Changed exercise details',
  'team.activity_file_added': 'Attached a file to an activity',
  'team.activity_file_removed': 'Removed a file from an activity',
  'team.activity_planned': 'Planned an activity',
  'team.planned_activity_changed': 'Changed a planned activity',
  'team.planned_activity_cancelled': 'Cancelled a planned activity',
  'team.planned_activity_restored': 'Put back a planned activity',
  'team.planned_activity_emailed': 'Emailed the team about a planned activity',
  'team.planned_activity_removed': 'Removed a planned activity that had passed',
  'team.meeting_everyone_out': 'Tagged everyone out of a meeting',
  'team.attendance_confirmed': 'Confirmed attendance at an activity',
  'team.tag_device_paired': 'Paired a sign-in tablet',
  'team.tag_device_renamed': 'Renamed a sign-in tablet',
  'team.tag_device_revoked': 'Revoked a sign-in tablet',
  'team.tag_device_meeting_chosen': 'Chose the meeting on the sign-in tablets',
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
  'team.view_changed': 'Changed a saved roster view',
  'team.view_deleted': 'Deleted a saved roster view',
  'team.view_saved': 'Saved a roster view',
  'training.course_added': 'Added a team course',
  'training.course_archived': 'Archived a team course',
  'training.course_changed': 'Changed a team course',
  'training.requirement_added': 'Added a course to the training list',
  'training.requirement_changed': 'Changed a course on the training list',
  'training.requirement_removed': 'Removed a course from the training list',
  'training.requirement_reordered': 'Reordered the training list',
  'training.start_chosen': 'Chose a training starting point',
  'training.task_book_tasks_added': "Added the Task Book's tasks to the training list",
};

// A Task Book level record's outcome (backend/app/teams/training.py LEVEL_OUTCOMES).
const TRAINING_LEVEL_OUTCOME_LABELS: Record<string, string> = {
  recommended: 'recommended as certified',
  needs_training: 'needs additional training',
};

// The starting points' names (backend/app/teams/training_catalog.py STARTING_POINTS).
export const TRAINING_START_LABELS: Record<string, string> = {
  ares_task_book: 'ARES Task Book (ARRL)',
  cert: 'CERT (FEMA)',
  nims: 'NIMS baseline',
  blank: 'Start blank',
};

export const GRANT_KIND_LABELS: Record<string, string> = {
  team_admin: 'team administrator',
  roster_manager: 'roster manager',
  library_editor: 'library editor',
  equipment_manager: 'equipment manager',
};

const PLANNED_EMAILS: Record<string, string> = {
  asked: "asked who's coming", reminder: 'reminder', moved: 'moved', place: 'new place', cancelled: 'cancelled', restored: 'back on',
};
const EXPORT_KIND_NAMES: Record<string, string> = { directory: 'directory', staff: 'full roster' };

// The record's own labels for its fields, so history reads like the form
// ("Cell phone", not "phone cell"). Same wording as the roster export.
const FIELD_LABELS: Record<string, string> = {
  first_name: 'first name', last_name: 'last name', gmrs_callsign: 'GMRS callsign',
  email: 'email', email_mode: 'email source', phone_cell: 'cell phone', phone_home: 'home phone',
  ok_to_text: 'okay to text', ok_to_call: 'okay to call', address: 'street address',
  share_with_team: 'sharing with the team', share_with_section: 'sharing with the section',
  license_class: 'license class', winlink_address: 'Winlink address', packet_address: 'packet address', ham_extensions: 'ham radio extensions', post_offices: 'post offices', other_memberships: 'other memberships', background_check: 'background check',
  background_check_on: 'background check approved date', background_check_sent_on: 'background check sent date',
  background_check_submitted_on: 'background check submitted date', background_check_agency_id: 'background check agency',
  stage: 'member status', joined_on: 'date joined', historical_on: 'date left',
  historical_disposition: 'why they left', unit_number: 'unit number', staff_note: 'staff note',
  // Library item fields.
  confirm_requested: 'read and understood',
  // Open action fields.
  due_on: 'due date', source: 'where it came from', holder: 'who has it', what: 'what needs doing', retest_on: 'retest date',
  retest_result: 'retest result',
  owner_membership_id: 'owner', deputy_membership_id: 'deputy', superseded_by_id: 'superseded by',
  reference_id: 'shared reference', effective_on: 'effective date', review_on: 'review date',
  sort_order: 'order', body: 'page text', url: 'web address',
  // Equipment fields.
  serial_number: 'serial number', asset_tag: 'asset tag', legal_owner: 'owner', parent_id: 'kit',
  held_since: 'holder since', held_note: 'holder note', backup_power: 'backup power', radio_position: 'radio spot', antenna_options: 'antenna', installed_radio: 'radio there now', radio_capabilities: 'what works by radio', shares_station: 'SHARES', usual_location: 'usually kept at', usual_location_id: 'usually kept at',
  // Location fields.
  location_type: 'type', is_supported: 'supported', coordinates: 'coordinates', details: 'extra columns',
  // Agency and agency contact fields.
  agreement_review_on: 'agreement review date', contact_role: 'primary or alternate', phone_alt: 'second phone',
  contact_order: 'order of contacts', may_activate: 'may activate the team', activation_by: 'who may activate the team',
  mission_scope: 'what the team may do', reporting_chain: 'who the team reports to', acceptors: 'who may accept a request',
  // Station fields.
  max_power_watts: 'power', power_sources: 'power sources', backup_hours: 'hours on backup power',
  // Team field settings.
  help: 'help text', exportable: 'export', contact_detail: 'contact detail',
};

// The background check settings, by their dotted keys. Written as pairs, not as object keys, because
// backend/tests/test_team_history_labels.py reads every quoted "word.word": line of this file as an action.
const SETTING_LABELS: Record<string, string> = Object.fromEntries([
  ['background_check.required', 'background check requirement'], ['background_check.agency_id', 'background check agency'],
  ['background_check.form_id', 'background check form'], ['background_check.renew_months', 'background check renewal'],
  ['tag_board.roster_template', 'sign-in sheet layout'],
]);

// A stored field or setting name, as words: "phone_cell" becomes "cell phone".
const words = (name: string) => FIELD_LABELS[name] ?? SETTING_LABELS[name] ?? name.replace(/[._]+/g, ' ');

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
    case 'binder.made':
      if (details.leader_copy) extra = "leader's copy";
      break;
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
    case 'team.view_saved':
    case 'team.view_deleted':
    case 'team.view_changed': {
      // The view's name only (and the old one on a rename); never the question it asks.
      const name = typeof details.name === 'string' ? details.name : '';
      extra = typeof details.was === 'string' ? `${details.was} to ${name}` : name;
      break;
    }
    case 'team.grant_given':
    case 'team.grant_revoked':
      extra = typeof details.kind === 'string' ? GRANT_KIND_LABELS[details.kind] ?? words(details.kind) : '';
      break;
    case 'library.adopted':
      extra = [typeof details.title === 'string' && details.title, typeof details.number === 'number' && `version ${details.number}`].filter(Boolean).join(', ');
      break;
    case 'membership.handed_over': {
      // Who to, then every item and action by name, so the row says what moved.
      const items = Array.isArray(details.library) ? details.library.map(asRecord) : [];
      const moved = [...items.map((item) => `${item.title}${item.role === 'deputy' ? ' (deputy)' : ''}`), ...names(details.actions)];
      // Support access is not sent the library items' names.
      return `Handed over ${plural(count(details.count), 'item', 'items')}${typeof details.to === 'string' ? ` to ${details.to}` : ''}${moved.length ? `: ${moved.join('; ')}` : ''}`;
    }
    case 'library.confirmation_recorded':
    case 'library.draft_discarded':
    case 'library.draft_saved':
    case 'hours.time_changed':
    case 'hours.time_logged':
    case 'hours.time_removed':
    case 'open_action.added':
    case 'open_action.closed':
    case 'library.item_added':
    case 'library.item_removed':
    case 'library.file_replaced':
    case 'asset.added':
    case 'asset.retired':
    case 'asset.restored':
      extra = typeof details.title === 'string' ? details.title : typeof details.name === 'string' ? details.name : '';
      break;
    case 'asset.guide_linked':
    case 'asset.guide_unlinked':
    case 'asset.guide_reviewed':
    case 'asset.guide_report_added':
    case 'asset.guide_report_resolved':
    case 'asset.antenna_system_added':
    case 'asset.antenna_system_changed':
    case 'asset.antenna_system_archived':
    case 'asset.sweep_recorded':
    case 'asset.sweep_corrected':
    case 'asset.sweep_reviewed':
      extra = [details.name, details.version && `version ${details.version}`, details.result].filter(Boolean).join(', ');
      break;
    case 'asset.ownership_acquired':
    case 'asset.ownership_transferred':
    case 'asset.ownership_disposed':
    case 'asset.ownership_corrected':
    case 'asset.ownership_document_added':
    case 'asset.donation_recorded':
    case 'asset.donation_changed':
    case 'asset.donation_acknowledged':
    case 'asset.donation_form_filed': {
      // The item and the owner it went to; never a price, a donor, an address or a note.
      const name = typeof details.name === 'string' ? details.name : '';
      const owner = typeof details.owner === 'string' ? details.owner : '';
      extra = [name, owner && `(${owner})`].filter(Boolean).join(' ');
      break;
    }
    case 'team.asset_owner_added':
    case 'team.asset_owner_archived':
    case 'team.asset_owner_restored':
      extra = typeof details.name === 'string' ? details.name : '';
      break;
    case 'team.asset_owner_changed': {
      // The owner's name and the fields changed, never the EIN, the address or the notes.
      const fields = names(details.fields).map(words).join(', ');
      extra = [typeof details.name === 'string' ? details.name : '', fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'report.cert_exported': {
      // The period and how many people were in it, never what was in a column.
      const ending = typeof details.ending === 'string' ? `12 months to ${details.ending}` : '';
      const rows = typeof details.rows === 'number' ? plural(details.rows, 'member', 'members') : '';
      extra = [ending, rows].filter(Boolean).join(', ');
      break;
    }
    case 'roster.hours_exported':
      extra = typeof details.period === 'string' ? details.period : '';
      break;
    case 'report.monthly_exported':
    case 'report.monthly_reopened':
    case 'report.monthly_submitted':
    case 'section_report.changed':
    case 'section_report.exported':
    case 'section_report.reopened':
    case 'section_report.submitted':
    case 'report.monthly_changed': {
      // The month, and the items changed, never the figures or text.
      const month = typeof details.month === 'string' ? details.month : '';
      const changed = names(details.changed).join('; ');
      extra = [month, changed && `(${changed})`].filter(Boolean).join(' ');
      break;
    }
    case 'section_meeting.county_entered':
    case 'section_meeting.county_removed':
      extra = typeof details.name === 'string' ? details.name : '';
      break;
    case 'section_report.county_entered':
    case 'section_report.county_removed':
      extra = [details.name, details.month].filter((part) => typeof part === 'string').join(', ');
      break;
    case 'team.asset_report_exported':
      extra = details.report === 'donations' ? 'donations' : 'equipment by owner';
      break;
    case 'asset.custody_acknowledged':
    case 'asset.custody_checkout':
    case 'asset.custody_correction':
    case 'asset.custody_found':
    case 'asset.custody_from_repair':
    case 'asset.custody_missing':
    case 'asset.custody_problem':
    case 'asset.custody_return':
    case 'asset.custody_to_repair':
    case 'asset.custody_transfer': {
      // The item and the member it went to or came from; never a note or a place.
      const name = typeof details.name === 'string' ? details.name : '';
      const holder = typeof details.holder === 'string' ? details.holder : '';
      extra = [name, holder && `(${holder})`].filter(Boolean).join(' ');
      break;
    }
    case 'library.item_changed':
    case 'open_action.changed':
    case 'asset.changed': {
      const title = typeof details.title === 'string' ? details.title : typeof details.name === 'string' ? details.name : '';
      const fields = names(details.fields).map(words).join(', ');
      extra = [title, fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'membership.station_test_added':
    case 'membership.station_test_changed':
    case 'membership.station_test_removed':
    case 'membership.station_test_reviewed': {
      // The station, the combination tested and the result; never the notes or the endpoint.
      const tested = asRecord(details.combination);
      const combination = typeof tested.band === 'string' && typeof tested.mode === 'string'
        ? combinationText({
          band: tested.band, mode: tested.mode,
          function: typeof tested.function === 'string' ? tested.function as never : null,
          path: typeof tested.path === 'string' ? tested.path as never : null,
        }) : '';
      const result = typeof details.result === 'string' ? testResultLabel(details.result).toLowerCase() : '';
      extra = [typeof details.station === 'string' ? details.station : '', combination, result].filter(Boolean).join(', ');
      break;
    }
    case 'announcement.deleted':
    case 'announcement.emailed':
    case 'announcement.sent':
      // Its subject and how many people. Never the message.
      extra = [typeof details.name === 'string' && details.name, details.exercise === true && 'exercise',
        typeof details.people === 'number' && plural(details.people, 'person', 'people')].filter(Boolean).join(', ');
      break;
    case 'callout.closed':
    case 'callout.emailed':
    case 'callout.linked':
    case 'callout.list_printed':
    case 'callout.opened':
    case 'callout.person_added':
    case 'callout.reopened':
    case 'callout.request_recorded':
    case 'callout.revised':
    case 'callout.texted':
      // Which callout and version, and whether it was an exercise. Never what it asked, an answer or a note.
      extra = [typeof details.name === 'string' && details.name, typeof details.number === 'number' && `version ${details.number}`,
        details.exercise === true && 'exercise', entry.action === 'callout.emailed' && (details.people === 1 ? '1 email' : `${details.people} emails`),
        entry.action === 'callout.texted' && (details.people === 1 ? '1 text' : `${details.people} texts`)].filter(Boolean).join(', ');
      break;
    case 'incident.after_action_saved':
    case 'incident.after_action_entered':
    case 'incident.after_action_sent':
    case 'incident.after_action_removed':
    case 'incident.after_action_file_saved':
    case 'incident.after_action_file_removed':
    case 'incident.attached':
    case 'incident.changed':
    case 'incident.closed':
    case 'incident.detached':
    case 'incident.nets_made':
    case 'incident.opened':
    case 'incident.periods_set':
    case 'incident.reminders_set':
    case 'incident.reopened':
    case 'incident.status_reported':
      // Never what a county said.
      extra = [details.name, details.county, details.record].filter((part) => typeof part === 'string').join(', ');
      if (typeof details.count === 'number') extra += `, ${details.count}`;
      break;
    case 'radio_plan.adopted':
    case 'radio_plan.archived':
    case 'radio_plan.draft_discarded':
    case 'radio_plan.draft_saved':
    case 'radio_plan.restored':
      // Which plan and version, never what it says.
      extra = [typeof details.name === 'string' && details.name, typeof details.number === 'number' && `version ${details.number}`].filter(Boolean).join(', ');
      break;
    case 'team.county_added':
    case 'team.county_changed':
    case 'team.county_removed':
      extra = String(details.name ?? '');
      break;
    case 'team.coverage_result_added':
    case 'team.coverage_result_changed':
    case 'team.coverage_result_removed':
    case 'team.coverage_sites_matched':
    case 'team.location_added':
    case 'team.location_archived':
    case 'team.location_restored':
      extra = typeof details.name === 'string' ? details.name : '';
      break;
    case 'team.location_changed': {
      // The location's name and the fields changed, never an address, a coordinate or a note.
      const fields = names(details.fields).map(words).join(', ');
      extra = [typeof details.name === 'string' ? details.name : '', fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'team.locations_imported': {
      // Counts only: the history never holds the names or anything about the rows.
      const count = (key: string) => (typeof details[key] === 'number' ? details[key] as number : 0);
      extra = [`${count('added')} added`, `${count('already_on_list')} already on the list`, count('repeated') > 0 && `${count('repeated')} repeated in the file`]
        .filter(Boolean).join(', ');
      break;
    }
    case 'agency.added':
    case 'agency.archived':
    case 'agency.restored':
      extra = typeof details.name === 'string' ? details.name : '';
      break;
    case 'agency.changed': {
      const fields = names(details.fields).map(words).join(', ');
      extra = [typeof details.name === 'string' ? details.name : '', fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'agency.contact_added':
    case 'agency.contact_changed':
    case 'agency.contact_removed': {
      // The contact's name and the agency's. Never a phone, email or note: the history never holds them.
      const who = [typeof details.name === 'string' ? details.name : '', typeof details.agency === 'string' ? `at ${details.agency}` : '']
        .filter(Boolean).join(' ');
      const fields = entry.action === 'agency.contact_changed' ? names(details.fields).map(words).join(', ') : '';
      extra = [who, fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'training.start_chosen':
      extra = typeof details.start === 'string' ? TRAINING_START_LABELS[details.start] ?? words(details.start) : '';
      break;
    case 'training.requirement_added':
    case 'training.requirement_changed':
    case 'training.requirement_removed':
    case 'training.course_added':
    case 'training.course_changed':
    case 'training.course_archived':
    case 'membership.training_added':
    case 'membership.training_changed':
    case 'membership.training_checked':
    case 'membership.training_removed':
    case 'membership.training_certificate_added':
    case 'membership.training_certificate_replaced':
    case 'membership.training_certificate_removed': {
      // The course and level only: a certificate number, file name or note is never in the history.
      const course = typeof details.course === 'string' ? details.course : '';
      const level = typeof details.level === 'string' ? `at ${details.level}` : '';
      extra = [course, level].filter(Boolean).join(' ');
      break;
    }
    case 'membership.training_level_signed':
    case 'membership.training_level_changed':
    case 'membership.training_level_removed': {
      // "Signed off Basic: recommended as certified" (the History tab adds " · <member>").
      // The level and outcome only: the comments are never in the history.
      if (typeof details.level !== 'string') break;
      const outcome = typeof details.outcome === 'string' ? TRAINING_LEVEL_OUTCOME_LABELS[details.outcome] ?? '' : '';
      const sentence = entry.action === 'membership.training_level_signed' ? `Signed off ${details.level}`
        : entry.action === 'membership.training_level_changed' ? `Changed the ${details.level} sign-off`
          : `Removed the ${details.level} sign-off`;
      return outcome ? `${sentence}: ${outcome}` : sentence;
    }
    case 'training.task_book_tasks_added':
      extra = typeof details.count === 'number' ? plural(details.count, 'task', 'tasks') : '';
      break;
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
    case 'membership.equipment_added':
    case 'membership.equipment_changed':
    case 'membership.equipment_removed': {
      // The make and model, and which fields changed; never the serial number, the note or the reason.
      const item = typeof details.make_model === 'string' ? details.make_model : '';
      const fields = names(details.fields).map(words).join(', ');
      extra = [item, fields && `(${fields})`].filter(Boolean).join(' ');
      break;
    }
    case 'membership.background_check_changed':
      // The step only, from the fixed list: never a date, an agency or anything about a result.
      extra = typeof details.step === 'string' ? BACKGROUND_STEP_LABELS[details.step as keyof typeof BACKGROUND_STEP_LABELS] ?? '' : '';
      break;
    case 'membership.confirmed':
      if (details.via === 'follow_up') return 'Confirmed a record after a follow-up';
      break;
    case 'member.contact_cleared':
      extra = details.how === 'retention' ? 'retention settings' : details.how === 'staff' ? 'by staff' : '';
      break;
    case 'member.training_deleted':
      // Counts only: what the records said is never in the history.
      extra = [
        count(details.records) > 0 && plural(count(details.records), 'record', 'records'),
        count(details.levels) > 0 && plural(count(details.levels), 'level sign-off', 'level sign-offs'),
        count(details.certificates) > 0 && plural(count(details.certificates), 'certificate', 'certificates'),
      ].filter(Boolean).join(', ');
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
    case 'team.tag_board_opened':
      // Not recorded before there were kinds.
      extra = typeof details.kind === 'string' ? kindLabel(details.kind as ActivityKind) : '';
      break;
    case 'team.activity_planned':
      extra = [details.name, kindLabel(details.kind as ActivityKind), details.repeat ? 'repeats' : '', details.on_section_calendar === true && 'shown on the section calendar'].filter(Boolean).join(', ');
      break;
    case 'team.exercise_saved':
      extra = String(details.name ?? '');
      break;
    case 'team.planned_activity_emailed':
      extra = [details.name, PLANNED_EMAILS[details.what as string], details.sent === 1 ? '1 email' : `${details.sent} emails`].filter(Boolean).join(', ');
      break;
    case 'team.planned_activity_changed':
    case 'team.planned_activity_cancelled':
    case 'team.planned_activity_restored':
    case 'team.planned_activity_removed':
      extra = [details.name, details.all === true && 'this date and later ones',
        typeof details.on_section_calendar === 'boolean' &&
          (details.on_section_calendar ? 'shown on the section calendar' : 'removed from the section calendar')].filter(Boolean).join(', ');
      break;
    case 'team.activity_kind_changed':
      extra = `${kindLabel(details.from as ActivityKind | null)} to ${kindLabel(details.to as ActivityKind)}`;
      break;
    case 'team.tag_roll_call_started':
      extra = plural(count(details.called), 'person called', 'people called');
      break;
    case 'team.tag_roll_call_ended':
      extra = `${count(details.unanswered)} not answered`;
      break;
    case 'team.tag_overdue_digest':
      extra = plural(count(details.overdue), 'person', 'people');
      break;
    case 'team.tag_board_exported':
      extra = [plural(count(details.rows), 'row', 'rows'),
        count(details.export_number) > 1 && `export ${count(details.export_number)}`].filter(Boolean).join(', ');
      break;
    case 'team.tag_sign_in_sheet_printed':
      extra = [details.blank === true ? 'blank' : 'filled in', plural(count(details.rows), 'person', 'people')].join(', ');
      break;
    case 'team.roster_template_added':
    case 'team.roster_template_changed':
    case 'team.roster_template_removed':
      extra = typeof details.title === 'string' ? details.title : '';
      break;
    case 'team.tag_device_paired':
    case 'team.tag_device_revoked':
      extra = typeof details.name === 'string' ? details.name : '';
      break;
    case 'team.tag_device_renamed':
      extra = `${details.was} to ${details.name}`;
      break;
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
        count(details.tag_whereabouts_cleared) > 0 && `places or tasks cleared from ${plural(count(details.tag_whereabouts_cleared), 'visit', 'visits')}`,
        count(details.tag_notes_cleared) > 0 && `${plural(count(details.tag_notes_cleared), 'activity note', 'activity notes')} cleared`,
        count(details.callout_notes_cleared) > 0 && `${plural(count(details.callout_notes_cleared), 'deployment note', 'deployment notes')} cleared`,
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

// ========== HISTORY LIST: FILTERS, GROUPS AND DATES ==========
// Pure helpers for components/teams/manage/HistoryTab.tsx.

export type HistoryFilter = 'all' | 'members' | 'training' | 'equipment' | 'library' | 'agencies' | 'callouts' | 'incidents' | 'actions' | 'radio' | 'locations' | 'settings' | 'imports';

export const HISTORY_FILTERS: { id: HistoryFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'members', label: 'Members' },
  { id: 'training', label: 'Training' },
  { id: 'equipment', label: 'Equipment' },
  { id: 'library', label: 'Library' },
  { id: 'agencies', label: 'Agencies' },
  { id: 'callouts', label: 'Deployments and announcements' },
  { id: 'incidents', label: 'Incidents' },
  { id: 'actions', label: 'Open actions' },
  { id: 'radio', label: 'Radio plans' },
  { id: 'locations', label: 'Locations' },
  { id: 'settings', label: 'Settings' },
  { id: 'imports', label: 'Imports' },
];

// Import work first: member.imported and friends are records an import touched, not hand edits.
const IMPORT_ACTIONS = new Set(['member.imported', 'member.import_reversed', 'member.updated']);

/**
 * The chip an action belongs to, from its prefix. 'other' (an action this list does not know) shows
 * under All only, so a new action is never hidden from the whole list.
 */
export function historyCategory(action: string): Exclude<HistoryFilter, 'all'> | 'other' {
  if (action.startsWith('import.') || IMPORT_ACTIONS.has(action)) return 'imports';
  if (action.startsWith('asset.') || action.startsWith('team.asset_')) return 'equipment';
  if (action.startsWith('library.') || action.startsWith('binder.')) return 'library';
  if (action.startsWith('agency.')) return 'agencies';
  if (action.startsWith('callout.') || action.startsWith('announcement.')) return 'callouts';
  if (action.startsWith('incident.')) return 'incidents';
  if (action.startsWith('open_action.')) return 'actions';
  if (action.startsWith('radio_plan.')) return 'radio';
  if (action.startsWith('team.location') || action.startsWith('team.coverage')) return 'locations';
  if (action.startsWith('training.') || action.startsWith('membership.training_')) return 'training';
  // A saved roster view is a roster tool, not a team setting.
  if (action.startsWith('team.view_') || action.startsWith('team.admin_request')) return 'members';
  if (/^(team|custom_field|retention|activity)\./.test(action)) return 'settings';
  // The monthly reports sit with the hours download (roster.hours_exported).
  if (/^(membership|member|application|invite|roster|report|section_report|section_meeting|hours)\./.test(action)) return 'members';
  return 'other';
}

export function matchesHistoryFilter(action: string, filter: HistoryFilter): boolean {
  return filter === 'all' || historyCategory(action) === filter;
}

type GroupableEntry = Pick<TeamHistoryEntry, 'id' | 'created_at' | 'action' | 'actor_label'>;

export interface HistoryGroup<T extends GroupableEntry = TeamHistoryEntry> {
  /** Stable across loading more: the newest entry's id. */
  key: number;
  entries: T[];
}

// The minute an entry was written in, in the server's own clock, so two entries compare the same
// whatever time zone is shown.
const minuteOf = (createdAt: string) => createdAt.slice(0, 16);

/**
 * Collapse neighbours with the same actor, action and minute into one group (a bulk add writes one
 * entry per item). Only adjacent entries join, so the newest-first order never changes.
 */
export function groupHistory<T extends GroupableEntry>(entries: T[]): HistoryGroup<T>[] {
  const groups: HistoryGroup<T>[] = [];
  for (const entry of entries) {
    const last = groups[groups.length - 1];
    const head = last?.entries[0];
    if (head && head.action === entry.action && head.actor_label === entry.actor_label
      && minuteOf(head.created_at) === minuteOf(entry.created_at)) {
      last.entries.push(entry);
    } else {
      groups.push({ key: entry.id, entries: [entry] });
    }
  }
  return groups;
}

// How a run of the same action reads, where "9 times" would be clumsy.
const GROUP_SENTENCES: Record<string, (n: number) => string> = {
  'team.coverage_result_added': (n) => `Added ${n} coverage results`,
  'team.location_added': (n) => `Added ${n} locations`,
  'team.location_changed': (n) => `Changed ${n} locations`,
  'asset.added': (n) => `Added ${n} equipment items`,
  'asset.changed': (n) => `Changed ${n} equipment items`,
  'asset.retired': (n) => `Retired ${n} equipment items`,
  'asset.restored': (n) => `Restored ${n} equipment items`,
  'library.item_added': (n) => `Added ${n} library items`,
  'library.item_changed': (n) => `Changed ${n} library items`,
  'library.item_removed': (n) => `Removed ${n} library items`,
  'membership.created': (n) => `Added ${n} roster records`,
  'member.imported': (n) => `Added ${n} roster records by import`,
  'member.updated': (n) => `Changed ${n} members' details by import`,
  'membership.profile_updated': (n) => `Changed ${n} members' details`,
  'membership.unit_assigned': (n) => `Added ${n} members to units`,
  'membership.unit_removed': (n) => `Removed ${n} members from units`,
  'membership.unit_number_changed': (n) => `Issued ${n} unit numbers`,
  'invite.sent': (n) => `Sent ${n} invites`,
  'membership.review_reminded': (n) => `Emailed ${n} review reminders`,
  'membership.update_asked': (n) => `Asked ${n} members to check their records`,
  'membership.confirmed': (n) => `Confirmed ${n} records are still correct`,
  'membership.background_check_changed': (n) => `Changed ${n} background check steps`,
  'membership.station_added': (n) => `Added ${n} stations`,
};

/** The one sentence for a group of two or more; a group of one reads as its entry does. */
export function describeHistoryGroup(group: HistoryGroup<TeamHistoryEntry>): string {
  const n = group.entries.length;
  if (n === 1) return describeTeamHistory(group.entries[0]);
  const sentence = GROUP_SENTENCES[group.entries[0].action];
  if (sentence) return sentence(n);
  return `${TEAM_HISTORY_LABELS[group.entries[0].action] ?? group.entries[0].action} (${n} times)`;
}

/**
 * "Dec 10, 5:20 AM" in the viewer's time zone (UTC when they prefer it), with the year only when it
 * is not this year's. No seconds: the list is for finding a change, not timing it.
 */
export function formatHistoryWhen(iso: string, preferUtc = false, now: Date = new Date()): string {
  const date = parseUtc(iso);
  const zone = preferUtc ? 'UTC' : undefined;
  const year = new Intl.DateTimeFormat('en-US', { year: 'numeric', timeZone: zone });
  const sameYear = year.format(date) === year.format(now);
  const text = new Intl.DateTimeFormat('en-US', {
    month: 'short', day: 'numeric', ...(sameYear ? {} : { year: 'numeric' }),
    hour: 'numeric', minute: '2-digit', timeZone: zone,
  }).format(date);
  return preferUtc ? `${text} UTC` : text;
}
