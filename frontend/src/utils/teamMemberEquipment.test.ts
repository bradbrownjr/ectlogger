import { describe, expect, it } from 'vitest';
import type { TeamEquipmentResponse, TeamStationResponse } from '../services/api';
import {
  alsoUsedByText, categoryLabel, draftFromItem, emptyItem, equipmentReason, itemLine, itemToSend, joinNames,
  needsRepairText, removeItemMessage, sameItems, sharedTexts, stationItemIds, stationSections, takenFromText, usedByText,
} from './teamMemberEquipment';
import { memberReason } from './teamStations';

const item = (over: Partial<TeamEquipmentResponse> = {}): TeamEquipmentResponse => ({
  id: 1, category: 'radio', make_model: 'Yaesu FT-991A', serial: 'SN-0001', note: null, status: 'in_service',
  out_of_service_reason: null, confirmed_on: '2026-12-16', updated_at: null, version: 1, used_by: [], ...over,
});
const station = (id: number, kind: TeamStationResponse['kind'], name = `S${id}`): TeamStationResponse => ({
  id, kind, name, bands: [], modes: [], max_power_watts: null, power_sources: [], backup_hours: null, antenna: null,
  notes: null, status: 'reported', updated_at: null, version: 1,
});

describe('station sections', () => {
  it('groups stations as Home, Vehicles and Deployable, with portable under Deployable', () => {
    const stations = [station(1, 'portable'), station(2, 'home'), station(3, 'deployable'), station(4, 'vehicle')];
    const sections = stationSections(stations);
    expect(sections.map((s) => s.label)).toEqual(['Home', 'Vehicles', 'Deployable']);
    expect(sections[2].stations.map((s) => s.id)).toEqual([1, 3]);
  });

  it('leaves out a section with no stations', () => {
    expect(stationSections([station(1, 'vehicle')]).map((s) => s.label)).toEqual(['Vehicles']);
    expect(stationSections([])).toEqual([]);
  });
});

describe('the equipment list', () => {
  it('reads as category, make and model, and the stations that use it', () => {
    expect(itemLine(item({ used_by: [{ id: 1, name: 'Home station' }, { id: 2, name: 'Go kit' }] })))
      .toBe('Radio · Yaesu FT-991A · used by Home station, Go kit');
    expect(itemLine(item({ category: 'feed_line', make_model: 'LMR-400' }))).toBe('Feed line · LMR-400');
    expect(categoryLabel('power_supply')).toBe('Power supply');
  });

  it('names a list in words', () => {
    expect(joinNames(['Home station'])).toBe('Home station');
    expect(joinNames(['Home station', 'Go kit'])).toBe('Home station and Go kit');
    expect(joinNames(['A', 'B', 'C'])).toBe('A, B and C');
  });

  it('says which stations an item comes off when it is removed', () => {
    expect(removeItemMessage(item())).toBe('It comes off your equipment list.');
    expect(removeItemMessage(item({ used_by: [{ id: 1, name: 'Go kit' }] })))
      .toBe('It is used by Go kit. It comes off that station too, and their tests may need repeating.');
    expect(removeItemMessage(item({ used_by: [{ id: 1, name: 'Home station' }, { id: 2, name: 'Go kit' }] })))
      .toBe('It is used by Home station and Go kit. It comes off those stations too, and their tests may need repeating.');
  });
});

describe('what an item form sends', () => {
  it('trims, nulls blanks, and drops the reason of an item in service', () => {
    const draft = { ...emptyItem(), make_model: '  Yaesu FT-991A ', serial: ' ', note: 'Bought used', out_of_service_reason: 'old reason' };
    expect(itemToSend(draft)).toEqual({
      category: 'radio', make_model: 'Yaesu FT-991A', note: 'Bought used', status: 'in_service', out_of_service_reason: null, serial: null,
    });
    expect(itemToSend({ ...draft, status: 'out_of_service', out_of_service_reason: ' Final amp ' }).out_of_service_reason)
      .toBe('Final amp');
  });

  it('leaves the serial out when the viewer cannot set it', () => {
    expect('serial' in itemToSend(emptyItem(), false)).toBe(false);
  });

  it('fills the edit form from the item, a missing serial as blank', () => {
    expect(draftFromItem(item({ serial: undefined, note: 'x' })).serial).toBe('');
    expect(draftFromItem(item()).serial).toBe('SN-0001');
  });
});

describe('what deploying costs', () => {
  const line = { station_id: 1, station: 'Go kit', kind: 'deployable' as const, items: ['Yaesu FT-991A', 'Laptop'] };

  it('words each derived line', () => {
    expect(takenFromText({ ...line, station: 'Home station', kind: 'home' })).toBe('Taken from Home station: Yaesu FT-991A, Laptop');
    expect(usedByText(line)).toBe('Used by Go kit: Yaesu FT-991A, Laptop. When Go kit is deployed, this station is without them.');
    expect(usedByText({ ...line, items: ['Yaesu FT-991A'] }))
      .toBe('Used by Go kit: Yaesu FT-991A. When Go kit is deployed, this station is without it.');
    expect(alsoUsedByText({ ...line, station: 'Truck' })).toBe('Also used by Truck: Yaesu FT-991A, Laptop');
  });

  it('lists the lines in order and none for a station that shares nothing', () => {
    expect(sharedTexts(station(1, 'home'))).toEqual([]);
    const texts = sharedTexts({
      shared: { taken_from: [line], used_by: [{ ...line, station_id: 2, station: 'Kit B' }], also_used_by: [{ ...line, station_id: 3, station: 'Truck' }] },
    });
    expect(texts.map((t) => t.key)).toEqual(['taken-1', 'used-2', 'also-3']);
  });

  it('flags the out-of-service items a station uses', () => {
    const broken = { id: 1, category: 'radio' as const, make_model: 'Yaesu FT-991A', status: 'out_of_service' as const, out_of_service_reason: null };
    const fine = { ...broken, id: 2, make_model: 'Laptop', status: 'in_service' as const };
    expect(needsRepairText({ equipment: [broken, fine] })).toBe('Needs repair: Yaesu FT-991A');
    expect(needsRepairText({ equipment: [fine] })).toBeNull();
    expect(needsRepairText({})).toBeNull();
    expect(stationItemIds({ equipment: [broken, fine] })).toEqual([1, 2]);
    expect(stationItemIds(null)).toEqual([]);
    expect(sameItems([1, 2], [2, 1])).toBe(true);
    expect(sameItems([1], [1, 2])).toBe(false);
  });
});

describe('the search names an out-of-service item', () => {
  it('words the reason and adds it to the member line', () => {
    expect(equipmentReason(['Yaesu FT-991A'])).toBe('equipment out of service: Yaesu FT-991A');
    expect(equipmentReason(undefined)).toBe('');
    const reason = memberReason({
      membership_id: 1, group: 'needs_confirmation', training: null, lines: [{
        result: 'confirm', stations: [{ id: 1, name: 'Home', kind: 'home', combination_ids: [] }], missing: [], unstated: [],
        no_combination: false, lists_only: false, from_lists: false, test: null, changed: [], equipment: ['Yaesu FT-991A'],
      }],
    });
    expect(reason).toBe('Home (home): equipment out of service: Yaesu FT-991A');
  });
});
