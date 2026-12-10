import { describe, expect, it } from 'vitest';
import {
  exportKinds, filenameFromDisposition, groupExportColumns, memberCountLabel, selectedExportFields,
} from './teamExport';

const available = [
  { key: 'name', label: 'Name', group: 'identity' },
  { key: 'stage', label: 'Stage', group: 'roster' },
  { key: 'email', label: 'Email', group: 'contact' },
  { key: 'address', label: 'Street address', group: 'address' },
  { key: 'callsign', label: 'Callsign', group: 'identity' },
  { key: 'custom:shirt_size', label: 'Shirt size', group: 'team_fields' },
];

describe('exportKinds', () => {
  it('offers the full roster first and only what the viewer may download', () => {
    expect(exportKinds({ export_directory: true, export_staff_roster: true })).toEqual(['staff', 'directory']);
    expect(exportKinds({ export_directory: true, export_staff_roster: false })).toEqual(['directory']);
    expect(exportKinds({ export_directory: false, export_staff_roster: false })).toEqual([]);
  });
});

describe('groupExportColumns', () => {
  it('puts columns under their group heading in a fixed order', () => {
    const groups = groupExportColumns(available.map((column) => ({ ...column })));
    expect(groups.map((group) => group.label)).toEqual(['Identity', 'Membership', 'Contact', 'Address', 'Team fields']);
    expect(groups[0].columns.map((column) => column.key)).toEqual(['name', 'callsign']);
  });

  it('keeps an unknown group, after the known ones', () => {
    const groups = groupExportColumns([{ key: 'x', label: 'X', group: 'future' }, ...available.map((column) => ({ ...column }))]);
    expect(groups[groups.length - 1].group).toBe('future');
  });
});

describe('selectedExportFields', () => {
  it('follows the offered order, not the order of ticking', () => {
    expect(selectedExportFields(available, new Set(['address', 'name', 'stage']))).toEqual(['name', 'stage', 'address']);
    expect(selectedExportFields(available, new Set())).toEqual([]);
  });
});

describe('memberCountLabel', () => {
  it('says member for one and members otherwise', () => {
    expect([0, 1, 2].map(memberCountLabel)).toEqual(['0 members', '1 member', '2 members']);
  });
});

describe('filenameFromDisposition', () => {
  it('reads the name the server chose', () => {
    expect(filenameFromDisposition('attachment; filename="county-staff-2026-12-09.csv"', 'x.csv')).toBe('county-staff-2026-12-09.csv');
  });
  it('falls back when the header is missing or carries a path', () => {
    expect(filenameFromDisposition(undefined, 'roster.csv')).toBe('roster.csv');
    expect(filenameFromDisposition('attachment', 'roster.csv')).toBe('roster.csv');
    expect(filenameFromDisposition('attachment; filename="../etc/passwd"', 'roster.csv')).toBe('roster.csv');
  });
});
