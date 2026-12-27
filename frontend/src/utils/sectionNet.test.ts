import { describe, expect, it } from 'vitest';
import { pickRepresents, representsEdit, representsText } from './sectionNet';

const counties = [{ county_id: 4, name: 'York County' }, { county_id: null, name: 'Hills Team' }];

describe('who a check-in is for', () => {
  it('reads back as one line', () => {
    expect(representsText({ represents: 'York County', represents_as: 'agency' })).toBe('York County');
    expect(representsText({ represents: 'York County', represents_as: 'member', represents_remote: true })).toBe('York County, team member, remote');
    expect(representsText({ represents_as: 'iss' })).toBe('Independent support station');
    expect(representsText({})).toBe('');
  });
  it('takes a county, an agency that is not listed, or neither', () => {
    expect(pickRepresents({}, 'york county', counties)).toEqual({ represents: 'York County', represents_county_id: 4, represents_as: 'agency', represents_remote: null });
    expect(pickRepresents({ represents_as: 'member', represents_remote: true }, 'Hills Team', counties)).toMatchObject({ represents_county_id: null, represents_as: 'member', represents_remote: true });
    expect(pickRepresents({}, 'Red Cross', counties)).toMatchObject({ represents: 'Red Cross', represents_county_id: null });
    expect(pickRepresents({ represents: 'York County', represents_as: 'member' }, 'General', counties)).toMatchObject({ represents: null, represents_as: 'general' });
    expect(pickRepresents({ represents: 'York County', represents_as: 'member' }, null, counties).represents_as).toBeNull();
  });
  it('sends an edit only when something changed', () => {
    const row = { represents: 'York County', represents_county_id: 4, represents_as: 'agency' as const, represents_remote: null };
    expect(representsEdit(row, { ...row })).toEqual({});
    expect(representsEdit(row, { name: 'Pat' } as object)).toEqual({});
    expect(representsEdit(row, { ...row, represents_remote: true })).toEqual({ ...row, represents_remote: true });
  });
});
