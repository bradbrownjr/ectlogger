import { describe, expect, it } from 'vitest';
import {
  buildMergeRequest, differingFields, displayValue, duplicateGroups, frequencyLabel, sideUsed,
} from './frequencyMerge';

// Production's #35 and #50: the same repeater, the newer one with its offset and tone.
const old = { id: 35, frequency: '146.700', mode: 'FM', description: 'K1JEK - Northwood, NH' };
const copy = { id: 50, frequency: '146.700', mode: 'FM', description: 'K1JEK - Northwood, NH', offset: '-0.600', tx_tone: '88.5' };

describe('differingFields', () => {
  it('lists only the fields that differ, a blank against a value included', () => {
    expect(differingFields(old, copy)).toEqual(['offset', 'tx_tone']);
  });

  it('treats null, missing and spaces alike', () => {
    expect(differingFields({ ...old, network: null }, { ...old, network: '  ', description: ' K1JEK - Northwood, NH ' })).toEqual([]);
  });
});

describe('sideUsed and buildMergeRequest', () => {
  it("fills the kept entry's blank from the other entry until a side is tapped", () => {
    expect(sideUsed(old, copy, 'offset', {})).toBe('drop');
    expect(sideUsed(old, copy, 'offset', { offset: 'keep' })).toBe('keep');
    // The other way round, the kept entry's value wins over the other's blank.
    expect(sideUsed(copy, old, 'offset', {})).toBe('keep');
    expect(sideUsed(copy, old, 'offset', { offset: 'drop' })).toBe('drop');
  });

  it('keeps the kept value when both have one and nothing is tapped', () => {
    expect(sideUsed(old, { ...old, description: 'K1JEK Northwood' }, 'description', {})).toBe('keep');
  });

  it('sends a side for every differing field and ignores picks on shared ones', () => {
    expect(sideUsed(old, copy, 'description', { description: 'drop' })).toBe('keep');
    expect(buildMergeRequest(old, copy, { description: 'drop', tx_tone: 'keep' })).toEqual({
      keep_id: 35, drop_id: 50, choices: { offset: 'drop', tx_tone: 'keep' },
    });
  });
});

describe('labels', () => {
  it('names an entry the way the list shows it', () => {
    expect(frequencyLabel(copy)).toBe('146.700 FM −0.600 PL 88.5 (K1JEK - Northwood, NH)');
    expect(frequencyLabel({ id: 2, mode: 'DMR', network: 'NEDECN', talkgroup: '759' })).toBe('NEDECN DMR TG 759');
  });

  it('shows a blank as None and N/W in words', () => {
    expect(displayValue(old, 'offset')).toBe('None');
    expect(displayValue({ ...old, bandwidth: 'W' }, 'bandwidth')).toBe('Wide');
  });
});

describe('duplicateGroups', () => {
  it('counts each group once', () => {
    expect(duplicateGroups([
      { id: 35, possible_duplicate_ids: [50] },
      { id: 50, possible_duplicate_ids: [35] },
      { id: 44, possible_duplicate_ids: [45] },
      { id: 45, possible_duplicate_ids: [44] },
      { id: 3, possible_duplicate_ids: [] },
    ])).toEqual([[35, 50], [44, 45]]);
  });
});
