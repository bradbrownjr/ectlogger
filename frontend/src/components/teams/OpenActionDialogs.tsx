import { useEffect, useState } from 'react';
import { Alert, Autocomplete, CircularProgress, TextField, Typography } from '@mui/material';
import MemberDialog from './MemberDialog';
import { MemberDateField } from './MemberFields';
import { useManagementMutation } from './manage/managementRequests';
import { teamOpenActionApi, type OpenAction, type OpenActionOptions } from '../../services/teamOpenActions';
import { getErrorMessage } from '../../utils/apiErrors';
import { actionDraft, actionFields, actionPatch, LINK_KIND_LABELS, type ActionDraft } from '../../utils/openActions';
import { libraryPersonLabel } from '../../utils/teamLibrary';

interface DialogProps { teamId: number; onClose: () => void; onSaved: () => void }

// ========== ADD OR CHANGE AN OPEN ACTION ==========
export function ActionDialog({ teamId, action, onClose, onSaved }: DialogProps & { action?: OpenAction }) {
  const [draft, setDraft] = useState<ActionDraft>(() => actionDraft(action));
  const [options, setOptions] = useState<OpenActionOptions>();
  const [loadError, setLoadError] = useState('');
  const { busy, error, run } = useManagementMutation();
  const set = <K extends keyof ActionDraft>(key: K, value: ActionDraft[K]) => setDraft((current) => ({ ...current, [key]: value }));

  useEffect(() => {
    let active = true;
    teamOpenActionApi.options(teamId).then(({ data }) => { if (active) setOptions(data); })
      .catch((err) => { if (active) setLoadError(getErrorMessage(err, 'Could not load the choices.')); });
    return () => { active = false; };
  }, [teamId]);

  // Whoever has it now stays a choice after they have left the team.
  const people = [...(options?.people ?? [])];
  if (action?.holder && !people.some((person) => person.membership_id === action.holder?.membership_id)) people.unshift(action.holder);
  const links = [...(options?.links ?? [])];
  if (action?.link && !links.some((link) => link.kind === action.link?.kind && link.id === action.link.id)) links.unshift(action.link);

  const submit = () => void run('save', 'Could not save the action.', async () => {
    if (action) {
      const patch = actionPatch(action, draft);
      if (Object.keys(patch).length) await teamOpenActionApi.update(teamId, action.id, { ...patch, version: action.version });
    } else await teamOpenActionApi.add(teamId, actionFields(draft));
    onSaved();
  });

  return (
    <MemberDialog title={action ? 'Edit action' : 'Add an action'} action="Save" maxWidth="sm" busy={Boolean(busy)} error={error} disabled={!draft.what.trim() || !options}
      onClose={onClose} onSubmit={submit} onReload={onSaved}>
      {loadError && <Alert severity="error">{loadError}</Alert>}
      {!options && !loadError && <CircularProgress aria-label="Loading the choices" />}
      {options && <>
        <TextField label="What needs doing" required autoFocus multiline value={draft.what} disabled={Boolean(busy)} onChange={(event) => set('what', event.target.value)} slotProps={{
          htmlInput: { maxLength: 500 }
        }} />
        {/* Null when the viewer may not see the team's directory. */}
        {options.people && <Autocomplete options={people} value={people.find((person) => person.membership_id === draft.holder) ?? null} disabled={Boolean(busy)}
          getOptionLabel={(person) => libraryPersonLabel(person) || 'Unnamed member'} getOptionKey={(person) => person.membership_id}
          isOptionEqualToValue={(a, b) => a.membership_id === b.membership_id} noOptionsText="No one on the roster."
          onChange={(_, person) => set('holder', person?.membership_id ?? null)} renderInput={(params) => <TextField {...params} label="Who has it" />} />}
        <MemberDateField label="Due date" value={draft.due_on} disabled={Boolean(busy)} onChange={(event) => set('due_on', event.target.value)} />
        <TextField label="Where it came from" value={draft.source} disabled={Boolean(busy)} placeholder="October drill review" onChange={(event) => set('source', event.target.value)} slotProps={{
          htmlInput: { maxLength: 300 }
        }} />
        <Autocomplete options={links} value={draft.link} disabled={Boolean(busy)} groupBy={(link) => LINK_KIND_LABELS[link.kind]}
          getOptionLabel={(link) => link.title} getOptionKey={(link) => `${link.kind}-${link.id}`}
          isOptionEqualToValue={(a, b) => a.kind === b.kind && a.id === b.id} noOptionsText="Nothing to link to."
          onChange={(_, link) => set('link', link)} renderInput={(params) => <TextField {...params} label="Link"
            helperText={action?.link_hidden && !draft.link ? "It links to something you can't open. Choosing another replaces that link." : undefined} />} />
        <MemberDateField label="Retest date" value={draft.retest_on} disabled={Boolean(busy)} onChange={(event) => set('retest_on', event.target.value)} />
      </>}
    </MemberDialog>
  );
}

// ========== CLOSE AN ACTION ==========
export function CloseActionDialog({ teamId, action, onClose, onSaved }: DialogProps & { action: OpenAction }) {
  const [how, setHow] = useState('');
  const { busy, error, run } = useManagementMutation();
  return (
    <MemberDialog title="Close this action?" action="Close action" color="success" busy={Boolean(busy)} error={error} disabled={!how.trim()} onClose={onClose} onReload={onSaved}
      onSubmit={() => void run('close', 'Could not close the action.', async () => { await teamOpenActionApi.close(teamId, action.id, action.version, how.trim()); onSaved(); })}>
      <Typography>{action.what}</Typography>
      <TextField label="How it was closed" required autoFocus multiline minRows={2} value={how} disabled={Boolean(busy)} helperText={action.link ? `The whole team can read this. ${LINK_KIND_LABELS[action.link.kind]}: ${action.link.title} is not changed.` : 'The whole team can read this.'}
        onChange={(event) => setHow(event.target.value)}
        slotProps={{
          htmlInput: { maxLength: 2000 }
        }} />
    </MemberDialog>
  );
}

// ========== THE RETEST OF A CLOSED ACTION ==========
export function RetestDialog({ teamId, action, onClose, onSaved }: DialogProps & { action: OpenAction }) {
  const [on, setOn] = useState(action.retest_on ?? '');
  const [result, setResult] = useState(action.retest_result ?? '');
  const { busy, error, run } = useManagementMutation();
  return (
    <MemberDialog title="Retest" action="Save" busy={Boolean(busy)} error={error} onClose={onClose} onReload={onSaved}
      onSubmit={() => void run('retest', 'Could not save the retest.', async () => {
        await teamOpenActionApi.update(teamId, action.id, { version: action.version, retest_on: on || null, retest_result: result.trim() || null });
        onSaved();
      })}>
      <Typography>{action.what}</Typography>
      <MemberDateField label="Retest date" value={on} disabled={Boolean(busy)} onChange={(event) => setOn(event.target.value)} />
      <TextField label="Result" multiline minRows={2} value={result} disabled={Boolean(busy)} onChange={(event) => setResult(event.target.value)} slotProps={{
        htmlInput: { maxLength: 2000 }
      }} />
    </MemberDialog>
  );
}
