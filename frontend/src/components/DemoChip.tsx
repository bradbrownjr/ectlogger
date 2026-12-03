import React from 'react';
import { Chip, Tooltip } from '@mui/material';
import ScienceIcon from '@mui/icons-material/Science';
import { demoChipHint, type DemoNetLike } from '../utils/demoNet';

interface DemoChipProps {
  // A net: the tooltip then says when it will be deleted. Omit for a schedule.
  net?: DemoNetLike | null;
  preferUtc?: boolean;
}

// ========== DEMO CHIP ==========
// The label on a demo schedule or net (schedule_type 'demo', Net.is_demo). One
// component so it looks the same on schedule cards, net cards, the net view
// header, the schedule home page and the Archived Nets list.
const DemoChip: React.FC<DemoChipProps> = ({ net, preferUtc }) => (
  <Tooltip title={net ? demoChipHint(net, { preferUtc }) : 'Demo schedule. Each net is deleted 24 hours after it closes.'}>
    <Chip icon={<ScienceIcon />} label="Demo" size="small" color="info" variant="outlined" sx={{ fontWeight: 600 }} data-testid="demo-chip" />
  </Tooltip>
);

export default DemoChip;
