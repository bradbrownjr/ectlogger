import { useEffect, useState } from 'react';
import {
  Alert, Button, Checkbox, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, FormControl, FormControlLabel,
  FormGroup, FormLabel, Radio, RadioGroup, Stack, Typography,
} from '@mui/material';
import { teamApi, type RosterExportKind, type RosterExportPreview, type TeamActions } from '../../services/api';
import {
  blobErrorMessage, EXPORT_KIND_CAPTIONS, EXPORT_KIND_LABELS, exportKinds, filenameFromDisposition, groupExportColumns,
  memberCountLabel, saveBlob, selectedExportFields,
} from '../../utils/teamExport';

// ========== ROSTER EXPORT DIALOG ==========
// Download the roster as a CSV file. The choices come from the server's preview, which sends
// column names and a count and never a person's details, so nothing private is drawn here.
export default function RosterExportDialog({ teamId, actions, onClose }: {
  teamId: number;
  actions: Pick<TeamActions, 'export_directory' | 'export_staff_roster'>;
  onClose: () => void;
}) {
  const kinds = exportKinds(actions);
  const [kind, setKind] = useState<RosterExportKind>(kinds[0] ?? 'directory');
  const [preview, setPreview] = useState<RosterExportPreview>();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // ---------- Load the columns on offer each time the kind changes ----------
  useEffect(() => {
    let active = true;
    setPreview(undefined);
    setError('');
    teamApi.exportPreview(teamId, kind).then(({ data }) => {
      if (!active) return;
      setPreview(data);
      // The server's default columns start ticked. Address columns are never among them.
      setSelected(new Set(data.columns.map(({ key }) => key)));
    }).catch((err) => {
      if (active) void blobErrorMessage(err, 'Could not load the export.').then((message) => active && setError(message));
    });
    return () => { active = false; };
  }, [teamId, kind]);

  const fields = preview ? selectedExportFields(preview.available, selected) : [];
  const toggle = (key: string, checked: boolean) => setSelected((current) => {
    const next = new Set(current);
    if (checked) next.add(key); else next.delete(key);
    return next;
  });

  const download = async () => {
    if (!preview || busy || !fields.length) return;
    setBusy(true); setError('');
    try {
      const response = await teamApi.exportRoster(teamId, kind, fields);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], `roster-${kind}.csv`));
      onClose();
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the roster.'));
      setBusy(false);
    }
  };

  return (
    <Dialog open fullWidth maxWidth="xs" onClose={busy ? undefined : onClose} aria-labelledby="roster-export-title">
      <DialogTitle id="roster-export-title">Export the roster</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1, overflowWrap: 'anywhere' }}>
          {error && <Alert severity="error">{error}</Alert>}

          {/* ========== WHICH EXPORT ========== */}
          {/* Only people who may download both see the choice. */}
          {kinds.length > 1
            ? <FormControl>
              <FormLabel id="roster-export-kind">What to export</FormLabel>
              <RadioGroup aria-labelledby="roster-export-kind" value={kind} onChange={(event) => setKind(event.target.value as RosterExportKind)}>
                {kinds.map((item) => <FormControlLabel key={item} value={item} disabled={busy} control={<Radio />}
                  label={<><Typography component="span">{EXPORT_KIND_LABELS[item]}</Typography>
                    <Typography variant="body2" sx={{
                      color: "text.secondary"
                    }}>{EXPORT_KIND_CAPTIONS[item]}</Typography></>} />)}
              </RadioGroup>
            </FormControl>
            : <Typography sx={{
            color: "text.secondary"
          }}>{EXPORT_KIND_CAPTIONS[kind]}</Typography>}

          {!preview && !error && <CircularProgress size={24} aria-label="Loading columns" />}

          {/* ========== COLUMNS ========== */}
          {preview && <>
            <Typography aria-live="polite">{memberCountLabel(preview.rows)}</Typography>
            {groupExportColumns(preview.available).map(({ group, label, columns }) => <FormControl key={group} component="fieldset" variant="standard">
              <FormLabel component="legend">{label}</FormLabel>
              <FormGroup>
                {columns.map((column) => <FormControlLabel key={column.key} label={column.label} disabled={busy}
                  control={<Checkbox checked={selected.has(column.key)} onChange={(_, checked) => toggle(column.key, checked)} />} />)}
              </FormGroup>
            </FormControl>)}
          </>}
        </Stack>
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" color="inherit" disabled={busy} onClick={onClose} sx={{ minHeight: 44 }}>Cancel</Button>
        <Button variant="contained" color="primary" disabled={busy || !preview || !fields.length} onClick={() => void download()}
          startIcon={busy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Download</Button>
      </DialogActions>
    </Dialog>
  );
}
