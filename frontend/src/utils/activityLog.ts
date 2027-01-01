// ========== ACTIVITY LOG WORDING ==========
// How Admin > Activity names each action the server logs (backend
// app/audit.py). backend/tests/test_activity_log_labels.py fails when the
// server writes an action this list doesn't name, so a new event can't ship
// showing its raw code.

export interface ActivityEvent {
  id: number;
  created_at: string;
  action: string;
  actor_user_id: number | null;
  actor_label: string | null;
  ip: string | null;
  user_agent: string | null;
  location: string | null;
  target_type: string | null;
  target_id: number | null;
  target_label: string | null;
  subject_user_id: number | null;
  net_id: number | null;
  template_id: number | null;
  details: Record<string, any> | null;
}

/** The filter groups, in the order the filter menu lists them. */
export const ACTION_GROUPS: { prefix: string; label: string }[] = [
  { prefix: 'alert.', label: 'Security alerts' },
  { prefix: 'auth.', label: 'Sign-ins' },
  { prefix: 'user.', label: 'Accounts' },
  { prefix: 'section_calendar_feed.', label: 'Section calendar feeds' },
  { prefix: 'calendar_feed.', label: 'Calendar feeds' },
  { prefix: 'net.', label: 'Nets' },
  { prefix: 'schedule.', label: 'Schedules' },
  { prefix: 'check_in.', label: 'Check-ins' },
  { prefix: 'chat.', label: 'Chat' },
  { prefix: 'off_net_log.', label: 'Off-net log' },
  { prefix: 'admin.', label: 'Site settings' },
  { prefix: 'frequency.', label: 'Frequencies' },
  { prefix: 'training.', label: 'Training' },
  { prefix: 'team.', label: 'Teams' },
  { prefix: 'library.', label: 'Shared library' },
  { prefix: 'contact.', label: 'Contacts' },
  { prefix: 'email.', label: 'Email delivery' },
  { prefix: 'backup.', label: 'Backups' },
];

export const ACTION_LABELS: Record<string, string> = {
  'alert.failed_sign_ins': 'Failed sign-in alert sent',
  'alert.muted_often': 'Muted-by-others alert sent',
  'alert.callsign_taken': 'Callsign-taken alert sent',

  'email.blocked': 'Email address blocked after a refusal',
  'email.unblocked': 'Email address unblocked',
  'email.blocking_paused': 'Email blocking paused: too many refusals',

  'auth.signed_in': 'Signed in',
  'auth.password_failed': 'Wrong password',
  'auth.mfa_failed': 'Wrong two-factor code',
  'auth.banned_sign_in_refused': 'Banned account tried to sign in',
  'auth.provider_failed': 'Provider sign-in failed',
  'auth.provider_linked': 'Linked a sign-in option',
  'auth.provider_unlinked': 'Unlinked a sign-in option',
  'admin_mode.opened': 'Switched to admin',
  'admin_mode.locked': 'Locked admin',

  'user.created': 'Account created',
  'user.created_by_admin': 'Account created by an admin',
  'user.profile_changed': 'Profile changed',
  'user.avatar_changed': 'Profile picture changed',
  'user.avatar_removed': 'Profile picture removed',
  'user.email_change_requested': 'Asked to change email',
  'user.email_changed': 'Email changed',
  'user.backup_email_requested': 'Backup email confirmation sent',
  'user.backup_email_added': 'Backup email added',
  'user.backup_email_removed': 'Backup email removed',
  'user.backup_email_made_primary': 'Backup email made primary',
  'user.merged': 'Accounts merged',
  'user.password_set': 'Password set',
  'user.password_changed': 'Password changed',
  'user.mfa_enabled': 'Two-factor turned on',
  'user.mfa_replaced': 'Two-factor device replaced',
  'user.mfa_disabled': 'Two-factor turned off',
  'user.admin_edited': 'Account edited by an admin',
  'user.role_changed': 'Site role changed',
  'user.banned': 'Banned',
  'user.unbanned': 'Unbanned',
  'user.password_reset_by_admin': 'Password reset by an admin',
  'user.mfa_reset_by_admin': 'Two-factor reset by an admin',
  'user.early_access_granted': 'Early schedule and team access granted',
  'user.early_access_revoked': 'Early schedule and team access revoked',
  'user.callsign_claim_reverted': 'Callsign takeover reverted',
  'user.deleted': 'Account deleted',

  'section_calendar_feed.created': 'Section calendar feed turned on',
  'section_calendar_feed.regenerated': 'Section calendar link replaced',
  'section_calendar_feed.revoked': 'Section calendar feed turned off',
  'calendar_feed.created': 'Calendar feed turned on',
  'calendar_feed.regenerated': 'Calendar feed link replaced',
  'calendar_feed.revoked': 'Calendar feed turned off',

  'net.closed': 'Net closed',
  'net.log_sent': 'Net log sent',
  'net.reopened': 'Net reopened',
  'net.close_undone': 'Net close undone',
  'net.check_out_times_fixed': 'Check-out times fixed',
  'net.log_resent': 'Net log sent again',
  'net.distribution_list_changed': 'Distribution list changed',
  'net.auto_closed': 'Net closed automatically',
  'net.cancelled': 'Net cancelled',
  'net.restored': 'Net restored',
  'net.archived': 'Net archived',
  'net.auto_archived': 'Net archived automatically',
  'net.unarchived': 'Net unarchived',
  'net.deleted': 'Net deleted',
  'net.role_assigned': 'Net role given',
  'net.role_removed': 'Net role removed',
  'net.ncs_claimed': 'Claimed NCS',

  'schedule.deleted': 'Schedule deleted',
  'schedule.merged': 'Schedules merged into this one',
  'schedule.merged_away': 'Schedule merged into another',
  'schedule.manager_changed': 'Schedule handed to a new manager',
  'schedule.distribution_list_changed': 'Distribution list changed',
  'schedule.staff_added': 'Staff added',
  'schedule.staff_removed': 'Staff removed',
  'schedule.staff_changed': 'Staff changed',
  'schedule.rotation_added': 'Added to NCS rotation',
  'schedule.rotation_removed': 'Removed from NCS rotation',
  'schedule.rotation_cleared': 'NCS rotation cleared',
  'schedule.rotation_start_changed': 'Changed when the new NCS rotation starts',
  'schedule.rotation_skip_mode_changed': 'Changed what a skipped date does to the NCS rotation',
  'schedule.skip_date_added': 'Skip date added',
  'schedule.skip_date_changed': 'Skip date changed',
  'schedule.skip_date_removed': 'Skip date removed',
  'schedule.skip_dates_copied': 'Skip dates copied from another schedule',

  'check_in.deleted': 'Check-in deleted',
  'check_in.corrected': 'Sent log corrected',
  'net.station_blocked': 'Station removed and blocked from the net',
  'net.station_unblocked': 'Station unblocked',
  'net.activity_entry_deleted': 'ICS-214 line deleted',
  'chat.message_deleted': "Someone else's chat message deleted",
  'chat.station_muted': 'Station muted for everyone',
  'chat.station_unmuted': 'Station unmuted for everyone',
  'chat.muted_by_peer': 'Muted by another station',
  'chat.unmuted_by_peer': 'Unmuted by another station',
  'off_net_log.deleted': 'Off-net log entry deleted',

  'admin.settings_changed': 'Site settings changed',
  'admin.logo_changed': 'Site logo changed',
  'admin.logo_removed': 'Site logo removed',
  'admin.field_created': 'Check-in field added',
  'admin.field_changed': 'Check-in field changed',
  'admin.field_archived': 'Check-in field archived',
  'admin.emailed_all_users': 'Emailed all users',
  'admin.sign_in_provider_added': 'Sign-in option added',
  'admin.sign_in_provider_changed': 'Sign-in option changed',
  'admin.sign_in_provider_removed': 'Sign-in option removed',
  'admin.texting_changed': 'Texting settings changed',
  'admin.team_texting_changed': 'Texting changed for a team',
  'admin.support_changed': 'Support page changed',
  'frequency.deleted': 'Frequency deleted',
  'frequency.merged': 'Frequencies merged',
  'contact.deleted': 'Contact deleted',

  'team.membership_stage_changed': 'Team member status changed',
  'team.application_approved': 'Team application approved',
  'team.created': 'Team created',
  'team.archived': 'Team archived',
  'team.deletion_scheduled': 'Team set to be deleted',
  'team.deleted': 'Team deleted',
  'team.restored': 'Team restored',
  'team.grant_given': 'Team permission granted',
  'team.admin_requested': 'New team administrator requested',
  'team.admin_request_approved': 'New team administrator approved',
  'team.admin_request_declined': 'New team administrator declined',
  'team.admin_request_withdrawn': 'New team administrator request withdrawn',
  'team.grant_revoked': 'Team permission revoked',
  'team.section_linked': 'Team section link requested or accepted',
  'team.section_unlinked': 'Team section link declined or ended',
  'team.report_changed': 'Team monthly report changed',
  'team.report_submitted': 'Team monthly report marked submitted',
  'team.report_reopened': 'Team monthly report reopened',
  'team.section_report_submitted': 'Section report marked submitted',
  'team.section_report_reopened': 'Section report reopened',
  'team.support_read': 'Team records viewed in admin mode',
  'library.reference_added': 'Shared library reference added',
  'library.reference_changed': 'Shared library reference changed',
  'library.reference_retired': 'Shared library reference retired',
  'training.session_created': 'Training session posted',
  'training.session_changed': 'Training session changed',
  'training.session_deleted': 'Training session removed',

  'backup.downloaded': 'Backup downloaded',
  'backup.key_changed': 'Backup key changed',
  'backup.key_file_downloaded': 'Backup key file downloaded',
  'backup.settings_changed': 'Backup settings changed',
  'backup.target_added': 'Backup destination added',
  'backup.target_changed': 'Backup destination changed',
  'backup.target_removed': 'Backup destination removed',
  'backup.target_key_regenerated': 'Backup destination key replaced',
  'backup.target_host_key_trusted': 'Backup server key trusted',
};

export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action;
}

function show(value: unknown): string {
  if (value === null || value === undefined || value === '') return '(empty)';
  // A list of objects, such as an account merge's {label, count} moves,
  // read "Chat messages: 1" rather than "[object Object]".
  if (Array.isArray(value)) {
    if (!value.length) return '(empty)';
    return value.map((item) => {
      if (item && typeof item === 'object' && 'label' in item && 'count' in item) {
        return `${(item as { label: unknown }).label}: ${(item as { count: unknown }).count}`;
      }
      return item !== null && typeof item === 'object' ? JSON.stringify(item) : String(item);
    }).join(', ');
  }
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

/** "Field: old → new" lines for an event's recorded changes. */
export function describeChanges(details: ActivityEvent['details']): string[] {
  const changes = details?.changes;
  if (!changes || typeof changes !== 'object') return [];
  return Object.entries(changes as Record<string, [unknown, unknown]>).map(
    ([field, [before, after]]) => `${field.replace(/_/g, ' ')}: ${show(before)} → ${show(after)}`,
  );
}

/** The event's other details, one "key: value" line each. */
export function describeDetails(details: ActivityEvent['details']): string[] {
  if (!details) return [];
  return Object.entries(details)
    .filter(([key]) => key !== 'changes')
    .map(([key, value]) => `${key.replace(/_/g, ' ')}: ${show(value)}`);
}
