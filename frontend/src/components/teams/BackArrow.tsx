import { Link as RouterLink } from 'react-router-dom';
import { IconButton, Tooltip } from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';

// ========== BACK ARROW ==========
// A page under a team's page (roster, profile, apply) puts this before its
// title, in the title row (DESIGN.md "Back Links"). The team's page itself has
// none: the top bar's Teams is the way back from there.
export default function BackArrow({ to, label }: { to: string; label: string }) {
  return (
    <Tooltip title={label}>
      <IconButton component={RouterLink} to={to} aria-label={label} sx={{ ml: -1, flexShrink: 0 }}>
        <ArrowBackIcon />
      </IconButton>
    </Tooltip>
  );
}
