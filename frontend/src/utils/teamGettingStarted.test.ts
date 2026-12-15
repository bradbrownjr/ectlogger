import { describe, expect, it } from 'vitest';
import type { TeamGettingStartedStep } from '../services/api';
import { hide, hideKey, isHidden, showGettingStarted, splitSteps, stepInfo, stepsRemaining } from './teamGettingStarted';

const steps = (...done: boolean[]): TeamGettingStartedStep[] => {
  const keys: TeamGettingStartedStep['key'][] = ['add_members', 'invite_members', 'name_manager', 'add_library'];
  return done.map((d, i) => ({ key: keys[i], done: d }));
};

const memory = () => {
  const data = new Map<string, string>();
  return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => { data.set(k, v); } };
};

describe('getting started', () => {

  it('counts what is left and shows until none is', () => {
    expect(stepsRemaining(steps(true, false, false))).toBe(2);
    expect(showGettingStarted(steps(true, false), false)).toBe(true);
    expect(showGettingStarted(steps(true, true), false)).toBe(false);
    expect(showGettingStarted([], false)).toBe(false);
  });

  it('splits the steps into the ones to do and the titles of the finished ones', () => {
    const { todo, doneTitles } = splitSteps(steps(true, false, true), 5);
    expect(todo.map((step) => step.key)).toEqual(['invite_members']);
    expect(doneTitles).toEqual(['Add your members', 'Name a roster manager or second administrator']);
    expect(splitSteps(steps(false), 5).doneTitles).toEqual([]);
  });

  it('stays hidden once an administrator hides it, for that team and account only', () => {
    const store = memory();
    const use = () => store;
    expect(isHidden(5, 1, use)).toBe(false);
    hide(5, 1, use);
    expect(isHidden(5, 1, use)).toBe(true);
    expect(isHidden(5, 2, use)).toBe(false);
    expect(isHidden(6, 1, use)).toBe(false);
    expect(showGettingStarted(steps(false), isHidden(5, 1, use))).toBe(false);
    expect(hideKey(5, 1)).not.toBe(hideKey(5, 2));
  });

  it('treats unavailable storage as not hidden', () => {
    const broken = () => { throw new Error('blocked'); };
    expect(isHidden(5, 1, broken)).toBe(false);
    expect(() => hide(5, 1, broken)).not.toThrow();
  });

  it('links every step to the page where it is done', () => {
    expect(stepInfo('name_manager', 7).links[0].to).toBe('/teams/7/manage?tab=permissions');
    expect(stepInfo('link_section', 7).links[0].to).toBe('/teams/7/manage?tab=section');
    expect(stepInfo('add_library', 7).links[0].to).toBe('/teams/7/library');
    expect(stepInfo('add_agency', 7)).toMatchObject({ title: 'Add the agency you serve', links: [{ to: '/teams/7/agencies' }] });
    expect(stepInfo('choose_training', 7)).toMatchObject({ title: 'Choose your training courses', links: [{ to: '/teams/7/manage?tab=training' }] });
    expect(stepInfo('add_members', 7).links.map((l) => l.to)).toEqual(['/teams/7/roster/import', '/teams/7/roster']);
  });
});
