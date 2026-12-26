import { useEffect, useState } from 'react';
import { MenuItem, Stack, TextField, Typography } from '@mui/material';
import { ServiceReminder } from '../maintenance/MaintenanceSection';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { teamAssetApi, teamOwnerApi, type TeamAsset, type TeamAssetList, type TeamAssetOwner } from '../../../services/api';
import {
  assetDraftFrom, assetDraftProblem, assetFields, assetPatch, CATEGORIES, CATEGORY_LABELS, CONDITIONS, CONDITION_LABELS,
  emptyAssetDraft, personLabel, type AssetDraft,
} from '../../../utils/teamEquipment';
import { ACQUIRED_HOWS, ACQUIRED_LABELS } from '../../../utils/teamOwnership';

// ========== ADD OR EDIT AN EQUIPMENT ITEM ==========
// One form for both. Adding an item also says where it starts (inside a kit, or with a member); that is its
// first custody row. After that, where it is and who has it change only through the custody actions on the
// item's page (Check out, Transfer, Return...), so the edit form leaves them out.
// An item inside a kit is held with the kit, so choosing a kit hides the holder fields and sends them empty.
// A 409 (someone saved first) shows the stale message with Reload, as other Teams forms do.
export default function AssetDialog({ teamId, asset, parentId, register, onClose, onSaved }: {
  teamId: number;
  /** The item to edit; absent to add one. */
  asset?: TeamAsset;
  /** Add the new item inside this kit. */
  parentId?: number | null;
  register: TeamAssetList;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<AssetDraft>(() => asset ? assetDraftFrom(asset) : emptyAssetDraft(parentId ?? null));
  const [touched, setTouched] = useState(false);
  // "Other place" is chosen when the item has free text and no location from the list, or the editor picks it.
  const [otherPlace, setOtherPlace] = useState(() => draft.usual_location_id == null && draft.usual_location !== '');
  const { busy, error, run } = useManagementMutation();
  const details = register.may_see_details;
  // Adding only: the team's owners, for the first owner. After that the owner changes by a transfer on the item's page.
  const [owners, setOwners] = useState<TeamAssetOwner[]>([]);
  useEffect(() => {
    if (asset) return;
    let active = true;
    teamOwnerApi.list(teamId).then(({ data }) => { if (active) setOwners(data.owners); }).catch(() => undefined);
    return () => { active = false; };
  }, [teamId, asset]);
  const set = <K extends keyof AssetDraft>(key: K, value: AssetDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const problem = assetDraftProblem(draft);
  const inKit = draft.parent_id != null;

  // A kit can't go inside itself; the server also refuses deeper loops.
  const kits = (register.kits ?? []).filter((kit) => kit.id !== asset?.id);
  // The current holder stays choosable even if they are no longer a teammate.
  const choices = [...(register.holder_choices ?? [])];
  if (asset?.holder && asset.held_by_membership_id != null && !choices.some((p) => p.membership_id === asset.held_by_membership_id)) {
    choices.push(asset.holder);
  }

  // The team's locations that are not archived, with the item's current one kept even when it has been archived.
  const places = [...(register.location_choices ?? [])];
  if (asset?.usual_location_id != null && asset.usual_location_name && !places.some((p) => p.id === asset.usual_location_id)) {
    places.push({ id: asset.usual_location_id, name: `${asset.usual_location_name} (archived)`, location_type: 'other' });
  }
  const placeValue = draft.usual_location_id ?? (otherPlace || draft.usual_location ? 'other' : '');
  const pickPlace = (value: string) => {
    if (value === '') { setOtherPlace(false); setDraft((d) => ({ ...d, usual_location_id: null, usual_location: '' })); }
    else if (value === 'other') { setOtherPlace(true); setDraft((d) => ({ ...d, usual_location_id: null })); }
    else { setOtherPlace(false); setDraft((d) => ({ ...d, usual_location_id: Number(value), usual_location: '' })); }
  };

  const submit = () => {
    setTouched(true);
    if (problem) return;
    void run('save', 'Could not save the item.', async () => {
      if (asset) {
        await teamAssetApi.update(teamId, asset.id, { version: asset.version, ...assetPatch(asset, draft, details) });
      } else {
        await teamAssetApi.add(teamId, assetFields(draft, details));
      }
      onSaved();
      onClose();
    });
  };

  const field = (key: 'name' | 'make' | 'model' | 'serial_number' | 'asset_tag' | 'usual_location' | 'held_note' | 'notes',
    label: string, extra: Record<string, unknown> = {}) =>
    <TextField label={label} value={draft[key]} onChange={(e) => set(key, e.target.value)} fullWidth {...extra} />;

  return (
    <MemberDialog title={asset ? `Edit ${asset.name}` : 'Add equipment'} action={asset ? 'Save' : 'Add'} busy={Boolean(busy)}
      error={error} onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      {asset?.condition === 'out_of_service' && draft.condition !== 'out_of_service' && <ServiceReminder team={teamId} asset={asset.id} />}
      {/* ---------- What it is ---------- */}
      {field('name', 'Name', { required: true, autoFocus: !asset, error: touched && Boolean(problem), helperText: touched && problem ? problem : 'For example Go-kit 2 or FT-891 #1', slotProps: { htmlInput: { maxLength: 200 } } })}
      <TextField select label="Category" value={draft.category} onChange={(e) => set('category', e.target.value as AssetDraft['category'])} fullWidth>
        {CATEGORIES.map((c) => <MenuItem key={c} value={c}>{CATEGORY_LABELS[c]}</MenuItem>)}
      </TextField>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        {field('make', 'Make', { slotProps: { htmlInput: { maxLength: 100 } } })}
        {field('model', 'Model', { slotProps: { htmlInput: { maxLength: 100 } } })}
      </Stack>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        {details && field('serial_number', 'Serial number', { slotProps: { htmlInput: { maxLength: 100 } } })}
        {field('asset_tag', 'Asset tag', { helperText: "The team's own label on it", slotProps: { htmlInput: { maxLength: 100 } } })}
      </Stack>
      {/* ---------- Owner: chosen from the team's list when adding; changed later by Transfer ownership ---------- */}
      {!asset && <>
        <TextField select label="Owner" value={draft.owner_id ?? ''} fullWidth
          onChange={(e) => set('owner_id', e.target.value === '' ? null : Number(e.target.value))}
          helperText={owners.length ? 'Who owns it. Leave blank if not known.' : 'The team has no owners yet. Add them on the Owners page, or leave this blank.'}>
          <MenuItem value="">Not recorded</MenuItem>
          {owners.map((o) => <MenuItem key={o.id} value={o.id}>{o.name}</MenuItem>)}
        </TextField>
        {/* Shows once an owner is chosen: how and when it came in. */}
        {draft.owner_id != null && <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField select label="How it came in" value={draft.acquired_how} fullWidth
            onChange={(e) => set('acquired_how', e.target.value as AssetDraft['acquired_how'])}>
            <MenuItem value="">Not recorded</MenuItem>
            {ACQUIRED_HOWS.map((h) => <MenuItem key={h} value={h}>{ACQUIRED_LABELS[h]}</MenuItem>)}
          </TextField>
          <TextField label="Date" type="date" value={draft.acquired_on} onChange={(e) => set('acquired_on', e.target.value)}
            fullWidth slotProps={{
            inputLabel: { shrink: true }
          }} />
        </Stack>}
      </>}
      {asset && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>To change the owner, open the item and use Transfer ownership.</Typography>}

      {/* ---------- Its state ---------- */}
      <TextField select label="Condition" value={draft.condition} onChange={(e) => set('condition', e.target.value as AssetDraft['condition'])} fullWidth>
        {CONDITIONS.map((c) => <MenuItem key={c} value={c}>{c === 'unknown' ? 'Unknown' : CONDITION_LABELS[c]}</MenuItem>)}
      </TextField>

      {/* ---------- Where it starts: adding only. After that, the custody actions move it. ---------- */}
      {!asset && <TextField select label="Inside a kit" value={draft.parent_id ?? ''} fullWidth
        onChange={(e) => set('parent_id', e.target.value === '' ? null : Number(e.target.value))}>
        <MenuItem value="">Not in a kit</MenuItem>
        {kits.map((kit) => <MenuItem key={kit.id} value={kit.id}>{kit.name}</MenuItem>)}
      </TextField>}
      {/* ---------- Usually kept at: a location from the team's list, or another place typed in ---------- */}
      <TextField select label="Usually kept at" value={placeValue} onChange={(e) => pickPlace(e.target.value)} fullWidth
        helperText={places.length ? undefined : 'The team has no locations yet. Type the place under Other place.'}>
        <MenuItem value="">Not recorded</MenuItem>
        {places.map((place) => <MenuItem key={place.id} value={place.id}>{place.name}</MenuItem>)}
        <MenuItem value="other">Other place</MenuItem>
      </TextField>
      {/* Shows for Other place: anything that is not on the team's list. */}
      {placeValue === 'other' && field('usual_location', 'Other place', { slotProps: { htmlInput: { maxLength: 200 } } })}
      {/* Adding a loose item: who has it now, if anyone. An item in a kit is held with the kit. */}
      {!asset && (inKit ? <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>An item inside a kit is held with the kit.</Typography> : <>
        <TextField select label="With a member now" value={draft.held_by_membership_id ?? ''} fullWidth
          onChange={(e) => set('held_by_membership_id', e.target.value === '' ? null : Number(e.target.value))}>
          <MenuItem value="">No one</MenuItem>
          {choices.map((p) => <MenuItem key={p.membership_id} value={p.membership_id}>{personLabel(p)}</MenuItem>)}
        </TextField>
        {draft.held_by_membership_id != null && <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField label="With them since" type="date" value={draft.held_since} onChange={(e) => set('held_since', e.target.value)}
            fullWidth slotProps={{
            inputLabel: { shrink: true }
          }} />
          {details && field('held_note', 'Handoff note', { slotProps: { htmlInput: { maxLength: 500 } } })}
        </Stack>}
      </>)}
      {/* Editing: where it is and who has it are on the item's page. */}
      {asset && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>To change where it is or who has it, open the item and use Check out, Transfer or Return.</Typography>}
      {details && field('notes', 'Notes', { multiline: true, minRows: 2, slotProps: { htmlInput: { maxLength: 20000 } } })}
    </MemberDialog>
  );
}
