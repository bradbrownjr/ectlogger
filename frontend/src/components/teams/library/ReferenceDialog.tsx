import { useState } from 'react';
import { Checkbox, ListItemText, MenuItem, TextField } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { MemberDateField } from '../MemberFields';
import { useManagementMutation } from '../manage/managementRequests';
import { teamLibraryApi, type LibraryReference } from '../../../services/api';
import {
  emptyReferenceDraft, REFERENCE_APPLIES_TO, REFERENCE_CATEGORIES, REFERENCE_STATUS_CHOICES, referenceDraftFrom,
  referenceInput, type ReferenceDraft,
} from '../../../utils/teamLibrary';

// ========== ADD OR CHANGE A SHARED REFERENCE ==========
// A site admin in admin mode adds and changes the shared references (routers/teams_library.py). The
// form sends the whole reference with the version it was opened at; a 409 shows the Reload message.
export default function ReferenceDialog({ reference, others, onClose, onSaved }: {
  /** The entry being changed; none to add a new one. */
  reference?: LibraryReference;
  /** The other entries, for "Replaced by". */
  others: readonly LibraryReference[];
  onClose: () => void;
  /** The list is read again after a save, and also when the Reload button closes the form. */
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<ReferenceDraft>(() => reference ? referenceDraftFrom(reference) : emptyReferenceDraft());
  const { busy, error, run } = useManagementMutation();
  const set = <K extends keyof ReferenceDraft>(key: K, value: ReferenceDraft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  const missing = !draft.title.trim() || !draft.organization.trim() || !draft.url.trim();

  const submit = () => void run('save', 'Could not save the reference.', async () => {
    const body = referenceInput(draft);
    if (reference) await teamLibraryApi.updateReference(reference.id, { ...body, version: reference.version });
    else await teamLibraryApi.addReference(body);
    onSaved();
    onClose();
  });

  return (
    <MemberDialog title={reference ? 'Edit reference' : 'Add a reference'} action="Save" busy={Boolean(busy)} disabled={missing}
      error={error} onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }} maxWidth="sm">
      <TextField label="Title" required value={draft.title} disabled={Boolean(busy)} autoFocus fullWidth
        onChange={(event) => set('title', event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField label="Published by" required value={draft.organization} disabled={Boolean(busy)} fullWidth
        onChange={(event) => set('organization', event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField label="Web address" required type="url" value={draft.url} disabled={Boolean(busy)} fullWidth
        helperText="Starts with http:// or https://" onChange={(event) => set('url', event.target.value)} slotProps={{
        htmlInput: { maxLength: 2000 }
      }} />
      <TextField select label="Category" value={draft.category} disabled={Boolean(busy)} fullWidth onChange={(event) => set('category', event.target.value)}>
        {REFERENCE_CATEGORIES.map(({ id, label }) => <MenuItem key={id} value={id}>{label}</MenuItem>)}
      </TextField>
      {/* Several groups may apply, so each option carries a checkbox (docs/DESIGN.md "Multi-Select Menus"). */}
      <TextField select label="Applies to" value={draft.applies_to} disabled={Boolean(busy)} fullWidth
        onChange={(event) => set('applies_to', event.target.value as unknown as string[])}
        slotProps={{
          select: { multiple: true, renderValue: (selected) => (selected as string[]).map((id) => REFERENCE_APPLIES_TO.find((tag) => tag.id === id)?.label ?? id).join(', ') }
        }}>
        {REFERENCE_APPLIES_TO.map(({ id, label }) => <MenuItem key={id} value={id}>
          <Checkbox size="small" checked={draft.applies_to.includes(id)} tabIndex={-1} disableRipple />
          <ListItemText primary={label} />
        </MenuItem>)}
      </TextField>
      <TextField label="Edition" value={draft.edition} disabled={Boolean(busy)} fullWidth onChange={(event) => set('edition', event.target.value)}
        slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
      <MemberDateField label="Published" value={draft.published_on} disabled={Boolean(busy)} onChange={(event) => set('published_on', event.target.value)} />
      <MemberDateField label="Checked" value={draft.last_reviewed_on} disabled={Boolean(busy)}
        helperText="The day someone last confirmed the link and the edition" onChange={(event) => set('last_reviewed_on', event.target.value)} />
      <TextField label="Description" multiline minRows={3} value={draft.description} disabled={Boolean(busy)} fullWidth
        onChange={(event) => set('description', event.target.value)} slotProps={{
        htmlInput: { maxLength: 20000 }
      }} />
      <TextField select label="Status" value={draft.status} disabled={Boolean(busy)} fullWidth onChange={(event) => set('status', event.target.value)}>
        {REFERENCE_STATUS_CHOICES.map(({ value, label }) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
      </TextField>
      {draft.status === 'superseded' && <TextField select label="Replaced by" value={draft.superseded_by_id ?? ''} disabled={Boolean(busy)} fullWidth
        onChange={(event) => set('superseded_by_id', event.target.value === '' ? null : Number(event.target.value))}>
        <MenuItem value="">Not chosen</MenuItem>
        {others.filter(({ id }) => id !== reference?.id).map(({ id, title }) => <MenuItem key={id} value={id} sx={{ whiteSpace: 'normal' }}>{title}</MenuItem>)}
      </TextField>}
    </MemberDialog>
  );
}
