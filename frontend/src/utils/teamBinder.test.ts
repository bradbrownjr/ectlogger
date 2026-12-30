import { describe, expect, it } from 'vitest';
import type { BinderRecords } from '../services/teamBinder';
import { emptyPostOffice, emptyStation } from './teamContacts';
import { binderParts, changesSince, choiceOf, chosenParts, copyParts, digestOf, onPaper, sameChoice } from './teamBinder';

const records = (over: Partial<Record<keyof BinderRecords, unknown>> = {}) => ({
  roster: { members: [
    { id: 1, name: 'Ann Example', callsign: 'W1ANN', titles: ['EC'], stage: 'active', phone_cell: '207-555-0101', ok_to_call: false },
    { id: 2, name: 'Left Longago', stage: 'historical', phone_cell: '207-555-0102' }] },
  plans: { plans: [
    { id: 3, archived: false, adopted: { id: 30, number: 2, name: 'Storm net' }, draft: null },
    { id: 4, archived: false, adopted: null, draft: { id: 40, number: 1, name: 'Unfinished' } }] },
  postOffices: [], ownStations: [],
  library: { items: [
    { id: 5, kind: 'page', title: 'Activation', category: 'procedure', status: 'adopted', created_at: 'a', updated_at: null, edition: null, effective_on: null, review_on: null, adoption: null },
    { id: 6, kind: 'page', title: 'Draft page', category: 'procedure', status: 'draft', created_at: 'a' },
    { id: 7, kind: 'file', title: 'Repeater manual', category: 'manual', status: 'adopted', created_at: 'a', file: { file_name: 'manual.pdf' }, adoption: null }] },
  agencies: { agencies: [{ id: 1, name: 'Example EMA', kind: 'emergency_management', archived: false, agreement: 'MOU', agreement_review_on: '2020-01-01', contacts: [] }] },
  locations: { locations: [{ id: 1, name: 'Shelter', location_type: 'shelter', archived: false, address: null, details: null, radio_capabilities: [] }] },
  coverage: { locations: [{ id: 1, status: 'two_way' }] },
  equipment: { items: [
    { id: 1, name: 'Go-kit', retired: false, parent: null, holder: null, status: 'in_service', condition: 'good' },
    { id: 2, name: 'Radio', retired: false, parent: { id: 1, name: 'Go-kit' }, holder: null, status: 'missing', condition: 'good' }] },
  ...over,
}) as unknown as BinderRecords;
const keys = (parts: { key: string }[]) => parts.map(({ key }) => key);

describe('binderParts', () => {
  const parts = binderParts(records());
  const find = (key: string) => JSON.stringify(parts.find((part) => part.key === key)?.content);
  it('prints what is adopted, and nothing in draft or about somebody who left', () => {
    expect(keys(parts)).toEqual(['roster', 'radio_plan:3', 'library:5', 'library', 'agencies', 'locations', 'equipment', 'form:213', 'form:214', 'form:309']);
    expect(JSON.stringify(parts)).not.toMatch(/Longago|Unfinished|Draft page/);
  });
  it('lists a file to print by hand, a kit above its contents, and a request not to be called', () => {
    expect(find('library')).toContain('manual.pdf');
    expect(find('equipment')).toMatch(/Go-kit.*"indent":1.*Radio/);
    expect(find('roster')).toContain('Asked not to be called');
  });
  it('leaves out a column nobody has anything in', () => {
    expect(find('locations')).not.toContain('Address');
    expect(find('locations')).toContain('Coverage');
  });
  it('puts an uploaded PDF in library order and detects the replacement upload', () => {
    const now = records();
    const manual = now.library.items[2];
    manual.file = { id: 10, content_type: 'application/pdf', file_name: 'manual.pdf', size: 600, is_current: true, uploaded_at: '2026-12-25' };
    const before = binderParts(now);
    expect(keys(before).slice(2, 4)).toEqual(['library:7', 'library:5']);
    expect(before.find((part) => part.key === 'library:7')?.content.type).toBe('pdf');
    manual.file = { ...manual.file, id: 11 };
    expect(keys(changesSince(copyParts(before), binderParts(now)).replace)).toEqual(['library:7']);
  });
  it('adds the post offices after the plans while preserving every existing part and digest', () => {
    const node = { ...emptyPostOffice(), callsign: 'W1AW' };
    const before = binderParts(records());
    const after = binderParts(records({ postOffices: [node] }));
    expect(after[2]).toMatchObject({ key: 'post_offices', title: 'Team contacts and post offices', section: 'radio_plans' });
    expect(JSON.stringify(after.filter(({ key }) => key !== 'post_offices'))).toBe(JSON.stringify(before));
    expect(keys(changesSince(copyParts(before), after).add)).toEqual(['post_offices']);
    const station = { ...emptyStation(), callsign: 'W1AW' };
    expect(binderParts(records({ ownStations: [station] })).map(({ key }) => key)).toContain('post_offices');
    expect(keys(changesSince(copyParts(after), binderParts(records({ postOffices: [node], ownStations: [station] }))).replace)).toEqual(['post_offices']);
    const confirmed = binderParts(records({ postOffices: [{ ...node, no_internet_on: '2026-12-28' }] }));
    expect(keys(changesSince(copyParts(after), confirmed).replace)).toEqual(['post_offices']);
  });
  it('makes no part of an empty list', () => {
    expect(keys(binderParts(records({ roster: { members: [] }, agencies: { agencies: [] } })))).not.toContain('agencies');
  });
  it('never says on paper that a review was due', () => {
    expect(find('agencies')).toContain('review by');
  });
});

describe('changes since a copy', () => {
  const before = binderParts(records());
  const copy = copyParts(before);
  it('finds none when the records read the same', () => {
    expect(changesSince(copy, binderParts(records()))).toEqual({ replace: [], add: [], remove: [] });
  });
  it('names the part that changed, the new one and the one that is gone', () => {
    const now = records({ plans: { plans: [{ id: 3, archived: false, adopted: { id: 31, number: 3, name: 'Storm net' } }] } });
    now.library.items = [{ ...now.library.items[0], id: 8, title: 'New page' }, now.library.items[2]];
    const changes = changesSince(copy, binderParts(now));
    expect([keys(changes.replace), keys(changes.add), keys(changes.remove)]).toEqual([['radio_plan:3'], ['library:8'], ['library:5']]);
  });
  it('sees a new phone number, and not a change that is never printed', () => {
    const now = records();
    (now.roster.members[0] as { skills?: string }).skills = 'climbs';
    expect(changesSince(copy, binderParts(now)).replace).toEqual([]);
    now.roster.members[0].phone_cell = '207-555-0199';
    expect(keys(changesSince(copy, binderParts(now)).replace)).toEqual(['roster']);
  });
});

describe('the choice', () => {
  it('starts with the original sections and respects a saved choice', () => {
    expect(choiceOf({ sections: null, left_out: [] }).sections).toEqual(['roster', 'radio_plans', 'library', 'agencies', 'locations', 'equipment', 'forms']);
    expect(choiceOf({ sections: ['my_pages'], left_out: [] }).sections).toEqual(['my_pages']);
    expect(chosenParts(binderParts(records()), choiceOf({ sections: null, left_out: [] }))).toHaveLength(10);
  });
  it('leaves out a section and a single page', () => {
    const choice = choiceOf({ sections: ['library', 'roster'], left_out: ['library:5'] });
    expect(keys(chosenParts(binderParts(records()), choice))).toEqual(['roster', 'library']);
    expect(sameChoice(choice, { sections: ['roster', 'library'], leftOut: ['library:5'] })).toBe(true);
  });
  it('reprints for A4 and keeps Letter digests', () => {
    const parts = binderParts(records());
    const letter = copyParts(parts);
    expect(changesSince(letter, onPaper(parts, 'letter')).replace).toEqual([]);
    expect(keys(changesSince(letter, onPaper(parts, 'a4')).replace)).toEqual(keys(parts));
  });
  it('digests are what the server accepts', () => {
    expect(digestOf(['x'])).toMatch(/^[0-9a-f]{1,32}$/);
    expect(digestOf(['x'])).not.toBe(digestOf(['y']));
  });
});
