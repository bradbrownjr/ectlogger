import { useState } from 'react';
import { Box, Button, MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { teamCoverageApi, type CoverageNet, type TeamLocationChoice } from '../../../services/api';
import { changedMatches, coverageDay, matchChoices, repeatedChoice, type MatchChoice } from '../../../utils/teamCoverage';

// ========== MATCH A NET'S SITES TO THE TEAM'S LOCATIONS ==========
// Team administrators only. A net's sites are typed on the net, so a person
// says which location each one is. The same name is chosen already, to be
// checked before saving; nothing is matched on its own. Works on a closed
// net and changes nothing on it.
export default function MatchSitesDialog({ teamId, nets, locations, onClose, onSaved }: {
  teamId: number;
  nets: CoverageNet[];
  /** Open locations, by name. */
  locations: Pick<TeamLocationChoice, 'id' | 'name'>[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [netId, setNetId] = useState(nets[0]?.id);
  const net = nets.find((n) => n.id === netId);
  const [choices, setChoices] = useState<Record<number, MatchChoice>>(() => (net ? matchChoices(net) : {}));
  const { busy, error, run } = useManagementMutation();
  const pick = (id: number) => {
    setNetId(id);
    setChoices(matchChoices(nets.find((n) => n.id === id) as CoverageNet));
  };
  const matches = net ? changedMatches(net, choices) : [];
  const repeated = repeatedChoice(choices);
  const blank = net?.sites.filter((site) => choices[site.id] === '') ?? [];
  const problem = repeated !== undefined ? `${locations.find((l) => l.id === repeated)?.name} is chosen for two sites.` : '';

  const submit = () => void run('save', 'Could not save the matches.', async () => {
    await teamCoverageApi.match(teamId, (net as CoverageNet).id, matches);
    onSaved();
    onClose();
  });

  return (
    <MemberDialog title="Match a net's sites" action="Save" busy={Boolean(busy)} error={error || problem} disabled={!net || !matches.length || Boolean(problem)}
      onClose={onClose} onSubmit={submit} maxWidth="sm">
      {/* No net to match: say what makes one appear. */}
      {!net && <Typography>None of this team&apos;s nets has sites yet. Choose this team on the net&apos;s Edit page, closed nets included, and it is listed here.</Typography>}
      {net && <>
        <TextField select label="Net" value={net.id} onChange={(e) => pick(Number(e.target.value))} fullWidth>
          {nets.map((n) => <MenuItem key={n.id} value={n.id}>{n.name}, {coverageDay(n.date)}</MenuItem>)}
        </TextField>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Choose which of the team&apos;s locations each site is. The net itself stays as it is.</Typography>
        {blank.length > 1 && <Box><Button variant="outlined" sx={{ minHeight: 44 }} onClick={() => setChoices((c) => ({ ...c, ...Object.fromEntries(blank.map((s) => [s.id, 'add'])) }))}>
          Add {blank.length} as new locations</Button></Box>}
        {net.sites.map((site) => <TextField
          key={site.id}
          select
          size="small"
          fullWidth
          label={site.name}
          value={choices[site.id] ?? ''}
          helperText={site.location || undefined}
          onChange={(e) => setChoices((c) => ({ ...c, [site.id]: e.target.value === '' || e.target.value === 'add' ? e.target.value : Number(e.target.value) }))}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value=""><em>Not matched</em></MenuItem>
          <MenuItem value="add">Add as a new location</MenuItem>
          {locations.map((l) => <MenuItem key={l.id} value={l.id}>{l.name}</MenuItem>)}
        </TextField>)}
      </>}
    </MemberDialog>
  );
}
