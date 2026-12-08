import { useState, type FormEvent } from 'react';
import axios from 'axios';
import { Alert, Box, FormControlLabel, Stack, Switch, TextField, Typography } from '@mui/material';
import { teamApi, type TeamDetail } from '../../../services/api';
import MemberDialog from '../MemberDialog';
import TeamProgramsField from '../TeamProgramsField';
import { ManagementButton, ManagementFooter } from './ManagementControls';
import { useManagementMutation } from './managementRequests';

const staleTeamMessage = 'This team was changed by someone else. Reload and try again.';

function teamFields(team: TeamDetail) {
  return {
    name: team.name, description: team.description ?? '', region: team.region ?? '',
    country: team.country ?? '', programs: team.programs, discoverable: team.discoverable,
  };
}

// ========== TEAM DETAILS AND ARCHIVE ==========
export default function TeamDetailsTab({ team, onUpdate }: {
  team: TeamDetail;
  onUpdate: (team: TeamDetail) => void;
}) {
  const [draft, setDraft] = useState<{ base: TeamDetail; fields: ReturnType<typeof teamFields> }>();
  const form = draft?.fields ?? teamFields(team);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const { busy, error, run, clearError } = useManagementMutation();
  const dirty = Boolean(draft && JSON.stringify(form) !== JSON.stringify(teamFields(draft.base)));

  function change<K extends keyof typeof form>(field: K, value: typeof form[K]) {
    // Keep the version the editor saw when they began editing, even if another tab refreshes access.
    setDraft((current) => ({
      base: current?.base ?? team,
      fields: { ...(current?.fields ?? teamFields(team)), [field]: value },
    }));
    setSaved(false);
  }

  function save(event: FormEvent) {
    event.preventDefault();
    const version = draft?.base.version;
    if (!dirty || !form.name.trim() || version == null) return;
    void run('save', 'Could not save the team.', async () => {
      try {
        const { data } = await teamApi.update(team.id, {
          ...form, version,
          name: form.name.trim(), description: form.description.trim() || null,
          region: form.region.trim() || null, country: form.country.trim().toUpperCase() || null,
        });
        onUpdate(data);
        setDraft(undefined);
        setSaved(true);
      } catch (err) {
        if (axios.isAxiosError(err) && err.response?.status === 409) {
          try {
            const { data } = await teamApi.get(team.id);
            onUpdate(data);
            setDraft(undefined);
          } finally {
            throw new Error(staleTeamMessage);
          }
        }
        throw err;
      }
    });
  }

  function changeArchive(archive: boolean) {
    void run(archive ? 'archive' : 'restore', archive ? 'Could not archive the team.' : 'Could not restore the team.', async () => {
      const { data } = await (archive ? teamApi.archive(team.id) : teamApi.restore(team.id));
      setArchiveOpen(false);
      setSaved(false);
      // Archive and restore change version. Keep the draft if the team fields stayed the same.
      setDraft((current) => current && JSON.stringify(teamFields(current.base)) === JSON.stringify(teamFields(data))
        ? { ...current, base: data }
        : current);
      onUpdate(data);
    });
  }

  return <Stack spacing={3}>
    {/* ========== TEAM FORM ========== */}
    <Box component="form" onSubmit={save}>
      <Stack spacing={2}>
        {/* Archive errors stay in the open confirmation. */}
        {!archiveOpen && error && <Alert severity="error">{error}</Alert>}
        {saved && <Alert severity="success" onClose={() => setSaved(false)}>Changes saved.</Alert>}
        <TextField label="Team name" value={form.name} required inputProps={{ maxLength: 200 }}
          disabled={Boolean(busy)} onChange={(event) => change('name', event.target.value)} />
        <TextField label="Description" value={form.description} multiline minRows={3}
          disabled={Boolean(busy)} onChange={(event) => change('description', event.target.value)} />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField label="Region" value={form.region} fullWidth inputProps={{ maxLength: 100 }}
            disabled={Boolean(busy)} onChange={(event) => change('region', event.target.value)} />
          <TextField label="Country" value={form.country} fullWidth inputProps={{ maxLength: 2, pattern: '[A-Za-z]{2}' }}
            helperText="Two-letter country code" disabled={Boolean(busy)}
            onChange={(event) => change('country', event.target.value.toUpperCase())} />
        </Stack>
        <TeamProgramsField programs={form.programs} onChange={(programs) => change('programs', programs)} disabled={Boolean(busy)} />
        <Box>
          <FormControlLabel label="List this team on the Teams page"
            control={<Switch checked={form.discoverable} disabled={Boolean(busy)} onChange={(_, checked) => change('discoverable', checked)} />} />
          <Typography variant="body2" color="text.secondary">People can find it and apply.</Typography>
        </Box>
      </Stack>
      <ManagementFooter busy={busy === 'save'} dirty={dirty && !busy && Boolean(form.name.trim()) && team.version != null}
        onDiscard={() => { setDraft(undefined); clearError(); setSaved(false); }} />
    </Box>

    {/* ========== ARCHIVE OR RESTORE ========== */}
    <Box>
      {team.archived
        ? <ManagementButton variant="outlined" onClick={() => changeArchive(false)} busy={busy === 'restore'} disabled={Boolean(busy)}>Restore</ManagementButton>
        : <ManagementButton variant="outlined" color="error" disabled={Boolean(busy)}
          onClick={() => { clearError(); setArchiveOpen(true); }}>Archive team</ManagementButton>}
    </Box>
    {/* Confirm before the team is hidden from public discovery. */}
    {archiveOpen && <MemberDialog title="Archive team" action="Archive" color="error" busy={busy === 'archive'}
      error={error} onClose={() => { setArchiveOpen(false); clearError(); }} onSubmit={() => changeArchive(true)}>
      <Typography>Archiving hides the team from public discovery and stops new applications. It pauses roster, settings, unit and permission changes. The team keeps its records and any existing section link. A team administrator can restore it.</Typography>
    </MemberDialog>}
  </Stack>;
}
