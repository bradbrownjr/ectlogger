import { useEffect, useState, type FormEvent } from 'react';
import { Alert, Box, FormControlLabel, Stack, Switch, TextField, Typography } from '@mui/material';
import { teamApi, type TeamDetail } from '../../../services/api';
import { teamCalloutApi } from '../../../services/teamCallouts';
import { openCalloutsNote } from '../../../utils/callouts';
import MemberDialog from '../MemberDialog';
import TeamError from '../TeamError';
import TeamProgramsField from '../TeamProgramsField';
import CountryRegionFields from '../CountryRegionFields';
import { isStationCallsign } from '../../../utils/teamContacts';
import { countryValue } from '../../../utils/teamPlaces';
import { formatReportShortDate } from '../../../utils/dateUtils';
import DeleteTeamDialog from './DeleteTeamDialog';
import { ManagementButton, ManagementFooter } from './ManagementControls';
import { useManagementMutation } from './managementRequests';

function teamFields(team: TeamDetail) {
  return {
    name: team.name, callsign: team.callsign ?? '', description: team.description ?? '', region: team.region ?? '',
    country: team.country ?? '', programs: team.programs, discoverable: team.discoverable,
  };
}

// ========== TEAM DETAILS, ARCHIVE AND DELETE ==========
export default function TeamDetailsTab({ team, onUpdate }: {
  team: TeamDetail;
  onUpdate: (team: TeamDetail) => void;
}) {
  const [draft, setDraft] = useState<{ base: TeamDetail; fields: ReturnType<typeof teamFields> }>();
  const form = draft?.fields ?? teamFields(team);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const confirming = archiveOpen || deleteOpen;
  const [saved, setSaved] = useState(false);
  // What both confirmations say about callouts still open; empty when there are none.
  const [calloutNote, setCalloutNote] = useState('');
  const { busy, error, run, clearError } = useManagementMutation();
  const badCallsign = Boolean(form.callsign.trim()) && !isStationCallsign(form.callsign);
  const dirty = Boolean(draft && JSON.stringify(form) !== JSON.stringify(teamFields(draft.base)));

  useEffect(() => {
    if (!confirming) return undefined;
    let active = true;
    setCalloutNote('');
    teamCalloutApi(team.id).list().then(({ data }) => { if (active) setCalloutNote(openCalloutsNote(data.callouts)); })
      .catch(() => { if (active) setCalloutNote('Could not check for open deployments.'); });
    return () => { active = false; };
  }, [confirming, team.id]);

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
    if (!dirty || !form.name.trim() || badCallsign || version == null) return;
    void run('save', 'Could not save the team.', async () => {
      const { data } = await teamApi.update(team.id, {
        ...form, version,
        name: form.name.trim(), callsign: form.callsign.trim() || null, description: form.description.trim() || null,
        region: form.region.trim() || null, country: countryValue(form.country),
      });
      onUpdate(data);
      setDraft(undefined);
      setSaved(true);
    });
  }

  // Fetch the other person's version of the team and drop the unsaved edits made against the old one.
  function reloadTeam() {
    void run('reload', 'Could not reload the team.', async () => {
      const { data } = await teamApi.get(team.id);
      onUpdate(data);
      setDraft(undefined);
      setArchiveOpen(false);
      setDeleteOpen(false);
      setSaved(false);
    });
  }

  // Archive, delete and restore change version. Keep the draft if the team fields stayed the same.
  function showArchived(data: TeamDetail) {
    setArchiveOpen(false);
    setDeleteOpen(false);
    setSaved(false);
    setDraft((current) => current && JSON.stringify(teamFields(current.base)) === JSON.stringify(teamFields(data))
      ? { ...current, base: data }
      : current);
    onUpdate(data);
  }

  function changeArchive(archive: boolean) {
    const version = team.version;
    if (version == null) return;
    void run(archive ? 'archive' : 'restore', archive ? 'Could not archive the team.' : 'Could not restore the team.', async () => {
      const { data } = await (archive ? teamApi.archive(team.id, version) : teamApi.restore(team.id, version));
      showArchived(data);
    });
  }

  function deleteTeam(name: string) {
    const version = team.version;
    if (version == null) return;
    void run('delete', 'Could not delete the team.', async () => { showArchived((await teamApi.remove(team.id, version, name)).data); });
  }

  return (
    <Stack spacing={3}>
      {/* ========== TEAM FORM ========== */}
      <Box component="form" onSubmit={save}>
        <Stack spacing={2}>
          {/* Archive and delete errors stay in the open confirmation. */}
          {!confirming && error && <TeamError message={error} onReload={reloadTeam} />}
          {saved && <Alert severity="success" onClose={() => setSaved(false)}>Changes saved.</Alert>}
          <TextField label="Team name" value={form.name} required disabled={Boolean(busy)}
            onChange={(event) => change('name', event.target.value)} slotProps={{
            htmlInput: { maxLength: 200 }
          }} />
          <TextField label="Team callsign" value={form.callsign} disabled={Boolean(busy)} error={badCallsign}
            helperText={badCallsign ? 'Enter a callsign such as W1AW.' : "Shown with the team's name to anyone who can see the team"}
            onChange={(event) => change('callsign', event.target.value.toUpperCase())} slotProps={{
            htmlInput: { maxLength: 20 }
          }} />
          <TextField label="Description" value={form.description} multiline minRows={3} disabled={Boolean(busy)}
            onChange={(event) => change('description', event.target.value)} slotProps={{
            htmlInput: { maxLength: 4000 }
          }} />
          {/* Country and region are lists (states and provinces for the US and Canada). */}
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <CountryRegionFields country={form.country} region={form.region} disabled={Boolean(busy)}
              onChange={(next) => { change('country', next.country); change('region', next.region); }} />
          </Stack>
          <TeamProgramsField programs={form.programs} onChange={(programs) => change('programs', programs)} disabled={Boolean(busy)} />
          <Box>
            <FormControlLabel label="List this team on the Teams page"
              control={<Switch checked={form.discoverable} disabled={Boolean(busy)} onChange={(_, checked) => change('discoverable', checked)} />} />
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>People can find it and apply.</Typography>
          </Box>
        </Stack>
        <ManagementFooter busy={busy === 'save'} dirty={dirty && !busy && !badCallsign && Boolean(form.name.trim()) && team.version != null}
          onDiscard={() => { setDraft(undefined); clearError(); setSaved(false); }} />
      </Box>

      {/* ========== ARCHIVE, RESTORE OR DELETE ========== */}
      {team.delete_after && <Alert severity="warning">This team will be deleted on {formatReportShortDate(team.delete_after)}. Restore it to keep it.</Alert>}
      <Stack direction="row" useFlexGap spacing={1} sx={{
        flexWrap: "wrap"
      }}>
        {team.archived
          ? <ManagementButton variant="outlined" onClick={() => changeArchive(false)} busy={busy === 'restore'} disabled={Boolean(busy)}>Restore</ManagementButton>
          : <ManagementButton variant="outlined" color="error" disabled={Boolean(busy)}
            onClick={() => { clearError(); setArchiveOpen(true); }}>Archive team</ManagementButton>}
        {!team.delete_after && <ManagementButton variant="outlined" color="error" disabled={Boolean(busy)}
          onClick={() => { clearError(); setDeleteOpen(true); }}>Delete team</ManagementButton>}
      </Stack>
      {/* Confirm before the team is hidden from public discovery. */}
      {archiveOpen && <MemberDialog title="Archive team" action="Archive" color="error" busy={busy === 'archive'}
        error={error} onReload={reloadTeam} onClose={() => { setArchiveOpen(false); clearError(); }} onSubmit={() => changeArchive(true)}>
        <Typography>Archiving hides the team from public discovery and stops new applications. It pauses roster, settings, unit and permission changes. The team keeps its records and any existing section link. A team administrator can restore it.</Typography>
        {calloutNote && <Alert severity="warning">{calloutNote}</Alert>}
      </MemberDialog>}
      {deleteOpen && <DeleteTeamDialog team={team} busy={busy === 'delete'} error={error} onReload={reloadTeam}
        onClose={() => { setDeleteOpen(false); clearError(); }} onDelete={deleteTeam}>
        {calloutNote && <Alert severity="warning">{calloutNote}</Alert>}
      </DeleteTeamDialog>}
    </Stack>
  );
}
