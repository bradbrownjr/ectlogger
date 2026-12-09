import { describe, expect, it } from 'vitest';
import { activityTeamPayload } from './activityTeam';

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
