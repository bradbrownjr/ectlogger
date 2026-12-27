import { useEffect, useState } from 'react';
import { Alert, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle, FormControlLabel, Radio, RadioGroup, Typography } from '@mui/material';
import { useNavigate } from 'react-router-dom';
import { netApi, type LogRevision } from '../../services/api';
import { formatDateTime } from '../../utils/dateUtils';
import { revisionDateInput } from '../../utils/logRevision';

// ========== SENT LOG REVISIONS ==========
// The choice belongs to this view only; opening a report does not change the log.
export default function RevisionDialog({ netId, open, onClose, preferUtc }: {
  netId: number; open: boolean; onClose: () => void; preferUtc: boolean;
}) {
  const navigate = useNavigate();
  const [revisions, setRevisions] = useState<LogRevision[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    setError('');
    setSelected(null);
    netApi.getLogRevisions(netId).then(({ data }) => {
      if (!active) return;
      setRevisions(data);
      setSelected(data[0]?.number ?? null);
    }).catch(() => { if (active) setError("Couldn't load revisions."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [netId, open]);

  const show = (report: 'report' | 'ics309') => {
    if (selected === null) return;
    onClose();
    navigate(`/nets/${netId}/${report}?revision=${selected}`);
  };
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Revisions</DialogTitle>
      <DialogContent>
        <DialogContentText>Choose a revision, then open the net report or ICS-309.</DialogContentText>
        {loading && <CircularProgress size={24} />}
        {error && <Alert severity="error">{error}</Alert>}
        {!loading && !error && (
          <RadioGroup value={selected ?? ''} onChange={(event) => setSelected(Number(event.target.value))} aria-label="Revision">
            {revisions.map((revision) => (
              <FormControlLabel key={revision.number} value={revision.number} control={<Radio />} label={
                <span>
                  <Typography component="span" variant="body1">{revision.number === 0 ? 'Original' : `Revision ${revision.number}`} - {formatDateTime(revisionDateInput(revision.time), preferUtc)}</Typography>
                  {/* The original is the log as emailed; it has no author or changed fields */}
                  <Typography
                    component="span"
                    variant="body2"
                    sx={{
                      color: "text.secondary",
                      display: 'block'
                    }}>
                    {revision.number === 0 ? 'As sent' : `${revision.who || 'Not recorded'}: ${revision.summary.replace(/_/g, ' ')}`}
                  </Typography>
                </span>
              } />
            ))}
          </RadioGroup>
        )}
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap' }}>
        <Button variant="outlined" color="inherit" onClick={onClose}>Close</Button>
        <Button variant="outlined" color="primary" disabled={loading || selected === null} onClick={() => show('ics309')}>ICS-309</Button>
        <Button variant="contained" color="primary" disabled={loading || selected === null} onClick={() => show('report')}>Net report</Button>
      </DialogActions>
    </Dialog>
  );
}
