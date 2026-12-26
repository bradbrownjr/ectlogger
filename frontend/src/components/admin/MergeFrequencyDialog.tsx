import React, { useEffect, useState } from 'react';
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  ButtonBase,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from '@mui/material';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import { frequencyApi } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDate } from '../../utils/dateUtils';
import { useAuth } from '../../contexts/AuthContext';
import {
  MERGE_FIELDS,
  MergeableFrequency,
  MergeChoices,
  MergeField,
  MergeSide,
  buildMergeRequest,
  differingFields,
  displayValue,
  frequencyLabel,
  sideUsed,
} from '../../utils/frequencyMerge';

// ========== MERGE FREQUENCIES DIALOG ==========
// Opened from a row's Merge button on the Frequencies tab, on the entry to
// fold away (usually a near-copy someone added because they couldn't edit
// the original). Pick the entry to keep, tap the values to keep where the
// two differ, read where each is used, then Merge entries. Same layout as
// MergeAccountDialog.tsx. Everything using the merged entry moves to the
// kept one, and the merged entry is deleted (backend
// services/frequency_merge.py).

export interface MergeCandidateFrequency extends MergeableFrequency {
  possible_duplicate_ids?: number[];
}

interface MergeSideInfo extends MergeableFrequency {
  created_at?: string | null;
  created_by?: string | null;
  uses: { label: string; count: number }[];
}

interface MergePreview {
  keep: MergeSideInfo;
  drop: MergeSideInfo;
}

interface MergeFrequencyDialogProps {
  /** The entry that will be merged away; null when closed. */
  source: MergeCandidateFrequency | null;
  /** The entry to start on as the one to keep (a possible duplicate). */
  initialKeepId?: number;
  frequencies: MergeCandidateFrequency[];
  onClose: () => void;
  onMerged: (message: string) => void;
}

const MergeFrequencyDialog: React.FC<MergeFrequencyDialogProps> = ({ source, initialKeepId, frequencies, onClose, onMerged }) => {
  const { user } = useAuth();
  const preferUtc = user?.prefer_utc || false;
  const [keep, setKeep] = useState<MergeCandidateFrequency | null>(null);
  const [preview, setPreview] = useState<MergePreview | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // Values picked from either entry, by field; unpicked keeps the kept entry's.
  const [choices, setChoices] = useState<MergeChoices>({});

  // Start clean each time the dialog opens on an entry.
  useEffect(() => {
    setKeep(frequencies.find((f) => f.id === initialKeepId && f.id !== source?.id) ?? null);
    setPreview(null);
    setError('');
  }, [source?.id]);

  useEffect(() => {
    setChoices({});
    if (!source || !keep) {
      setPreview(null);
      return;
    }
    setLoading(true);
    setError('');
    frequencyApi.mergePreview(keep.id, source.id)
      .then((response) => setPreview(response.data))
      .catch((err) => { setPreview(null); setError(getErrorMessage(err, "Couldn't preview the merge")); })
      .finally(() => setLoading(false));
  }, [source?.id, keep?.id]);

  // The source's possible duplicates first, then everything else.
  const duplicateIds = new Set(source?.possible_duplicate_ids ?? []);
  const candidates = frequencies
    .filter((f) => f.id !== source?.id)
    .sort((a, b) => Number(duplicateIds.has(b.id)) - Number(duplicateIds.has(a.id)));

  const handleMerge = async () => {
    if (!preview) return;
    setBusy(true);
    setError('');
    try {
      await frequencyApi.merge(buildMergeRequest(preview.keep, preview.drop, choices));
      onMerged(`Merged ${frequencyLabel(preview.drop)} into ${frequencyLabel(preview.keep)}.`);
    } catch (err: any) {
      setError(getErrorMessage(err, "Couldn't merge the entries"));
    } finally {
      setBusy(false);
    }
  };

  // One value in the comparison. Where the entries differ it is a button,
  // and says whether it is kept or dropped.
  const valueCell = (p: MergePreview, field: MergeField, side: MergeSide) => {
    const entry = side === 'keep' ? p.keep : p.drop;
    const value = displayValue(entry, field);
    const used = sideUsed(p.keep, p.drop, field, choices) === side;
    const content = (
      <Box component="span" sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.75, minWidth: 0 }}>
        {used && <CheckCircleIcon fontSize="small" color="primary" aria-hidden sx={{ mt: 0.25 }} />}
        <Box component="span" sx={{ minWidth: 0 }}>
          <Box component="span" sx={{ display: 'block', textDecoration: used ? 'none' : 'line-through',
            color: used ? 'text.primary' : 'text.secondary', overflowWrap: 'anywhere' }}>
            {value}
          </Box>
          <Typography component="span" variant="caption" sx={{ display: 'block', color: used ? 'primary.main' : 'text.secondary' }}>
            {used ? 'Kept' : 'Dropped'}
          </Typography>
        </Box>
      </Box>
    );
    return (
      <TableCell sx={{ p: 0.5 }}>
        <ButtonBase
          onClick={() => setChoices((c) => ({ ...c, [field]: side }))}
          aria-pressed={used}
          aria-label={`Keep ${value}`}
          sx={{
            width: '100%', minHeight: 44, px: 1, py: 0.5, justifyContent: 'flex-start', textAlign: 'left', borderRadius: 1,
            border: 1, borderColor: used ? 'primary.main' : 'divider',
            bgcolor: used ? 'action.selected' : 'transparent',
          }}
        >
          {content}
        </ButtonBase>
      </TableCell>
    );
  };

  // A section's table. The column headings name the two entries.
  const comparison = (p: MergePreview, rows: React.ReactNode) => (
    <Table size="small" sx={{ tableLayout: 'fixed', mb: 2 }}>
      <colgroup>
        <col style={{ width: '28%' }} />
        <col style={{ width: '36%' }} />
        <col style={{ width: '36%' }} />
      </colgroup>
      <TableHead>
        <TableRow>
          <TableCell />
          <TableCell sx={{ overflowWrap: 'anywhere' }}>#{p.keep.id} {frequencyLabel(p.keep)}</TableCell>
          <TableCell sx={{ overflowWrap: 'anywhere' }}>#{p.drop.id} {frequencyLabel(p.drop)}</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>{rows}</TableBody>
    </Table>
  );

  const sectionTitle = (title: string, hint?: string) => (
    <>
      <Typography variant="subtitle2">{title}</Typography>
      {hint && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{hint}</Typography>}
    </>
  );

  const differing = preview ? differingFields(preview.keep, preview.drop) : [];
  // Every place either entry is used, in the order the server listed them.
  const useLabels = preview ? Array.from(new Set([...preview.keep.uses, ...preview.drop.uses].map((u) => u.label))) : [];
  const countOf = (side: MergeSideInfo, label: string) => side.uses.find((u) => u.label === label)?.count ?? 0;

  return (
    <Dialog open={source !== null} onClose={busy ? undefined : onClose} maxWidth="sm" fullWidth>
      <DialogTitle>Merge {source ? frequencyLabel(source) : ''} into another entry</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ mb: 2 }}>
          Use this when two entries are the same repeater or channel. Pick the entry to keep. Every net, schedule,
          check-in and ICS-205 line using this entry will use the kept one, and this entry is deleted.
        </DialogContentText>
        <Autocomplete
          options={candidates}
          value={keep}
          onChange={(_, value) => setKeep(value)}
          groupBy={(f) => (duplicateIds.has(f.id) ? 'Possible duplicates' : 'Other entries')}
          getOptionLabel={(f) => `#${f.id} ${frequencyLabel(f)}`}
          isOptionEqualToValue={(a, b) => a.id === b.id}
          renderInput={(params) => <TextField {...params} label="Entry to keep" autoFocus />}
          sx={{ mb: 2 }}
        />

        {loading && <CircularProgress size={20} />}

        {/* Shows once an entry to keep is picked */}
        {preview && (
          <>
            {/* ========== THE TWO ENTRIES ========== */}
            {comparison(preview, (
              <>
                <TableRow>
                  <TableCell component="th" scope="row">Entry</TableCell>
                  <TableCell><Typography variant="body2" sx={{
                    color: "primary.main"
                  }}>Kept</Typography></TableCell>
                  <TableCell><Typography variant="body2" sx={{
                    color: "text.secondary"
                  }}>Deleted after the merge</Typography></TableCell>
                </TableRow>
                <TableRow>
                  <TableCell component="th" scope="row">Added by</TableCell>
                  <TableCell>{preview.keep.created_by || 'Not recorded'}</TableCell>
                  <TableCell>{preview.drop.created_by || 'Not recorded'}</TableCell>
                </TableRow>
                <TableRow>
                  <TableCell component="th" scope="row">Added</TableCell>
                  <TableCell>{preview.keep.created_at ? formatDate(preview.keep.created_at, preferUtc) : 'Not recorded'}</TableCell>
                  <TableCell>{preview.drop.created_at ? formatDate(preview.drop.created_at, preferUtc) : 'Not recorded'}</TableCell>
                </TableRow>
              </>
            ))}

            {/* ========== DETAILS: PICK WHICH VALUE TO KEEP ========== */}
            {/* Shows only the fields the two entries differ on */}
            {differing.length > 0 ? (
              <>
                {sectionTitle('Details', 'Tap the value to keep. A value only one entry has is picked for you. Details the two entries share stay as they are.')}
                {comparison(preview, MERGE_FIELDS.filter(({ field }) => differing.includes(field)).map(({ field, label }) => (
                  <TableRow key={field}>
                    <TableCell component="th" scope="row">{label}</TableCell>
                    {valueCell(preview, field, 'keep')}
                    {valueCell(preview, field, 'drop')}
                  </TableRow>
                )))}
              </>
            ) : (
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mb: 2
                }}>
                The two entries have the same details.
              </Typography>
            )}

            {/* ========== WHERE EACH IS USED ========== */}
            {sectionTitle('Where each is used')}
            {useLabels.length > 0 ? (
              comparison(preview, useLabels.map((label) => (
                <TableRow key={label}>
                  <TableCell component="th" scope="row">{label}</TableCell>
                  <TableCell>{countOf(preview.keep, label)}</TableCell>
                  <TableCell>{countOf(preview.drop, label)}</TableCell>
                </TableRow>
              )))
            ) : (
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mb: 2
                }}>
                Neither entry is used yet.
              </Typography>
            )}

            <Alert severity="warning">
              Everything using #{preview.drop.id} moves to #{preview.keep.id}. A net or schedule that lists both keeps
              #{preview.keep.id} and its ICS-205 line. #{preview.drop.id} is then deleted, and this can't be undone.
            </Alert>
          </>
        )}
        {error && <Alert severity="error" sx={{ mt: 2 }}>{error}</Alert>}
      </DialogContent>
      <DialogActions disableSpacing sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, px: 3, pb: 2 }}>
        <Button variant="outlined" color="inherit" onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button
          variant="contained"
          color="error"
          onClick={handleMerge}
          disabled={!preview || busy}
          startIcon={busy ? <CircularProgress size={20} color="inherit" /> : undefined}
        >
          Merge entries
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default MergeFrequencyDialog;
