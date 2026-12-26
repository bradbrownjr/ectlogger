import React, { useState } from 'react';
import {
  Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Typography,
} from '@mui/material';
import { useLongStays } from '../../hooks/useLongStays';
import { netApi } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import type { LongStayPerson } from '../../utils/longStays';
import LongStaysFields from './LongStaysFields';

interface LongStaysDialogProps {
  open: boolean;
  netId: number;
  preferUtc: boolean;
  onClose: () => void;
  // After a save: who is still unanswered, and the toast NetView shows
  onSaved: (people: LongStayPerson[], message: string) => void;
}

// ========== CHECK-OUT TIMES, AFTER THE NET CLOSED ==========
// Opened from the email about long stays (?long_stays=1), the Reports menu,
// the draft log banner and a "Not confirmed" mark, for the people who can
// correct the log (actions.confirm_stays). The same list as the Close Net
// window (LongStaysFields). Works on any closed or archived net.
const LongStaysDialog: React.FC<LongStaysDialogProps> = ({ open, netId, preferUtc, onClose, onSaved }) => {
  const form = useLongStays(netId, open, preferUtc);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const nothingToSave = form.answers.length === 0 && !form.endedAt;

  const close = () => {
    setSaveError(null);
    onClose();
  };

  const save = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      const { data } = await netApi.answerLongStays(netId, form.answers, form.endedAt);
      // Another person had the list open and answered first; theirs is kept
      const taken = data.already_answered.length > 0
        ? ` ${data.already_answered.join(', ')}: already saved by someone else, not changed.` : '';
      onSaved(data.people, `Check-out times saved.${taken}`);
      close();
    } catch (error) {
      setSaveError(getErrorMessage(error, 'The check-out times could not be saved'));
      await form.reload();
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onClose={saving ? undefined : close} maxWidth="sm" fullWidth
      slotProps={{
        paper: { sx: { m: { xs: 1, sm: 4 } } }
      }}>
      <DialogTitle>Check-out times</DialogTitle>
      <DialogContent>
        {/* Loading, failed, or nobody left to ask about */}
        {!form.asking && (
          form.data
            ? <Typography>Every long stay on this net has a check-out time.</Typography>
            : form.loadError
              ? <Typography color="error">{form.loadError}</Typography>
              : <CircularProgress sx={{ display: 'block', mx: 'auto' }} />
        )}
        <LongStaysFields form={form} closing={false} preferUtc={preferUtc} disabled={saving} />
        {saveError && <Typography color="error" variant="body2" sx={{ mt: 2 }}>{saveError}</Typography>}
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, px: 3, pb: 2 }} disableSpacing>
        <Button onClick={close} variant="outlined" color="inherit" disabled={saving}>
          {form.asking ? 'Cancel' : 'Close'}
        </Button>
        {form.asking && (
          <Button onClick={save} variant="contained" disabled={saving || form.blocked || nothingToSave}
            startIcon={saving ? <CircularProgress size={20} color="inherit" /> : undefined}>
            Save
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
};

export default LongStaysDialog;
