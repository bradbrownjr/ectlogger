import { useState } from 'react';
import { Autocomplete, Box, Checkbox, FormControlLabel, MenuItem, Stack, TextField, Typography } from '@mui/material';
import { teamApi, type TeamGrantResponse } from '../../../services/api';
import { buildUnitTree, matchesRosterSearch } from '../../../utils/teams';
import { SensitiveText } from '../../shared/Sensitive';
import MemberDialog from '../MemberDialog';
import TitleLink from '../../shared/TitleLink';
import { recordDate } from '../MemberFields';
import { ManagementButton, ManagementFeedback, ManagementList, managementRow } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';

const permissionGroups = [
  { kind: 'team_admin', title: 'Team administrators', label: 'Team administrator',
    description: 'Team administrators manage the team, its roster, settings, units, permissions and section links.' },
  { kind: 'roster_manager', title: 'Roster managers', label: 'Roster manager',
    description: 'Roster managers can see the full roster and update records within the area they manage.' },
  { kind: 'library_editor', title: 'Library editors', label: 'Library editor',
    description: "Library editors add, change and remove items in the team's library. They get no roster access." },
  { kind: 'equipment_manager', title: 'Equipment managers', label: 'Equipment manager',
    description: "Equipment managers add and change the team's equipment. They get no roster access." },
] as const;

type GrantKind = typeof permissionGroups[number]['kind'];

async function loadPermissions(id: number) {
  const [grants, units, roster] = await Promise.all([teamApi.grants(id), teamApi.units(id), teamApi.roster(id)]);
  // Grants are effective for trainees, active members and reserves with accounts.
  const members = roster.data.members.filter(({ has_account, stage }) =>
    has_account && (stage === 'trainee' || stage === 'active' || stage === 'reserve'));
  return { grants: grants.data, units: units.data, members };
}

function personLabel(person: { name?: string | null; callsign?: string | null }) {
  return [person.name, person.callsign].filter(Boolean).join(' · ') || 'Unnamed member';
}

// ========== TEAM ADMINISTRATORS AND ROSTER MANAGERS ==========
export default function PermissionsTab({ teamId, refreshTeam }: { teamId: number; refreshTeam: () => void }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadPermissions, 'Could not load permissions.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [dialog, setDialog] = useState<'add' | TeamGrantResponse>();
  const [membership, setMembership] = useState<number>();
  const [kind, setKind] = useState<GrantKind>('team_admin');
  const [unitId, setUnitId] = useState<number>();
  const [descendants, setDescendants] = useState(false);
  if (!data) return <ManagementFeedback error={loadError} label="Loading permissions" />;

  const close = () => { setDialog(undefined); clearError(); };
  const openAdd = () => {
    setMembership(undefined);
    setKind('team_admin');
    setUnitId(undefined);
    setDescendants(false);
    setDialog('add');
  };
  const submit = () => {
    if (!dialog || (dialog === 'add' && membership == null)) return;
    void run('grant', 'Could not change the permission.', async () => {
      if (dialog === 'add' && membership != null) {
        const scope = kind === 'roster_manager' ? unitId ?? null : null;
        await teamApi.createGrant(teamId, {
          membership_id: membership, kind, unit_id: scope, include_descendants: scope !== null && descendants,
        });
      } else if (dialog !== 'add') {
        await teamApi.revokeGrant(teamId, dialog.id, dialog.version);
      }
      close();
      // A team administrator may have removed their own permission.
      if (dialog !== 'add' && dialog.kind === 'team_admin') refreshTeam();
      reload();
    });
  };

  function grantRow(grant: TeamGrantResponse) {
    const unit = data?.units.find(({ id }) => id === grant.unit_id);
    const scope = grant.unit_id == null ? 'Whole team' : unit?.name ?? 'Unknown unit';
    return (
      <Box key={grant.id} component="li" sx={managementRow}>
        <Box sx={{ minWidth: 0, flex: '1 1 210px' }}>
          <Typography><TitleLink to={`/teams/${teamId}/members/${grant.membership_id}`}>{personLabel(grant)}</TitleLink></Typography>
          <Typography variant="body2" component="div" sx={{
            color: "text.secondary"
          }}>
            Granted by <SensitiveText text={grant.granted_by ?? 'Unknown'} /> · {recordDate(grant.granted_at)}
          </Typography>
          {/* A roster manager may cover the whole team or one unit and its descendants. */}
          {grant.kind === 'roster_manager' && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {scope}{unit?.archived_at && ' (archived)'}
            {grant.unit_id != null && (grant.include_descendants ? ' · Includes units below' : ' · This unit only')}
          </Typography>}
        </Box>
        <ManagementButton variant="outlined" color="error" aria-label={`Remove permission for ${personLabel(grant)}`}
          onClick={() => setDialog(grant)}>Remove</ManagementButton>
      </Box>
    );
  }

  return <Stack spacing={3}>
    <Box><ManagementButton variant="contained" onClick={openAdd}>Add</ManagementButton></Box>
    {permissionGroups.map((group) => <Stack component="section" key={group.kind} spacing={1}>
      <Typography variant="h6" component="h2">{group.title}</Typography>
      <Typography>{group.description}</Typography>
      <ManagementList items={data.grants.filter((grant) => grant.kind === group.kind)} label={group.title.toLowerCase()}
        empty={`No ${group.title.toLowerCase()}.`} matches={matchesRosterSearch} render={grantRow} />
    </Stack>)}

    {/* ========== ADD OR REMOVE A PERMISSION ========== */}
    {dialog === 'add' && <MemberDialog title="Add permission" action="Add" busy={Boolean(busy)}
      disabled={membership == null} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
      <Autocomplete options={data.members} value={data.members.find(({ id }) => id === membership) ?? null}
        getOptionLabel={personLabel} isOptionEqualToValue={(option, value) => option.id === value.id}
        disabled={Boolean(busy)} onChange={(_, member) => setMembership(member?.id)}
        noOptionsText="No eligible members with accounts."
        renderInput={(params) => <TextField {...params} label="Member" autoFocus required />} />
      <TextField select label="Permission" value={kind} disabled={Boolean(busy)}
        onChange={(event) => { setKind(event.target.value as GrantKind); setUnitId(undefined); setDescendants(false); }}>
        {permissionGroups.map((group) => <MenuItem key={group.kind} value={group.kind}>{group.label}</MenuItem>)}
      </TextField>
      {/* Only a roster manager can be assigned to a unit. */}
      {kind === 'roster_manager' && <>
        <TextField select label="Unit" value={unitId ?? 'whole'} disabled={Boolean(busy)}
          onChange={(event) => { setUnitId(event.target.value === 'whole' ? undefined : Number(event.target.value)); setDescendants(false); }}>
          <MenuItem value="whole">Whole team</MenuItem>
          {buildUnitTree(data.units).active.map(({ unit, indent }) =>
            <MenuItem key={unit.id} value={unit.id} sx={{ pl: 2 + indent, whiteSpace: 'normal' }}>{unit.name}</MenuItem>)}
        </TextField>
        {unitId != null && <FormControlLabel label="Include the units under it"
          control={<Checkbox checked={descendants} disabled={Boolean(busy)} onChange={(_, checked) => setDescendants(checked)} />} />}
      </>}
    </MemberDialog>}
    {dialog && dialog !== 'add' && <MemberDialog title="Remove permission" action="Remove" color="error"
      busy={Boolean(busy)} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
      <Typography>Remove the {permissionGroups.find(({ kind }) => kind === dialog.kind)?.label.toLowerCase() ?? 'selected'} permission from {personLabel(dialog)}?</Typography>
    </MemberDialog>}
  </Stack>;
}
