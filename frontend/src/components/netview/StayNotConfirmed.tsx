import React from 'react';
import { Link, Tooltip, Typography } from '@mui/material';

interface StayNotConfirmedProps {
  // Opens Check-out times; without it (the popped-out check-in list) the
  // mark is plain text
  onOpen?: () => void;
}

// ========== "NOT CONFIRMED" ==========
// On a check-in whose check-out time net control was asked about and hasn't
// answered (backend services/long_stays.py). Shown only to people who can fix
// it. Used by the check-in table, the mobile list and a station's timeline.
const StayNotConfirmed: React.FC<StayNotConfirmedProps> = ({ onOpen }) => (
  <Tooltip title="A long stay with no check-out recorded" arrow>
    {onOpen ? (
      <Link
        component="button"
        type="button"
        variant="caption"
        onClick={(e: React.MouseEvent) => { e.stopPropagation(); onOpen(); }}
        sx={{
          color: "warning.main",
          display: 'block',
          textAlign: 'left',
          whiteSpace: 'nowrap'
        }}>
        Not confirmed
      </Link>
    ) : (
      <Typography
        variant="caption"
        sx={{
          color: "warning.main",
          display: 'block',
          whiteSpace: 'nowrap'
        }}>Not confirmed</Typography>
    )}
  </Tooltip>
);

export default StayNotConfirmed;
