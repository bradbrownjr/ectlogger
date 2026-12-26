import { useMemo, useState } from 'react';
import { Button, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, Stack, TextField, Typography } from '@mui/material';
import type { TeamLocation } from '../../services/api';
import { locationTypeLabel, sortLocations } from '../../utils/teamLocations';

// ========== ADD THE TEAM'S LOCATIONS TO A NET'S SITES ==========
// For somebody who reads the team's whole list. Each one added keeps its tie
// to the list, so what the net finds counts on the team's Coverage page.
export default function TeamSitesDialog({ locations, onClose, onAdd }: {
  /** Open locations not already on the net. */
  locations: TeamLocation[];
  onClose: () => void;
  onAdd: (chosen: TeamLocation[]) => void;
}) {
  const [query, setQuery] = useState('');
  const [chosen, setChosen] = useState<Set<number>>(new Set());
  const sorted = useMemo(() => sortLocations(locations, 'name'), [locations]);
  const shown = sorted.filter((l) => `${l.name} ${locationTypeLabel(l.location_type)}`.toLowerCase().includes(query.trim().toLowerCase()));
  const allShown = shown.length > 0 && shown.every((l) => chosen.has(l.id));
  const toggle = (ids: number[], on: boolean) => setChosen((prev) => {
    const next = new Set(prev);
    ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
    return next;
  });
  return (
    <Dialog open fullWidth maxWidth="sm" onClose={onClose} aria-labelledby="team-sites-title">
      <DialogTitle id="team-sites-title">Add the team&apos;s locations</DialogTitle>
      <DialogContent>
        {locations.length === 0 ? <Typography>Every location on the team&apos;s list is already on this net.</Typography> : <>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mb: 2
            }}>
            Everyone who can see the net sees a supported location&apos;s name and town. The others, and every address, stay with net staff.
          </Typography>
          {locations.length > 8 && <TextField size="small" fullWidth label="Search locations" value={query} onChange={(e) => setQuery(e.target.value)} sx={{ mb: 1 }} />}
          <FormControlLabel label={query.trim() ? 'All shown' : 'All locations'} control={<Checkbox checked={allShown}
            indeterminate={!allShown && shown.some((l) => chosen.has(l.id))} onChange={() => toggle(shown.map((l) => l.id), !allShown)} />} />
          <Stack>
            {shown.map((l) => <FormControlLabel key={l.id} sx={{ ml: 1 }} control={<Checkbox checked={chosen.has(l.id)} onChange={(e) => toggle([l.id], e.target.checked)} />}
              label={<>{l.name} <Typography component="span" variant="body2" sx={{
                color: "text.secondary"
              }}>{[locationTypeLabel(l.location_type), l.is_supported && 'supported'].filter(Boolean).join(', ')}</Typography></>} />)}
          </Stack>
        </>}
      </DialogContent>
      <DialogActions>
        <Button variant="outlined" color="inherit" onClick={onClose}>Cancel</Button>
        <Button variant="contained" disabled={chosen.size === 0} onClick={() => { onAdd(sorted.filter((l) => chosen.has(l.id))); onClose(); }}>Add{chosen.size > 0 && ` ${chosen.size}`}</Button>
      </DialogActions>
    </Dialog>
  );
}
