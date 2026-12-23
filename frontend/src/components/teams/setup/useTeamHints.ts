import { useEffect, useState } from 'react';
import { teamSetupApi, type TeamHint } from '../../../services/teamSetup';

// The hints for the team's programs and country. A failed read shows none: a hint is only information,
// so it never stands in the way of the settings beside it. `basis` is anything that changes with the
// programs or country, to read them again.
export function useTeamHints(teamId: number, basis = ''): TeamHint[] {
  const [hints, setHints] = useState<TeamHint[]>([]);
  useEffect(() => {
    let active = true;
    teamSetupApi.hints(teamId).then(({ data }) => { if (active) setHints(data.hints); })
      .catch(() => { if (active) setHints([]); });
    return () => { active = false; };
  }, [teamId, basis]);
  return hints;
}
