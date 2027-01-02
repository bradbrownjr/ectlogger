import { Snackbar } from '@mui/material';

// ========== CALLSIGN LOOKUP NOTICE ==========
// Says for 3 seconds that HamDB.org filled in a station's details
// (checkInActions.ts::hamDbMessage). At the top of the screen, unlike the
// other pop-ups: it appears while net control is filling in the entry row,
// and at the bottom it covered that row's Status and frequency controls.
export default function LookupNotice({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <Snackbar
      open={message !== ''}
      autoHideDuration={3000}
      onClose={onClose}
      message={message}
      anchorOrigin={{ vertical: 'top', horizontal: 'center' }}
    />
  );
}
