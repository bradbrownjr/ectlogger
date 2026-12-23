import { useState } from 'react';
import type { TeamIdentity } from '../services/api';
import { activityHasTeam, activityTeamPayload } from '../utils/activityTeam';

// The Team field and the Team only switch on Create/Edit Net and Create/Edit
// Schedule. They save together, because the server refuses Team only without
// a team. `load` takes the `team` from the read (null when there is none or
// the viewer may not see it) and its `team_only`.
export function useActivityTeam() {
  const [current, setCurrent] = useState<TeamIdentity | null>(null);
  const [choice, setChoice] = useState<number | null | undefined>();
  const [teamOnly, setTeamOnly] = useState(false);
  // Team only as loaded: with no team shown, the net has one this viewer can't see.
  const [loadedTeamOnly, setLoadedTeamOnly] = useState(false);
  return {
    /** The team shown in the field, for the parts of the form that follow it. Null with none, or one the viewer can't see. */
    teamId: choice === undefined ? current?.id ?? null : choice,
    field: {
      current, choice, onChange: setChoice,
      teamOnly, onTeamOnlyChange: setTeamOnly,
      hasTeam: activityHasTeam(current?.id, choice, loadedTeamOnly),
    },
    payload: { ...activityTeamPayload(current?.id, choice), team_only: teamOnly },
    load(team: TeamIdentity | null, isTeamOnly: boolean) {
      setCurrent(team);
      setChoice(undefined);
      setTeamOnly(isTeamOnly);
      setLoadedTeamOnly(isTeamOnly);
    },
  };
}
