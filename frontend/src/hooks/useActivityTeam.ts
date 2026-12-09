import { useState } from 'react';
import type { TeamIdentity } from '../services/api';
import { activityTeamPayload } from '../utils/activityTeam';

// The Team field on Create/Edit Net and Create/Edit Schedule. `load` takes the
// `team` from the read (null when there is none or the viewer may not see it).
export function useActivityTeam() {
  const [current, setCurrent] = useState<TeamIdentity | null>(null);
  const [choice, setChoice] = useState<number | null | undefined>();
  return {
    field: { current, choice, onChange: setChoice },
    payload: activityTeamPayload(current?.id, choice),
    load(team: TeamIdentity | null) {
      setCurrent(team);
      setChoice(undefined);
    },
  };
}
