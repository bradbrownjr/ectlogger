import React from 'react';
import { Chip, Tooltip } from '@mui/material';
import GroupsIcon from '@mui/icons-material/Groups';

// ========== TEAM ONLY CHIP ==========
// The red label on a team only net (Net.team_only, backend
// services/team_nets.py), beside the Participants only label wherever that
// one shows. Participants only asks other stations to listen; team only is
// enforced: the server refuses check-ins and chat from anyone outside the team.
export const TEAM_ONLY_HINT = "For the net's team. Only its members can check in and chat.";

// Why an outsider can't, shown where they try (NetResponse.may_take_part).
// The same wording as the server's refusals.
export const TEAM_ONLY_NO_CHECK_IN =
  "This net is team only. Only the team's members can check in here. If you call in on the air, net control can log you.";
export const TEAM_ONLY_NO_CHAT = "This net is team only. Only the team's members can use its chat.";

const TeamOnlyChip: React.FC = () => (
  <Tooltip title={TEAM_ONLY_HINT}>
    <Chip icon={<GroupsIcon />} label="Team only" size="small" color="error" sx={{ fontWeight: 600 }} />
  </Tooltip>
);

export default TeamOnlyChip;
