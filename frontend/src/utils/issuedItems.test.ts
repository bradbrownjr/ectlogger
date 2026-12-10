import { describe, expect, it } from 'vitest';
import type { TeamIssuedItem } from '../services/api';
import { emptyIssuedItemDraft, issuedItemBody, issuedItemDraft, issuedItemLine, issuedItemProblem, sortIssuedItems } from './issuedItems';
import { describeTeamHistory } from './teamHistory';

const day = (value: string) => value;
const item = (values: Partial<TeamIssuedItem>): TeamIssuedItem => ({
  id: 1, kind: 'uniform_shirt', name: null, size: null, number: null, issued_on: null, returned_on: null, version: 1, ...values,
});

describe('issued item line', () => {
  it('names the kind, size and issue date', () => {
    expect(issuedItemLine(item({ size: 'L', issued_on: '2026-03-04' }), day)).toBe('Uniform shirt · L · issued 2026-03-04');
  });
  it('names a label and a return date in place of the issue date', () => {
    expect(issuedItemLine(item({ kind: 'door_access', name: 'EOC side door', issued_on: '2025-01-01', returned_on: '2026-06-01' }), day))
      .toBe('Door access · EOC side door · returned 2026-06-01');
  });
  it('says an unknown issue date is unknown, and uses the name of an Other item', () => {
    expect(issuedItemLine(item({ kind: 'other', name: 'Radio harness' }), day)).toBe('Radio harness · issue date unknown');
    expect(issuedItemLine(item({ kind: 'id_badge', number: '7731' }), day)).toBe('ID badge · No. 7731 · issue date unknown');
  });
  it('lists items still out before returned ones', () => {
    const sorted = sortIssuedItems([item({ id: 1, returned_on: '2026-01-01' }), item({ id: 3 }), item({ id: 2 })]);
    expect(sorted.map(({ id }) => id)).toEqual([2, 3, 1]);
  });
});

describe('issued item form', () => {
  it('needs a kind, and a name for Other', () => {
    expect(issuedItemProblem(emptyIssuedItemDraft())).toBe('Choose the item.');
    expect(issuedItemProblem({ ...emptyIssuedItemDraft(), kind: 'other', name: ' ' })).toBe('Enter what the item is.');
    expect(issuedItemProblem({ ...emptyIssuedItemDraft(), kind: 'vest' })).toBeNull();
  });
  it('refuses a return date before the issue date', () => {
    expect(issuedItemProblem({ ...emptyIssuedItemDraft(), kind: 'kit', issued_on: '2026-03-04', returned_on: '2026-03-01' }))
      .toBe('The return date is before the issue date.');
  });
  it('sends only the fields the kind takes, and never fills in an issue date', () => {
    const body = issuedItemBody({ ...emptyIssuedItemDraft(), kind: 'id_badge', size: 'L', number: ' 12 ', note: '' });
    expect(body).toEqual({ name: null, size: null, number: '12', issued_on: null, returned_on: null, note: null });
  });
  it('starts an edit from the item', () => {
    expect(issuedItemDraft(item({ size: 'M', note: 'spare' }))).toMatchObject({ kind: 'uniform_shirt', size: 'M', note: 'spare', issued_on: '' });
  });
});

describe('issued item history', () => {
  it('names the kind only', () => {
    expect(describeTeamHistory({ action: 'membership.item_issued', details: { kind: 'uniform_shirt', item_id: 4 } }))
      .toBe('Recorded an issued item: Uniform shirt');
    expect(describeTeamHistory({ action: 'membership.item_changed', details: { kind: 'id_badge', how: 'import' } }))
      .toBe('Changed an issued item: ID badge, by import');
  });
});
