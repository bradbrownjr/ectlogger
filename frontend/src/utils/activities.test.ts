import { AxiosError, AxiosHeaders } from 'axios';
import { describe, expect, it } from 'vitest';
import type { Elsewhere } from '../services/teamTagBoards';
import { activityAddress, activityPath, alreadyOpenQuestion, elsewhereIn, kindLabel, moveQuestion, onRosterIn, openActivitiesIn, openFor } from './activities';

const refused = (detail: unknown, status = 409) => {
  const config = { headers: new AxiosHeaders() };
  return new AxiosError('refused', undefined, config, undefined, { status, data: { detail }, statusText: '', headers: {}, config });
};

describe('addresses', () => {
  it('spells an activity one way, and takes nothing but a number', () => {
    expect(activityPath('3', '12')).toBe('/teams/3?tab=activities&activity=12');
    expect(activityPath(3)).toBe('/teams/3?tab=activities');
    expect(activityPath('3', '1&x=2')).toBe('/teams/3?tab=activities');
  });
  it('still opens the links and printed QR codes of the old spelling', () => {
    const at = (query: string) => activityAddress(new URLSearchParams(query));
    expect(at('tab=activities&activity=12')).toEqual({ onTab: true, id: 12 });
    expect(at('tab=board&board=12')).toEqual({ onTab: true, id: 12 });
    expect(at('tab=board')).toEqual({ onTab: true, id: undefined });
    expect(at('')).toEqual({ onTab: false, id: undefined });
    expect(at('tab=activities&activity=x')).toEqual({ onTab: true, id: undefined });
  });
});

describe('what the list says', () => {
  it('names an activity started before there were kinds', () => {
    expect(kindLabel(null)).toBe('Activity');
    expect(kindLabel('work_session')).toBe('Work session');
  });
  it('says how long one has been open', () => {
    const start = '2026-12-23T09:00:00-05:00';
    const after = (minutes: number) => openFor(start, Date.parse(start) + minutes * 60000);
    expect(after(0)).toBe('Just started');
    expect(after(59)).toBe('Open 59 min');
    expect(after(60)).toBe('Open 1 h');
    expect(after(135)).toBe('Open 2 h 15 min');
    expect(after(1440)).toBe('Open 1 day');
    expect(after(2900)).toBe('Open 2 days');
  });
});

describe('questions', () => {
  const there: Elsewhere = { activity: 'Saturday shelter drill', state: 'in', reference: 'abc', held_equipment: [], equipment_note: null };
  it('names the other activity to those who may know, and not to others', () => {
    expect(moveQuestion(there, 'in')).toBe("You're still in at Saturday shelter drill. Tag out there and tag in here?");
    expect(moveQuestion({ ...there, state: 'en_route' }, 'in', 'Morgan')).toBe('Morgan is still en route to Saturday shelter drill. Tag out there and tag in here?');
    expect(moveQuestion({ ...there, activity: null, state: null }, 'en_route', 'Morgan'))
      .toBe('Morgan is still tagged in at another activity. Tag out there and report en route to this one?');
    expect(moveQuestion(null, 'in')).toBe("You're no longer in at the other activity. Tag in here?");
  });
  it('asks about one open activity by name', () => {
    expect(alreadyOpenQuestion([{ id: 1, name: 'Drill night', kind: 'drill' }])).toBe('Drill night is already open. Go to it, or start another?');
    expect(alreadyOpenQuestion([{ id: 1, name: 'A', kind: null }, { id: 2, name: 'B', kind: null }])).toBe('These are already open. Go to one, or start another?');
  });
  it('finds the members a guest may be', () => {
    const members = [{ membership_id: 4, name: 'Morgan Lee', callsign: null }];
    expect(onRosterIn(refused({ message: 'x', on_roster: members }))).toEqual(members);
    expect(onRosterIn(refused('Another reason.'))).toBeUndefined();
  });
  it('tells the two refusals from every other error', () => {
    expect(elsewhereIn(refused({ message: 'x', elsewhere: there }))).toEqual(there);
    expect(elsewhereIn(refused({ message: 'x', elsewhere: null }))).toBeNull();
    expect(elsewhereIn(refused('This person already has an open tag.'))).toBeUndefined();
    expect(elsewhereIn(refused({ elsewhere: there }, 422))).toBeUndefined();
    expect(elsewhereIn(new Error('offline'))).toBeUndefined();
    expect(openActivitiesIn(refused({ message: 'x', open_activities: [] }))).toEqual([]);
    expect(openActivitiesIn(refused({ message: 'x', elsewhere: null }))).toBeUndefined();
  });
});
