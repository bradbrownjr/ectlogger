import { describe, expect, it } from 'vitest';
import { sortTeams } from './teams';

const teams = [
  { name: 'Zulu', region: null, member_count: 4 },
  { name: 'Bravo', region: 'West', member_count: 7 },
  { name: 'Alpha', region: 'West', member_count: 7 },
  { name: 'Charlie', region: 'East', member_count: 1 },
  { name: 'Delta', region: '', member_count: 2 },
];

describe('sortTeams', () => {
  it('sorts by name without changing the input', () => {
    expect(sortTeams(teams, 'name').map((team) => team.name)).toEqual(['Alpha', 'Bravo', 'Charlie', 'Delta', 'Zulu']);
    expect(teams[0].name).toBe('Zulu');
  });
  it('sorts by member count with names breaking ties', () => {
    expect(sortTeams(teams, 'size').map((team) => team.name)).toEqual(['Alpha', 'Bravo', 'Zulu', 'Delta', 'Charlie']);
  });
  it('sorts by region, then name, with missing regions last', () => {
    expect(sortTeams(teams, 'region').map((team) => team.name)).toEqual(['Charlie', 'Alpha', 'Bravo', 'Delta', 'Zulu']);
  });
});
