import { useState } from 'react';
import { Accordion, AccordionDetails, AccordionSummary, Box, MenuItem, Stack, TextField, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { teamApi, type TeamUnitResponse } from '../../../services/api';
import { buildUnitTree } from '../../../utils/teams';
import MemberDialog from '../MemberDialog';
import TitleLink from '../../shared/TitleLink';
import { ManagementButton, ManagementFeedback, ManagementList, managementRow } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';

async function loadUnits(id: number) {
  const [units, settings] = await Promise.all([teamApi.units(id), teamApi.settings(id)]);
  const levels = settings.data.find(({ key }) => key === 'unit_level_names')?.value;
  return { units: units.data, levels: Array.isArray(levels) ? levels : [] };
}

type UnitDialog = { kind: 'edit'; unit?: TeamUnitResponse } | { kind: 'archive'; unit: TeamUnitResponse };

// ========== UNIT TREE ==========
export default function UnitsTab({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadUnits, 'Could not load units.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [dialog, setDialog] = useState<UnitDialog>();
  const [name, setName] = useState('');
  const [parent, setParent] = useState<number | ''>('');
  if (!data) return <ManagementFeedback error={loadError} label="Loading units" />;

  const { active, archived } = buildUnitTree(data.units);
  const close = () => { setDialog(undefined); clearError(); };
  const openEdit = (unit?: TeamUnitResponse) => {
    setName(unit?.name ?? '');
    setParent(unit?.parent_id ?? '');
    setDialog({ kind: 'edit', unit });
  };
  const submit = () => {
    if (!dialog) return;
    void run(dialog.kind, dialog.kind === 'archive' ? 'Could not archive the unit.' : 'Could not save the unit.', async () => {
      if (dialog.kind === 'archive') {
        await teamApi.archiveUnit(teamId, dialog.unit.id, dialog.unit.version);
      } else {
        const fields = { name: name.trim(), parent_id: parent === '' ? null : parent };
        if (dialog.unit) await teamApi.updateUnit(teamId, dialog.unit.id, { ...fields, version: dialog.unit.version });
        else await teamApi.createUnit(teamId, fields);
      }
      close();
      reload();
    });
  };

  // The edited branch cannot be its own parent. The server checks the level limit.
  const blockedParents = new Set<number>();
  if (dialog?.kind === 'edit' && dialog.unit) {
    blockedParents.add(dialog.unit.id);
    for (const { unit } of active) {
      if (unit.parent_id != null && blockedParents.has(unit.parent_id)) blockedParents.add(unit.id);
    }
  }
  const matchUnit = ({ unit }: typeof active[number], query: string) => unit.name.toLocaleLowerCase().includes(query);
  function unitRow({ unit, indent }: typeof active[number]) {
    return (
      <Box component="li" key={unit.id} sx={{ ...managementRow, '&&': { pl: { xs: 1 + indent * 1.25, sm: 1 + indent * 2 } } }}>
        <Box sx={{ flex: '1 1 160px', minWidth: 0 }}>
          <Typography><TitleLink onClick={unit.archived_at ? undefined : () => openEdit(unit)}>{unit.name}</TitleLink></Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{data?.levels[unit.level] ?? `Level ${unit.level + 1}`}</Typography>
        </Box>
        {/* Archived units have no management actions. */}
        {!unit.archived_at && <Stack direction="row" spacing={1} useFlexGap sx={{
          flexWrap: "wrap"
        }}>
          <ManagementButton variant="outlined" onClick={() => openEdit(unit)} aria-label={`Edit ${unit.name}`}>Edit</ManagementButton>
          <ManagementButton variant="outlined" color="error" aria-label={`Archive ${unit.name}`}
            onClick={() => setDialog({ kind: 'archive', unit })}>Archive</ManagementButton>
        </Stack>}
      </Box>
    );
  }

  // The level a unit gets is set by where it sits: top level, or one below its parent. Say so up
  // front, with this team's own level names, so nobody has to add a unit to find out.
  const levelName = (level: number) => data.levels[level] ?? `Level ${level + 1}`;
  const parentLevel = parent === '' ? -1 : (data.units.find((unit) => unit.id === parent)?.level ?? -1);
  return (
    <Stack spacing={2}>
      <Typography sx={{
        color: "text.secondary"
      }}>
        Units are groups inside this team, such as the districts or towns its members belong to. They
        don't change which section this team reports to: that is set under Section.{data.levels.length > 0
          ? ` This team's levels, from the top: ${data.levels.join(', then ')}. A top-level unit is a ${data.levels[0]}; a unit inside it takes the next level. Rename the levels under Settings, "Unit level names".`
          : ''}
      </Typography>
      <Box><ManagementButton variant="contained" onClick={() => openEdit()}>Add unit</ManagementButton></Box>
      <ManagementList items={active} label="units" empty="No units." matches={matchUnit} render={unitRow} />
      {/* Archived units stay out of the active tree and start collapsed. */}
      {archived.length > 0 && <Accordion disableGutters variant="outlined">
        <AccordionSummary expandIcon={<ExpandMoreIcon />} id="archived-units" aria-controls="archived-units-list">Archived units</AccordionSummary>
        <AccordionDetails><ManagementList items={archived} label="archived units" empty="No archived units."
          matches={matchUnit} render={unitRow} /></AccordionDetails>
      </Accordion>}

      {/* ========== ADD, EDIT OR ARCHIVE ========== */}
      {dialog?.kind === 'edit' && <MemberDialog title={dialog.unit ? 'Edit unit' : 'Add unit'}
        action="Save" busy={Boolean(busy)} disabled={!name.trim()} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
        <TextField label="Name" required autoFocus value={name} disabled={Boolean(busy)}
          onChange={(event) => setName(event.target.value)} slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
        <TextField select label="Inside" value={parent || 'top'} disabled={Boolean(busy)}
          helperText={`This unit will be a ${levelName(parentLevel + 1)}.`}
          onChange={(event) => setParent(event.target.value === 'top' ? '' : Number(event.target.value))}>
          <MenuItem value="top">Nothing (top level)</MenuItem>
          {active.filter(({ unit }) => !blockedParents.has(unit.id)).map(({ unit, indent }) =>
            <MenuItem key={unit.id} value={unit.id} sx={{ pl: 2 + indent, whiteSpace: 'normal' }}>{unit.name}</MenuItem>)}
        </TextField>
      </MemberDialog>}
      {dialog?.kind === 'archive' && <MemberDialog title="Archive unit" action="Archive" color="error"
        busy={Boolean(busy)} error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={submit}>
        <Typography>Archive {dialog.unit.name}? Move its assigned members and move or archive its open units first.</Typography>
      </MemberDialog>}
    </Stack>
  );
}
