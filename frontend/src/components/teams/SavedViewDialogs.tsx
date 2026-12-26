import { useState, type FormEvent } from 'react';
import { Alert, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle, Stack, TextField, Typography } from '@mui/material';
import type { TeamSavedView } from '../../services/api';
import { SAVED_VIEW_NAME_MAX, viewNameProblem } from '../../utils/teamSavedViews';

// ========== SAVE AS VIEW / RENAME (roster staff) ==========
// One name field. `definition` is the question being saved, in words, so the name is chosen knowing
// what it holds. onSubmit returns an error message, or '' once it worked (the page then closes this).
export function SaveViewDialog({ mode, initialName, others, definition, onSubmit, onClose }: {
  mode: 'save' | 'rename';
  initialName: string;
  /** The team's other views: a name is unique in the team, whatever its case. */
  others: readonly TeamSavedView[];
  definition?: string;
  onSubmit: (name: string) => Promise<string>;
  onClose: () => void;
}) {
  const [name, setName] = useState(initialName);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const problem = viewNameProblem(name, others);
  // A taken or empty name is shown once the field has been touched, not on an untouched empty one.
  const [touched, setTouched] = useState(false);
  const title = mode === 'save' ? 'Save as view' : 'Rename view';

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (problem || saving) return;
    setSaving(true);
    setError('');
    const failure = await onSubmit(name.trim().replace(/\s+/g, ' '));
    if (failure) { setError(failure); setSaving(false); }
  };

  return (
    <Dialog open onClose={saving ? undefined : onClose} fullWidth maxWidth="xs" aria-labelledby="saved-view-title">
      <form onSubmit={submit}>
        <DialogTitle id="saved-view-title">{title}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            {error && <Alert severity="error">{error}</Alert>}
            <TextField label="View name" autoFocus required value={name} disabled={saving}
              onChange={(event) => { setName(event.target.value); setTouched(true); }}
              error={touched && Boolean(problem)} helperText={touched && problem ? problem : `Up to ${SAVED_VIEW_NAME_MAX} characters. Everyone who manages this roster sees it.`}
              slotProps={{
                htmlInput: { maxLength: SAVED_VIEW_NAME_MAX + 20 }
              }} />
            {definition && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{mode === 'save' ? 'Saves: ' : 'Holds: '}{definition}</Typography>}
          </Stack>
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap' }}>
          <Button variant="outlined" color="inherit" onClick={onClose} disabled={saving} sx={{ minHeight: 44 }}>Cancel</Button>
          <Button type="submit" variant="contained" disabled={saving || Boolean(problem)}
            startIcon={saving ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

// ========== DELETE A VIEW ==========
export function DeleteViewDialog({ view, onConfirm, onClose }: {
  view: TeamSavedView;
  onConfirm: () => Promise<string>;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const confirm = async () => {
    setBusy(true);
    setError('');
    const failure = await onConfirm();
    if (failure) { setError(failure); setBusy(false); }
  };
  return <Dialog open onClose={busy ? undefined : onClose} fullWidth maxWidth="xs" aria-labelledby="delete-view-title">
    <DialogTitle id="delete-view-title">Delete this view?</DialogTitle>
    <DialogContent>
      <Stack spacing={2}>
        {error && <Alert severity="error">{error}</Alert>}
        <DialogContentText>{view.name} is removed for everyone who manages this roster. No member record changes.</DialogContentText>
      </Stack>
    </DialogContent>
    <DialogActions sx={{ flexWrap: 'wrap' }}>
      <Button variant="outlined" color="inherit" onClick={onClose} disabled={busy} sx={{ minHeight: 44 }}>Cancel</Button>
      <Button variant="contained" color="error" onClick={confirm} disabled={busy}
        startIcon={busy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Delete</Button>
    </DialogActions>
  </Dialog>;
}
