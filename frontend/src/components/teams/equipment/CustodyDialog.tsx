import { useMemo, useState } from 'react';
import {
  Checkbox, FormControlLabel, FormGroup, MenuItem, Stack, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material';
import { ServiceReminder } from '../maintenance/MaintenanceSection';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import {
  teamCustodyApi, type TeamAsset, type TeamAssetCondition, type TeamAssetList, type TeamCustodyResult,
} from '../../../services/api';
import { CONDITIONS, CONDITION_LABELS, personLabel } from '../../../utils/teamEquipment';
import {
  emptyPlace, emptyTerms, inputToInstant, kitContents, localNowInput, newRequestId, placeProblem, placeTarget,
  STAFF_ACK_LABELS, STAFF_ACK_METHODS, termsFields, toggleCameBack, type PlaceChoice, type PlaceDraft, type TermsDraft,
} from '../../../utils/teamCustody';

// ========== CUSTODY DIALOGS ==========
// One dialog per custody action on an item's page. Each opens with a fresh retry key (request_id), so a
// double click or a retry after a dropped connection records one handoff, and carries the version the page
// read, so a change by someone else (or a handoff of the kit it is in) shows the stale message with Reload.
// Which actions are offered is the server's call (the item's `actions`); the server checks every rule again.

export type CustodyMode = 'checkout' | 'transfer' | 'return' | 'to_repair' | 'from_repair' | 'missing' | 'found'
  | 'correct' | 'problem' | 'record_ack';

const TITLES: Record<CustodyMode, string> = {
  checkout: 'Check out', transfer: 'Transfer', return: 'Return', to_repair: 'Send for repair',
  from_repair: 'Received from repair', missing: 'Mark missing', found: 'Found', correct: 'Correct the record',
  problem: 'Report a problem', record_ack: 'Record acknowledgment',
};
const BUTTONS: Record<CustodyMode, string> = {
  checkout: 'Check out', transfer: 'Transfer', return: 'Record return', to_repair: 'Send for repair',
  from_repair: 'Record it back', missing: 'Mark missing', found: 'Record found', correct: 'Save correction',
  problem: 'Report', record_ack: 'Record',
};
// Where each action may send the item (backend teams/custody.py MOVES).
const DESTINATIONS: Partial<Record<CustodyMode, PlaceChoice[]>> = {
  transfer: ['member', 'location', 'in_kit'],
  return: ['location', 'in_kit'],
  from_repair: ['location', 'member', 'in_kit'],
  found: ['location', 'member', 'in_kit'],
  correct: ['member', 'location', 'in_kit'],
};
const PLACE_LABELS: Record<PlaceChoice, string> = { member: 'A member', location: 'A place', in_kit: 'Inside a kit' };

function MemberSelect({ label, value, onChange, register, helperText }: {
  label: string; value: number | null; onChange: (id: number | null) => void; register: TeamAssetList; helperText?: string;
}) {
  return <TextField select label={label} value={value ?? ''} onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
    fullWidth required helperText={helperText}>
    {(register.holder_choices ?? []).map((p) => <MenuItem key={p.membership_id} value={p.membership_id}>{personLabel(p)}</MenuItem>)}
  </TextField>;
}

// ---------- Where it goes: a member, a place (a team location or Other place), or a kit ----------
function PlaceFields({ draft, setDraft, choices, register, asset, items }: {
  draft: PlaceDraft; setDraft: (d: PlaceDraft) => void; choices: PlaceChoice[]; register: TeamAssetList; asset: TeamAsset; items: TeamAsset[];
}) {
  // Not into itself or anything inside it: the server refuses those loops too.
  const inside = new Set(kitContents(items, asset.id).map((i) => i.id));
  const kits = (register.kits ?? []).filter((k) => k.id !== asset.id && !inside.has(k.id));
  return (
    <>
      {choices.length > 1 && <ToggleButtonGroup exclusive size="small" value={draft.kind} aria-label="Where it goes"
        onChange={(_, kind: PlaceChoice | null) => kind && setDraft(emptyPlace(kind))} sx={{ flexWrap: 'wrap' }}>
        {choices.map((c) => <ToggleButton key={c} value={c} sx={{ minHeight: 44 }}>{PLACE_LABELS[c]}</ToggleButton>)}
      </ToggleButtonGroup>}
      {draft.kind === 'member' && <MemberSelect label="Member" value={draft.membershipId} register={register}
        onChange={(id) => setDraft({ ...draft, membershipId: id })} />}
      {draft.kind === 'location' && <>
        <TextField select label="Place" value={draft.locationId ?? ''} fullWidth required
          onChange={(e) => setDraft({ ...draft, locationId: e.target.value === 'other' ? 'other' : Number(e.target.value) })}>
          {(register.location_choices ?? []).map((l) => <MenuItem key={l.id} value={l.id}>{l.name}</MenuItem>)}
          <MenuItem value="other">Other place</MenuItem>
        </TextField>
        {/* Shows for Other place: anywhere not on the team's list. */}
        {draft.locationId === 'other' && <TextField label="Other place" value={draft.place} fullWidth required
          onChange={(e) => setDraft({ ...draft, place: e.target.value })} slotProps={{
          htmlInput: { maxLength: 200 }
        }} />}
      </>}
      {draft.kind === 'in_kit' && <TextField select label="Kit" value={draft.kitId ?? ''} fullWidth required
        onChange={(e) => setDraft({ ...draft, kitId: Number(e.target.value) })}>
        {kits.map((k) => <MenuItem key={k.id} value={k.id}>{k.name}</MenuItem>)}
      </TextField>}
    </>
  );
}

// ---------- Due back, or ongoing with a review date (both optional) ----------
function TermsFields({ terms, setTerms }: { terms: TermsDraft; setTerms: (t: TermsDraft) => void }) {
  return (
    <>
      <TextField label="Purpose" value={terms.purpose} onChange={(e) => setTerms({ ...terms, purpose: e.target.value })} fullWidth
        helperText="For example SET exercise or shelter station" slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField select label="Due back" value={terms.mode} fullWidth onChange={(e) => setTerms({ ...terms, mode: e.target.value as TermsDraft['mode'] })}>
        <MenuItem value="none">No date</MenuItem>
        <MenuItem value="due">On a date</MenuItem>
        <MenuItem value="ongoing">Ongoing, with a review date</MenuItem>
      </TextField>
      {terms.mode === 'due' && <TextField label="Due on" type="date" value={terms.dueOn} fullWidth onChange={(e) => setTerms({ ...terms, dueOn: e.target.value })}
        slotProps={{
          inputLabel: { shrink: true }
        }} />}
      {terms.mode === 'ongoing' && <TextField label="Review on" type="date" value={terms.reviewOn} fullWidth onChange={(e) => setTerms({ ...terms, reviewOn: e.target.value })}
        slotProps={{
          inputLabel: { shrink: true }
        }} />}
    </>
  );
}

export default function CustodyDialog({ teamId, asset, register, items, mode, correctsEventId, onClose, onSaved, onReload }: {
  teamId: number;
  asset: TeamAsset;
  /** The register read: member, location and kit choices. */
  register: TeamAssetList;
  /** Every item of the team, to list a kit's contents on a return. */
  items: TeamAsset[];
  mode: CustodyMode;
  /** For a correction: the handoff being corrected (the item's newest). */
  correctsEventId?: number;
  onClose: () => void;
  onSaved: (result?: TeamCustodyResult) => void;
  onReload: () => void;
}) {
  const [requestId] = useState(newRequestId);
  const [happenedAt, setHappenedAt] = useState(localNowInput);
  const [place, setPlace] = useState<PlaceDraft>(() => emptyPlace(DESTINATIONS[mode]?.[0] ?? 'location'));
  const [terms, setTerms] = useState<TermsDraft>(emptyTerms);
  const [memberId, setMemberId] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const [condition, setCondition] = useState<TeamAssetCondition | ''>('');
  const [ack, setAck] = useState<'' | 'phone' | 'in_person' | 'paper'>('');
  const [destination, setDestination] = useState('');
  const [expectedOn, setExpectedOn] = useState('');
  const [touched, setTouched] = useState(false);
  const contents = useMemo(() => kitContents(items, asset.id), [items, asset.id]);
  const [cameBack, setCameBack] = useState<Set<number>>(() => new Set(contents.map((c) => c.id)));
  const [damaged, setDamaged] = useState<Set<number>>(new Set());
  const { busy, error, run } = useManagementMutation();

  const notBack = contents.filter((c) => !cameBack.has(c.id));
  const toMember = (DESTINATIONS[mode] && place.kind === 'member') || mode === 'checkout';
  const problem = (() => {
    if (mode === 'checkout' || mode === 'missing') return memberId == null ? 'Choose the member.' : '';
    if (mode === 'to_repair') {
      if (!destination.trim()) return 'Enter where it was sent.';
      return memberId == null ? 'Choose the team liaison.' : '';
    }
    if (mode === 'problem' || mode === 'correct') {
      if (!note.trim()) return mode === 'problem' ? 'Describe the problem.' : 'Say what was wrong.';
    }
    if (mode === 'record_ack') return ack ? '' : 'Choose how they acknowledged.';
    if (DESTINATIONS[mode]) return placeProblem(place);
    return '';
  })();

  const submit = () => {
    setTouched(true);
    if (problem) return;
    void run('custody', `Could not record it. ${TITLES[mode]} did not go through.`, async () => {
      const base = {
        version: asset.version, request_id: requestId, happened_at: inputToInstant(happenedAt), note: note.trim() || null,
        condition: condition || null,
      };
      const due = toMember ? termsFields(terms) : {};
      let result: TeamCustodyResult | undefined;
      if (mode === 'checkout') {
        result = (await teamCustodyApi.checkout(teamId, asset.id, { ...base, ...due, membership_id: memberId!, acknowledgment: ack || null })).data;
      } else if (mode === 'transfer') {
        result = (await teamCustodyApi.transfer(teamId, asset.id, { ...base, ...due, to: placeTarget(place), acknowledgment: toMember ? ack || null : null })).data;
      } else if (mode === 'return') {
        result = (await teamCustodyApi.returnItem(teamId, asset.id, {
          ...base, to: placeTarget(place), came_back: contents.length ? [...cameBack] : null, damaged: [...damaged],
          investigator_membership_id: notBack.length ? memberId : null,
        })).data;
      } else if (mode === 'to_repair') {
        result = (await teamCustodyApi.toRepair(teamId, asset.id, {
          ...base, destination: destination.trim(), liaison_membership_id: memberId!, expected_return_on: expectedOn || null,
        })).data;
      } else if (mode === 'from_repair') {
        result = (await teamCustodyApi.fromRepair(teamId, asset.id, { ...base, ...due, to: placeTarget(place) })).data;
      } else if (mode === 'missing') {
        result = (await teamCustodyApi.missing(teamId, asset.id, { ...base, investigator_membership_id: memberId! })).data;
      } else if (mode === 'found') {
        result = (await teamCustodyApi.found(teamId, asset.id, { ...base, ...due, to: placeTarget(place) })).data;
      } else if (mode === 'correct') {
        result = (await teamCustodyApi.correct(teamId, asset.id, {
          ...base, ...due, corrects_event_id: correctsEventId!, to: placeTarget(place), note: note.trim(),
        })).data;
      } else if (mode === 'problem') {
        result = (await teamCustodyApi.problem(teamId, asset.id, { request_id: requestId, note: note.trim() })).data;
      } else {
        await teamCustodyApi.acknowledge(teamId, asset.id, ack || undefined);
      }
      onSaved(result);
      onClose();
    });
  };

  const timeLabel = mode === 'to_repair' ? 'Sent on' : mode === 'missing' ? 'Noticed missing' : 'When it happened';
  const showTime = !['problem', 'record_ack'].includes(mode);
  const showCondition = ['checkout', 'transfer', 'return', 'from_repair', 'found'].includes(mode);
  const showAck = mode === 'checkout' || (mode === 'transfer' && place.kind === 'member');
  const noteLabel = mode === 'missing' ? 'Follow-up note' : mode === 'correct' ? 'What was wrong' : mode === 'problem' ? 'What is wrong' : 'Note';

  return (
    <MemberDialog title={`${TITLES[mode]}: ${asset.name}`} action={BUTTONS[mode]} busy={Boolean(busy)}
      color={mode === 'missing' ? 'warning' : 'primary'} error={error || (touched && problem) || undefined}
      onClose={onClose} onSubmit={submit} onReload={() => { onReload(); onClose(); }} maxWidth="sm">
      {mode === 'checkout' && <ServiceReminder team={teamId} asset={asset.id} checkout />}
      {(mode === 'from_repair' || asset.condition === 'out_of_service') && (condition || asset.condition) !== 'out_of_service'
        && <ServiceReminder team={teamId} asset={asset.id} />}
      {/* ---------- Who or where ---------- */}
      {mode === 'checkout' && <MemberSelect label="Member" value={memberId} onChange={setMemberId} register={register}
        helperText={asset.category === 'kit' && contents.length ? `Everything inside goes with it (${contents.length} ${contents.length === 1 ? 'item' : 'items'}).` : undefined} />}
      {DESTINATIONS[mode] && <PlaceFields draft={place} setDraft={setPlace} choices={DESTINATIONS[mode]!} register={register} asset={asset} items={items} />}
      {mode === 'to_repair' && <>
        <TextField label="Sent to" value={destination} onChange={(e) => setDestination(e.target.value)} fullWidth required
          helperText="The repair shop or the person repairing it" slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
        <MemberSelect label="Team liaison" value={memberId} onChange={setMemberId} register={register} />
        <TextField label="Expected back" type="date" value={expectedOn} onChange={(e) => setExpectedOn(e.target.value)}
          fullWidth helperText="Leave blank if not known" slotProps={{
          inputLabel: { shrink: true }
        }} />
      </>}
      {mode === 'missing' && <MemberSelect label="Following it up" value={memberId} onChange={setMemberId} register={register} />}

      {/* ---------- A kit coming back: what came back, and what came back damaged ---------- */}
      {mode === 'return' && contents.length > 0 && <>
        <Typography variant="subtitle2">What came back</Typography>
        <FormGroup>
          {contents.map((item) => <Stack
            key={item.id}
            direction="row"
            useFlexGap
            sx={{
              alignItems: "center",
              flexWrap: "wrap",
              pl: item.parent?.id === asset.id ? 0 : 3
            }}>
            <FormControlLabel label={item.name} control={<Checkbox checked={cameBack.has(item.id)}
              onChange={() => setCameBack(toggleCameBack(contents, cameBack, item.id))} />} sx={{ minHeight: 44, mr: 1 }} />
            {/* Shows once it came back: only something that came back can be damaged. */}
            {cameBack.has(item.id) && <FormControlLabel label="Damaged" control={<Checkbox size="small" checked={damaged.has(item.id)}
              onChange={() => setDamaged((d) => { const n = new Set(d); if (n.has(item.id)) n.delete(item.id); else n.add(item.id); return n; })} />} />}
          </Stack>)}
        </FormGroup>
        {/* Shows when something did not come back: it is recorded missing, last seen with the holder. */}
        {notBack.length > 0 && <>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {notBack.length === 1 ? `${notBack[0].name} will be recorded missing.` : `${notBack.length} items will be recorded missing.`} The kit is not recorded as ready.
          </Typography>
          <MemberSelect label="Following it up" value={memberId} onChange={setMemberId} register={register} helperText="Leave blank to follow it up yourself" />
        </>}
      </>}

      {/* ---------- When, terms, condition, acknowledgment ---------- */}
      {showTime && <TextField label={timeLabel} type="datetime-local" value={happenedAt} onChange={(e) => setHappenedAt(e.target.value)}
        fullWidth helperText="Change it if it happened earlier" slotProps={{
        inputLabel: { shrink: true }
      }} />}
      {toMember && mode !== 'correct' && <TermsFields terms={terms} setTerms={setTerms} />}
      {showCondition && <TextField
        select
        label="Condition"
        value={condition}
        onChange={(e) => setCondition(e.target.value as TeamAssetCondition | '')}
        fullWidth
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
        <MenuItem value="">Not checked</MenuItem>
        {CONDITIONS.filter((c) => c !== 'unknown').map((c) => <MenuItem key={c} value={c}
          disabled={mode === 'return' && notBack.length > 0 && c === 'good'}>{CONDITION_LABELS[c]}</MenuItem>)}
      </TextField>}
      {(showAck || mode === 'record_ack') && <TextField
        select
        label="Acknowledged"
        value={ack}
        onChange={(e) => setAck(e.target.value as typeof ack)}
        fullWidth
        helperText={mode === 'record_ack' ? 'How they told you they have it' : 'Leave as Not yet: they can acknowledge in the app'}
        slotProps={{
          select: { displayEmpty: mode !== 'record_ack' },
          inputLabel: { shrink: mode !== 'record_ack' || Boolean(ack) }
        }}>
        {mode !== 'record_ack' && <MenuItem value="">Not yet</MenuItem>}
        {STAFF_ACK_METHODS.map((m) => <MenuItem key={m} value={m}>{STAFF_ACK_LABELS[m]}</MenuItem>)}
      </TextField>}
      {mode !== 'record_ack' && <TextField label={noteLabel} value={note} onChange={(e) => setNote(e.target.value)} fullWidth multiline minRows={2}
        required={mode === 'problem' || mode === 'correct'} helperText={mode === 'problem' ? 'Your custodians see it on the item' : 'Seen by the team\'s equipment staff'}
        slotProps={{
          htmlInput: { maxLength: 500 }
        }} />}
    </MemberDialog>
  );
}
