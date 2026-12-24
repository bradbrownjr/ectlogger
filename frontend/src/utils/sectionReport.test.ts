import { describe, expect, it } from 'vitest';
import type { SectionCounty } from '../services/sectionReport';
import type { ReportValueKey } from '../services/teamReport';
import { countyFigure, incompleteText, readValues, typedPositions, typedValues } from './sectionReport';

const county = (status: SectionCounty['status'], values: Partial<Record<ReportValueKey, number | null>> = {}): SectionCounty => ({
  county_id: 1, team_id: null, name: 'York', status, at: null, values: values as SectionCounty['values'],
  reporter: '', activity_details: '', comments: '', entry_version: 0,
});

describe('incompleteText', () => {
  const four = [county('reported'), county('waiting'), county('no_report'), county('vacant')];
  it('names the counties the totals lack, and leaves out one with no EC', () => {
    expect(incompleteText({ counties: four, missing: ['Oxford', 'York'], vacant: ['Waldo'] }))
      .toBe('Incomplete: 2 of 3 counties are not in the figures. Missing: Oxford and York.');
  });
  it('is empty when every awaited county reported', () => {
    expect(incompleteText({ counties: four, missing: [], vacant: ['Waldo'] })).toBe('');
  });
});

describe('countyFigure', () => {
  it('never shows a missing figure as 0', () => {
    expect(countyFigure(county('reported', { members: 0 }), 'members')).toBe('0');
    expect(countyFigure(county('reported', { members: null }), 'members')).toBe('Not given');
    expect(countyFigure(county('waiting', { members: null }), 'members')).toBe('Not submitted yet');
  });
});

describe('typing in a county', () => {
  it('sends only the boxes that hold a figure, and keeps a typed 0', () => {
    expect(readValues({ members: '12', net_sessions: ' ', count_8: '0', hours_8: '3.5' }))
      .toEqual({ values: { members: 12, count_8: 0, hours_8: 3.5 }, wrong: [] });
  });
  it('points at a box it cannot read', () => {
    expect(readValues({ members: '1.5', hours_8: 'two' }).wrong).toEqual(['members', 'hours_8']);
  });
  it('starts from what was entered before', () => {
    expect(typedValues(county('entered', { members: 4, net_sessions: null, hours_8: 0 }))).toEqual({ members: '4', hours_8: '0' });
  });
  it('reads item 3 as the server does', () => {
    expect([typedPositions(''), typedPositions('16'), typedPositions('1001'), typedPositions('1.5')]).toEqual([null, 16, undefined, undefined]);
  });
});
