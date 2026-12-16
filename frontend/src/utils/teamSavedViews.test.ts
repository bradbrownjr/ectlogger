import { describe, expect, it } from 'vitest';
import type { TeamSavedView, TeamStationSearch } from '../services/api';
import {
  needsUpdateNotice, questionChanged, questionToSave, requirementText, savedByLine, savedViewFromParam, savedViewParam, searchFromSaved, searchSummary,
  viewDefinition, viewForSaved, viewNameProblem,
} from './teamSavedViews';
import { emptyRequirement, emptySearch } from './teamStations';
import { describeTeamHistory, historyCategory } from './teamHistory';

const line = (part: Partial<ReturnType<typeof emptyRequirement>>) => ({ ...emptyRequirement(), ...part });
const search = (part: Partial<TeamStationSearch>): TeamStationSearch => ({ ...emptySearch(), ...part });
const saved = (part: Partial<TeamSavedView> = {}): TeamSavedView => ({
  id: 7, name: 'HF net control', builtin: 'deployable', search: null, saved_by: 'KC1ABC', saved_at: '2026-12-16T15:00:00+00:00',
  updated_at: null, version: 1, can_change: true, ...part,
});

describe('saved view summary', () => {
  it('words one requirement line', () => {
    expect(requirementText(line({ kinds: ['portable', 'vehicle'], band: '2m', mode: 'FM voice', power: 'battery', min_watts: 50 })))
      .toBe('Portable or Vehicle, 2m, FM voice, battery power, at least 50 W');
    expect(requirementText(line({ function: 'net_control' }))).toBe('Voice net control');
    expect(requirementText(line({}))).toBe('Any station');
  });

  it('words a one-line search without a join', () => {
    expect(searchSummary(search({ lines: [line({ band: '40m', mode: 'SSB' })] }))).toBe('40m, SSB.');
  });

  it('joins several lines by all or any and adds the options', () => {
    const lines = [line({ band: '2m', mode: 'FM voice' }), line({ band: '40m', mode: 'SSB' })];
    expect(searchSummary(search({ lines }))).toBe('All of: 2m, FM voice; 40m, SSB.');
    expect(searchSummary(search({ lines, join: 'any', tested: true, include: ['reserve', 'trainee'], training: 'checked' })))
      .toBe('Any of: 2m, FM voice; 40m, SSB. Tested only. Also searching reserve and trainees. Required training: checked by staff.');
    expect(searchSummary(search({ lines: [line({ band: '2m' })], reviewed: true, tested: true, include: ['trainee'] })))
      .toBe('2m. Reviewed only. Also searching trainees.');
    expect(searchSummary(search({ lines: [line({ band: '2m' })], training: 'recorded' }))).toBe('2m. Required training: recorded.');
  });

  it('says nothing for no search or an empty one', () => {
    expect(searchSummary(null)).toBeNull();
    expect(searchSummary(emptySearch())).toBeNull();
    expect(viewDefinition('Active and willing to deploy', null)).toBe('Active and willing to deploy');
  });

  it('puts the built-in caption before the question', () => {
    expect(viewDefinition('Reserve members', search({ lines: [line({ band: '2m' })] }))).toBe('Reserve members; 2m.');
  });

  it('names who saved it and when', () => {
    expect(savedByLine(saved(), true)).toBe('Saved by KC1ABC, Dec 16, 2026');
    expect(savedByLine(saved({ saved_by: null }), true)).toBe('Saved Dec 16, 2026');
  });
});

describe('saved view links', () => {
  const views = [saved({ id: 7 }), saved({ id: 12, name: 'Other' })];
  it('opens a saved view by its id', () => {
    expect(savedViewParam(12)).toBe('saved-12');
    expect(savedViewFromParam('saved-12', views)?.name).toBe('Other');
  });
  it('falls back for a deleted, unknown or malformed id', () => {
    expect(savedViewFromParam('saved-99', views)).toBeNull();
    expect(savedViewFromParam('saved-', views)).toBeNull();
    expect(savedViewFromParam('saved-0', views)).toBeNull();
    expect(savedViewFromParam('saved-7x', views)).toBeNull();
    expect(savedViewFromParam('saved--1', views)).toBeNull();
    expect(savedViewFromParam('deployable', views)).toBeNull();
    expect(savedViewFromParam(null, views)).toBeNull();
  });
});

describe('opening and changing a saved view', () => {
  it('opens on All when this roster does not offer the built-in view', () => {
    expect(viewForSaved({ builtin: 'review_overdue' }, null, false)).toBe('all');
    expect(viewForSaved({ builtin: 'review_overdue' }, 365, false)).toBe('review_overdue');
    expect(viewForSaved({ builtin: 'training' }, null, false)).toBe('all');
    expect(viewForSaved({ builtin: 'training' }, null, true)).toBe('training');
    expect(viewForSaved({ builtin: 'reserve' }, null, false)).toBe('reserve');
  });

  it('fills the search with the view, or one empty line', () => {
    expect(searchFromSaved({ search: null }).lines).toHaveLength(1);
    const filled = searchFromSaved({ search: search({ lines: [line({ band: '2m' })], join: 'any' }) });
    expect(filled.lines[0].band).toBe('2m');
    expect(filled.join).toBe('any');
    expect(searchFromSaved({ search: search({ lines: [], training: 'recorded' }) }).lines).toHaveLength(1);
  });

  it('sees a changed question, and ignores empty lines and spelling order', () => {
    const view = saved({ builtin: 'reserve', search: search({ lines: [line({ kinds: ['home', 'vehicle'], band: '2m' })] }) });
    expect(questionChanged(view, 'reserve', search({ lines: [line({ kinds: ['vehicle', 'home'], band: '2m' }), line({})] }))).toBe(false);
    expect(questionChanged(view, 'all', search({ lines: [line({ kinds: ['home', 'vehicle'], band: '2m' })] }))).toBe(true);
    expect(questionChanged(view, 'reserve', search({ lines: [line({ band: '2m' })] }))).toBe(true);
    expect(questionChanged(view, 'reserve', search({ lines: [line({ kinds: ['home', 'vehicle'], band: '2m' })], tested: true }))).toBe(true);
    expect(questionChanged(saved({ builtin: 'all', search: null }), 'all', emptySearch())).toBe(false);
    expect(questionChanged(saved({ builtin: 'all', search: null }), 'all', search({ lines: [line({ band: '2m' })] }))).toBe(true);
  });

  it('saves no search when it asks nothing', () => {
    expect(questionToSave('reserve', emptySearch())).toEqual({ builtin: 'reserve', search: null });
    expect(questionToSave('all', search({ lines: [line({ band: '2m' }), line({})] })).search?.lines).toHaveLength(1);
  });
});

describe('saved view names', () => {
  const others = [{ name: 'HF net control' }];
  it('wants a name of at most 60 characters, unique in the team whatever its case', () => {
    expect(viewNameProblem('  ', others)).toBe('Enter a name for the view.');
    expect(viewNameProblem('x'.repeat(61), others)).toBe('A view name is at most 60 characters.');
    expect(viewNameProblem('x'.repeat(60), others)).toBe('');
    expect(viewNameProblem('hf  NET control', [])).toBe('');
    expect(viewNameProblem('hf NET control', others)).toBe('This team already has a view with that name.');
    expect(viewNameProblem('VHF', others)).toBe('');
  });
});

describe('saved view history', () => {
  it('words the three actions with the name only', () => {
    expect(describeTeamHistory({ action: 'team.view_saved', details: { name: 'HF net control' } })).toBe('Saved a roster view: HF net control');
    expect(describeTeamHistory({ action: 'team.view_deleted', details: { name: 'HF net control' } })).toBe('Deleted a saved roster view: HF net control');
    expect(describeTeamHistory({ action: 'team.view_changed', details: { name: 'Nets', was: 'HF net control' } }))
      .toBe('Changed a saved roster view: HF net control to Nets');
    expect(historyCategory('team.view_saved')).toBe('members');
  });
});

describe('a view whose search no longer fits', () => {
  it('tells whoever can change it what to do, and others who to ask', () => {
    expect(needsUpdateNotice(saved())).toBeNull();
    expect(needsUpdateNotice(saved({ needs_update: true }))).toBe("This view's search no longer fits the current search options. Open the search, adjust it and choose Save changes.");
    expect(needsUpdateNotice(saved({ needs_update: true, can_change: false }))).toBe('This view needs updating by whoever saved it.');
  });
});
