import { useId, type FormEvent, type ReactNode } from 'react';
import { Alert, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Stack } from '@mui/material';

export default function MemberDialog({ title, action, color = 'primary', busy, error, disabled, onClose, onSubmit, children }: {
  title: string;
  action: string;
  color?: 'primary' | 'error' | 'warning' | 'success';
  busy: boolean;
  error?: ReactNode;
  disabled?: boolean;
  onClose: () => void;
  onSubmit: () => void;
  children: ReactNode;
}) {
  const id = useId();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!busy && !disabled) onSubmit();
  };

  return <Dialog open fullWidth maxWidth="xs" onClose={busy ? undefined : onClose} aria-labelledby={id}
    PaperProps={{ component: 'form', onSubmit: submit }}>
    <DialogTitle id={id}>{title}</DialogTitle>
    <DialogContent>
      <Stack spacing={2} sx={{ pt: 1, overflowWrap: 'anywhere' }}>
        {error && <Alert severity="error">{error}</Alert>}
        {children}
      </Stack>
    </DialogContent>
    <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
      <Button variant="outlined" color="inherit" disabled={busy} onClick={onClose} sx={{ minHeight: 44 }}>Cancel</Button>
      <Button variant="contained" color={color} type="submit" disabled={busy || disabled} sx={{ minHeight: 44 }}
        startIcon={busy ? <CircularProgress size={20} /> : undefined}>{action}</Button>
    </DialogActions>
  </Dialog>;
}
