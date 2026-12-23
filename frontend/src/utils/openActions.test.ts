import { describe, expect, it } from 'vitest';
import { actionDraft, actionFields, actionPatch, holderText, linkPath, movable, retestText } from './openActions';
import { attentionRows } from './teams';
import { describeTeamHistory, historyCategory } from './teamHistory';
import { openActionsTileText } from './teamHome';
import type { OpenAction } from '../services/teamOpenActions';

const pat = { membership_id: 7, name: 'Pat Doe', callsign: 'W1AW', on_team: true };
const action = (extra: Partial<OpenAction> = {}): OpenAction => ({
  id: 1, what: 'Replace the battery', holder: pat, holder_hidden: false, mine: false, due_on: '2027-01-05', overdue: false, source: null,
  link: null, link_hidden: false, created_at: '2026-12-01T00:00:00+00:00', created_by: null, closed_at: null, closed_by: null, closed_how: null,
  retest_on: null, retest_result: null, version: 1, actions: { edit: true, close: true }, ...extra,
});

describe('open actions', () => {
  it('names who has it, when the viewer may know', () => {
    expect(holderText(action())).toBe('Pat Doe \u00b7 W1AW');
    expect(holderText(action({ holder: null }))).toBe('Nobody yet');
    expect(holderText(action({ holder: null, holder_hidden: true }))).toBe('Assigned');
    expect(holderText(action({ holder: { ...pat, on_team: false } }))).toContain('not on the team now');
  });
  it('opens each kind of link where it lives', () => {
    const link = (kind: 'library' | 'activity' | 'callout' | 'kit' | 'radio_plan', item_kind: 'page' | 'link' | null = null) => linkPath(3, { kind, id: 9, title: 'X', item_kind });
    expect(link('library', 'page')).toBe('/teams/3/library/9');
    expect(link('library', 'link')).toBe('/teams/3/library');
    expect(link('activity')).toBe('/teams/3?tab=activities&activity=9');
    expect([link('callout'), link('kit'), link('radio_plan')]).toEqual(['/teams/3/deployments/9', '/teams/3/equipment/9', '/teams/3/radio-plans/9']);
  });
  it('sends only what changed, so a hidden holder or link is kept', () => {
    const hidden = action({ holder: null, holder_hidden: true, link_hidden: true });
    expect(actionPatch(hidden, { ...actionDraft(hidden), due_on: '' })).toEqual({ due_on: null });
    expect(actionPatch(action(), actionDraft(action()))).toEqual({});
    expect(actionFields({ ...actionDraft(), what: ' Test ', source: ' ' })).toEqual({
      what: 'Test', holder_membership_id: null, due_on: null, source: null, link: null, retest_on: null });
  });
  it('words the retest and the tile', () => {
    expect(retestText(action())).toBe('');
    expect(retestText(action({ retest_on: '2027-02-01', retest_result: 'Ran six hours' }))).toBe('Retest Feb 1, 2027: Ran six hours');
    expect(openActionsTileText([])).toBe('None open');
    expect(openActionsTileText([{ overdue: true }, { overdue: false }])).toBe('2 open, 1 overdue');
  });
  it('words the attention rows', () => {
    expect(attentionRows(3, [
      { kind: 'library_confirm', item_id: 4, item_kind: 'file', title: 'Storm plan' }, { kind: 'own_action_overdue', item_id: 5, title: 'Test it', on: '2026-12-01' },
      { kind: 'actions_overdue', count: 1, on: '2026-12-01' },
    ]).map(({ text, to, overdue }) => [text, to, overdue])).toEqual([
      ['Storm plan: confirm you have read it', '/teams/3/library/4', false], ['Test it: was due Dec 1, 2026', '/teams/3/open-actions', true],
      ['1 open action past the due date', '/teams/3/open-actions', true]]);
  });
});

describe('handing over', () => {
  it('counts an item once when they are its owner and deputy', () => {
    const item = { item_id: 1, title: 'Plan', kind: 'page' as const, status: 'adopted' as const, role: 'owner' as const };
    expect(movable({ library: [item, { ...item, role: 'deputy' }], actions: [{ id: 1, what: 'X', due_on: null }] })).toBe('1 library item and 1 open action');
    expect(movable({ library: [], actions: [] })).toBe('');
  });
  it('names the count and each item in the history', () => {
    expect(describeTeamHistory({ action: 'membership.handed_over', details: {
      to: 'W1AW', count: 3, library: [{ title: 'Map', role: 'deputy' }, { title: 'Plan', role: 'owner' }], actions: ['Test it'] } }))
      .toBe('Handed over 3 items to W1AW: Map (deputy); Plan; Test it');
    expect(describeTeamHistory({ action: 'library.adopted', details: { title: 'Plan', number: 2 } })).toBe('Adopted a library item: Plan, version 2');
    expect(historyCategory('open_action.closed')).toBe('actions');
    expect(historyCategory('membership.handed_over')).toBe('members');
  });
});
