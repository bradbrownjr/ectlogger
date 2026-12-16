import { describe, expect, it } from 'vitest';
import type { TeamAssetAssignment } from '../services/api';
import {
  ackText, assignmentText, dueText, eventMove, eventTitle, inputToInstant, kitContents, localNowInput, manifestSummary,
  newRequestId, placeProblem, placeTarget, emptyPlace, termsFields, emptyTerms, toggleCameBack,
} from './teamCustody';

const a = (extra: Partial<TeamAssetAssignment>): TeamAssetAssignment => ({
  kind: 'location', member: null, location_id: null, location_name: null, location_archived: false, place: null, kit: null,
  since: null, ...extra,
});
const ham = { membership_id: 3, name: 'Pat Doe', callsign: 'N1PAT' };

describe('assignmentText', () => {
  it('names each kind of assignment', () => {
    expect(assignmentText(a({ kind: 'member', member: ham }))).toBe('With N1PAT');
    expect(assignmentText(a({ kind: 'member' }))).toBe('With a member');
    expect(assignmentText(a({ location_name: 'EMA Office A' }))).toBe('At EMA Office A');
    expect(assignmentText(a({ location_name: 'Old shed', location_archived: true }))).toBe('At Old shed (archived)');
    expect(assignmentText(a({ place: 'Trailer' }))).toBe('At Trailer');
    expect(assignmentText(a({}))).toBe('Place not recorded');
    expect(assignmentText(a({ place_hidden: true }))).toBe('At a team place');
    expect(assignmentText(a({ kind: 'out_for_repair', place: 'Radio shop' }))).toBe('Out for repair at Radio shop');
    expect(assignmentText(a({ kind: 'missing' }))).toBe('Missing');
  });
  it('words an item in a kit by the outermost kit and its assignment', () => {
    const inKit = a({ kind: 'in_kit', kit: { id: 2, name: 'Pouch' } });
    expect(assignmentText(inKit, a({ kind: 'member', member: ham }), { name: 'Go-kit 2' })).toBe('In Go-kit 2, with N1PAT');
    expect(assignmentText(inKit, a({}), { name: 'Go-kit 2' })).toBe('In Go-kit 2');
    expect(assignmentText(inKit)).toBe('In Pouch');
  });
});

describe('terms', () => {
  it('reads a due date or an ongoing review', () => {
    expect(dueText({ due_on: '2026-12-20', ongoing: false, review_on: null } as never)).toBe('Due Dec 20, 2026');
    expect(dueText({ due_on: null, ongoing: true, review_on: '2027-01-05' } as never)).toBe('Ongoing, review Jan 5, 2027');
    expect(dueText({ due_on: null, ongoing: false, review_on: null } as never)).toBe('');
  });
  it('says how a handoff was acknowledged', () => {
    expect(ackText({ acknowledgment: 'phone', acknowledged_at: '2026-12-09T10:00:00+00:00', acknowledgment_pending: false }))
      .toBe('Acknowledged by phone, Dec 9, 2026');
    expect(ackText({ acknowledgment: null, acknowledged_at: null, acknowledgment_pending: true })).toBe('Not acknowledged yet');
    expect(ackText({ acknowledgment: null, acknowledged_at: null, acknowledgment_pending: false })).toBe('');
  });
  it('sends a due date or an ongoing review date, never both', () => {
    expect(termsFields({ ...emptyTerms(), mode: 'due', dueOn: '2026-12-20', reviewOn: '2027-01-01' }))
      .toEqual({ purpose: null, due_on: '2026-12-20', ongoing: false, review_on: null });
    expect(termsFields({ ...emptyTerms(), purpose: ' SET ', mode: 'ongoing', dueOn: '2026-12-20', reviewOn: '2027-01-01' }))
      .toEqual({ purpose: 'SET', due_on: null, ongoing: true, review_on: '2027-01-01' });
  });
});

describe('timeline rows', () => {
  it('titles a row and its move', () => {
    expect(eventTitle({ kind: 'checkout', from_register: false, via_kit: null })).toBe('Checked out');
    expect(eventTitle({ kind: 'initial', from_register: true, via_kit: null })).toBe('From the register before custody history');
    expect(eventTitle({ kind: 'checkout', from_register: false, via_kit: { id: 1, name: 'Go-kit 2' } })).toBe('Checked out with Go-kit 2');
    expect(eventMove({ kind: 'checkout', from_assignment: a({ place: 'Shelf' }), to_assignment: a({ kind: 'member', member: ham }) }))
      .toBe('At Shelf → With N1PAT');
    expect(eventMove({ kind: 'problem', from_assignment: null, to_assignment: null })).toBe('');
  });
  it('summarizes a manifest', () => {
    expect(manifestSummary({ manifest: { present: [{ id: 1, name: 'x' }], away: [{ id: 2, name: 'y' }], came_back: null, not_back: [], damaged: [] } }))
      .toBe('1 item, 1 away');
    expect(manifestSummary({ manifest: null })).toBe('');
    // A return: the coax did not come back, so it is counted once, as not back.
    expect(manifestSummary({ manifest: { present: [{ id: 1, name: 'x' }], away: [{ id: 5, name: 'Coax' }], came_back: [1], not_back: [5], damaged: [] } }))
      .toBe('1 item, 1 not back');
  });
});

describe('destinations', () => {
  it('needs a member, a kit, or a place', () => {
    expect(placeProblem(emptyPlace('member'))).toBe('Choose the member.');
    expect(placeProblem({ ...emptyPlace(), locationId: 'other' })).toBe('Type the place.');
    expect(placeProblem({ ...emptyPlace(), locationId: 4 })).toBe('');
  });
  it('sends only the fields of the kind chosen', () => {
    expect(placeTarget({ ...emptyPlace(), locationId: 4, place: 'ignored' })).toEqual({ kind: 'location', location_id: 4 });
    expect(placeTarget({ ...emptyPlace(), locationId: 'other', place: ' Trailer ' })).toEqual({ kind: 'location', place: 'Trailer' });
    expect(placeTarget({ ...emptyPlace('in_kit'), kitId: 9 })).toEqual({ kind: 'in_kit', kit_id: 9 });
  });
});

describe('a kit coming back', () => {
  const items = [
    { id: 2, parent: { id: 1 } }, { id: 3, parent: { id: 1 } }, { id: 4, parent: { id: 3 } }, { id: 5, parent: null },
  ];
  it('lists everything inside a kit at any depth', () => expect(kitContents(items, 1).map((i) => i.id)).toEqual([2, 3, 4]));
  it('unticks what is inside a kit that did not come back, and ticks the kits around what did', () => {
    const all = new Set([2, 3, 4]);
    const without = toggleCameBack(items, all, 3);
    expect([...without].sort()).toEqual([2]);
    expect([...toggleCameBack(items, without, 4)].sort()).toEqual([2, 3, 4]);
  });
});

describe('form values', () => {
  it('makes a fresh retry key each time', () => {
    expect(newRequestId()).toMatch(/^[0-9a-f]{32}$/);
    expect(newRequestId()).not.toBe(newRequestId());
  });
  it('turns a local time box into an instant and back', () => {
    const now = new Date('2026-12-09T15:30:00Z');
    const local = localNowInput(now);
    expect(inputToInstant(local)).toBe('2026-12-09T15:30:00.000Z');
    expect(inputToInstant('')).toBeNull();
  });
});
