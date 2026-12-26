import { useState } from 'react';
import {
  Accordion, AccordionDetails, AccordionSummary, Box, Checkbox, FormControl, FormControlLabel, FormLabel, IconButton,
  MenuItem, Radio, RadioGroup, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import DeleteIcon from '@mui/icons-material/Delete';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { teamApi, type TeamCustomField, type TeamCustomFieldAudience, type TeamCustomFieldKind } from '../../../services/api';
import {
  changedFieldSettings, draftFromField, emptyFieldDraft, FIELD_AUDIENCE_LABELS, FIELD_EDITOR_LABELS, FIELD_KIND_LABELS,
  fieldDraftIssues, fieldSummary, moveId, newFieldBody, splitFields, type FieldDraft,
} from '../../../utils/teamFields';
import MemberDialog from '../MemberDialog';
import TitleLink from '../../shared/TitleLink';
import { ManagementButton, ManagementFeedback, managementRow, stripedRows } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';

const MAX_FIELDS = 30;

async function loadFields(id: number) {
  return (await teamApi.customFields(id)).data;
}

type FieldDialog =
  | { kind: 'edit'; field?: TeamCustomField }
  | { kind: 'archive' | 'restore' | 'remove'; field: TeamCustomField };

// ========== FIELD SETTINGS FORM ==========
function FieldForm({ draft, setDraft, field, busy }: {
  draft: FieldDraft; setDraft: (next: FieldDraft) => void; field?: TeamCustomField; busy: boolean;
}) {
  const set = <K extends keyof FieldDraft>(key: K, value: FieldDraft[K]) => setDraft({ ...draft, [key]: value });
  // A record holds a value: the kind stays, and a choice in use stays (its name can change).
  const kindLocked = Boolean(field?.in_use);
  const setAudience = (audience: TeamCustomFieldAudience) =>
    setDraft({ ...draft, audience, editors: audience === 'staff' ? 'staff' : draft.editors });
  return (
    <>
      <TextField label="Label" required autoFocus value={draft.label} disabled={busy} onChange={(event) => set('label', event.target.value)}
        slotProps={{
          htmlInput: { maxLength: 60 }
        }} />
      <TextField label="Help text" value={draft.help} disabled={busy} multiline minRows={2} helperText="Shown under the field on a member's record."
        onChange={(event) => set('help', event.target.value)} slotProps={{
        htmlInput: { maxLength: 300 }
      }} />
      <TextField select label="Answer type" value={draft.kind} disabled={busy || kindLocked}
        helperText={kindLocked ? 'Records hold values for this field, so its kind cannot change.' : undefined}
        onChange={(event) => {
          const kind = event.target.value as TeamCustomFieldKind;
          setDraft({ ...draft, kind, choices: kind === 'choice' && !draft.choices.length ? [{ label: '' }] : draft.choices });
        }}>
        {Object.entries(FIELD_KIND_LABELS).map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
      </TextField>

      {/* ========== CHOICES (choice fields only) ========== */}
      {draft.kind === 'choice' && <Stack spacing={1} component="fieldset" sx={{ border: 0, p: 0, m: 0 }}>
        <Typography component="legend" variant="body2" sx={{
          color: "text.secondary"
        }}>Choices</Typography>
        {draft.choices.map((choice, index) => {
          const saved = Boolean(choice.code && field?.choices.some(({ code }) => code === choice.code));
          return (
            <Stack key={choice.code ?? `new-${index}`} direction="row" spacing={1} sx={{
              alignItems: "center"
            }}>
              <TextField size="small" fullWidth label={`Choice ${index + 1}`} value={choice.label} disabled={busy}
                onChange={(event) => set('choices', draft.choices.map((item, i) => (i === index ? { ...item, label: event.target.value } : item)))}
                slotProps={{
                  htmlInput: { maxLength: 60 }
                }} />
              {/* A saved choice may be in use; the server refuses removing one a record holds. */}
              <Tooltip title={saved && field?.in_use ? 'Remove (refused if a record uses it)' : 'Remove'}>
                <span><IconButton aria-label={`Remove choice ${index + 1}`} disabled={busy} sx={{ minWidth: 44, minHeight: 44 }}
                  onClick={() => set('choices', draft.choices.filter((_, i) => i !== index))}><DeleteIcon /></IconButton></span>
              </Tooltip>
            </Stack>
          );
        })}
        <Box><ManagementButton variant="outlined" disabled={busy || draft.choices.length >= 50}
          onClick={() => set('choices', [...draft.choices, { label: '' }])}>Add choice</ManagementButton></Box>
      </Stack>}

      {/* ========== WHO SEES IT, WHO CHANGES IT ========== */}
      <FormControl disabled={busy}>
        <FormLabel id="field-audience">Who can see it</FormLabel>
        <RadioGroup aria-labelledby="field-audience" value={draft.audience} onChange={(event) => setAudience(event.target.value as TeamCustomFieldAudience)}>
          {Object.entries(FIELD_AUDIENCE_LABELS).map(([value, label]) => <FormControlLabel key={value} value={value} control={<Radio />} label={label} />)}
        </RadioGroup>
      </FormControl>
      <FormControl disabled={busy}>
        <FormLabel id="field-editors">Who can change it</FormLabel>
        <RadioGroup aria-labelledby="field-editors" value={draft.editors} onChange={(event) => set('editors', event.target.value as FieldDraft['editors'])}>
          {Object.entries(FIELD_EDITOR_LABELS).map(([value, label]) => <FormControlLabel key={value} value={value} control={<Radio />} label={label}
            disabled={value === 'member' && draft.audience === 'staff'} />)}
        </RadioGroup>
        {draft.audience === 'staff' && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Only staff change a field only staff see.</Typography>}
      </FormControl>
      <FormControlLabel label="Include in exports" control={<Checkbox checked={draft.exportable} disabled={busy}
        onChange={(event) => set('exportable', event.target.checked)} />} />
      <FormControlLabel label="Counts as a contact detail (removed with contact details)" control={<Checkbox checked={draft.contact_detail} disabled={busy}
        onChange={(event) => set('contact_detail', event.target.checked)} />} />
    </>
  );
}

// ========== TEAM FIELDS ==========
export default function FieldsTab({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadFields, 'Could not load team fields.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [dialog, setDialog] = useState<FieldDialog>();
  const [draft, setDraft] = useState<FieldDraft>(emptyFieldDraft());
  if (!data) return <ManagementFeedback error={loadError} label="Loading team fields" />;

  const { active, archived } = splitFields(data);
  const close = () => { setDialog(undefined); clearError(); };
  const openEdit = (field?: TeamCustomField) => {
    setDraft(field ? draftFromField(field) : emptyFieldDraft());
    setDialog({ kind: 'edit', field });
  };
  const issues = dialog?.kind === 'edit' ? fieldDraftIssues(draft) : [];

  const submit = () => {
    if (!dialog) return;
    const failure = {
      edit: 'Could not save the field.', archive: 'Could not archive the field.',
      restore: 'Could not restore the field.', remove: 'Could not remove the field.',
    }[dialog.kind];
    void run(dialog.kind, failure, async () => {
      if (dialog.kind === 'edit') {
        if (dialog.field) {
          const changes = changedFieldSettings(dialog.field, draft);
          if (Object.keys(changes).length) {
            await teamApi.updateCustomField(teamId, dialog.field.id, { ...changes, version: dialog.field.version ?? 1 });
          }
        } else {
          await teamApi.createCustomField(teamId, newFieldBody(draft));
        }
      } else {
        const { id, version = 1, in_use: inUse } = dialog.field;
        if (dialog.kind === 'archive' || (dialog.kind === 'remove' && inUse)) await teamApi.archiveCustomField(teamId, id, version);
        else if (dialog.kind === 'restore') await teamApi.restoreCustomField(teamId, id, version);
        else await teamApi.removeCustomField(teamId, id, version);
      }
      close();
      reload();
    });
  };

  const move = (index: number, delta: -1 | 1) => {
    clearError();
    void run('order', 'Could not change the order.', async () => {
      await teamApi.orderCustomFields(teamId, { ids: moveId(active.map(({ id }) => id), index, delta) });
      reload();
    });
  };

  function fieldRow(field: TeamCustomField, index: number) {
    return (
      <Box component="li" key={field.id} sx={managementRow}>
        <Box sx={{ flex: '1 1 200px', minWidth: 0 }}>
          <Typography><TitleLink onClick={field.archived ? undefined : () => openEdit(field)}>{field.label}</TitleLink></Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{fieldSummary(field)}</Typography>
          {(field.contact_detail || field.exportable === false) && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {[field.contact_detail && 'Contact detail', field.exportable === false && 'Not in exports'].filter(Boolean).join(' · ')}
          </Typography>}
        </Box>
        <Stack
          direction="row"
          spacing={1}
          useFlexGap
          sx={{
            flexWrap: "wrap",
            alignItems: "center"
          }}>
          {/* ---------- Order: active fields only ---------- */}
          {!field.archived && <>
            <IconButton aria-label={`Move ${field.label} up`} disabled={Boolean(busy) || index === 0}
              sx={{ minWidth: 44, minHeight: 44 }} onClick={() => move(index, -1)}><ArrowUpwardIcon /></IconButton>
            <IconButton aria-label={`Move ${field.label} down`} disabled={Boolean(busy) || index === active.length - 1}
              sx={{ minWidth: 44, minHeight: 44 }} onClick={() => move(index, 1)}><ArrowDownwardIcon /></IconButton>
            <ManagementButton variant="outlined" aria-label={`Edit ${field.label}`} onClick={() => openEdit(field)}>Edit</ManagementButton>
            <ManagementButton variant="outlined" aria-label={`Archive ${field.label}`}
              onClick={() => setDialog({ kind: 'archive', field })}>Archive</ManagementButton>
          </>}
          {field.archived && <ManagementButton variant="outlined" aria-label={`Restore ${field.label}`}
            disabled={active.length >= MAX_FIELDS} onClick={() => setDialog({ kind: 'restore', field })}>Restore</ManagementButton>}
          {/* An archived field with saved values stays archived: there is nothing else to offer. */}
          {!(field.archived && field.in_use) && <ManagementButton variant="outlined" color="error" aria-label={`Remove ${field.label}`}
            onClick={() => setDialog({ kind: 'remove', field })}>Remove</ManagementButton>}
        </Stack>
      </Box>
    );
  }

  return (
    <Stack spacing={2}>
      <Typography sx={{
        color: "text.secondary"
      }}>
        Built in already: contact details, stations, issued items. Add a field here only for something they
        don&apos;t cover. A team can have up to {MAX_FIELDS} fields in use.
      </Typography>
      {/* A failed reorder has no dialog to show its message in. */}
      {!dialog && error && <Typography color="error" role="alert">{error}</Typography>}
      <Box><ManagementButton variant="contained" disabled={active.length >= MAX_FIELDS} onClick={() => openEdit()}>Add field</ManagementButton></Box>
      {active.length
        ? <Stack component="ul" spacing={0.5} sx={stripedRows}>{active.map(fieldRow)}</Stack>
        : <Typography sx={{
        color: "text.secondary"
      }}>No team fields.</Typography>}
      {/* Archived fields keep their values for staff and start collapsed. */}
      {archived.length > 0 && <Accordion disableGutters variant="outlined">
        <AccordionSummary expandIcon={<ExpandMoreIcon />} id="archived-fields" aria-controls="archived-fields-list">
          Archived fields ({archived.length})
        </AccordionSummary>
        <AccordionDetails id="archived-fields-list">
          <Stack component="ul" spacing={0.5} sx={stripedRows}>{archived.map(fieldRow)}</Stack>
        </AccordionDetails>
      </Accordion>}

      {/* ========== ADD OR EDIT ========== */}
      {dialog?.kind === 'edit' && <MemberDialog title={dialog.field ? 'Edit field' : 'Add field'} action="Save" maxWidth="sm"
        busy={Boolean(busy)} disabled={issues.length > 0} error={error}
        onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
        <FieldForm draft={draft} setDraft={setDraft} field={dialog.field} busy={Boolean(busy)} />
        {issues.length > 0 && draft.label.trim() && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{issues.join(' ')}</Typography>}
      </MemberDialog>}

      {/* ========== ARCHIVE, RESTORE OR REMOVE ========== */}
      {dialog?.kind === 'archive' && <MemberDialog title="Archive field" action="Archive" color="warning"
        busy={Boolean(busy)} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
        <Typography>Archive {dialog.field.label}? It leaves members&apos; records, forms and imports. Staff can still read
          and export the values already saved, and you can restore it later.</Typography>
      </MemberDialog>}
      {dialog?.kind === 'restore' && <MemberDialog title="Restore field" action="Restore"
        busy={Boolean(busy)} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
        <Typography>Restore {dialog.field.label}? It goes back on records at the end of the list.</Typography>
      </MemberDialog>}
      {/* A field with saved values can't be removed; the dialog offers Archive instead. */}
      {dialog?.kind === 'remove' && (dialog.field.in_use
        ? <MemberDialog title="Remove field" action="Archive instead" color="warning"
          busy={Boolean(busy)} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
          <Typography>Records hold values for {dialog.field.label}, so it can&apos;t be removed. Archive it instead: it
            leaves records and forms, and staff can still read and export its values.</Typography>
        </MemberDialog>
        : <MemberDialog title="Remove field" action="Remove" color="error"
          busy={Boolean(busy)} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
          <Typography>Remove {dialog.field.label}? No record holds a value for it. This can&apos;t be undone.</Typography>
        </MemberDialog>)}
    </Stack>
  );
}
