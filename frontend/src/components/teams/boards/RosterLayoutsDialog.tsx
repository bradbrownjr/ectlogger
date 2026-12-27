import { useCallback, useEffect, useState } from 'react';
import {
  Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, MenuItem, Stack, Switch, TextField, Typography,
} from '@mui/material';
import MemberDialog from '../MemberDialog';
import { stripedRows } from '../manage/ManagementControls';
import { teamAgencyApi, type TeamIdentity } from '../../../services/api';
import {
  SHEET_HEADINGS, rosterLayouts, type RosterLayout, type SheetHeading,
} from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';

const HEADINGS: Record<SheetHeading, string> = {
  occasion: 'Name of meeting / event / incident', date: 'Date', start: 'Start time', end: 'End time', name: 'Name',
  title: 'Title / position', agency: 'Agency', phone: 'Phone', email: 'Email', travel: 'Travel time round trip',
  time_in: 'Time in', time_out: 'Time out',
};

// ========== ONE LAYOUT ==========
function LayoutForm({ team, layout, agencies, dismiss, saved }: {
  team: number; layout?: RosterLayout; agencies: TeamIdentity[]; dismiss: () => void; saved: () => void;
}) {
  const [values, setValues] = useState<Record<string, string>>(() => ({
    title: layout?.title ?? '', agency: layout?.agency_id?.toString() ?? '', footer: layout?.footer_text ?? '',
    source: layout?.source ?? '', revised: layout?.revision_date ?? '',
    ...Object.fromEntries(SHEET_HEADINGS.map(key => [`label_${key}`, layout?.labels[key] ?? ''])),
  }));
  const [published, setPublished] = useState(layout?.published ?? false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const field = (key: string) => ({
    value: values[key] ?? '',
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => setValues({ ...values, [key]: event.target.value }),
  });
  const submit = async () => {
    setBusy(true);
    setError('');
    // The footer is sent as typed: it is the agency's wording.
    const data = {
      title: values.title, agency_id: Number(values.agency) || null, footer_text: values.footer || null,
      source: values.source.trim() || null, revision_date: values.revised || null, published,
      labels: Object.fromEntries(SHEET_HEADINGS.flatMap(key => {
        const value = values[`label_${key}`].trim();
        return value ? [[key, value]] : [];
      })),
    };
    try {
      if (layout) await rosterLayouts(team).change(layout.id, { ...data, version: layout.version });
      else await rosterLayouts(team).add(data);
      saved();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save the layout.'));
      setBusy(false);
    }
  };
  return (
    <MemberDialog title={layout ? 'Edit layout' : 'Add layout'} action="Save" busy={busy} error={error}
      onClose={dismiss} onSubmit={submit} maxWidth="sm">
      <TextField required label="Sheet title" {...field('title')} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField
        select
        label="Agency"
        {...field('agency')}
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
        <MenuItem value="">Whole team</MenuItem>
        {agencies.map(agency => <MenuItem key={agency.id} value={String(agency.id)}>{agency.name}</MenuItem>)}
      </TextField>
      <TextField multiline minRows={3} label="Footer text" {...field('footer')} helperText="Copy the agency's wording exactly. It prints as entered."
        slotProps={{
          htmlInput: { maxLength: 5000 }
        }} />
      <TextField label="Source" {...field('source')} helperText="Who gave you this form, or the document it came from."
        slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
      <TextField type="date" label="Revision date" {...field('revised')} slotProps={{
        inputLabel: { shrink: true }
      }} />
      <Box>
        <FormControlLabel label="Published" sx={{ minHeight: 44 }}
          control={<Switch checked={published} onChange={(_, on) => setPublished(on)} />} />
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          Publishing needs a source, and a revision date if there is footer text.
        </Typography>
      </Box>
      <Box component="details">
        <Typography component="summary" sx={{ cursor: 'pointer', py: 1 }}>Column headings</Typography>
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 1.5, pt: 1 }}>
          {SHEET_HEADINGS.map(key => <TextField key={key} size="small" label={HEADINGS[key]} placeholder={HEADINGS[key]}
            {...field(`label_${key}`)} slotProps={{
            htmlInput: { maxLength: 80 }
          }} />)}
        </Box>
      </Box>
    </MemberDialog>
  );
}

// ========== SIGN-IN SHEET LAYOUTS ==========
export default function RosterLayoutsDialog({ team, dismiss }: { team: number; dismiss: () => void }) {
  const [layouts, setLayouts] = useState<RosterLayout[]>();
  const [agencies, setAgencies] = useState<TeamIdentity[]>([]);
  const [editing, setEditing] = useState<{ layout?: RosterLayout }>();
  const [removing, setRemoving] = useState<RosterLayout>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(() => {
    rosterLayouts(team).list().then(({ data }) => { setLayouts(data.templates); setError(''); })
      .catch(err => setError(getErrorMessage(err, 'Could not load the layouts.')));
  }, [team]);
  useEffect(() => {
    load();
    teamAgencyApi.list(team).then(({ data }) => setAgencies(data.agencies))
      .catch(err => setError(getErrorMessage(err, 'Could not load the agencies.')));
  }, [team, load]);

  const remove = async () => {
    setBusy(true);
    try {
      await rosterLayouts(team).remove(removing!.id, removing!.version);
      setRemoving(undefined);
      load();
    } catch (err) {
      setRemoving(undefined);
      setError(getErrorMessage(err, 'Could not remove the layout.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open fullWidth maxWidth="sm" onClose={dismiss} aria-labelledby="roster-layouts-title">
      <DialogTitle id="roster-layouts-title">Sign-in sheet layouts</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            An agency's own title, column headings and footer. Choose the team's usual one under Manage, Settings, Activities.
          </Typography>
          {error && <Alert severity="error">{error}</Alert>}
          {!layouts && !error && <CircularProgress aria-label="Loading layouts" />}
          {layouts && !layouts.length && <Typography sx={{
            color: "text.secondary"
          }}>No layouts yet. The sheet has plain headings.</Typography>}
          {!!layouts?.length && <Stack component="ul" sx={stripedRows}>
            {layouts.map(item => <Box component="li" key={item.id}>
              <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
                <Typography>{item.title}</Typography>
                <Chip size="small" label={item.published ? 'Published' : 'Draft'} />
                {item.is_default && <Chip size="small" color="primary" label="Default" />}
              </Box>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{item.agency ?? 'Whole team'}</Typography>
              <Button onClick={() => setEditing({ layout: item })} sx={{ minHeight: 44 }}>Edit</Button>
              <Button color="error" onClick={() => setRemoving(item)} sx={{ minHeight: 44 }}>Remove</Button>
            </Box>)}
          </Stack>}
        </Stack>
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" color="inherit" onClick={dismiss} sx={{ minHeight: 44 }}>Close</Button>
        <Button variant="contained" onClick={() => setEditing({})} sx={{ minHeight: 44 }}>Add layout</Button>
      </DialogActions>
      {editing && <LayoutForm team={team} layout={editing.layout} agencies={agencies} dismiss={() => setEditing(undefined)}
        saved={() => { setEditing(undefined); load(); }} />}
      {removing && <MemberDialog title="Remove layout" action="Remove" color="error" busy={busy}
        onClose={() => setRemoving(undefined)} onSubmit={remove}>
        <Typography>Remove {removing.title}?</Typography>
      </MemberDialog>}
    </Dialog>
  );
}
