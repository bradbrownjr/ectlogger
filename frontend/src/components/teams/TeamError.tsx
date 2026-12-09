import type { ReactNode } from 'react';
import { Alert, Button, type AlertProps } from '@mui/material';
import { STALE_MEMBER_MESSAGE } from '../../utils/teams';

// ========== TEAM ERROR ==========
// An error alert for a Teams save. When someone else changed the record first, the server
// sends one fixed sentence (utils/teams.ts), and this adds a Reload button that fetches
// their version. The user's unsent edits stay on screen until they press it.
export default function TeamError({ message, onReload, children, sx }: {
  message: string;
  /** Reload the record the failed save was for. Without it the alert is plain text. */
  onReload?: () => void;
  /** Replaces the message text (e.g. wrapped in SensitiveText). */
  children?: ReactNode;
  sx?: AlertProps['sx'];
}) {
  const stale = message === STALE_MEMBER_MESSAGE && onReload !== undefined;
  return <Alert severity="error" sx={sx}
    action={stale ? <Button color="inherit" size="small" onClick={onReload} sx={{ minHeight: 44 }}>Reload</Button> : undefined}>
    {children ?? message}
  </Alert>;
}
