import { useState } from 'react';
import { Checkbox, FormControlLabel, MenuItem, Stack, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { teamOwnerApi, type TeamAssetOwner, type TeamAssetOwnerList } from '../../../services/api';
import { personLabel } from '../../../utils/teamEquipment';
import {
  emptyOwnerDraft, EXEMPT_LABELS, OWNER_KIND_LABELS, OWNER_KINDS, ownerDraftFrom, ownerDraftProblem, ownerFields, ownerPatch,
  type OwnerDraft,
} from '../../../utils/teamOwnership';

// ========== ADD OR EDIT AN EQUIPMENT OWNER ==========
// One form for both. An owner is a name on the team's list: an agency, an organization, a member, or someone
// else. The nonprofit details (status, EIN, mailing address) go only with an organization and are for the
// acknowledgment letter. They are team-staff only: the server sends them to no one else.
export default function OwnerDialog({ teamId, owner, list, onClose, onSaved }: {
  teamId: number;
  /** The owner to edit; absent to add one. */
  owner?: TeamAssetOwner;
  list: TeamAssetOwnerList;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<OwnerDraft>(() => (owner ? ownerDraftFrom(owner) : emptyOwnerDraft()));
  const [touched, setTouched] = useState(false);
  const { busy, error, run } = useManagementMutation();
  const set = <K extends keyof OwnerDraft>(key: K, value: OwnerDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const problem = ownerDraftProblem(draft);
  const withDetails = list.may_see_details;

  const submit = () => {
    setTouched(true);
    if (problem) return;
    void run('save', 'Could not save the owner.', async () => {
      if (owner) {
        await teamOwnerApi.update(teamId, owner.id, { version: owner.version ?? 1, ...ownerPatch(owner, draft, withDetails) });
      } else {
        await teamOwnerApi.add(teamId, ownerFields(draft, withDetails));
      }
      onSaved();
      onClose();
    });
  };

  const nameProblem = touched && !draft.name.trim();
  const einProblem = touched && Boolean(problem) && !nameProblem;
  return (
    <MemberDialog title={owner ? `Edit ${owner.name}` : 'Add an owner'} action={owner ? 'Save' : 'Add'} busy={Boolean(busy)}
      error={error} onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <TextField label="Name" value={draft.name} onChange={(e) => set('name', e.target.value)} fullWidth required autoFocus={!owner}
        error={nameProblem} helperText={nameProblem ? problem : 'For example County EMA or the club'} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField select label="Type" value={draft.kind} onChange={(e) => set('kind', e.target.value as OwnerDraft['kind'])} fullWidth>
        {OWNER_KINDS.map((k) => <MenuItem key={k} value={k}>{OWNER_KIND_LABELS[k]}</MenuItem>)}
      </TextField>

      {/* Shows for an agency: link it to one of the team's served agencies, if it is one. */}
      {draft.kind === 'agency' && <TextField select label="Served agency" value={draft.agency_id ?? ''} fullWidth
        onChange={(e) => set('agency_id', e.target.value === '' ? null : Number(e.target.value))}
        helperText="Optional. Links this owner to an agency on the team's Agencies page.">
        <MenuItem value="">Not linked</MenuItem>
        {(list.agency_choices ?? []).map((a) => <MenuItem key={a.id} value={a.id}>{a.name}</MenuItem>)}
      </TextField>}
      {/* Shows for a member: link it to their roster record. */}
      {draft.kind === 'member' && <TextField select label="Member" value={draft.membership_id ?? ''} fullWidth
        onChange={(e) => set('membership_id', e.target.value === '' ? null : Number(e.target.value))}
        helperText="Optional. Links this owner to the member's roster record.">
        <MenuItem value="">Not linked</MenuItem>
        {(list.member_choices ?? []).map((p) => <MenuItem key={p.membership_id} value={p.membership_id}>{personLabel(p)}</MenuItem>)}
      </TextField>}

      {/* ---------- An organization: the details the acknowledgment letter needs ---------- */}
      {draft.kind === 'organization' && withDetails && <>
        <FormControlLabel label="A nonprofit organization" control={<Checkbox checked={draft.is_nonprofit}
          onChange={(e) => set('is_nonprofit', e.target.checked)} />} />
        {draft.is_nonprofit && <>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField select label="501(c)(3) status" value={draft.exempt_501c3} fullWidth
              onChange={(e) => set('exempt_501c3', e.target.value as OwnerDraft['exempt_501c3'])}>
              <MenuItem value="">Not recorded</MenuItem>
              {(Object.keys(EXEMPT_LABELS) as (keyof typeof EXEMPT_LABELS)[]).map((k) => <MenuItem key={k} value={k}>{EXEMPT_LABELS[k]}</MenuItem>)}
            </TextField>
            <TextField label="Effective date" type="date" value={draft.exempt_effective_on} fullWidth
              onChange={(e) => set('exempt_effective_on', e.target.value)} slotProps={{
              inputLabel: { shrink: true }
            }} />
          </Stack>
          <TextField label="EIN" value={draft.ein} onChange={(e) => set('ein', e.target.value)} fullWidth placeholder="12-3456789"
            error={einProblem} helperText={einProblem ? problem : 'Printed on the acknowledgment letter. Only team administrators and equipment managers see it.'}
            slotProps={{
              htmlInput: { maxLength: 10 }
            }} />
          <TextField label="Mailing address" value={draft.address} onChange={(e) => set('address', e.target.value)} fullWidth multiline minRows={2}
            helperText="Printed on the acknowledgment letter." slotProps={{
            htmlInput: { maxLength: 500 }
          }} />
        </>}
      </>}
      {withDetails && <TextField label="Notes" value={draft.notes} onChange={(e) => set('notes', e.target.value)} fullWidth multiline minRows={2}
        slotProps={{
          htmlInput: { maxLength: 2000 }
        }} />}
      {owner && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Changing the name changes it on every item and in the history.</Typography>}
    </MemberDialog>
  );
}
