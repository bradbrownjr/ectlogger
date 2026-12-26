import { useEffect, useState } from 'react';
import { Alert, MenuItem, TextField } from '@mui/material';
import { teamApi, type TeamIdentity } from '../../services/api';

export interface ActivityTeamField {
  current: TeamIdentity | null;
  choice: number | null | undefined;
  onChange: (id: number | null) => void;
  // The Team only switch, drawn in NetFeaturesPanel (hooks/useActivityTeam.ts)
  teamOnly: boolean;
  onTeamOnlyChange: (teamOnly: boolean) => void;
  hasTeam: boolean;
}

export default function ActivityTeamSelect({ current, choice, onChange, kind }: Pick<ActivityTeamField, 'current' | 'choice' | 'onChange'> & { kind: 'net' | 'schedule' }) {
  const [teams, setTeams] = useState<TeamIdentity[]>([]);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    teamApi.linkable().then(({ data }) => { if (active) setTeams(data); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, []);

  const selected = choice === undefined ? current?.id : choice;
  return (
    <>
      {error && <Alert severity="error">Could not load team choices.</Alert>}
      {/* An existing team stays visible even when the editor can only clear it. */}
      {(teams.length > 0 || current) && <TextField
        select
        fullWidth
        label="Team"
        margin="normal"
        value={selected ?? ''}
        onChange={(event) => onChange(event.target.value === '' ? null : Number(event.target.value))}
        helperText={kind === 'net' ? "Counts this net toward the team's reports. Gives no one access to the net."
          : "Nets made from this schedule count toward the team's reports. Gives no one access to them."}
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
        <MenuItem value="">None</MenuItem>
        {current && !teams.some((team) => team.id === current.id) &&
          <MenuItem disabled value={current.id}>{current.name}</MenuItem>}
        {teams.map((team) => <MenuItem key={team.id} value={team.id}>{team.name}</MenuItem>)}
      </TextField>}
    </>
  );
}
