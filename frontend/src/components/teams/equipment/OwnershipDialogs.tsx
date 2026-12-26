import { useState } from 'react';
import { Checkbox, FormControlLabel, MenuItem, Stack, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import {
  teamAssetApi, teamOwnershipApi, type TeamAssetAcquisitionFields, type TeamAssetDetail, type TeamAssetDonation,
  type TeamAssetOwnerRef, type TeamLibraryPerson, type TeamOwnershipEvent, type TeamOwnershipEventFields, type TeamOwnershipKind,
  type TeamOwnershipResult,
} from '../../../services/api';
import { personLabel } from '../../../utils/teamEquipment';
import {
  ACQUIRED_HOWS, ACQUIRED_LABELS, centsToInput, DISPOSAL_LABELS, DISPOSAL_REASONS, eventTitle, INSURED_LABELS, inputToCents, MONEY_PROBLEM,
  todayInput,
} from '../../../utils/teamOwnership';

// ========== OWNERSHIP DIALOGS ==========
// The forms on an item's Ownership and value section. Each carries the version the page read, so someone
// else's change shows the stale message with Reload. Which are offered is the server's call
// (`actions.manage_ownership`); the server checks every rule again.

const text = (value: string) => value.trim() || null;

// ---------- Acquired, transferred, disposed, and a correction of any of them ----------
export type OwnershipMode = 'acquire' | 'transfer' | 'dispose' | 'correct';

const TITLES: Record<OwnershipMode, string> = {
  acquire: 'Set the owner', transfer: 'Transfer ownership', dispose: 'Record disposal', correct: 'Correct a row',
};
const BUTTONS: Record<OwnershipMode, string> = { acquire: 'Set owner', transfer: 'Transfer', dispose: 'Record disposal', correct: 'Save correction' };
const KIND_LABELS: Record<TeamOwnershipKind, string> = { acquired: 'Acquired', transferred: 'Transferred', disposed: 'Disposed of' };

export function OwnershipDialog({ teamId, asset, mode, event, ownerChoices, currentOwnerId, onClose, onSaved }: {
  teamId: number;
  asset: TeamAssetDetail;
  mode: OwnershipMode;
  /** The row being corrected (mode correct). */
  event?: TeamOwnershipEvent;
  ownerChoices: TeamAssetOwnerRef[];
  currentOwnerId: number | null;
  onClose: () => void;
  onSaved: (result: TeamOwnershipResult) => void;
}) {
  const [kind, setKind] = useState<TeamOwnershipKind>(event?.kind ?? (mode === 'dispose' ? 'disposed' : mode === 'transfer' ? 'transferred' : 'acquired'));
  const [ownerId, setOwnerId] = useState<number | null>(event?.to_owner?.id ?? null);
  const [date, setDate] = useState(event?.happened_on ?? (mode === 'acquire' ? '' : todayInput()));
  const [reason, setReason] = useState<string>(event?.disposal_reason ?? '');
  const [price, setPrice] = useState(centsToInput(event?.sale_price_cents));
  const [note, setNote] = useState(mode === 'correct' ? '' : '');
  const [touched, setTouched] = useState(false);
  const { busy, error, run } = useManagementMutation();

  const needsOwner = kind !== 'disposed';
  const sold = kind === 'disposed' && reason === 'sold';
  const cents = sold ? inputToCents(price) : null;
  const priceBad = sold && Number.isNaN(cents);
  // An owner the row names may have been archived since; it stays choosable on a correction of that row.
  const choices = [...ownerChoices.filter((o) => mode !== 'transfer' || o.id !== currentOwnerId)];
  if (event?.to_owner && !choices.some((o) => o.id === event.to_owner!.id)) choices.push(event.to_owner);

  const problem = (needsOwner && ownerId == null ? 'Choose the owner.' : '')
    || (kind !== 'acquired' && !date ? 'Enter the date.' : '')
    || (kind === 'disposed' && !reason ? 'Choose the reason.' : '')
    || (priceBad ? MONEY_PROBLEM : '')
    || (mode === 'correct' && !note.trim() ? 'Say what was wrong.' : '');

  const submit = () => {
    setTouched(true);
    if (problem) return;
    const fields: TeamOwnershipEventFields = {
      kind, to_owner_id: needsOwner ? ownerId : null, happened_on: date || null, note: text(note),
      disposal_reason: kind === 'disposed' ? reason as TeamOwnershipEventFields['disposal_reason'] : null,
      sale_price_cents: sold ? cents : null,
    };
    void run('save', 'Could not save.', async () => {
      const { data } = mode === 'correct' && event
        ? await teamOwnershipApi.correct(teamId, asset.id, event.id, { version: asset.version, ...fields, note: note.trim() })
        : await teamOwnershipApi.record(teamId, asset.id, { version: asset.version, ...fields });
      onSaved(data);
      onClose();
    });
  };

  return (
    <MemberDialog title={mode === 'correct' && event ? `Correct: ${eventTitle(event)}` : TITLES[mode]} action={BUTTONS[mode]}
      color={mode === 'dispose' ? 'error' : 'primary'} busy={Boolean(busy)} error={error} onClose={onClose} onSubmit={submit}
      onReload={() => { onClose(); }} maxWidth="sm">
      {mode === 'correct' && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        The original stays in the history, marked as corrected. Fill in what the row should have said.
      </Typography>}
      {mode === 'dispose' && <Typography variant="body2">
        Disposing of {asset.name} retires it. It stays in the history, and you can still see it under Retired.
      </Typography>}
      {mode === 'correct' && <TextField select label="What happened" value={kind} fullWidth
        onChange={(e) => setKind(e.target.value as TeamOwnershipKind)}>
        {(Object.keys(KIND_LABELS) as TeamOwnershipKind[]).map((k) => <MenuItem key={k} value={k}>{KIND_LABELS[k]}</MenuItem>)}
      </TextField>}
      {needsOwner && <TextField select required label={mode === 'transfer' ? 'New owner' : 'Owner'} value={ownerId ?? ''} fullWidth
        error={touched && ownerId == null} onChange={(e) => setOwnerId(e.target.value === '' ? null : Number(e.target.value))}
        helperText={choices.length ? undefined : 'No other owners yet. Add one on the Owners page first.'}>
        {choices.map((o) => <MenuItem key={o.id} value={o.id}>{o.name}</MenuItem>)}
      </TextField>}
      {kind === 'disposed' && <TextField select required label="Reason" value={reason} fullWidth error={touched && !reason}
        onChange={(e) => setReason(e.target.value)}>
        {DISPOSAL_REASONS.map((r) => <MenuItem key={r} value={r}>{DISPOSAL_LABELS[r]}</MenuItem>)}
      </TextField>}
      {/* Shows when the reason is Sold: what it sold for. */}
      {sold && <TextField label="Sale price" value={price} onChange={(e) => setPrice(e.target.value)} fullWidth placeholder="125.00"
        error={touched && priceBad} helperText={touched && priceBad ? MONEY_PROBLEM : 'In dollars. Optional.'} />}
      <TextField label={kind === 'acquired' ? 'Date acquired' : kind === 'disposed' ? 'Date disposed of' : 'Date transferred'} type="date" value={date}
        required={kind !== 'acquired'} error={touched && kind !== 'acquired' && !date} onChange={(e) => setDate(e.target.value)}
        fullWidth helperText={kind === 'acquired' ? 'Optional.' : undefined} slotProps={{
        inputLabel: { shrink: true }
      }} />
      <TextField label={mode === 'correct' ? 'What was wrong' : 'Note'} value={note} onChange={(e) => setNote(e.target.value)} fullWidth multiline
        minRows={2} required={mode === 'correct'} error={touched && mode === 'correct' && !note.trim()} helperText={mode === 'correct' ? undefined : 'Optional. Attach a transfer memo or bill of sale afterward.'}
        slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
      {touched && problem && !priceBad && <Typography variant="body2" color="error">{problem}</Typography>}
    </MemberDialog>
  );
}

// ---------- How and when it came in, what it cost and is worth, and the grant details ----------
export function AcquisitionDialog({ teamId, asset, onClose, onSaved }: {
  teamId: number; asset: TeamAssetDetail; onClose: () => void; onSaved: () => void;
}) {
  const a = asset.acquisition;
  const [how, setHow] = useState<string>(a?.acquired_how ?? '');
  const [on, setOn] = useState(a?.acquired_on ?? '');
  const [from, setFrom] = useState(a?.acquired_from ?? '');
  const [cost, setCost] = useState(centsToInput(a?.cost_cents));
  const [value, setValue] = useState(centsToInput(a?.replacement_value_cents));
  const [insured, setInsured] = useState<string>(a?.insured ?? '');
  const [insuredNote, setInsuredNote] = useState(a?.insured_note ?? '');
  const [source, setSource] = useState(a?.funding_source ?? '');
  const [award, setAward] = useState(a?.award_number ?? '');
  const [share, setShare] = useState(a?.federal_share_percent != null ? String(a.federal_share_percent) : '');
  const [inventory, setInventory] = useState(a?.last_inventory_on ?? '');
  const [touched, setTouched] = useState(false);
  const { busy, error, run } = useManagementMutation();

  const grant = how === 'grant_funded';
  const costCents = inputToCents(cost);
  const valueCents = inputToCents(value);
  const shareNumber = share.trim() === '' ? null : Number(share);
  const shareBad = shareNumber != null && (!Number.isFinite(shareNumber) || shareNumber < 0 || shareNumber > 100);
  const bad = Number.isNaN(costCents) || Number.isNaN(valueCents) || shareBad;

  const submit = () => {
    setTouched(true);
    if (bad) return;
    // Grant fields go with grant-funded items only: sent empty otherwise, which clears them.
    const fields: Partial<TeamAssetAcquisitionFields> = {
      acquired_how: (how || null) as TeamAssetAcquisitionFields['acquired_how'], acquired_on: on || null, acquired_from: text(from),
      cost_cents: costCents, replacement_value_cents: valueCents,
      insured: (insured || null) as TeamAssetAcquisitionFields['insured'], insured_note: insured ? text(insuredNote) : null,
      funding_source: grant ? text(source) : null, award_number: grant ? text(award) : null,
      federal_share_percent: grant ? shareNumber : null, last_inventory_on: inventory || null,
    };
    void run('save', 'Could not save.', async () => {
      await teamAssetApi.update(teamId, asset.id, { version: asset.version, ...fields });
      onSaved();
      onClose();
    });
  };

  return (
    <MemberDialog title={`Ownership and value: ${asset.name}`} action="Save" busy={Boolean(busy)} error={error} onClose={onClose}
      onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        <TextField select label="How it came in" value={how} onChange={(e) => setHow(e.target.value)} fullWidth>
          <MenuItem value="">Not recorded</MenuItem>
          {ACQUIRED_HOWS.map((h) => <MenuItem key={h} value={h}>{ACQUIRED_LABELS[h]}</MenuItem>)}
        </TextField>
        <TextField label="Date" type="date" value={on} onChange={(e) => setOn(e.target.value)} fullWidth slotProps={{
          inputLabel: { shrink: true }
        }} />
      </Stack>
      <TextField label="Acquired from" value={from} onChange={(e) => setFrom(e.target.value)} fullWidth helperText="Who sold or gave it, or the shop it came from."
        slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        <TextField label="Cost" value={cost} onChange={(e) => setCost(e.target.value)} fullWidth placeholder="450.00"
          error={touched && Number.isNaN(costCents)} helperText={touched && Number.isNaN(costCents) ? MONEY_PROBLEM : 'In dollars.'} />
        <TextField label="Replacement value" value={value} onChange={(e) => setValue(e.target.value)} fullWidth placeholder="500.00"
          error={touched && Number.isNaN(valueCents)} helperText={touched && Number.isNaN(valueCents) ? MONEY_PROBLEM : 'In dollars.'} />
      </Stack>
      <TextField select label="Insured" value={insured} onChange={(e) => setInsured(e.target.value)} fullWidth>
        <MenuItem value="">Not recorded</MenuItem>
        {(Object.keys(INSURED_LABELS) as (keyof typeof INSURED_LABELS)[]).map((k) => <MenuItem key={k} value={k}>{INSURED_LABELS[k]}</MenuItem>)}
      </TextField>
      {insured && <TextField label="Insurance note" value={insuredNote} onChange={(e) => setInsuredNote(e.target.value)} fullWidth
        helperText="Who insures it and the policy, such as the EMA's property policy." slotProps={{
        htmlInput: { maxLength: 500 }
      }} />}
      {/* Shows for a grant-funded item: what the grant rules ask a property record to carry (2 CFR 200.313(d)(1)). */}
      {grant && <>
        <TextField label="Funding source" value={source} onChange={(e) => setSource(e.target.value)} fullWidth helperText="The grant program, such as a state homeland security grant."
          slotProps={{
            htmlInput: { maxLength: 200 }
          }} />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField label="Award number" value={award} onChange={(e) => setAward(e.target.value)} fullWidth helperText="The Federal Award Identification Number."
            slotProps={{
              htmlInput: { maxLength: 100 }
            }} />
          <TextField label="Federal share (%)" value={share} onChange={(e) => setShare(e.target.value)} fullWidth inputMode="decimal"
            error={touched && shareBad} helperText={touched && shareBad ? 'Enter a number from 0 to 100.' : 'The share the grant paid for.'} />
        </Stack>
      </>}
      <TextField label="Last physical inventory" type="date" value={inventory} onChange={(e) => setInventory(e.target.value)}
        fullWidth helperText={grant ? 'The day someone last counted it. Grant-funded equipment is counted at least every two years.' : 'The day someone last counted it.'}
        slotProps={{
          inputLabel: { shrink: true }
        }} />
    </MemberDialog>
  );
}

// ---------- A donation's details: who gave it, when, what, and what the donor said it was worth ----------
export function DonationDialog({ teamId, asset, event, donation, memberChoices, onClose, onSaved }: {
  teamId: number;
  asset: TeamAssetDetail;
  event: TeamOwnershipEvent;
  /** The donation to edit; absent to add one to this row. */
  donation?: TeamAssetDonation;
  memberChoices: TeamLibraryPerson[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [member, setMember] = useState<number | null>(donation?.donor.membership_id ?? null);
  const [name, setName] = useState(donation?.donor.name ?? '');
  const [address, setAddress] = useState(donation?.donor.address ?? '');
  const [received, setReceived] = useState(donation?.received_on ?? event.happened_on ?? todayInput());
  const [description, setDescription] = useState(donation?.description ?? asset.name);
  const [condition, setCondition] = useState(donation?.condition ?? '');
  const [stated, setStated] = useState(centsToInput(donation?.stated_value_cents));
  const [sectionB, setSectionB] = useState(donation?.section_b_signed ?? false);
  const [small, setSmall] = useState(donation?.stated_500_or_less ?? false);
  const [touched, setTouched] = useState(false);
  const { busy, error, run } = useManagementMutation();

  const statedCents = inputToCents(stated);
  const problem = (!member && !name.trim() ? 'Choose a member or enter the donor\'s name.' : '')
    || (!received ? 'Enter the date received.' : '') || (!description.trim() ? 'Describe what was given.' : '')
    || (Number.isNaN(statedCents) ? MONEY_PROBLEM : '');

  const submit = () => {
    setTouched(true);
    if (problem) return;
    const fields = {
      donor_membership_id: member, donor_name: text(name), donor_address: text(address), received_on: received,
      description: description.trim(), condition: text(condition), stated_value_cents: statedCents,
      section_b_signed: sectionB, stated_500_or_less: small,
    };
    void run('save', 'Could not save the donation.', async () => {
      if (donation) await teamOwnershipApi.updateDonation(teamId, asset.id, event.id, { version: donation.version, ...fields });
      else await teamOwnershipApi.addDonation(teamId, asset.id, event.id, fields);
      onSaved();
      onClose();
    });
  };

  return (
    <MemberDialog title={donation ? 'Edit donation details' : 'Add donation details'} action={donation ? 'Save' : 'Add'} busy={Boolean(busy)}
      error={error} onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <TextField select label="Donor on the roster" value={member ?? ''} fullWidth
        onChange={(e) => setMember(e.target.value === '' ? null : Number(e.target.value))}
        helperText="Leave blank when the donor is not on the team.">
        <MenuItem value="">Not on the roster</MenuItem>
        {memberChoices.map((p) => <MenuItem key={p.membership_id} value={p.membership_id}>{personLabel(p)}</MenuItem>)}
      </TextField>
      <TextField label="Donor name" value={name} onChange={(e) => setName(e.target.value)} fullWidth error={touched && !member && !name.trim()}
        helperText={member ? 'Leave blank to use the roster name.' : 'Required when the donor is not on the roster.'} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField label="Donor mailing address" value={address} onChange={(e) => setAddress(e.target.value)} fullWidth multiline minRows={2}
        helperText="Printed on the acknowledgment letter. Only team administrators and equipment managers see it." slotProps={{
        htmlInput: { maxLength: 500 }
      }} />
      <TextField label="Date received" type="date" value={received} required onChange={(e) => setReceived(e.target.value)}
        fullWidth error={touched && !received} slotProps={{
        inputLabel: { shrink: true }
      }} />
      <TextField label="What was given" value={description} required onChange={(e) => setDescription(e.target.value)} fullWidth
        error={touched && !description.trim()} helperText="Printed on the acknowledgment letter, without a value." slotProps={{
        htmlInput: { maxLength: 500 }
      }} />
      <TextField label="Condition when received" value={condition} onChange={(e) => setCondition(e.target.value)} fullWidth slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField label="Value the donor stated" value={stated} onChange={(e) => setStated(e.target.value)} fullWidth placeholder="250.00"
        error={touched && Number.isNaN(statedCents)} helperText={touched && Number.isNaN(statedCents) ? MONEY_PROBLEM : 'In dollars. Optional. It is never printed on the letter.'} />
      <FormControlLabel label="The owner signed Form 8283, Section B" control={<Checkbox checked={sectionB} onChange={(e) => setSectionB(e.target.checked)} />} />
      <FormControlLabel label="The donor stated a value of $500 or less" control={<Checkbox checked={small} onChange={(e) => setSmall(e.target.checked)} />} />
      {touched && problem && !Number.isNaN(statedCents) && <Typography variant="body2" color="error">{problem}</Typography>}
    </MemberDialog>
  );
}
