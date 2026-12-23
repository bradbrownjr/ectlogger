import { describe, expect, it } from 'vitest';
import type { TeamHint } from '../services/teamSetup';
import { hintFor, nextStep, SETUP_STEPS, settingLines, settingText, stepAfter, stepBefore, STRENGTH_LABELS, titleDay, titleSuggestions } from './teamSetup';

describe('setup steps', () => {
  it('opens the first step nobody has answered', () => {
    expect(nextStep([{ key: 'backup_leader', status: 'skipped' }, { key: 'appointment', status: null }, { key: 'programs', status: null }])).toBe('appointment');
    expect(nextStep([{ key: 'backup_leader', status: 'done' }])).toBeUndefined();
  });

  it('walks forward to the summary and back to the first step', () => {
    expect(stepAfter('backup_leader')).toBe('appointment');
    expect(stepAfter('training')).toBeUndefined();
    expect(stepBefore('backup_leader')).toBeUndefined();
    expect(stepBefore('training')).toBe('access');
  });
});

describe('settings in words', () => {
  it.each([
    ['roster_visible_to_members', true, 'Members see the directory'],
    ['roster_visible_to_members', false, 'Staff only'],
    ['tag_board.who_may_open', 'staff', 'Staff'],
    ['retention.tag_whereabouts_days', 90, '90 days'],
    ['retention.tag_whereabouts_days', null, 'Kept'],
    ['review_period_days', null, 'Not set'],
    ['training.start', null, 'Not chosen'],
    ['unit_level_names', ['District', 'Zone'], 'District, Zone'],
    ['timezone', 'America/New_York', 'America/New_York'],
    ['a_new_setting', false, 'Off'],
  ])('%s %s', (key, value, text) => { expect(settingText(key, value)).toBe(text); });

  it('leaves out a setting the server did not send', () => {
    const names = SETUP_STEPS.find((step) => step.key === 'names')!;
    expect(settingLines(names, [{ key: 'timezone', label: 'Team time zone', value: 'UTC' }])).toEqual([{ label: 'Time zone', value: 'UTC' }]);
  });
});

describe('hints', () => {
  it('never calls a delegated choice a requirement', () => {
    expect(STRENGTH_LABELS.delegated).toBe('Your team decides');
    expect(new Set(Object.values(STRENGTH_LABELS)).size).toBe(4);
  });

  it('finds the hint beside a setting, and none for a setting without one', () => {
    const hint = { key: 'x', attaches_to: 'unit_level_names' } as TeamHint;
    expect(hintFor([hint], 'unit_level_names')).toBe(hint);
    expect(hintFor([hint], 'timezone')).toBeUndefined();
  });
});

describe('titles', () => {
  it('suggests ARES titles by the kind of team', () => {
    expect(titleSuggestions('team', ['ares'])[0]).toContain('(EC)');
    expect(titleSuggestions('section', ['ares'])[0]).toContain('(SEC)');
    expect(titleSuggestions('team', ['cert'])).toEqual([]);
  });

  it('never dates a title after the server day or the local day', () => {
    const now = new Date('2026-12-23T02:00:00Z');
    expect(titleDay(now) <= '2026-12-23').toBe(true);
    expect(titleDay(now)).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});
