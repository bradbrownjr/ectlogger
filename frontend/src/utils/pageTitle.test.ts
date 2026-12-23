import { describe, expect, it } from 'vitest';
import app from '../App.tsx?raw';
import { PAGE_TITLES, pageTitle } from './pageTitle';

describe('browser tab titles', () => {
  it('has words for every page in App.tsx', () => {
    const routes = [...app.matchAll(/path="(\/[^"]*)"/g)].map((match) => match[1]).filter((path) => !path.includes('/pane/'));
    expect(routes.length).toBeGreaterThan(50);
    expect(routes.filter((path) => !PAGE_TITLES.some((page) => page.path === path))).toEqual([]);
  });
  it('says the page, then whose it is', () => {
    expect(pageTitle('/teams/3/roster')).toBe('Roster - ECTLogger');
    expect(pageTitle('/teams/3/roster', 'Example County ARES')).toBe('Roster - Example County ARES - ECTLogger');
  });
  it('lets a thing\'s own page carry its name', () => {
    expect(pageTitle('/teams/3')).toBe('Team - ECTLogger');
    expect(pageTitle('/teams/3', 'Example County ARES')).toBe('Example County ARES - ECTLogger');
  });
  it('takes an address with its own words over one with a number in that place', () => {
    expect(pageTitle('/teams/library')).toBe('Shared library - ECTLogger');
    expect(pageTitle('/teams/3/equipment/owners')).toBe('Equipment owners - ECTLogger');
    expect(pageTitle('/scheduler/create')).toBe('Create a schedule - ECTLogger');
  });
  it('is only the site name anywhere else', () => expect(pageTitle('/nowhere/at/all')).toBe('ECTLogger'));
});
