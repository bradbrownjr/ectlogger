import { useState } from 'react';
import { Alert, Button, Checkbox, FormControlLabel, MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import SheetFields from './SheetFields';
import PostOfficeEditor from '../contacts/PostOfficeEditor';
import TeamStationEditor from '../contacts/TeamStationEditor';
import { postOfficeProblem, stationProblem } from '../../../utils/teamContacts';
import SiteRadioEditor, { SharesField } from '../SiteRadioEditor';
import { countySheetApi, type SectionCountyRow, type SiteRadio, type SectionDirectory, type TeamSectionLinkResponse } from '../../../services/api';
import { plural } from '../../../utils/teamHours';
import { badLink, EMPTY_COUNTY, SECTION_FIELDS } from '../../../utils/countySheets';
import { linesToSend, radioDraftFrom, siteRadioProblem } from '../../../utils/siteRadio';
import { BACKUP_POWER_LABELS, BACKUP_POWERS } from '../../../utils/teamLocations';

// ========== A COUNTY ON THE SECTION'S LIST ==========
// While a linked team covers the county its own sheet is shown, so only the
// name and the team are asked for. The section's lines are kept for later.
export default function CountyDialog({ sectionId, row, rows, links, onClose, onSaved }: {
  sectionId: number;
  /** The county to change; absent to add one. A linked team not on the list yet has no id. */
  row?: SectionCountyRow;
  rows: SectionCountyRow[];
  links: TeamSectionLinkResponse[];
  onClose: () => void;
  onSaved: (directory?: SectionDirectory) => void;
}) {
  const listed = row?.id != null;
  const [name, setName] = useState(row?.name ?? '');
  const [teamId, setTeamId] = useState<number | ''>(row?.team_id ?? '');
  const [vacant, setVacant] = useState(row?.vacant ?? false);
  const [fields, setFields] = useState(row?.section_fields ?? EMPTY_COUNTY);
  const [radio, setRadio] = useState(() => radioDraftFrom(fields.eoc_radio.lines));
  const setEoc = (part: Partial<SiteRadio>) => setFields((now) => ({ ...now, eoc_radio: { ...now.eoc_radio, ...part } }));
  const { busy, error, run } = useManagementMutation();
  // A team covers one county, so one already placed elsewhere isn't offered.
  const free = links.filter((link) => link.status === 'active' && (link.team_id === row?.team_id || !rows.some((other) => other.id != null && other.team_id === link.team_id)));
  // The section's own lines aren't sent while a team covers the county, so they can't be edited or overwritten here.
  const covered = teamId !== '';
  const savedNodes = row?.section_fields?.post_offices;
  const nodes = fields.post_offices ?? [];
  const stations = fields.stations ?? [];
  const keepsOwn = listed && row?.source !== 'section';

  const save = () => void run('save', 'Could not save the county.', async () => {
    const data = { name: name.trim(), team_id: teamId === '' ? null : teamId, vacant,
      fields: keepsOwn ? null : { ...fields, post_offices: covered ? savedNodes : nodes, stations: covered ? row?.section_fields?.stations : stations, eoc_radio: { ...fields.eoc_radio, lines: linesToSend(radio) } } };
    const { data: saved } = listed ? await countySheetApi.changeCounty(sectionId, row.id as number, { ...data, version: row.version as number })
      : await countySheetApi.addCounty(sectionId, data);
    onSaved(saved);
    onClose();
  });
  const remove = () => void run('remove', 'Could not remove the county.', async () => {
    await countySheetApi.removeCounty(sectionId, row?.id as number, row?.version as number);
    onSaved();
    onClose();
  });

  return (
    <MemberDialog title={listed ? 'Edit county' : 'Add a county'} action={listed ? 'Save' : 'Add'} maxWidth="sm" busy={Boolean(busy)} error={error}
      disabled={!name.trim() || badLink(fields.website) || badLink(fields.meeting_link) || Boolean(siteRadioProblem(radio)) || (!covered && !keepsOwn && Boolean(postOfficeProblem(nodes) || stationProblem(stations)))} onReload={() => { onSaved(); onClose(); }} onClose={onClose} onSubmit={save}>
      <TextField label="County" value={name} required autoFocus fullWidth onChange={(event) => setName(event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <TextField select label="Team" value={teamId} fullWidth helperText="A linked team keeps its county's sheet itself"
        onChange={(event) => setTeamId(event.target.value === '' ? '' : Number(event.target.value))}>
        <MenuItem value="">No team on ECTLogger</MenuItem>
        {free.map((link) => <MenuItem key={link.team_id} value={link.team_id}>{link.name}</MenuItem>)}
      </TextField>
      <FormControlLabel control={<Checkbox checked={vacant} onChange={(event) => setVacant(event.target.checked)} />} label="No EC right now" />
      {/* The section's own lines, for a county with no team here. */}
      {!covered && !keepsOwn && <>
        {SECTION_FIELDS.filter(({ key }) => !(vacant && key === 'ec')).map(({ key, label, help, max }) => <TextField key={key} label={label} value={fields[key]} fullWidth
          helperText={help} multiline={max > 200} onChange={(event) => setFields({ ...fields, [key]: event.target.value })} slotProps={{
          htmlInput: { maxLength: max }
        }} />)}
        <SheetFields value={fields} onChange={setFields} />
        {/* ========== THE COUNTY'S STATIONS AND POST OFFICES ========== */}
        <Typography variant="subtitle1" component="h3">Stations</Typography>
        <TeamStationEditor stations={stations} disabled={Boolean(busy)}
          onChange={(next) => setFields((now) => ({ ...now, stations: next }))} />
        <Typography variant="subtitle1" component="h3">Post offices and BBS nodes</Typography>
        <PostOfficeEditor nodes={nodes} disabled={Boolean(busy)}
          onChange={(post_offices) => setFields((now) => ({ ...now, post_offices }))} />
        {/* ---------- The county EOC's radio ---------- */}
        <SiteRadioEditor title="What works by radio from the EOC" value={radio} onChange={setRadio} disabled={Boolean(busy)} />
        <TextField
          select
          label="Backup power at the EOC"
          value={fields.eoc_radio.backup_power ?? ''}
          fullWidth
          onChange={(event) => setEoc({ backup_power: (event.target.value || null) as SiteRadio['backup_power'] })}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value=""><em>Not stated</em></MenuItem>
          {BACKUP_POWERS.map((power) => <MenuItem key={power} value={power}>{BACKUP_POWER_LABELS[power]}</MenuItem>)}
        </TextField>
        <SharesField value={fields.eoc_radio.shares_station} onChange={(value) => setEoc({ shares_station: value })} />
      </>}
      {!covered && keepsOwn && <Alert severity="info">Save, then edit the county again to fill in its sheet.</Alert>}
      {/* Removing the county takes the section's typed figures with it (section_report.py). */}
      {listed && row.typed_months > 0 && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Removing it also deletes the figures typed in for {plural(row.typed_months, 'month', 'months')} on the Section report. Months already submitted keep them.
      </Typography>}
      {listed && <Button color="error" sx={{ minHeight: 44, alignSelf: 'flex-start' }} disabled={Boolean(busy)} onClick={remove}>Remove from the list</Button>}
    </MemberDialog>
  );
}
