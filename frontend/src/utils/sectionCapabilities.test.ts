import { describe, expect, it } from 'vitest';
import type { CapabilityCell, CapabilityEoc } from '../services/sectionCapabilities';
import { cellWord, memberDetail } from './sectionCapabilities';

const counts = (reported = 0, tested = 0, needs_confirmation = 0, not_stated = 0) => ({ reported, tested, needs_confirmation, not_stated });
const eoc = (status: CapabilityEoc['status']): CapabilityEoc => ({ name: 'North EOC', status, backup_power: null, lines: [] });
const cell = (members: CapabilityCell['members'], ...eocs: CapabilityEoc[]): CapabilityCell => ({ members, eocs });

describe('cellWord', () => {
  it('gives the best answer from members or EOCs', () => {
    expect(cellWord(cell(counts(3, 1)), 'shared', false)).toBe('Tested');
    expect(cellWord(cell(counts(3), eoc('tested')), 'shared', false)).toBe('Tested');
    expect(cellWord(cell(counts(3), eoc('not_sure')), 'shared', false)).toBe('Reported');
    expect(cellWord(cell(counts(0, 0, 2)), 'shared', false)).toBe('Not sure');
    expect(cellWord(cell(counts(0, 0, 0, 4), eoc('not_stated')), 'shared', false)).toBe('None');
  });

  it('shows a dash, never None, for a county that shares nothing', () => {
    expect(cellWord(cell(null), 'no_team', false)).toBe('-');
    expect(cellWord({ members: null, eocs: null }, 'not_shared', false)).toBe('-');
    expect(cellWord(cell(null, eoc('reported')), 'no_team', false)).toBe('Reported');
  });

  it('counts only worked tests with Tested only on', () => {
    expect(cellWord(cell(counts(3, 1)), 'shared', true)).toBe('Tested');
    expect(cellWord(cell(counts(3, 0, 1), eoc('not_sure')), 'shared', true)).toBe('None');
    expect(cellWord(cell(null, eoc('reported')), 'no_team', true)).toBe('-');
  });
});

describe('memberDetail', () => {
  it('leaves out what is zero', () => {
    expect(memberDetail(counts(3, 1, 1), 'shared')).toBe('3 reported, 1 tested, 1 not sure');
    expect(memberDetail(counts(), 'shared')).toBe('None reported');
    expect(memberDetail(counts(0, 0, 0, 2), 'shared')).toBe('None reported, 2 not stated');
    expect(memberDetail(null, 'no_team')).toBe('No team on ECTLogger');
  });
});
