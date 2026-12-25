import { describe, expect, it } from 'vitest';
import type { TeamLocation } from '../services/api';
import {
  coordinatesHint, emptyLocationDraft, filterLocations, locationDraftFrom, locationFields, locationsTileText, matchesChip,
  sortLocations, typesInUse,
} from './teamLocations';

const location = (extra: Partial<TeamLocation> = {}): TeamLocation => ({
  id: 1, name: 'Example County EOC', location_type: 'eoc', is_supported: true, archived: false, address: null, coordinates: null,
  notes: null, details: null, backup_power: null, radio_position: null, antenna_options: null, installed_radio: null, radio_capabilities: [], shares_station: null, created_at: null, updated_at: null, version: 1, ...extra,
});

describe('sortLocations', () => {
  const items = [
    location({ id: 1, name: 'riverside School shelter', location_type: 'shelter' }),
    location({ id: 2, name: 'Old Armory', location_type: 'staging', archived: true }),
    location({ id: 3, name: 'Example County EOC', location_type: 'eoc' }),
    location({ id: 4, name: 'Cove Fire Station', location_type: 'fire_station' }),
  ];
  it('sorts by name, ignoring case, with archived last', () => {
    expect(sortLocations(items, 'name').map((l) => l.id)).toEqual([4, 3, 1, 2]);
  });
  it('sorts by type in the order the types are listed, then name, archived still last', () => {
    expect(sortLocations(items, 'type').map((l) => l.id)).toEqual([3, 1, 4, 2]);
  });
  it('does not change the list it is given', () => {
    const before = items.map((l) => l.id);
    sortLocations(items, 'type');
    expect(items.map((l) => l.id)).toEqual(before);
  });
});

describe('filtering', () => {
  const items = [
    location({ id: 1, name: 'Riverside School shelter', location_type: 'shelter', address: '12 Example Rd', details: { Generator: 'Yes' } }),
    location({ id: 2, name: 'Hillside Gym', location_type: 'pod', is_supported: false }),
    location({ id: 3, name: 'Old Armory', archived: true, is_supported: true }),
  ];
  it('splits by status, with archived apart from the rest', () => {
    expect(items.filter((l) => matchesChip(l, 'all')).map((l) => l.id)).toEqual([1, 2]);
    expect(items.filter((l) => matchesChip(l, 'supported')).map((l) => l.id)).toEqual([1]);
    expect(items.filter((l) => matchesChip(l, 'not_supported')).map((l) => l.id)).toEqual([2]);
    expect(items.filter((l) => matchesChip(l, 'archived')).map((l) => l.id)).toEqual([3]);
  });
  it('searches the name, type, address and extra columns, every word', () => {
    expect(filterLocations(items, { query: 'riverside shelter', type: '', chip: 'all' }).map((l) => l.id)).toEqual([1]);
    expect(filterLocations(items, { query: 'example rd', type: '', chip: 'all' }).map((l) => l.id)).toEqual([1]);
    expect(filterLocations(items, { query: 'generator', type: '', chip: 'all' }).map((l) => l.id)).toEqual([1]);
    expect(filterLocations(items, { query: 'pod', type: '', chip: 'all' }).map((l) => l.id)).toEqual([2]);
    expect(filterLocations(items, { query: 'nowhere', type: '', chip: 'all' })).toEqual([]);
  });
  it('narrows by type and lists only the types in use', () => {
    expect(filterLocations(items, { query: '', type: 'pod', chip: 'all' }).map((l) => l.id)).toEqual([2]);
    expect(typesInUse(items)).toEqual(['eoc', 'shelter', 'pod']);
  });
});

describe('the location form', () => {
  it('starts as a shelter the team does not yet support', () => {
    expect(emptyLocationDraft()).toMatchObject({ location_type: 'shelter', is_supported: false });
  });
  it('sends blanks as not recorded and never sends the extra columns', () => {
    const saved = location({ address: ' 12 Example Rd ', details: { Generator: 'Yes' } });
    const fields = locationFields({ ...locationDraftFrom(saved), notes: '  ', coordinates: '' });
    expect(fields).toEqual({
      name: 'Example County EOC', location_type: 'eoc', address: '12 Example Rd', coordinates: null, notes: null, is_supported: true,
      backup_power: null, radio_position: null, antenna_options: null, installed_radio: null, radio_capabilities: [], shares_station: null,
    });
    expect('details' in fields).toBe(false);
  });
  it('warns when coordinates are not readable, and not when they are or are empty', () => {
    expect(coordinatesHint('')).toBe('');
    expect(coordinatesHint('43.1001, -70.2002')).toBe('');
    expect(coordinatesHint('FN43pc')).toBe('');
    expect(coordinatesHint('somewhere nice')).toMatch(/not read as coordinates/i);
  });
});

describe('locationsTileText', () => {
  it('invites before it is read and when the list is empty', () => {
    expect(locationsTileText(undefined)).toBe('Shelters, EOCs and other places');
    expect(locationsTileText({ locations: [], may_see_details: true })).toBe('None yet');
  });
  it('counts open locations and supported ones for staff', () => {
    const list = { locations: [location(), location({ is_supported: false }), location({ archived: true })], may_see_details: true };
    expect(locationsTileText(list)).toBe('2 locations, 1 supported');
  });
  it('tells a member only about the supported ones', () => {
    expect(locationsTileText({ locations: [location(), location()], may_see_details: false })).toBe('2 supported locations');
    expect(locationsTileText({ locations: [location()], may_see_details: false })).toBe('1 supported location');
  });
});
