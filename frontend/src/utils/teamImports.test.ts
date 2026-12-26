import { describe, expect, it } from 'vitest';
import {
  columnSamples, commitSummary, dependencyMessage, importKindLabel, importPreviewValue, importRowName, decodeMeaning, encodeMeaning, groupTargets, importCountsSentence, importError, importFileProblem, importHasSource,
  importReversalSentence, importStatusLabel, initialMeaningChoices, keyColumnOf, matchReason, mappingBody, meaningValueMaps, outcomeColor,
  outcomeFilters, outcomeLabel, previewItemStatus, previewValueText, reconciledLabel, rowChoices, rowDisplayName, sameMapping,
  sensitiveKindFor, setColumnTarget, setKeyColumn, setMeaning, stageMeaning, stageParts, unitChoices, unmappedValueRows, usedTargets,
  valueKey, valueNeedDefault,
} from './teamImports';
import { STALE_MEMBER_MESSAGE } from './teams';
import type { TeamImportMapping, TeamImportTarget, TeamImportValueNeed, TeamUnitResponse } from '../services/api';

const failure = (status: number, detail?: string) => Object.assign(new Error('failed'), { isAxiosError: true, response: { status, data: detail ? { detail } : {} } });

describe('importError', () => {
  it('turns a stale import into the one Reload sentence', () => {
    expect(importError(failure(409, 'Someone else changed this import. Reload to see their change.'), 'x'))
      .toEqual({ message: STALE_MEMBER_MESSAGE, reload: true });
  });
  it('shows any other server message as sent', () => {
    expect(importError(failure(409, 'This import was already committed.'), 'x')).toEqual({ message: 'This import was already committed.', reload: false });
    expect(importError(failure(422, 'Save the file as CSV UTF-8 and try again.'), 'x').message).toBe('Save the file as CSV UTF-8 and try again.');
    expect(importError(failure(413, 'The file is larger than 2 MB. Split it into smaller files.'), 'x').message)
      .toBe('The file is larger than 2 MB. Split it into smaller files.');
  });
  it('names the size limit when a 413 arrives with no text', () => {
    expect(importError(failure(413), 'Could not upload').message).toBe('The file is larger than 2 MB. Split it into smaller files.');
  });
  it('falls back for an error with no detail', () => {
    expect(importError(failure(500), 'Could not finish that.')).toEqual({ message: 'Could not finish that.', reload: false });
  });
});

describe('importFileProblem', () => {
  it('refuses a file over 2 MB or an empty one before uploading', () => {
    expect(importFileProblem({ name: 'a.csv', size: 2 * 1024 * 1024 + 1 })).toMatch(/larger than 2 MB/);
    expect(importFileProblem({ name: 'a.csv', size: 0 })).toBe('The file is empty.');
    expect(importFileProblem({ name: 'a.csv', size: 2 * 1024 * 1024 })).toBeNull();
  });
});

describe('importCountsSentence', () => {
  it('writes a finished import in plain words and leaves zeros out', () => {
    expect(importCountsSentence({ rows: 49, created: 12, updated: 30, unchanged: 4, skipped: 2, review: 1 }))
      .toBe('12 added, 30 updated, 4 unchanged, 2 skipped, 1 needs review');
  });
  it('reads a draft by its own names and adds the rest', () => {
    expect(importCountsSentence({ rows: 9, create: 3, update: 2, skip: 1, review: 2, error: 1 }))
      .toBe('3 to add, 2 to update, 1 to skip, 2 need review, 1 error');
    expect(importCountsSentence({ rows: 4, unmapped: 4 })).toBe('4 not mapped yet');
  });
  it('names conflicts and handles an empty import', () => {
    expect(importCountsSentence({ rows: 3, created: 2, conflict: 1 })).toBe('2 added, 1 changed since review');
    expect(importCountsSentence({ rows: 0 })).toBe('No rows');
  });
});

describe('reversal and reconciliation labels', () => {
  it('reads the reversal counts', () => {
    expect(importReversalSentence({ rows: 42, created: 42, reversal: { reversed: 40, kept: 2 } })).toBe('Reversed 40, kept 2');
    expect(importReversalSentence({ rows: 1, created: 1 })).toBeNull();
  });
  it('says whether the totals add up, for a finished import only', () => {
    expect(reconciledLabel({ status: 'committed', reconciled: true })).toBe('Reconciled');
    expect(reconciledLabel({ status: 'reversed', reconciled: false })).toBe("Totals don't add up");
    expect(reconciledLabel({ status: 'draft', reconciled: true })).toBeNull();
  });
});

describe('status and outcome labels', () => {
  it('labels the three statuses', () => {
    expect(['draft', 'committed', 'reversed'].map(importStatusLabel)).toEqual(['Draft', 'Imported', 'Reversed']);
  });
  it('labels every outcome a draft or a finished import has', () => {
    expect(['create', 'update', 'unchanged', 'review', 'skip', 'error', 'created', 'updated', 'skipped', 'conflict', 'reversed', 'kept'].map(outcomeLabel))
      .toEqual(['Add', 'Update', 'Unchanged', 'Needs review', 'Skip', 'Error', 'Added', 'Updated', 'Skipped', 'Not imported', 'Reversed', 'Kept']);
    expect(outcomeLabel('mystery')).toBe('mystery');
  });
  it('colours errors red and reviews amber', () => {
    expect(outcomeColor('error')).toBe('error');
    expect(outcomeColor('review')).toBe('warning');
    expect(outcomeColor('create')).toBe('success');
    expect(outcomeColor('unchanged')).toBe('default');
  });
});

describe('outcomeFilters', () => {
  it('always lists the six outcomes of a draft, in order', () => {
    const filters = outcomeFilters({ rows: 5, create: 3, skip: 1, error: 1 }, 'draft');
    expect(filters.map((item) => [item.outcome, item.count])).toEqual([
      ['create', 3], ['update', 0], ['unchanged', 0], ['review', 0], ['skip', 1], ['error', 1],
    ]);
  });
  it('adds a chip for rows not mapped yet', () => {
    expect(outcomeFilters({ rows: 2, unmapped: 2 }, 'draft')[6]).toEqual({ outcome: 'unmapped', label: 'Not mapped', count: 2 });
  });
  it('lists only the outcomes a committed import has', () => {
    expect(outcomeFilters({ rows: 6, created: 2, updated: 1, skipped: 1, conflict: 1, error: 1 }, 'committed').map((item) => item.outcome))
      .toEqual(['created', 'updated', 'skipped', 'error', 'conflict']);
  });
  it('lists reversed and kept rows for a reversed import', () => {
    expect(outcomeFilters({ rows: 4, created: 3, unchanged: 1, reversal: { reversed: 2, kept: 1 } }, 'reversed').map((item) => [item.outcome, item.count]))
      .toEqual([['reversed', 2], ['kept', 1], ['unchanged', 1]]);
  });
});

describe('commitSummary', () => {
  it('names team items and antenna sweeps in the preview and confirmation', () => {
    expect(importKindLabel('assets')).toBe('Team equipment and kits');
    expect(importKindLabel('sweeps')).toBe('Antenna sweeps');
    expect(commitSummary({ create: 1, update: 2 }, 'assets')).toBe('Add 1 item, update 2.');
    expect(commitSummary({ create: 2 }, 'sweeps')).toBe('Add 2 sweeps.');
  });
  it('says what will be added, updated and left out', () => {
    expect(commitSummary({ rows: 45, create: 12, update: 30, skip: 1, error: 1, review: 1 }))
      .toBe('Add 12 people, update 30. 3 rows will not be imported.');
  });
  it('handles one person, only adds, only updates and nothing to do', () => {
    expect(commitSummary({ rows: 1, create: 1 })).toBe('Add 1 person.');
    expect(commitSummary({ rows: 3, update: 1, skip: 1 })).toBe('Update 1 person. 1 row will not be imported.');
    expect(commitSummary({ rows: 2, unchanged: 2 })).toBe('Nothing will be added or updated.');
  });
  it('does not count unchanged rows among those left out', () => {
    expect(commitSummary({ rows: 5, create: 2, unchanged: 3 })).toBe('Add 2 people.');
  });
});

describe('rowDisplayName', () => {
  const headers = ['Key', 'First', 'Last'];
  const columns = { Key: 'key', First: 'first_name', Last: 'last_name' };
  it('reads the name from the file cells', () => {
    expect(rowDisplayName({ cells: ['k1', ' Ada ', 'Lovelace'] }, headers, columns)).toBe('Ada Lovelace');
  });
  it('falls back to the preview when the cells are gone', () => {
    const items = [
      { field: 'first_name', label: 'First name', current: null, new: 'Ada', action: 'set' as const, applied: true },
      { field: 'last_name', label: 'Last name', current: null, new: 'Lovelace', action: 'set' as const, applied: true },
    ];
    expect(rowDisplayName({ cells: null, items }, headers, columns)).toBe('Ada Lovelace');
    expect(rowDisplayName({ cells: null }, headers, columns)).toBe('');
  });
  it('uses what is there when only one name is mapped', () => {
    expect(rowDisplayName({ cells: ['', 'Ada', ''] }, headers, { First: 'first_name' })).toBe('Ada');
  });
});

describe('matches and row choices', () => {
  it('says why a record matched', () => {
    expect(matchReason(['callsign', 'name'])).toBe('same callsign, same name');
    expect(matchReason([])).toBe('possible match');
  });
  const match = { membership_id: 4, name: 'Ada', callsign: 'W1AAAA', by: ['callsign'] };
  it('offers a review row its matches, a new person and skip', () => {
    expect(rowChoices({ outcome: 'review', suggestions: [match], key_value: null }))
      .toEqual({ skip: true, useRecord: [match], addNew: true, addNewLabel: 'Add as a new person' });
  });
  it('lets a skipped row be accepted again, and a planned row only skipped', () => {
    expect(rowChoices({ outcome: 'skip', suggestions: [], key_value: 'k1' })).toEqual({ skip: false, useRecord: [], addNew: true, addNewLabel: 'Accept' });
    expect(rowChoices({ outcome: 'skip', suggestions: [], key_value: null }).addNewLabel).toBe('Add as a new person');
    expect(rowChoices({ outcome: 'update', suggestions: [match], key_value: 'k' })).toEqual({ skip: true, useRecord: [], addNew: false, addNewLabel: 'Add as a new person' });
    expect(rowChoices({ outcome: 'error', suggestions: undefined, key_value: null }).skip).toBe(true);
    expect(rowChoices({ outcome: 'unmapped', suggestions: undefined, key_value: null }).skip).toBe(false);
  });
});

describe('preview text', () => {
  it('shows a blank cell as Blank and yes or no as words', () => {
    expect(previewValueText('email', null)).toBe('Blank');
    expect(previewValueText('email', '')).toBe('Blank');
    expect(previewValueText('ok_to_text', true)).toBe('Yes');
    expect(previewValueText('ok_to_call', false)).toBe('No');
  });
  it('writes codes as the roster does', () => {
    expect(previewValueText('stage', 'reserve')).toBe('Reserve');
    expect(previewValueText('historical_disposition', 'silent_key')).toBe('Silent key');
    expect(previewValueText('deployment', 'not_willing')).toBe('Not willing');
    expect(previewValueText('participation', ['home', 'remote'])).toBe('Home, Remote');
    expect(previewValueText('background_check', 'unknown')).toBe('Unknown');
    expect(previewValueText('unit', ['Town A / Station 1'])).toBe('Town A / Station 1');
    expect(previewValueText('unit_number', 412)).toBe('412');
    expect(previewValueText('town', 'Waterboro')).toBe('Waterboro');
  });
  it('names the contact details Public mode hides', () => {
    expect(sensitiveKindFor('email')).toBe('email');
    expect(sensitiveKindFor('phone_cell')).toBe('phone');
    expect(sensitiveKindFor('phone_home')).toBe('phone');
    expect(sensitiveKindFor('address')).toBe('address');
    expect(sensitiveKindFor('callsign')).toBeNull();
  });
  it('says whether each field will be applied, with the server note when it sent one', () => {
    expect(previewItemStatus({ action: 'set', applied: true })).toEqual({ applied: true, label: 'Will be set', note: undefined });
    expect(previewItemStatus({ action: 'change', applied: true })).toEqual({ applied: true, label: 'Will be replaced', note: undefined });
    expect(previewItemStatus({ action: 'change', applied: false })).toEqual({ applied: false, label: 'Not applied: fill in blanks only' });
    expect(previewItemStatus({ action: 'same', applied: false })).toEqual({ applied: false, label: 'No change' });
    expect(previewItemStatus({ action: 'account', applied: false, note: 'Comes from the member\'s account.' }))
      .toEqual({ applied: false, label: 'Not applied', note: 'Comes from the member\'s account.' });
    expect(previewItemStatus({ action: 'set', applied: true, note: 'Added beside the member\'s other units.' }).note).toBe('Added beside the member\'s other units.');
  });
});

const target = (key: string, kind: string, group: string | null, choices: TeamImportTarget['choices'] = []): TeamImportTarget =>
  ({ key, label: key, kind, group, choices });
const targets = [
  target('first_name', 'text', 'identity'), target('email', 'email', 'contact'), target('stage', 'stage', 'roster'),
  target('staff_note', 'text', 'restricted'), target('custom:shirt_size', 'choice', 'team_fields'),
  target('key', 'key', null), target('ignore', 'ignore', null),
];

describe('columns step', () => {
  it('groups targets by field group, key last, and leaves out "do not import"', () => {
    const groups = groupTargets(targets);
    expect(groups.map((group) => group.label)).toEqual(['Identity', 'Membership', 'Contact', 'Staff only', 'Team fields', 'Matching']);
    expect(groups.flatMap((group) => group.targets.map((item) => item.key))).not.toContain('ignore');
  });
  it('lets a target be held by one column', () => {
    const columns = { A: 'first_name', B: 'email' };
    expect([...usedTargets(columns, 'A')]).toEqual(['email']);
    expect(setColumnTarget(columns, 'A', 'ignore')).toEqual({ B: 'email' });
    expect(setColumnTarget(columns, 'C', 'stage')).toEqual({ A: 'first_name', B: 'email', C: 'stage' });
  });
  it('moves the key to another column', () => {
    expect(keyColumnOf({ A: 'key', B: 'email' })).toBe('A');
    expect(setKeyColumn({ A: 'key', B: 'email' }, 'C')).toEqual({ B: 'email', C: 'key' });
    expect(setKeyColumn({ A: 'key', B: 'email' }, null)).toEqual({ B: 'email' });
    expect(keyColumnOf({ B: 'email' })).toBeNull();
  });
  it('reads up to three non-blank samples of a column', () => {
    const rows = [{ cells: ['', 'a'] }, { cells: ['x', ' b '] }, { cells: ['y', ''] }, { cells: ['z', 'c'] }, { cells: ['w', 'd'] }];
    expect(columnSamples(['One', 'Two'], rows, 'Two')).toEqual(['a', 'b', 'c']);
    expect(columnSamples(['One', 'Two'], rows, 'Missing')).toEqual([]);
  });
  it('saves only the value maps a column still needs', () => {
    const body = mappingBody({
      columns: { Status: 'stage', Mail: 'email', Skip: 'ignore' }, dateFormat: 'M/D/YYYY', updatePolicy: 'update',
      valueMaps: { stage: { Active: { stage: 'active' } }, ok_to_text: { Y: true }, email: { x: 'y' } },
    }, [...targets, target('ok_to_text', 'yesno', 'contact')]);
    expect(body).toEqual({
      columns: { Status: 'stage', Mail: 'email' }, key_column: null, date_format: 'M/D/YYYY', update_policy: 'update',
      value_maps: { stage: { Active: { stage: 'active' } } },
    });
  });
  it('names the key column in the body', () => {
    expect(mappingBody({ columns: { ID: 'key' }, dateFormat: 'YYYY-MM-DD', updatePolicy: 'fill_blanks', valueMaps: {} }, targets).key_column).toBe('ID');
  });
});

describe('sameMapping', () => {
  const base: TeamImportMapping = { columns: { A: 'first_name' }, key_column: null, date_format: 'YYYY-MM-DD', update_policy: 'fill_blanks', value_maps: {} };
  it('ignores the key spelling of a value and columns that are not imported', () => {
    const saved = { ...base, columns: { A: 'first_name', B: 'ignore' }, value_maps: { stage: { 'active  member': { stage: 'active' } } } };
    const edited = { ...base, value_maps: { stage: { 'Active Member': { stage: 'active' } } } };
    expect(sameMapping(edited, saved)).toBe(true);
    expect(valueKey('  Active   Member ')).toBe('active member');
  });
  it('sees a change in columns, formats, policy or a meaning', () => {
    expect(sameMapping({ ...base, columns: { A: 'last_name' } }, base)).toBe(false);
    expect(sameMapping({ ...base, date_format: 'M/D/YYYY' }, base)).toBe(false);
    expect(sameMapping({ ...base, update_policy: 'update' }, base)).toBe(false);
    expect(sameMapping({ ...base, value_maps: { stage: { a: { stage: 'active' } } } }, { ...base, value_maps: { stage: { a: { stage: 'reserve' } } } })).toBe(false);
  });
  it('treats a batch never mapped as different from any mapping', () => {
    expect(sameMapping(base, null)).toBe(false);
    expect(sameMapping(null, null)).toBe(true);
  });
});

describe('values step', () => {
  const need = (values: TeamImportValueNeed['values']): TeamImportValueNeed => ({ target: 'stage', column: 'Status', values, more: false });
  const needs = [need([
    { value: 'Active', rows: 10, mapped: true, maps_to: { stage: 'active' }, suggestion: { stage: 'active' } },
    { value: 'SK', rows: 2, mapped: false, maps_to: undefined, suggestion: { stage: 'historical', historical_disposition: 'silent_key' } },
    { value: 'Inactive', rows: 3, mapped: false, maps_to: undefined, suggestion: null },
  ])];
  it('starts from the saved meaning, then the suggestion, then nothing', () => {
    expect(valueNeedDefault(needs[0].values[0])).toEqual({ stage: 'active' });
    expect(valueNeedDefault(needs[0].values[1])).toEqual({ stage: 'historical', historical_disposition: 'silent_key' });
    expect(valueNeedDefault(needs[0].values[2])).toBeUndefined();
  });
  it('never starts from a saved blank, which is not a choice', () => {
    expect(valueNeedDefault({ mapped: true, maps_to: null, suggestion: null })).toBeUndefined();
  });
  it('presets every value that has a meaning', () => {
    expect(initialMeaningChoices(needs)).toEqual({ stage: { Active: { stage: 'active' }, SK: { stage: 'historical', historical_disposition: 'silent_key' } } });
  });
  it('counts the rows whose value has no meaning', () => {
    expect(unmappedValueRows(needs, initialMeaningChoices(needs))).toBe(3);
    expect(unmappedValueRows(needs, setMeaning(initialMeaningChoices(needs), 'stage', 'Inactive', { stage: 'reserve' }))).toBe(0);
    expect(unmappedValueRows(needs, {})).toBe(15);
  });
  it('sets and clears a meaning without changing the input', () => {
    const before = { stage: { A: { stage: 'active' } } };
    const after = setMeaning(before, 'stage', 'A', undefined);
    expect(after).toEqual({ stage: {} });
    expect(before.stage.A).toEqual({ stage: 'active' });
    expect(meaningValueMaps(after)).toEqual({});
    expect(meaningValueMaps(setMeaning(after, 'stage', 'B', { stage: 'reserve' }))).toEqual({ stage: { B: { stage: 'reserve' } } });
  });
  it('builds a stage meaning with a disposition only for Former and participation for the rest', () => {
    expect(stageMeaning('historical', 'left', ['home'])).toEqual({ stage: 'historical', historical_disposition: 'left' });
    expect(stageMeaning('active', 'left', ['home'])).toEqual({ stage: 'active', participation: ['home'] });
    expect(stageMeaning('reserve', '', [])).toEqual({ stage: 'reserve' });
    expect(stageMeaning('', 'left', [])).toBeUndefined();
  });
  it('reads a stage meaning back into its selects', () => {
    expect(stageParts({ stage: 'active', participation: ['home'] })).toEqual({ stage: 'active', disposition: '', participation: ['home'] });
    expect(stageParts(undefined)).toEqual({ stage: '', disposition: '', participation: [] });
  });
  it('encodes single-choice meanings for a select and back by kind', () => {
    expect(encodeMeaning(true)).toBe('yes');
    expect(encodeMeaning(false)).toBe('no');
    expect(encodeMeaning('willing')).toBe('willing');
    expect(encodeMeaning(7)).toBe('7');
    expect(encodeMeaning(undefined)).toBe('');
    expect(decodeMeaning('yesno', 'no')).toBe(false);
    expect(decodeMeaning('yesno', 'yes')).toBe(true);
    expect(decodeMeaning('unit', '7')).toBe(7);
    expect(decodeMeaning('choice', 'willing')).toBe('willing');
    expect(decodeMeaning('choice', '')).toBeUndefined();
  });
});

describe('unitChoices', () => {
  const unit = (id: number, name: string, parent_id: number | null, archived_at: string | null = null): TeamUnitResponse =>
    ({ id, name, parent_id, archived_at, level: 0, sort_order: 0, created_at: '', version: 1 });
  it('names active units by their path and skips archived ones', () => {
    expect(unitChoices([unit(1, 'North', null), unit(2, 'Station 2', 1), unit(3, 'Old', null, '2026-01-01')]))
      .toEqual([{ value: 1, label: 'North' }, { value: 2, label: 'North / Station 2' }]);
  });
});


describe('import kinds', () => {
  it('names the activity and the person on a past-activity row', () => {
    const headers = ['Activity name', 'Callsign'];
    const columns = { 'Activity name': 'name', Callsign: 'callsign' };
    const item = (field: string, value: string) => (({
      field,
      label: field,
      current: null,
      new: value,
      action: 'set',
      applied: true
    }) as never);
    expect(importRowName('past_activities', { cells: ['', 'N0AAAA'], items: [item('name', 'Fall drill'), item('person', 'Alex Example · N0AAAA')] }, headers, columns))
      .toBe('Fall drill · Alex Example · N0AAAA');
    expect(importRowName('past_activities', { cells: ['', 'N0AAAA'], applied: { name: [null, 'Fall drill'], person: [null, 'Alex Example'] } }, headers, columns))
      .toBe('Fall drill · Alex Example');
    expect(importRowName('past_activities', { cells: ['', 'N0ZZZZ'], items: [] }, headers, columns)).toBe('N0ZZZZ');
  });

  it('labels every kind and names rows from the mapped fields', () => {
    expect(importKindLabel('capabilities')).toBe('What works on each station');
    expect(importKindLabel('equipment')).toBe('Equipment');
    const targets: TeamImportTarget[] = [{ key: 'function', label: 'Used for', kind: 'choice', group: 'skills', choices: [{ value: 'winlink_client', label: 'Winlink client' }] }];
    expect(importPreviewValue('combination', { band: '2m', function: 'winlink_client' }, targets)).toBe('2m · Winlink client');
    expect(importPreviewValue('item_ids', [12, 13], [], 'radio-001; battery-001')).toBe('radio-001; battery-001');
    expect(importPreviewValue('item_ids', [12], [])).toBe('1 item');
    expect(commitSummary({ create: 2 }, 'equipment')).toBe('Add 2 items.');
    expect(commitSummary({ create: 1 }, 'capabilities')).toBe('Add 1 station capability.');
    expect(importRowName('equipment', { cells: ['Example radio'], items: [] }, ['Model'], { Model: 'make_model' })).toBe('Example radio');
    expect(importRowName('capabilities', { cells: ['2m', 'FM voice'], items: [] }, ['Band', 'Mode'], { Band: 'band', Mode: 'mode' })).toBe('2m · FM voice');
  });
  it('identifies the missing key and its source', () => {
    expect(dependencyMessage({ kind: 'item_other', key: 'GK-01' })).toBe("Item key GK-01 is not in this member's equipment. Import the equipment file first.");
    expect(dependencyMessage({ kind: 'station', key: 'home' })).toBe('Station key home was not found. Import the stations file first.');
  });
});

describe('radio plan imports', () => {
  it('counts lines and names a row by its plan, role and channel or method', () => {
    expect(importKindLabel('radio_plans')).toBe('Radio plans');
    expect(commitSummary({ create: 4 }, 'radio_plans')).toBe('Add 4 lines.');
    const headers = ['Plan name', 'Role', 'Frequency', 'Detail'];
    const columns = { 'Plan name': 'plan', Role: 'role', Frequency: 'frequency', Detail: 'detail' };
    expect(importRowName('radio_plans', { cells: ['Storm', 'Primary', '146.940', ''] }, headers, columns)).toBe('Storm · Primary · 146.940');
    expect(importRowName('radio_plans', { cells: ['Storm', 'Emergency', '', 'W1PINE'] }, headers, columns)).toBe('Storm · Emergency · W1PINE');
  });
  it('has no source name, since plans are matched by their own names', () => {
    expect(importHasSource('radio_plans')).toBe(false);
    expect(importHasSource('members')).toBe(true);
  });
  it('groups the plan columns under Radio plan', () => {
    const target: TeamImportTarget = { key: 'plan', label: 'Plan name', kind: 'text', group: 'radio_plan', choices: [] };
    expect(groupTargets([target]).map((group) => group.label)).toEqual(['Radio plan']);
  });
});
