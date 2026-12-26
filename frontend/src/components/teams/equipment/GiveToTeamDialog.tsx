import { useEffect, useState } from 'react';
import { Checkbox, FormControlLabel, MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { teamOwnerApi, teamOwnershipApi, type TeamAssetOwner, type TeamEquipmentResponse } from '../../../services/api';
import { itemLine } from '../../../utils/teamMemberEquipment';

// ========== GIVE AN ITEM TO THE TEAM ==========
// A member's own item becomes a team item: recorded as a donation from the member, received today, to the owner
// picked from the team's list, and it leaves the member's own list. The member (or equipment staff over their
// record) confirms. A station that uses the item is named, and the item is taken out of it. One change: either
// all of it happens or none does (backend routers/teams_ownership.py::give_to_team).
export default function GiveToTeamDialog({ teamId, memberId, item, onClose, onGiven, onReload }: {
  teamId: number; memberId: number; item: TeamEquipmentResponse; onClose: () => void; onGiven: () => void; onReload: () => void;
}) {
  const [owners, setOwners] = useState<TeamAssetOwner[]>();
  const [ownerId, setOwnerId] = useState<number | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const { busy, error, run } = useManagementMutation();
  const stations = item.used_by.map((s) => s.name);

  useEffect(() => {
    let active = true;
    teamOwnerApi.list(teamId).then(({ data }) => { if (active) setOwners(data.owners); }).catch(() => { if (active) setOwners([]); });
    return () => { active = false; };
  }, [teamId]);

  const submit = () => void run('give', 'Could not give the item to the team.', async () => {
    if (ownerId == null) return;
    await teamOwnershipApi.giveToTeam(teamId, memberId, item.id, { version: item.version, owner_id: ownerId, confirm: true, unlink_stations: stations.length > 0 });
    onGiven();
  });

  return (
    <MemberDialog title={`Give ${item.make_model} to the team?`} action="Give to the team" busy={Boolean(busy)} error={error}
      disabled={ownerId == null || !confirmed} onClose={onClose} onSubmit={submit} onReload={onReload}>
      <Typography variant="body2">
        It becomes a team item, recorded as a donation from this member, received today. It leaves the member's own equipment list. This cannot be undone from here.
      </Typography>
      {/* Shows when a station uses the item. */}
      {stations.length > 0 && <Typography variant="body2" sx={{
        color: "warning.main"
      }}>
        {stations.join(', ')} {stations.length === 1 ? 'uses' : 'use'} this item. It is taken out of {stations.length === 1 ? 'that station' : 'those stations'}.
      </Typography>}
      {owners && owners.length === 0 && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        The team has no owners yet. A team administrator or equipment manager adds them on the Owners page.
      </Typography>}
      <TextField select label="Who owns it" value={ownerId ?? ''} required fullWidth disabled={!owners?.length}
        onChange={(e) => setOwnerId(e.target.value === '' ? null : Number(e.target.value))}>
        {(owners ?? []).map((o) => <MenuItem key={o.id} value={o.id}>{o.name}</MenuItem>)}
      </TextField>
      <FormControlLabel label={`I am giving ${itemLine(item)} to the team`} control={<Checkbox checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />} />
    </MemberDialog>
  );
}
