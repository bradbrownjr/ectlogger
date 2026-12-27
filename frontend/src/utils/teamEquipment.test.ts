import { describe, expect, it } from 'vitest';
import {
  assetDraftFrom, assetFields, assetPatch, buildEquipmentTree, chipFromQuery, conditionColor, emptyAssetDraft, filterEquipment, flattenEquipment, makeModelLine,
} from './teamEquipment';
import type { TeamAsset } from '../services/api';

const asset = (extra: Partial<TeamAsset> = {}): TeamAsset => ({
  id: 1, name: 'Go-kit 2', category: 'kit', make: null, model: null, asset_tag: null, owner: null, acquisition: null, parent: null,
  content_count: 0, condition: 'unknown', status: 'in_service', retired: false, holder: null, held_with: null,
  held_by_membership_id: null, held_since: null, usual_location: null, usual_location_id: null,
  usual_location_name: null, usual_location_archived: false, serial_number: null, held_note: null, notes: null,
  created_at: '2026-12-10T00:00:00+00:00', updated_at: null, version: 1,
  assignment: null, outer_kit: null, kit_assignment: null, custody: null, held_by_me: false, holder_left: false,
  maintenance: { state: 'not_reviewed', due: false },
  actions: {
    see_maintenance: true, manage_maintenance: true, see_maintenance_history: true,
    edit: true, retire: true, restore: false, see_ownership: true, manage_ownership: true, checkout: false, transfer: false, return_item: false, to_repair: false,
    from_repair: false, mark_missing: false, found: false, correct: false, acknowledge: false, record_acknowledgment: false,
    report_problem: false, see_custody: false,
  }, ...extra,
});

describe('buildEquipmentTree', () => {
  it('nests an item under its kit when both are listed', () => {
    const kit = asset({ id: 1 });
    const radio = asset({ id: 2, name: 'FT-891 #1', category: 'radio', parent: { id: 1, name: 'Go-kit 2' } });
    const tree = buildEquipmentTree([kit, radio]);
    expect(tree.map((r) => r.asset.id)).toEqual([1]);
    expect(tree[0].children.map((r) => r.asset.id)).toEqual([2]);
  });

  it('keeps an item whose kit is filtered out at the top level', () => {
    const radio = asset({ id: 2, category: 'radio', parent: { id: 1, name: 'Go-kit 2' } });
    expect(buildEquipmentTree([radio]).map((r) => r.asset.id)).toEqual([2]);
  });

  it('nests kits inside kits', () => {
    const trailer = asset({ id: 1, name: 'Trailer' });
    const pack = asset({ id: 2, name: 'Backpack', parent: { id: 1, name: 'Trailer' } });
    const radio = asset({ id: 3, category: 'radio', parent: { id: 2, name: 'Backpack' } });
    const tree = buildEquipmentTree([radio, pack, trailer]);
    expect(tree.map((r) => r.asset.id)).toEqual([1]);
    expect(tree[0].children[0].children[0].asset.id).toBe(3);
  });

  it('never hides items caught in a parent loop', () => {
    const a = asset({ id: 1, parent: { id: 2, name: 'b' } });
    const b = asset({ id: 2, parent: { id: 1, name: 'a' } });
    const ids = buildEquipmentTree([a, b]).map((r) => r.asset.id).sort();
    expect(ids).toEqual([1, 2]);
  });
});

describe('the item form', () => {
  it('starts with condition unknown, never good', () => {
    expect(emptyAssetDraft().condition).toBe('unknown');
    expect(conditionColor('unknown')).toBe('default');
  });

  it('sends no holder for an item inside a kit', () => {
    const draft = { ...emptyAssetDraft(5), name: 'Radio', held_by_membership_id: 9, held_since: '2026-12-01', held_note: 'x' };
    const fields = assetFields(draft);
    expect(fields.parent_id).toBe(5);
    expect(fields.held_by_membership_id).toBeNull();
    expect(fields.held_since).toBeNull();
    expect(fields.held_note).toBeNull();
  });

  it('stores blank text as not recorded', () => {
    const fields = assetFields({ ...emptyAssetDraft(), name: '  Radio ', make: '   ' });
    expect(fields.name).toBe('Radio');
    expect(fields.make).toBeNull();
    // No owner chosen: none is sent, so the item starts with no ownership history.
    expect('owner_id' in fields).toBe(false);
    expect('acquired_how' in fields).toBe(false);
  });

  it('sends the first owner and how it came in only when chosen', () => {
    const fields = assetFields({ ...emptyAssetDraft(), name: 'Radio', owner_id: 4, acquired_how: 'purchased', acquired_on: '2026-01-02' });
    expect(fields).toMatchObject({ owner_id: 4, acquired_how: 'purchased', acquired_on: '2026-01-02' });
  });

  it('leaves out fields the viewer was not shown', () => {
    const fields = assetFields({ ...emptyAssetDraft(), name: 'Radio' }, false);
    expect('serial_number' in fields).toBe(false);
    expect('notes' in fields).toBe(false);
    expect('held_note' in fields).toBe(false);
  });

  it('patches only what changed', () => {
    const saved = asset({ category: 'radio', make: 'Yaesu', condition: 'good' });
    const draft = { ...assetDraftFrom(saved), condition: 'needs_repair' as const };
    expect(assetPatch(saved, draft)).toEqual({ condition: 'needs_repair' });
  });

  it('never patches the owner: that changes by a transfer', () => {
    const saved = asset({ category: 'radio' });
    const draft = { ...assetDraftFrom(saved), owner_id: 9, acquired_how: 'donated' as const, name: 'Renamed' };
    expect(assetPatch(saved, draft)).toEqual({ name: 'Renamed' });
  });

  it('never patches where it is or who has it: those change through custody', () => {
    const saved = asset({ category: 'radio' });
    const draft = { ...assetDraftFrom(saved), parent_id: 7, held_by_membership_id: 3, status: 'missing' as const, name: 'Renamed' };
    expect(assetPatch(saved, draft)).toEqual({ name: 'Renamed' });
  });
});

describe('filterEquipment', () => {
  const items = [
    asset({ id: 1, name: 'FT-891 #1', category: 'radio', make: 'Yaesu', condition: 'out_of_service' }),
    asset({ id: 2, name: 'Power supply', category: 'power', status: 'missing' }),
    asset({ id: 3, name: 'Go-kit 2', category: 'kit', holder: { membership_id: 4, name: 'Pat Doe', callsign: 'W1AW' } }),
  ];
  const ids = (query = '', category = '', chip: Parameters<typeof filterEquipment>[1]['chip'] = 'all') =>
    filterEquipment(items, { query, category, chip }).map((a) => a.id);

  it('counts out of service as needing repair', () => expect(ids('', '', 'needs_repair')).toEqual([1]));
  it('filters by status chip and category', () => {
    expect(ids('', '', 'missing')).toEqual([2]);
    expect(ids('', 'kit')).toEqual([3]);
  });
  it('searches make, name and holder', () => {
    expect(ids('yaesu')).toEqual([1]);
    expect(ids('w1aw')).toEqual([3]);
  });
  it('searches the owner name and matches the inventory chip on what the server sent', () => {
    const owned = asset({ id: 6, owner: { id: 1, name: 'Example County EMA', kind: 'agency', archived: false },
      acquisition: { inventory_overdue: true } as never });
    const pick = (query: string, chip: Parameters<typeof filterEquipment>[1]['chip'] = 'all') =>
      filterEquipment([...items, owned], { query, category: '', chip }).map((a) => a.id);
    expect(pick('county ema')).toEqual([6]);
    expect(pick('', 'inventory_due')).toEqual([6]);
  });
  it('matches the custody chips on what the server sent', () => {
    const mine = asset({ id: 4, held_by_me: true, custody: { overdue_since: '2026-12-01' } as never });
    const left = asset({ id: 5, holder_left: true });
    const all = [...items, mine, left];
    const pick = (chip: Parameters<typeof filterEquipment>[1]['chip']) => filterEquipment(all, { query: '', category: '', chip }).map((a) => a.id);
    expect(pick('held_by_me')).toEqual([4]);
    expect(pick('overdue')).toEqual([4]);
    expect(pick('to_recover')).toEqual([5]);
  });
});

describe('chipFromQuery', () => {
  it('reads a known chip and ignores anything else', () => {
    expect(chipFromQuery('overdue')).toBe('overdue');
    expect(chipFromQuery('nonsense')).toBe('all');
    expect(chipFromQuery(null)).toBe('all');
  });
});

describe('makeModelLine', () => {
  it('joins make, model and tag', () => {
    expect(makeModelLine({ make: 'Yaesu', model: 'FT-891', asset_tag: 'ECT-07' })).toBe('Yaesu FT-891 · Tag ECT-07');
    expect(makeModelLine({ make: null, model: null, asset_tag: null })).toBe('');
  });
});

describe('flattenEquipment', () => {
  const item = (id: number, parentId: number | null = null) => (({
    id,
    parent: parentId ? { id: parentId, name: 'kit' } : null
  }) as never);

  it('keeps a kit folded until opened, then lists its contents right after it, one level in', () => {
    const tree = buildEquipmentTree([item(1), item(2, 1), item(3, 2), item(4)]);
    expect(flattenEquipment(tree, () => false).map((r) => [r.asset.id, r.depth, r.inside, r.open])).toEqual([[1, 0, 1, false], [4, 0, 0, false]]);
    expect(flattenEquipment(tree, (id) => id === 1).map((r) => [r.asset.id, r.depth])).toEqual([[1, 0], [2, 1], [4, 0]]);
    expect(flattenEquipment(tree, () => true).map((r) => [r.asset.id, r.depth])).toEqual([[1, 0], [2, 1], [3, 2], [4, 0]]);
  });
});
