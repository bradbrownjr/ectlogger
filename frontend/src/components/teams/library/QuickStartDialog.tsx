import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Checkbox, CircularProgress, ListItemText, MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { teamAgencyApi, teamLibraryApi, teamLocationApi, type TeamAgency, type TeamLocation } from '../../../services/api';
import { teamRadioPlanApi, type RadioPlanVersion } from '../../../services/teamRadioPlans';
import { getErrorMessage } from '../../../utils/apiErrors';
import { quickStartPage } from '../../../utils/quickStart';

type Records = { agencies: TeamAgency[]; plans: RadioPlanVersion[]; stations: TeamLocation[] };

// ========== START A QUICK-START PLAN ==========
// Writes a draft Library page from the team's agencies, one adopted radio plan and the places it supports
// (utils/quickStart.ts), then opens it. From there it is a page like any other: edited, adopted and printed.
export default function QuickStartDialog({ teamId, onClose }: { teamId: number; onClose: () => void }) {
  const navigate = useNavigate();
  const [records, setRecords] = useState<Records>();
  const [loadError, setLoadError] = useState('');
  const [scenario, setScenario] = useState('');
  const [agencyIds, setAgencyIds] = useState<number[]>([]);
  const [planId, setPlanId] = useState<number | ''>('');
  const { busy, error, run } = useManagementMutation();

  useEffect(() => {
    let active = true;
    Promise.all([teamAgencyApi.list(teamId), teamRadioPlanApi.list(teamId), teamLocationApi.list(teamId)]).then(([agencies, plans, places]) => {
      if (!active) return;
      const adopted = plans.data.plans.flatMap((plan) => (plan.adopted && !plan.archived ? [plan.adopted] : []));
      setRecords({ agencies: agencies.data.agencies, plans: adopted, stations: places.data.locations.filter((place) => place.is_supported && !place.archived) });
      setAgencyIds(agencies.data.agencies.map((agency) => agency.id));
      if (adopted.length === 1) setPlanId(adopted[0].id);
    }).catch((err) => { if (active) setLoadError(getErrorMessage(err, "Could not load the team's records.")); });
    return () => { active = false; };
  }, [teamId]);

  const submit = () => records && void run('add', 'Could not start the plan.', async () => {
    const { data } = await teamLibraryApi.addItem(teamId, quickStartPage({
      scenario, agencies: records.agencies.filter((agency) => agencyIds.includes(agency.id)),
      plan: records.plans.find((plan) => plan.id === planId) ?? null, stations: records.stations,
    }));
    navigate(`/teams/${teamId}/library/${data.id}`);
  });

  return (
    <MemberDialog title="Start a quick-start plan" action="Start" busy={Boolean(busy)} error={error || loadError}
      disabled={!records || !scenario.trim()} onClose={onClose} onSubmit={submit}>
      <Typography>A draft page for one scenario, filled in from your records. You finish it, then adopt it.</Typography>
      <TextField label="Scenario" value={scenario} required autoFocus fullWidth disabled={Boolean(busy)} placeholder="Winter storm"
        onChange={(event) => setScenario(event.target.value)} slotProps={{
        htmlInput: { maxLength: 150 }
      }} />
      {!records && !loadError && <CircularProgress aria-label="Loading the team's records" />}
      {records && (records.agencies.length > 0
        ? <TextField select label="Agencies" value={agencyIds} fullWidth disabled={Boolean(busy)}
          onChange={(event) => setAgencyIds(event.target.value as unknown as number[])}
          slotProps={{
            select: { multiple: true, renderValue: (selected) => records.agencies.filter((agency) => (selected as number[]).includes(agency.id)).map((agency) => agency.name).join(', ') }
          }}>
          {/* Every option shows whether it is chosen (DESIGN.md "Multi-Select Menus"). */}
          {records.agencies.map((agency) => <MenuItem key={agency.id} value={agency.id}>
            <Checkbox size="small" checked={agencyIds.includes(agency.id)} sx={{ p: 0, mr: 1.5 }} />
            <ListItemText primary={agency.name} />
          </MenuItem>)}
        </TextField>
        : <Typography sx={{
        color: "text.secondary"
      }}>No agencies are recorded yet, so that part is left blank.</Typography>)}
      {records && (records.plans.length > 0
        ? <TextField
        select
        label="Radio plan"
        value={planId}
        fullWidth
        disabled={Boolean(busy)}
        onChange={(event) => setPlanId(event.target.value === '' ? '' : Number(event.target.value))}
        slotProps={{
          select: { displayEmpty: true },
          inputLabel: { shrink: true }
        }}>
          <MenuItem value="">None</MenuItem>
          {records.plans.map((plan) => <MenuItem key={plan.id} value={plan.id}>{plan.name}</MenuItem>)}
        </TextField>
        : <Typography sx={{
        color: "text.secondary"
      }}>No radio plan is adopted yet, so the frequencies are left blank.</Typography>)}
    </MemberDialog>
  );
}
