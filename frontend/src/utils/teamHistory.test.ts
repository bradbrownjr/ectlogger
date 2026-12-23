import { describe, expect, it } from 'vitest';
import {
  describeHistoryGroup, describeTeamHistory, formatHistoryWhen, groupHistory, historyCategory, matchesHistoryFilter, TEAM_HISTORY_LABELS,
} from './teamHistory';

const entry = (action: string, details: unknown = null) => ({ action, details });

describe('describeTeamHistory', () => {
  it('says what was handed over, and only how many when the names are not sent', () => {
    const details = { count: 2, to: 'N1ABC', library: [{ title: 'Net plan', role: 'deputy' }], actions: [] };
    expect(describeTeamHistory(entry('membership.handed_over', details))).toBe('Handed over 2 items to N1ABC: Net plan (deputy)');
    expect(describeTeamHistory(entry('membership.handed_over', { count: 2, to: 'N1ABC' }))).toBe('Handed over 2 items to N1ABC');
  });

  it('names a station test by station, combination and result, never its notes', () => {
    expect(describeTeamHistory(entry('membership.station_test_added', {
      station_id: 3, station: 'Go kit', test_id: 9, result: 'partial', notes: 'secret',
      combination: { band: '2m', mode: 'VARA', function: 'winlink_client', path: 'rf_peer' },
    }))).toBe('Recorded a station test: Go kit, 2m · VARA · Winlink client · RF peer-to-peer, partly worked');
  });

  it('names the course of a certificate change and counts deleted training, never a file name', () => {
    expect(describeTeamHistory(entry('membership.training_certificate_added', { course: 'IS-100 Introduction to ICS', course_key: 'is-100' })))
      .toBe('Attached a certificate: IS-100 Introduction to ICS');
    expect(describeTeamHistory(entry('membership.training_certificate_replaced', { course: 'IS-700' })))
      .toBe('Replaced a certificate: IS-700');
    expect(describeTeamHistory(entry('membership.training_certificate_removed', { file_name: 'secret.pdf' })))
      .toBe('Removed a certificate');
    expect(describeTeamHistory(entry('member.training_deleted', { records: 3, levels: 1, certificates: 2 })))
      .toBe("Deleted a former member's training: 3 records, 1 level sign-off, 2 certificates");
  });

  it('uses the label alone when the details add nothing', () => {
    expect(describeTeamHistory(entry('invite.sent', { invite_id: 4, email: 'pat@example.test' }))).toBe('Sent an invite');
    expect(describeTeamHistory(entry('team.created'))).toBe('Started the team');
  });

  it('names the level and outcome of a Task Book sign-off, never its comments', () => {
    expect(describeTeamHistory(entry('membership.training_level_signed', { level: 'Basic', outcome: 'recommended' })))
      .toBe('Signed off Basic: recommended as certified');
    expect(describeTeamHistory(entry('membership.training_level_changed', { level: 'Intermediate', outcome: 'needs_training' })))
      .toBe('Changed the Intermediate sign-off: needs additional training');
    expect(describeTeamHistory(entry('membership.training_level_removed', { level: 'Advanced', outcome: 'recommended' })))
      .toBe('Removed the Advanced sign-off: recommended as certified');
    expect(describeTeamHistory(entry('membership.training_level_signed', { comments: 'secret' }))).toBe('Signed off a level');
    expect(describeTeamHistory(entry('training.task_book_tasks_added', { count: 31 })))
      .toBe("Added the Task Book's tasks to the training list: 31 tasks");
  });

  it('falls back to the raw key for an action it has no sentence for', () => {
    expect(describeTeamHistory(entry('membership.invented', { a: 1 }))).toBe('membership.invented');
  });

  it('names the net or schedule in a link decision', () => {
    expect(describeTeamHistory(entry('activity.linked', { kind: 'schedule', name: 'Weekly', id: 6 })))
      .toBe('Linked a net or schedule: schedule Weekly');
    expect(describeTeamHistory(entry('activity.unlinked', { kind: 'net', name: 'Exercise', id: 7 })))
      .toBe('Unlinked a net or schedule: net Exercise');
  });

  it('names an export by kind and row count', () => {
    expect(describeTeamHistory(entry('roster.exported', { kind: 'staff', rows: 12, fields: ['name'] })))
      .toBe('Exported the roster: full roster, 12 rows');
    expect(describeTeamHistory(entry('roster.exported', { kind: 'directory', rows: 1 })))
      .toBe('Exported the roster: directory, 1 row');
    expect(describeTeamHistory(entry('roster.exported', {}))).toBe('Exported the roster');
  });

  it('names the fields a change touched, never their values', () => {
    expect(describeTeamHistory(entry('membership.profile_updated', { fields: ['phone_cell', 'address'] })))
      .toBe("Changed a member's details: cell phone, street address");
    expect(describeTeamHistory(entry('membership.updated', { fields: ['stage'] })))
      .toBe("Changed a member's status or dates: member status");
    expect(describeTeamHistory(entry('team.setting_changed', { changes: { 'retention.former_contact_days': [730, 200] } })))
      .toBe('Changed a setting: retention former contact days');
    expect(describeTeamHistory(entry('team.updated', { changes: { name: ['Old', 'New'] } })))
      .toBe('Changed the team details: name');
    expect(describeTeamHistory(entry('membership.staff_note_updated', { fields: ['staff_note'] })))
      .toBe('Changed a staff note');
  });

  it('adds the grant kind, the decision and the requested field', () => {
    expect(describeTeamHistory(entry('team.grant_given', { kind: 'roster_manager', unit_id: null })))
      .toBe('Gave a permission: roster manager');
    expect(describeTeamHistory(entry('team.grant_revoked', { kind: 'team_admin' }))).toBe('Took back a permission: team administrator');
    expect(describeTeamHistory(entry('invite.claim_decided', { decision: 'declined' }))).toBe('Decided an account link: declined');
    expect(describeTeamHistory(entry('membership.change_decided', { status: 'approved' }))).toBe('Decided a change request: approved');
    expect(describeTeamHistory(entry('membership.change_requested', { field: 'unit_number' }))).toBe('Asked for a change: unit number');
    expect(describeTeamHistory(entry('membership.claimed', { how: 'reviewed' }))).toBe('Linked an account after review');
    expect(describeTeamHistory(entry('membership.claimed', { how: 'invite' }))).toBe('Linked an account by invite');
  });

  it('says when an imported title waits for review, and when it is approved or declined', () => {
    expect(describeTeamHistory(entry('membership.appointment_created', { appointment_id: 1, title: 'EC', pending: true })))
      .toBe('Added a title by import, pending review');
    expect(describeTeamHistory(entry('membership.appointment_created', { appointment_id: 1, title: 'EC' }))).toBe('Added a title');
    expect(describeTeamHistory(entry('membership.appointment_approved', { appointment_id: 1 }))).toBe('Approved an imported title');
    expect(describeTeamHistory(entry('membership.appointment_declined', { appointment_id: 1 }))).toBe('Declined an imported title');
  });

  it('says how contact details were removed', () => {
    expect(describeTeamHistory(entry('member.contact_cleared', { how: 'retention' })))
      .toBe("Removed a former member's contact details: retention settings");
    expect(describeTeamHistory(entry('member.contact_cleared', { how: 'staff' })))
      .toBe("Removed a former member's contact details: by staff");
  });

  it('gives roll call and overdue counts without names', () => {
    expect(describeTeamHistory(entry('team.tag_roll_call_started', { board_id: 4, called: 1 }))).toBe('Started a roll call: 1 person called');
    expect(describeTeamHistory(entry('team.tag_roll_call_ended', { board_id: 4, unanswered: 2 }))).toBe('Ended a roll call: 2 not answered');
    expect(describeTeamHistory(entry('team.tag_roll_call_cancelled', { board_id: 4 }))).toBe('Cancelled a roll call');
    expect(describeTeamHistory(entry('team.tag_overdue_digest', { board_id: 4, overdue: 3 }))).toBe('Emailed about overdue people: 3 people');
    expect(describeTeamHistory(entry('team.tag_board_exported', { board_id: 4, export_number: 1, rows: 1 }))).toBe("Exported an activity's attendance: 1 row");
    expect(describeTeamHistory(entry('team.tag_board_exported', { board_id: 4, export_number: 2, rows: 3 }))).toBe("Exported an activity's attendance: 3 rows, export 2");
    expect(describeTeamHistory(entry('team.tag_sign_in_sheet_printed', { board_id: null, rows: 0, blank: true }))).toBe('Made a sign-in sheet: blank, 0 people');
  });

  it('reports only what a retention run removed', () => {
    expect(describeTeamHistory(entry('retention.applied', { tag_whereabouts_cleared: 1, tag_notes_cleared: 3 })))
      .toBe('Removed records under the retention settings: places or tasks cleared from 1 visit, 3 activity notes cleared');
    expect(describeTeamHistory(entry('retention.applied', { callout_notes_cleared: 1 })))
      .toBe('Removed records under the retention settings: 1 deployment note cleared');
    expect(describeTeamHistory(entry('retention.applied', { applications_deleted: 2, drafts_deleted: 1, contacts_cleared: 3 })))
      .toBe('Removed records under the retention settings: 2 closed applications deleted, 1 draft deleted, contact details removed for 3 former members');
    expect(describeTeamHistory(entry('retention.applied', { applications_deleted: 0, drafts_deleted: 0, contacts_cleared: 1 })))
      .toBe('Removed records under the retention settings: contact details removed for 1 former member');
  });

  it('tolerates details of the wrong shape', () => {
    expect(describeTeamHistory(entry('roster.exported', 'text'))).toBe('Exported the roster');
    expect(describeTeamHistory(entry('membership.updated', { fields: 'stage' }))).toBe("Changed a member's status or dates");
    expect(describeTeamHistory(entry('retention.applied', { applications_deleted: 'many' }))).toBe('Removed records under the retention settings');
  });
});

describe('TEAM_HISTORY_LABELS', () => {
  it('has one plain sentence per action, with no em dashes or trailing stops', () => {
    for (const [action, label] of Object.entries(TEAM_HISTORY_LABELS)) {
      expect(action).toMatch(/^[a-z_]+\.[a-z_]+$/);
      expect(label).not.toMatch(/[—–]|\.$/);
    }
  });
});

describe('record review history', () => {
  it('names a follow-up by its method and outcome, never its note', () => {
    expect(describeTeamHistory({ action: 'membership.follow_up_recorded', details: { method: 'in_person', outcome: 'no_answer', note: 'secret' } }))
      .toBe('Recorded a follow-up: in person, no answer');
    expect(describeTeamHistory({ action: 'membership.confirmed', details: { via: 'follow_up' } })).toBe('Confirmed a record after a follow-up');
    expect(describeTeamHistory({ action: 'membership.confirmed', details: null })).toBe('Confirmed a record is still correct');
    expect(describeTeamHistory({ action: 'membership.review_reminded', details: { due_on: '2026-01-01' } })).toBe('Emailed a review reminder');
  });
});

describe('history list helpers', () => {
  const row = (id: number, action: string, at: string, actor = 'W1AW') => ({ id, action, created_at: at, actor_label: actor, member: null, details: null });

  it('maps actions to a filter chip, and leaves an unknown one to All', () => {
    expect(historyCategory('asset.added')).toBe('equipment');
    expect(historyCategory('library.item_changed')).toBe('library');
    expect(historyCategory('team.setting_changed')).toBe('settings');
    expect(historyCategory('import.committed')).toBe('imports');
    expect(historyCategory('member.imported')).toBe('imports');
    expect(historyCategory('membership.created')).toBe('members');
    expect(historyCategory('training.start_chosen')).toBe('training');
    expect(historyCategory('membership.training_checked')).toBe('training');
    expect(historyCategory('application.approved')).toBe('members');
    expect(historyCategory('something.new')).toBe('other');
    expect(matchesHistoryFilter('something.new', 'all')).toBe(true);
    expect(matchesHistoryFilter('something.new', 'members')).toBe(false);
  });

  it('puts every known action under a chip', () => {
    const others = Object.keys(TEAM_HISTORY_LABELS).filter((action) => historyCategory(action) === 'other');
    expect(others).toEqual([]);
  });

  it('folds neighbours with the same actor, action and minute, and nothing else', () => {
    const entries = [
      row(9, 'asset.added', '2026-12-10T05:20:50'), row(8, 'asset.added', '2026-12-10T05:20:10'),
      row(7, 'asset.added', '2026-12-10T05:19:59'), row(6, 'asset.added', '2026-12-10T05:19:20', 'K1ABC'),
      row(5, 'library.item_added', '2026-12-10T05:19:10', 'K1ABC'), row(4, 'asset.added', '2026-12-10T05:19:05', 'K1ABC'),
    ];
    const groups = groupHistory(entries);
    expect(groups.map((g) => g.entries.map((e) => e.id))).toEqual([[9, 8], [7], [6], [5], [4]]);
    expect(groups[0].key).toBe(9);
  });

  it('words a folded group with a count', () => {
    const entries = Array.from({ length: 9 }, (_, i) => row(i + 1, 'asset.added', '2026-12-10T05:20:00'));
    expect(describeHistoryGroup(groupHistory(entries)[0] as never)).toBe('Added 9 equipment items');
    const two = [row(2, 'team.updated', '2026-12-10T05:20:00'), row(1, 'team.updated', '2026-12-10T05:20:30')];
    expect(describeHistoryGroup(groupHistory(two)[0] as never)).toBe('Changed the team details (2 times)');
    expect(describeHistoryGroup(groupHistory([entries[0]])[0] as never)).toBe('Added an equipment item');
  });

  it('formats the date to the minute, with the year only when it is not this year', () => {
    const now = new Date('2026-12-10T12:00:00Z');
    expect(formatHistoryWhen('2026-12-10T05:20:11', true, now)).toBe('Dec 10, 5:20 AM UTC');
    expect(formatHistoryWhen('2025-03-02T17:05:00+00:00', true, now)).toBe('Mar 2, 2025, 5:05 PM UTC');
  });
});
