import { describe, expect, it } from 'vitest';
import {
  attentionRows, confirmedText, reviewText, rosterViewFromParam, rosterViews,
  applicationSectionChips, applicationSubmitIssues, buildApplicationAnswers, buildUnitTree, canEditMemberField, hasContactDetails, localDate, managementTabs, matchesRosterSearch, matchesRosterView, mayImportRoster, mayManageTeam, memberError, MEMBER_FIELD_GROUPS,
  needsMemberRequest, proposedChangeLabel, teamViewKey, retentionSettings, ROSTER_VIEWS, sameFieldValue, settingsForTab, sortTeams, splitAppointments, stageChoices, STALE_MEMBER_MESSAGE,
} from './teams';
import type { TeamAnswerSection, TeamMemberResponse, TeamUnitResponse } from '../services/api';

const teams = [
  { name: 'Zulu', region: null, member_count: 4 },
  { name: 'Bravo', region: 'West', member_count: 7 },
  { name: 'Alpha', region: 'West', member_count: 7 },
  { name: 'Charlie', region: 'East', member_count: 1 },
  { name: 'Delta', region: '', member_count: 2 },
];

describe('sortTeams', () => {
  it('sorts by name without changing the input', () => {
    expect(sortTeams(teams, 'name').map((team) => team.name)).toEqual(['Alpha', 'Bravo', 'Charlie', 'Delta', 'Zulu']);
    expect(teams[0].name).toBe('Zulu');
  });
  it('sorts by member count with names breaking ties', () => {
    expect(sortTeams(teams, 'size').map((team) => team.name)).toEqual(['Alpha', 'Bravo', 'Zulu', 'Delta', 'Charlie']);
  });
  it('sorts by region, then name, with missing regions last', () => {
    expect(sortTeams(teams, 'region').map((team) => team.name)).toEqual(['Charlie', 'Alpha', 'Bravo', 'Delta', 'Zulu']);
  });
});

const record = (extra: Partial<TeamMemberResponse>): TeamMemberResponse => ({
  id: 1, actions: { manage: false, request_change: false, confirm: false }, ...extra,
});

const conflict = (detail: string) => Object.assign(new Error('conflict'), { isAxiosError: true, response: { status: 409, data: { detail } } });

describe('matchesRosterView', () => {
  const sample = [
    { stage: 'active', deployment: 'willing', participation: ['field'] },
    { stage: 'active', deployment: 'unable', participation: ['home'] },
    { stage: 'reserve', deployment: 'conditional', participation: ['remote'] },
    { stage: 'trainee', deployment: 'unknown', participation: [] },
    { stage: 'interested', deployment: 'unknown', participation: [] },
    { stage: 'historical', deployment: 'unknown', participation: ['home'] },
  ];
  const ids = (view: Parameters<typeof matchesRosterView>[1]) => sample.map((m, i) => (matchesRosterView(m, view) ? i : -1)).filter((i) => i >= 0);

  it('matches each saved view from stage, deployment and participation', () => {
    expect(ids('all')).toEqual([0, 1, 2, 3, 4, 5]);
    expect(ids('deployable')).toEqual([0]);
    expect(ids('unable')).toEqual([1]);
    expect(ids('reserve')).toEqual([2]);
    expect(ids('home')).toEqual([1, 2]);
    expect(ids('trainee')).toEqual([3]);
    expect(ids('interested')).toEqual([4]);
    expect(ids('historical')).toEqual([5]);
    expect(ids('unclassified')).toEqual([2, 3, 4]);
  });
  it('treats missing fields as no match rather than throwing', () => {
    expect(matchesRosterView({}, 'home')).toBe(false);
    expect(matchesRosterView({}, 'deployable')).toBe(false);
    expect(ROSTER_VIEWS.map((view) => view.id)).toContain('unclassified');
  });
});

describe('matchesRosterSearch', () => {
  it('matches a name or callsign, ignoring case and spaces at the ends', () => {
    expect(matchesRosterSearch({ name: 'Pat Doe', callsign: 'W1ABC' }, ' w1a ')).toBe(true);
    expect(matchesRosterSearch({ name: 'Pat Doe', callsign: null }, 'doe')).toBe(true);
    expect(matchesRosterSearch({ name: 'Pat Doe', callsign: 'W1ABC' }, 'zzz')).toBe(false);
    expect(matchesRosterSearch({}, '')).toBe(true);
  });
});

describe('canEditMemberField', () => {
  it('needs the field in the response and its group in write_groups', () => {
    const member = record({ phone_cell: '1', skills: 'x', write_groups: ['contact'] });
    expect(canEditMemberField(member, 'phone_cell')).toBe(true);
    expect(canEditMemberField(member, 'skills')).toBe(false);
    expect(canEditMemberField(member, 'phone_home')).toBe(false);
  });
  it('lets a member change deployment and participation through their own grants', () => {
    const member = record({ deployment: 'willing', participation: [], write_groups: ['deployment', 'participation'] });
    expect(canEditMemberField(member, 'deployment')).toBe(true);
    expect(canEditMemberField(member, 'participation')).toBe(true);
    expect(canEditMemberField(record({ stage: 'active', write_groups: ['deployment'] }), 'stage')).toBe(false);
  });
  it('maps every profile field the form edits to a group', () => {
    expect(MEMBER_FIELD_GROUPS.staff_note).toBe('restricted');
    expect(MEMBER_FIELD_GROUPS.share_with_team).toBe('sharing');
  });
});

describe('needsMemberRequest', () => {
  it('asks for the member request only from staff on someone else', () => {
    expect(needsMemberRequest(record({ actions: { manage: true, request_change: false, confirm: true } }))).toBe(true);
    expect(needsMemberRequest(record({ actions: { manage: true, request_change: true, confirm: true } }))).toBe(false);
    expect(needsMemberRequest(record({ actions: { manage: false, request_change: true, confirm: true } }))).toBe(false);
  });
});

describe('sameFieldValue', () => {
  it('treats empty text, null and undefined as the same, and an unset switch as off', () => {
    expect(sameFieldValue(null, '')).toBe(true);
    expect(sameFieldValue(undefined, '')).toBe(true);
    expect(sameFieldValue('a', 'b')).toBe(false);
    expect(sameFieldValue(null, false)).toBe(true);
    expect(sameFieldValue(null, true)).toBe(false);
    expect(sameFieldValue(['home'], ['home'])).toBe(true);
    expect(sameFieldValue(['home'], ['home', 'field'])).toBe(false);
  });
});

describe('memberError', () => {
  it('shows the API message as given and reloads only for the stale-record message', () => {
    expect(memberError(conflict(STALE_MEMBER_MESSAGE), 'x')).toEqual({ message: STALE_MEMBER_MESSAGE, reload: true });
    expect(memberError(conflict('Unit 4 was issued before and is not reused.'), 'x'))
      .toEqual({ message: 'Unit 4 was issued before and is not reused.', reload: false });
  });
  it('maps any conflict to the stale message when asked', () => {
    expect(memberError(conflict('anything'), 'x', true)).toEqual({ message: STALE_MEMBER_MESSAGE, reload: true });
  });
  it('falls back when the API sent nothing', () => {
    expect(memberError(new Error('boom'), 'Could not save.')).toEqual({ message: 'Could not save.', reload: false });
  });
});

describe('proposedChangeLabel', () => {
  const change = (field: string, proposed: unknown) => ({ id: 1, membership_id: 1, field, proposed, note: null, status: 'pending', requested_at: '', decided_at: null });
  it('reads a stage, a title and a unit number whether sent bare or in an object', () => {
    expect(proposedChangeLabel(change('stage', { stage: 'active' }))).toBe('Active');
    expect(proposedChangeLabel(change('stage', 'reserve'))).toBe('Reserve');
    expect(proposedChangeLabel(change('title', { title: 'Assistant EC' }))).toBe('Assistant EC');
    expect(proposedChangeLabel(change('unit_number', 12))).toBe('12');
    expect(proposedChangeLabel(change('unit_number', null))).toBe('Issue next');
  });
  it('shows the disposition and date a historical stage request would write', () => {
    expect(proposedChangeLabel(change('stage', { stage: 'historical', historical_disposition: 'transferred', historical_on: '2026-11-30' })))
      .toBe('Former (Transferred, 2026-11-30)');
  });
});

describe('splitAppointments', () => {
  it('keeps titles that have ended as history and the rest as current', () => {
    const rows = [
      { id: 1, title: 'EC', unit_id: null, appointed_by: null, starts_on: '2020-01-01', ends_on: '2021-01-01' },
      { id: 2, title: 'AEC', unit_id: null, appointed_by: null, starts_on: null, ends_on: null },
      { id: 3, title: 'PIO', unit_id: null, appointed_by: null, starts_on: null, ends_on: '2030-01-01' },
    ];
    const { current, past } = splitAppointments(rows, '2026-12-08');
    expect(past.map((row) => row.id)).toEqual([1]);
    expect(current.map((row) => row.id)).toEqual([2, 3]);
    expect(splitAppointments(null, '2026-12-08')).toEqual({ current: [], past: [], pending: [] });
  });

  it('keeps a title waiting for review out of current and past', () => {
    const rows = [
      { id: 1, title: 'EC', unit_id: null, appointed_by: null, starts_on: null, ends_on: null, pending_since: '2026-12-08T12:00:00Z' },
      { id: 2, title: 'AEC', unit_id: null, appointed_by: null, starts_on: null, ends_on: null, pending_since: null },
    ];
    const { current, past, pending } = splitAppointments(rows, '2026-12-08');
    expect(pending.map((row) => row.id)).toEqual([1]);
    expect(current.map((row) => row.id)).toEqual([2]);
    expect(past).toEqual([]);
  });
});

describe('localDate', () => {
  it('formats the local calendar day with zero padding', () => {
    expect(localDate(new Date(2026, 0, 5))).toBe('2026-01-05');
  });
});

describe('application answers', () => {
  it('keeps answered values and drops values from skipped and private sections', () => {
    const sections: Record<string, TeamAnswerSection> = {
      contact: { state: 'answered', values: { phone: '555-0100', ok_to_text: false } },
      participation: { state: 'answered', values: { participation: ['home', 'field'] } },
      training: { state: 'skipped', values: { training: 'want_training' } },
      stations: { state: 'private', values: { equipment: 'home' } },
    };
    expect(buildApplicationAnswers(sections)).toEqual({
      contact: sections.contact,
      participation: sections.participation,
      training: { state: 'skipped', values: {} },
      stations: { state: 'private', values: {} },
    });
    expect(sections.stations.values).toEqual({ equipment: 'home' });
  });

  it('keeps draft sections absent until they are filled or explicitly skipped', () => {
    expect(buildApplicationAnswers({ about: { state: 'answered' } })).toEqual({
      about: { state: 'answered', values: {} },
    });
  });
});

describe('application submit checks', () => {
  const about: TeamAnswerSection = { state: 'answered', values: { last_name: 'Doe', interests: 'Logging' } };

  it('matches the API validation messages and order', () => {
    expect(applicationSubmitIssues({ about: { state: 'answered', values: { first_name: '  ', interests: '  ' } } }, '', false)).toEqual([
      { section: 'about', message: 'Enter a name.' },
      { section: 'contact', message: 'Enter a way to reach you.' },
      { section: 'about', message: 'Enter your interests.' },
      { section: 'contact', message: 'Accept the data use statement.' },
    ]);
  });

  it.each([{ email: 'pat@example.org' }, { phone: '555-0100' }])('accepts either a supplied email or phone', (values) => {
    expect(applicationSubmitIssues({ about, contact: { state: 'answered', values } }, '', true)).toEqual([]);
  });

  it('uses the account email for contact when the contact section is private', () => {
    const answers = { about, contact: { state: 'private', values: { phone: '555-0100' } } } as const;
    expect(applicationSubmitIssues(answers, 'pat@example.org', true)).toEqual([]);
    expect(applicationSubmitIssues(answers, '', true)).toEqual([{ section: 'contact', message: 'Enter a way to reach you.' }]);
  });

  it('ignores values in an about section that was skipped', () => {
    const answers = { about: { ...about, state: 'skipped' } } as const;
    expect(applicationSubmitIssues(answers, 'pat@example.org', true).map(({ message }) => message))
      .toEqual(['Enter a name.', 'Enter your interests.']);
  });
});

describe('application section chips', () => {
  it('shows each section in form order and distinguishes answered, skipped, private and absent', () => {
    expect(applicationSectionChips({ stations: 'private', contact: 'skipped', about: 'answered' })).toEqual([
      { id: 'about', label: 'About you: Answered', state: 'answered' },
      { id: 'contact', label: 'Contact: Skipped', state: 'skipped' },
      { id: 'participation', label: 'Participation: Unanswered', state: undefined },
      { id: 'training', label: 'Training: Unanswered', state: undefined },
      { id: 'stations', label: 'Stations and equipment: Prefer not to say', state: 'private' },
    ]);
  });
});


describe('buildUnitTree', () => {
  const unit = (id: number, name: string, parent_id: number | null, level: number, fields: Partial<TeamUnitResponse> = {}): TeamUnitResponse =>
    ({ id, name, parent_id, level, version: 1, sort_order: 0, created_at: '2026-12-08', archived_at: null, ...fields });

  it('keeps branches together in sort order, then sorts siblings by name and id', () => {
    const units = [
      unit(1, 'First by name', null, 0),
      unit(6, 'Twin', 2, 1),
      unit(4, 'Local', 3, 2),
      unit(3, 'Alpha', 2, 1),
      unit(5, 'Twin', 2, 1),
      unit(2, 'First by order', null, 0, { sort_order: -1 }),
    ];
    const { active } = buildUnitTree(units);
    expect(active.map(({ unit, indent }) => [unit.id, indent])).toEqual([
      [2, 0], [3, 1], [4, 2], [5, 1], [6, 1], [1, 0],
    ]);
    expect(units.map(({ id }) => id)).toEqual([1, 6, 4, 3, 5, 2]);
  });

  it('lists archived units apart, without tree indentation', () => {
    const archive = { archived_at: '2026-12-08' };
    const { active, archived } = buildUnitTree([
      unit(2, 'District B', 1, 1, archive),
      unit(3, 'District A', 1, 1, archive),
      unit(1, 'Section', null, 0),
    ]);
    expect(active.map(({ unit }) => unit.id)).toEqual([1]);
    expect(archived.map(({ unit, indent }) => [unit.id, indent])).toEqual([[3, 0], [2, 0]]);
    expect(buildUnitTree([])).toEqual({ active: [], archived: [] });
  });
});

describe('settingsForTab', () => {
  it('keeps sharing settings on Section and all other settings on Settings, in API order', () => {
    const settings = [
      { key: 'section_share.leadership', may_change: true },
      { key: 'unit_level_names', may_change: true },
      { key: 'section_share.member_list', may_change: false },
      { key: 'tag_board.en_route', may_change: true },
    ];
    expect(settingsForTab(settings, 'settings')).toEqual([settings[1], settings[3]]);
    expect(settingsForTab(settings, 'section')).toEqual([settings[0], settings[2]]);
  });

  it('leaves the training choice to Manage > Training', () => {
    const settings = [{ key: 'training.start', may_change: false }, { key: 'training.task_book_edition', may_change: false },
      { key: 'unit_level_names', may_change: true }];
    expect(settingsForTab(settings, 'settings')).toEqual([settings[2]]);
  });

  it('leaves out settings nothing reads yet', () => {
    const hidden = ['doctrine_profile', 'unit_number_label',
      'section_share.deputy_named', 'section_share.net_participation'].map((key) => ({ key }));
    const shown = [{ key: 'unit_number_start' }, { key: 'section_share.leadership' }, { key: 'section_share.monthly_report' },
      { key: 'section_share.meeting_attendance' }, { key: 'section_share.capabilities' }, { key: 'section_share.exercises' }];
    expect(settingsForTab([...hidden, ...shown], 'settings')).toEqual([shown[0]]);
    expect(settingsForTab([...hidden, ...shown], 'section')).toEqual(shown.slice(1));
  });

  it('gives the retention settings their own group, on neither tab', () => {
    const settings = [
      { key: 'retention.closed_application_days' },
      { key: 'unit_level_names' },
      { key: 'retention.former_contact_days' },
    ];
    expect(settingsForTab(settings, 'settings')).toEqual([settings[1]]);
    expect(settingsForTab(settings, 'section')).toEqual([]);
    expect(retentionSettings(settings)).toEqual([settings[0], settings[2]]);
  });
});

describe('hasContactDetails', () => {
  it('is true for any contact detail, including an answered OK to text or call', () => {
    expect(hasContactDetails({})).toBe(false);
    expect(hasContactDetails({ email: null, phone_cell: '', address: null, ok_to_text: null })).toBe(false);
    for (const field of ['email', 'phone_cell', 'phone_home', 'address', 'town', 'county'] as const) {
      expect(hasContactDetails({ [field]: 'x' })).toBe(true);
    }
    expect(hasContactDetails({ ok_to_call: false })).toBe(true);
    // An invite's address counts even when the profile holds nothing; a cleared invite's does not.
    const invite = { id: 1, email: 'pat@example.test', sent_at: '', expires_at: '', status: 'open' as const };
    expect(hasContactDetails({ invite })).toBe(true);
    expect(hasContactDetails({ invite: { ...invite, email: '', status: 'revoked' as const } })).toBe(false);
  });

  it('counts a team field marked as a contact detail only while it holds a value', () => {
    const value = {
      field_id: 1, key: 'pager', label: 'Pager', kind: 'text' as const, value: '207-555-0102', display: '207-555-0102',
      archived: false, contact_detail: true, editable: true,
    };
    expect(hasContactDetails({ custom_fields: [value] })).toBe(true);
    expect(hasContactDetails({ custom_fields: [{ ...value, value: null, display: null }] })).toBe(false);
    expect(hasContactDetails({ custom_fields: [{ ...value, contact_detail: false }] })).toBe(false);
  });
});

describe('management tabs and entry point', () => {
  it.each([
    ['edit_team', 'team'],
    ['manage_units', 'units'],
    ['manage_grants', 'permissions'],
    ['see_history', 'history'],
    ['link_section', 'section'],
    ['answer_section_link', 'section'],
    ['manage_training', 'training'],
    ['manage_tag_devices', 'tablets'],
  ] as const)('shows Manage and %s alone in its corresponding tab', (action, tab) => {
    expect(managementTabs({ [action]: true }).map(({ id }) => id)).toEqual([tab]);
    expect(mayManageTeam({ [action]: true })).toBe(true);
  });

  it('keeps the display order and renders Section once when both actions are true', () => {
    expect(managementTabs({
      answer_section_link: true, manage_units: true, edit_team: true,
      change_settings: true, link_section: true, manage_grants: true,
      see_history: true,
    }).map(({ id }) => id)).toEqual(['team', 'units', 'permissions', 'settings', 'history', 'fields', 'section']);
  });

  it('gives a team administrator Settings and More fields together', () => {
    expect(managementTabs({ change_settings: true }).map(({ id }) => id)).toEqual(['settings', 'fields']);
  });

  it('hides Manage when all management actions are missing or false', () => {
    expect(managementTabs({})).toEqual([]);
    expect(mayManageTeam({
      edit_team: false, manage_units: false, manage_grants: false,
      change_settings: false, link_section: false, answer_section_link: false, see_history: false,
    })).toBe(false);
  });
});

describe('teamViewKey', () => {
  it('changes with the team, the record, the account and admin mode', () => {
    const base = { teamId: '3', memberId: '7', userId: 5, adminMode: false };
    const key = teamViewKey(base);
    expect(teamViewKey({ ...base })).toBe(key);
    for (const change of [{ teamId: '4' }, { memberId: '8' }, { userId: 6 }, { userId: null }, { adminMode: true }]) {
      expect(teamViewKey({ ...base, ...change })).not.toBe(key);
    }
    expect(teamViewKey({ teamId: '3', userId: 5, adminMode: false })).not.toBe(key);
  });
});

describe('mayImportRoster', () => {
  it('lets whole-team roster staff import on a team that is not archived', () => {
    expect(mayImportRoster({ manages_whole_team: true }, { archived: false })).toBe(true);
  });
  it('refuses an archived team, a roster manager over units, and a viewer the API sent no scope to', () => {
    expect(mayImportRoster({ manages_whole_team: true }, { archived: true })).toBe(false);
    expect(mayImportRoster({ manages_whole_team: false }, { archived: false })).toBe(false);
    expect(mayImportRoster({ manages_whole_team: null }, { archived: false })).toBe(false);
    expect(mayImportRoster({}, { archived: false })).toBe(false);
  });
});

// ========== RECORD REVIEW AND NEEDS ATTENTION ==========
describe('record review helpers', () => {
  it('names who confirmed a record, or says it never was', () => {
    expect(confirmedText({ last_confirmed_at: null })).toBe('Never confirmed');
    expect(confirmedText({ last_confirmed_at: '2026-03-02T01:00:00Z', last_confirmed_by_self: true })).toBe('Confirmed Mar 2, 2026 by the member');
    expect(confirmedText({ last_confirmed_at: '2026-03-02T01:00:00Z', last_confirmed_by_self: false, last_confirmed_by: 'KC1ABC' }))
      .toBe('Confirmed Mar 2, 2026 by KC1ABC');
    // The confirming account was deleted: the date stays, no name is invented.
    expect(confirmedText({ last_confirmed_at: '2026-03-02T01:00:00Z', last_confirmed_by_self: false })).toBe('Confirmed Mar 2, 2026');
  });

  it('says nothing about review when the team set no period', () => {
    expect(reviewText({})).toBe('');
    expect(reviewText({ review_status: 'overdue', review_due_on: '2026-01-31' })).toBe('Review overdue since Jan 31, 2026');
    expect(reviewText({ review_status: 'due', review_due_on: '2026-01-31' })).toBe('Review due Jan 31, 2026');
    expect(reviewText({ review_status: null, review_due_on: '2026-06-30' })).toBe('Next review Jun 30, 2026');
  });

  it('offers the review filters only with a review period, and reads them from the address', () => {
    expect(rosterViews(null).map((v) => v.id)).not.toContain('review_overdue');
    expect(rosterViews(365).map((v) => v.id)).toEqual(expect.arrayContaining(['review_overdue', 'review_due']));
    expect(rosterViewFromParam('review_overdue', 365)).toBe('review_overdue');
    expect(rosterViewFromParam('review_overdue', null)).toBe('all');
    expect(rosterViewFromParam('nonsense', 365)).toBe('all');
    expect(matchesRosterView({ stage: 'active', review_status: 'overdue' }, 'review_overdue')).toBe(true);
    expect(matchesRosterView({ stage: 'active', review_status: 'due' }, 'review_overdue')).toBe(false);
    expect(matchesRosterView({ stage: 'active', review_status: 'due' }, 'review_due')).toBe(true);
  });

  it('shows the background check settings, now that something reads them', () => {
    const keys = ['background_check.required', 'background_check.agency_id', 'background_check.form_id', 'background_check.renew_months'];
    expect(settingsForTab(keys.map((key) => ({ key })), 'settings').map((s) => s.key)).toEqual(keys);
  });

  it('offers Background check needed only when the roster carries the flag, and filters on it', () => {
    expect(rosterViews(null).map((v) => v.id)).not.toContain('background');
    expect(rosterViews(null, false, true).map((v) => v.id)).toContain('background');
    expect(rosterViewFromParam('background', null, false, true)).toBe('background');
    expect(rosterViewFromParam('background', null)).toBe('all');
    expect(matchesRosterView({ stage: 'active', background_check_needed: 'sent' }, 'background')).toBe(true);
    expect(matchesRosterView({ stage: 'active', background_check_needed: 'renewal' }, 'background')).toBe(true);
    expect(matchesRosterView({ stage: 'active', background_check_needed: null }, 'background')).toBe(false);
    expect(matchesRosterView({ stage: 'active' }, 'background')).toBe(false);
  });

  it('offers Training needed only when the roster carries training counts', () => {
    expect(rosterViews(null).map((v) => v.id)).not.toContain('training');
    expect(rosterViews(null, true).map((v) => v.id)).toContain('training');
    expect(rosterViewFromParam('training', null, true)).toBe('training');
    expect(rosterViewFromParam('training', null)).toBe('all');
    expect(matchesRosterView({ stage: 'active', training_missing: 2 }, 'training')).toBe(true);
    expect(matchesRosterView({ stage: 'active', training_missing: 0, training_due_soon: 1 }, 'training')).toBe(true);
    expect(matchesRosterView({ stage: 'active', training_missing: 0, training_due_soon: 0 }, 'training')).toBe(false);
  });

  it('words the equipment custody rows, never with the library wording', () => {
    const rows = attentionRows(7, [
      { kind: 'equipment_acknowledge', item_id: 4, title: 'Go-kit 2', on: '2026-12-01' },
      { kind: 'own_equipment_overdue', item_id: 4, title: 'Go-kit 2', status: 'overdue', on: '2026-12-05', item_kind: 'due' },
      { kind: 'own_equipment_overdue', item_id: 5, title: 'Loaner', status: 'overdue', on: '2026-12-06', item_kind: 'review' },
      { kind: 'equipment_overdue', count: 2, on: '2026-12-05' },
      { kind: 'equipment_to_recover', count: 1 },
    ]);
    expect(rows.map((r) => [r.text, r.to, r.overdue])).toEqual([
      ['Go-kit 2: acknowledge you have it', '/teams/7/equipment/4', false],
      ['Go-kit 2: was due back Dec 5, 2026', '/teams/7/equipment/4', true],
      ['Loaner: your loan was due for review Dec 6, 2026', '/teams/7/equipment/5', true],
      ['2 equipment items past the due or review date', '/teams/7/equipment?filter=overdue', true],
      ['1 equipment item to recover from people who left the team', '/teams/7/equipment?filter=to_recover', false],
    ]);
    expect(rows.every((r) => !r.text.includes('review due') && !r.text.includes('library'))).toBe(true);
  });

  it('words the Form 8282 and grant inventory rows for equipment staff', () => {
    const rows = attentionRows(7, [
      { kind: 'form_8282', item_id: 4, title: 'Donated radio', status: 'due', on: '2027-01-10' },
      { kind: 'form_8282', item_id: 5, title: 'Old antenna', status: 'overdue', on: '2026-12-01' },
      { kind: 'grant_inventory', count: 2, on: '2026-11-01' },
      { kind: 'grant_inventory', count: 1 },
    ]);
    expect(rows.map((r) => [r.text, r.to, r.overdue])).toEqual([
      ['Donated radio: Form 8282 due by Jan 10, 2027', '/teams/7/equipment/4', false],
      ['Old antenna: Form 8282 was due Dec 1, 2026', '/teams/7/equipment/5', true],
      ['2 grant-funded items to count: not inventoried in the last two years', '/teams/7/equipment?filter=inventory_due', false],
      ['1 grant-funded item to count: not inventoried in the last two years', '/teams/7/equipment?filter=inventory_due', false],
    ]);
  });

  it('words each Needs attention row and links it to where it is fixed, keeping the API order', () => {
    const rows = attentionRows(7, [
      { kind: 'own_review', status: 'overdue', on: '2026-01-01', membership_id: 3 },
      { kind: 'reviews', overdue: 2, due_soon: 1, count: 3, on: '2026-01-01' },
      { kind: 'applications', count: 1, on: '2026-02-01' },
      { kind: 'change_requests', count: 2 },
      { kind: 'claims', count: 1 },
      { kind: 'reviews', overdue: 0, due_soon: 4, count: 4 },
      { kind: 'library_review', status: 'due', on: '2026-03-04', item_id: 9, item_kind: 'page', title: 'Shelter plan' },
      { kind: 'library_review', status: 'overdue', on: '2026-01-04', item_id: 10, item_kind: 'file', title: 'MOU' },
      { kind: 'training', count: 3, missing: 2, due_soon: 1, on: '2026-02-01' },
      { kind: 'training', count: 1, missing: 0, due_soon: 1 },
      { kind: 'own_background_check', step: 'not_started', agency: 'Cumberland County EMA', membership_id: 3, item_id: 9, item_kind: 'file', title: 'Form' },
      { kind: 'own_background_check', step: 'submitted', agency: 'Cumberland County EMA', membership_id: 3 },
      { kind: 'background_checks', count: 5, steps: { not_started: 3, submitted: 2 } },
    ]);
    expect(rows.map((r) => [r.text, r.to, r.overdue])).toEqual([
      ['Your team record is overdue for review', '/teams/7/members/3', true],
      ['2 records overdue for review, 1 record due soon', '/teams/7/roster?view=review_overdue', true],
      ['1 application waiting for a decision', '/teams/7/roster?tab=applications', false],
      ['2 change requests waiting for review', '/teams/7/roster', false],
      ['1 account to confirm', '/teams/7/roster', false],
      ['4 records due soon', '/teams/7/roster?view=review_due', false],
      ['Shelter plan: review due Mar 4, 2026', '/teams/7/library/9', false],
      ['MOU: review overdue since Jan 4, 2026', '/teams/7/library', true],
      ['2 members missing required training, 1 member with a renewal due soon', '/teams/7/roster?view=training', false],
      ['1 member with a renewal due soon', '/teams/7/roster?view=training', false],
      ['Background check: download the form, sign it and send it to Cumberland County EMA', '/teams/7/members/3?tab=contact', false],
      ['Waiting for Cumberland County EMA to approve your background check', '/teams/7/members/3?tab=contact', false],
      ['Background checks: 3 not started, 2 waiting on the agency', '/teams/7/roster?view=background', false],
    ]);
    expect(rows.filter((r) => r.quiet).map((r) => r.text)).toEqual(['Waiting for Cumberland County EMA to approve your background check']);
    expect(new Set(rows.map((r) => r.key)).size).toBe(rows.length);
  });
});

describe('settings sections', () => {
  const setting = (key: string, value: unknown, def: unknown) => ({ key, value, default: def });
  const all = [
    setting('unit_level_names', ['A', 'B', 'C'], ['A', 'B', 'C']), setting('tag_board.tablet_search', false, true),
    setting('unit_number_start', null, null), setting('needs_attention_days', 30, 30), setting('review_period_days', 365, null),
    setting('review_reminders', false, false), setting('retention.closed_application_days', 365, 365),
    setting('retention.draft_application_days', null, 90), setting('mystery', 1, 1),
    setting('background_check.required', true, false), setting('background_check.renew_months', 36, null),
  ];

  it('groups board controls and keeps the cleanup period with retention', async () => {
    const { settingChips } = await import('./teams');
    const rows = [setting('tag_board.who_may_open', 'staff', 'members'), setting('tag_board.en_route', false, true),
      setting('tag_board.check_minutes', 20, 60),
      setting('retention.tag_whereabouts_days', 120, 90)];
    expect(settingChips('board', rows)).toEqual(['Staff only', 'En route off', 'Overdue after 20 min']);
    expect(settingChips('board', [setting('tag_board.check_minutes', 0, 60)])).toEqual(['Check interval off']);
    expect(settingChips('records', rows)).toEqual(['Places, tasks and notes']);
  });

  it('opens a section only when a setting in it differs from its default', async () => {
    const { settingSectionStartsOpen } = await import('./teams');
    expect(settingSectionStartsOpen('units', all)).toBe(false);
    expect(settingSectionStartsOpen('members', all)).toBe(false);
    expect(settingSectionStartsOpen('board', all)).toBe(true);
    expect(settingSectionStartsOpen('reviews', all)).toBe(true);
    expect(settingSectionStartsOpen('records', all)).toBe(true);
    expect(settingSectionStartsOpen('records', all.filter((s) => s.key !== 'retention.draft_application_days'))).toBe(false);
    expect(settingSectionStartsOpen('background', all)).toBe(true);
    expect(settingSectionStartsOpen('background', all.filter((s) => !s.key.startsWith('background_check')))).toBe(false);
  });

  it('puts retention keys in Keeping records, and leaves an unlisted key ungrouped', async () => {
    const { settingsInSection, ungroupedSettings, settingChips } = await import('./teams');
    expect(settingsInSection('records', all).map((s) => s.key)).toEqual(['retention.closed_application_days', 'retention.draft_application_days']);
    expect(settingsInSection('reviews', all).map((s) => s.key)).toEqual(['needs_attention_days', 'review_period_days', 'review_reminders']);
    expect(ungroupedSettings(all).map((s) => s.key)).toEqual(['mystery']);
    expect(settingChips('reviews', all)).toEqual(['Review every 365 days']);
    expect(settingChips('board', all)).toEqual(['Tablet name search off']);
    expect(settingChips('background', all)).toEqual(['Background check needed', 'Renew every 36 months']);
  });
});

describe('stageChoices', () => {
  const choices = (stage: TeamMemberResponse['stage'], stage_needs_admin?: boolean) =>
    Object.keys(stageChoices({ stage, actions: { stage_needs_admin } as TeamMemberResponse['actions'] }));

  it('offers every stage unless the person has permissions the viewer cannot manage', () => {
    expect(choices('active')).toEqual(['interested', 'trainee', 'active', 'reserve', 'historical', 'external']);
  });
  it('offers only the stages that leave the permissions as they are', () => {
    expect(choices('reserve', true)).toEqual(['trainee', 'active', 'reserve']);
    expect(choices('historical', true)).toEqual(['interested', 'historical', 'external']);
  });
});
