import { describe, expect, it } from 'vitest';
import { equipmentTileText, libraryTileText, membersTileText, netsTileText } from './teamHome';

const asset = (status: string, condition = 'good', retired = false) => ({ status, condition, retired }) as never;

describe('team home tiles', () => {
  it('counts members', () => {
    expect(membersTileText(6)).toBe('6 members');
    expect(membersTileText(1)).toBe('1 member');
    expect(membersTileText(undefined)).toBe('Who is on the team');
  });

  it('counts library items and reviews due', () => {
    const items = [{ review_on: '2026-01-01' }, { review_on: '2027-01-01' }, { review_on: null }, { review_on: null }];
    expect(libraryTileText(items, '2026-12-10')).toBe('4 items, 1 review due');
    expect(libraryTileText([{ review_on: null }], '2026-12-10')).toBe('1 item');
    expect(libraryTileText([], '2026-12-10')).toBe('No items yet');
    expect(libraryTileText(undefined)).toBe('Manuals, procedures and checklists');
  });

  it('counts equipment, flags missing and repair once each, and skips retired', () => {
    const items = [asset('in_service'), asset('missing', 'unknown'), asset('out_for_repair', 'needs_repair'),
      asset('in_service', 'out_of_service'), asset('in_service', 'good', true)];
    expect(equipmentTileText(items)).toBe('4 items, 1 missing, 2 need repair');
    expect(equipmentTileText([asset('in_service')])).toBe('1 item');
    expect(equipmentTileText([asset('in_service', 'good', true)])).toBe('No equipment yet');
  });

  it('words the linked nets', () => {
    expect(netsTileText({ nets: [], schedules: [] })).toBe('No nets yet');
    expect(netsTileText({ nets: [{}, {}] as never, schedules: [{}] as never })).toBe('1 schedule, 2 recent nets');
    expect(netsTileText({ nets: [{}] as never, schedules: [] })).toBe('1 recent net');
  });
});
