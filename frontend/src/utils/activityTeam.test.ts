import { describe, expect, it } from 'vitest';
import { activityHasTeam, activityTeamPayload } from './activityTeam';

describe('activityTeamPayload', () => {
  it('sends nothing when the field was not touched', () => {
    expect(activityTeamPayload(null, undefined)).toEqual({});
    expect(activityTeamPayload(4, undefined)).toEqual({});
  });

  it('sends nothing when the choice matches the team shown', () => {
    expect(activityTeamPayload(4, 4)).toEqual({});
    expect(activityTeamPayload(null, null)).toEqual({});
  });

  it('sends a new team, a move, or a clear', () => {
    expect(activityTeamPayload(null, 7)).toEqual({ team_id: 7 });
    expect(activityTeamPayload(4, 7)).toEqual({ team_id: 7 });
    expect(activityTeamPayload(4, null)).toEqual({ team_id: null });
  });
});

describe('activityHasTeam', () => {
  it('goes by the choice once the field is touched', () => {
    expect(activityHasTeam(null, 7, false)).toBe(true);
    expect(activityHasTeam(4, null, true)).toBe(false);
  });

  it('goes by what was loaded otherwise', () => {
    expect(activityHasTeam(4, undefined, false)).toBe(true);
    expect(activityHasTeam(undefined, undefined, false)).toBe(false);
  });

  it('knows a team only net has a team even when its name is hidden', () => {
    expect(activityHasTeam(null, undefined, true)).toBe(true);
  });
});
