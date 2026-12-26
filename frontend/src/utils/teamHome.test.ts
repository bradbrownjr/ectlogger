import { describe, expect, it } from 'vitest';
import { activitiesTileText, agenciesTileText, equipmentTileText, libraryTileText, rosterTileText } from './teamHome';

const asset = (status: string, condition = 'good', retired = false) => (({
  status,
  condition,
  retired
}) as never);

describe('team home tiles', () => {
  it('counts members', () => {
    expect(rosterTileText(6)).toBe('6 members');
    expect(rosterTileText(1)).toBe('1 member');
    expect(rosterTileText(undefined)).toBe('Who is on the team');
    expect(activitiesTileText([{ closed_at: null }, { closed_at: '2026-12-01' }])).toBe('1 open now');
    expect(activitiesTileText([{ closed_at: '2026-12-01' }])).toBe('Meetings, drills and activations');
    expect(activitiesTileText(undefined)).toBe('Meetings, drills and activations');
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

  it('counts agencies not archived and their contacts', () => {
    const agency = (contacts: number, archived = false) => (({
      archived,
      contacts: Array.from({ length: contacts })
    }) as never);
    expect(agenciesTileText([agency(2), agency(3), agency(4, true)])).toBe('2 agencies, 5 contacts');
    expect(agenciesTileText([agency(1)])).toBe('1 agency, 1 contact');
    expect(agenciesTileText([agency(0)])).toBe('1 agency');
    expect(agenciesTileText([agency(2, true)])).toBe('None yet');
    expect(agenciesTileText([])).toBe('None yet');
    expect(agenciesTileText(undefined)).toBe('Who the team works for');
  });
});
