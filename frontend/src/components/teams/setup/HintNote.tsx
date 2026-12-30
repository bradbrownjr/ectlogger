import { useState, type ReactElement } from 'react';
import { Box, ButtonBase, Chip, Link, TextField, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import GavelIcon from '@mui/icons-material/Gavel';
import GroupsIcon from '@mui/icons-material/Groups';
import PlaceOutlinedIcon from '@mui/icons-material/PlaceOutlined';
import ThumbUpOutlinedIcon from '@mui/icons-material/ThumbUpOutlined';
import type { HintStrength, TeamHint } from '../../../services/teamSetup';
import { STRENGTH_LABELS } from '../../../utils/teamSetup';
import { recordDate } from '../MemberFields';

// ========== HINT ==========
// What a published source says about the setting beside it. Information only: nothing on the page may
// depend on a hint.

const LOOK: Record<HintStrength, { icon: ReactElement; color: 'warning' | 'info' | 'success' | 'default' }> = {
  requirement: { icon: <GavelIcon />, color: 'warning' },
  recommendation: { icon: <ThumbUpOutlinedIcon />, color: 'info' },
  delegated: { icon: <GroupsIcon />, color: 'success' },
  local_example: { icon: <PlaceOutlinedIcon />, color: 'default' },
};

export function StrengthChip({ strength }: { strength: HintStrength }) {
  // The color is on the icon and outline. The word keeps the text color: orange and blue at this size
  // are under 4.5:1 on white.
  return <Chip size="small" variant="outlined" icon={LOOK[strength].icon} color={LOOK[strength].color}
    label={STRENGTH_LABELS[strength]} sx={{ '& .MuiChip-label': { color: 'text.primary' } }} />;
}

export default function HintNote({ hint, folded = false }: {
  hint?: TeamHint;
  /** One line until opened (the Settings tab). */
  folded?: boolean;
}) {
  const [open, setOpen] = useState(!folded);
  if (!hint) return null;
  const bodyId = `hint-${hint.key}`;
  const body = <Box id={bodyId} sx={{ mt: 0.75, overflowWrap: 'anywhere' }}>
    <Typography variant="body2">{hint.text}</Typography>
    {/* Shows when two sources disagree. */}
    {hint.conflict && <Typography variant="body2" sx={{ mt: 0.5 }}><strong>Sources differ.</strong> {hint.conflict}</Typography>}
    <Typography
      variant="body2"
      sx={{
        color: "text.secondary",
        mt: 0.5
      }}>
      <Link href={hint.url} target="_blank" rel="noopener noreferrer">{hint.source_title}</Link>, {hint.edition}.
      {hint.stale && ` Last checked ${recordDate(hint.reviewed)}, over a year ago. The source may have changed.`}
    </Typography>
  </Box>;

  return (
    <Box sx={{ borderLeft: 3, borderColor: 'divider', pl: 1.5, py: 0.25, minWidth: 0 }}>
      {folded
        ? <ButtonBase onClick={() => setOpen(!open)} aria-expanded={open} aria-controls={open ? bodyId : undefined}
          sx={{ width: '100%', minHeight: 44, justifyContent: 'flex-start', gap: 1, textAlign: 'left', borderRadius: 1 }}>
          <StrengthChip strength={hint.strength} />
          <Typography
            variant="body2"
            noWrap
            sx={{
              color: "text.secondary",
              minWidth: 0,
              flex: 1
            }}>{hint.source_title}</Typography>
          <ExpandMoreIcon fontSize="small" color="action" sx={{ transform: open ? 'rotate(180deg)' : undefined }} />
        </ButtonBase>
        : <StrengthChip strength={hint.strength} />}
      {open && body}
    </Box>
  );
}

// ========== WHY ==========
// The optional reason a saved setting carries into the decision log.
export const REASON_MAX = 500;

export function ReasonField({ value, disabled, onChange }: { value: string; disabled?: boolean; onChange: (value: string) => void }) {
  return (
    <TextField label="Why (optional)" size="small" fullWidth multiline maxRows={4} value={value} disabled={disabled}
      onChange={(event) => onChange(event.target.value)} slotProps={{
      htmlInput: { maxLength: REASON_MAX }
    }} />
  );
}
