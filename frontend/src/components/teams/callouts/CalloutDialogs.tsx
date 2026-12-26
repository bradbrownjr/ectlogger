import { useEffect, useState } from 'react';
import { CircularProgress, MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import AlsoText from './AlsoText';
import PeoplePicker from './PeoplePicker';
import { useManagementMutation } from '../manage/managementRequests';
import { teamCalloutApi, type Callout, type CalloutOptions } from '../../../services/teamCallouts';
import type { TeamIdentity } from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import { textAsk } from '../../../utils/callouts';

interface DialogProps {
  teamId: number;
  callout: Callout;
  onClose: () => void;
  onSaved: (callout: Callout) => void;
  onReload: () => void;
}

function useOptions(teamId: number) {
  const [options, setOptions] = useState<CalloutOptions>();
  const [failed, setFailed] = useState('');
  useEffect(() => {
    let active = true;
    teamCalloutApi(teamId).options().then(({ data }) => { if (active) setOptions(data); })
      .catch((err) => { if (active) setFailed(getErrorMessage(err, 'Could not load the choices.')); });
    return () => { active = false; };
  }, [teamId]);
  return { options, failed };
}

// ========== ADD PEOPLE TO THE VERSION IN FORCE ==========
export function AddPeopleDialog({ teamId, callout, onClose, onSaved, onReload }: DialogProps) {
  const [version] = useState(callout.version);
  const [ids, setIds] = useState<number[]>([]);
  const [alsoText, setAlsoText] = useState(false);
  const { options, failed } = useOptions(teamId);
  const { busy, error, run } = useManagementMutation();
  const already = new Set(callout.people?.map((person) => person.membership_id));
  return <MemberDialog title="Add people" action="Add" maxWidth="sm" busy={Boolean(busy)} error={error || failed} disabled={!ids.length} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('add', 'Could not add them.', async () => { onSaved((await teamCalloutApi(teamId).addPeople(callout.id, version, ids, alsoText)).data); onClose(); })}>
    <Typography>They are marked as added later, with your name and the time.</Typography>
    {options ? <PeoplePicker label="Team members" people={options.people.filter((person) => !already.has(person.membership_id))} value={ids} onChange={setIds} />
      : !failed && <CircularProgress aria-label="Loading the team" />}
    {callout.actions.text && <AlsoText teamId={teamId} label="Also text them" checked={alsoText} onChange={setAlsoText} ask={ids.length ? {
      ...textAsk(callout), audience: { kind: 'people', unit_ids: [], membership_ids: ids }, adding: true } : null} />}
  </MemberDialog>;
}

// ========== ACTIVITY AND NET ==========
// Only says which ones go together. Neither side changes the other.
export function LinkFields({ activities, nets, activity, net, onChange }: {
  activities: readonly (TeamIdentity & { closed: boolean })[]; nets: readonly TeamIdentity[]; activity: string; net: string;
  onChange: (links: { activity?: string; net?: string }) => void;
}) {
  return <>
    <TextField select label="Activity" value={activity} fullWidth onChange={(e) => onChange({ activity: e.target.value })}>
      <MenuItem value="">None</MenuItem>
      {activities.map((item) => <MenuItem key={item.id} value={String(item.id)}>{item.name}{item.closed && ' (closed)'}</MenuItem>)}
    </TextField>
    <TextField select label="Net" value={net} fullWidth onChange={(e) => onChange({ net: e.target.value })}
      helperText="A link only. Answering a deployment doesn't tag anyone in or check them in.">
      <MenuItem value="">None</MenuItem>
      {nets.map((item) => <MenuItem key={item.id} value={String(item.id)}>{item.name} #{item.id}</MenuItem>)}
    </TextField>
  </>;
}

export function LinksDialog({ teamId, callout, onClose, onSaved, onReload }: DialogProps) {
  const [version] = useState(callout.version);
  const [links, setLinks] = useState({ activity: callout.activity?.id.toString() ?? '', net: callout.net?.id.toString() ?? '' });
  const { options, failed } = useOptions(teamId);
  const { busy, error, run } = useManagementMutation();
  // The linked ones stay on the lists even when they are older than what the lists hold.
  const withLinked = <T extends TeamIdentity>(items: T[], linked: T | null) =>
    linked && !items.some((item) => item.id === linked.id) ? [linked, ...items] : items;
  return <MemberDialog title="Activity and net" action="Save" busy={Boolean(busy)} error={error || failed} disabled={!options} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('link', 'Could not save the links.', async () => {
      onSaved((await teamCalloutApi(teamId).link(callout.id, version, { activity_id: Number(links.activity) || null, net_id: Number(links.net) || null })).data);
      onClose();
    })}>
    {options ? <LinkFields activities={withLinked(options.activities, callout.activity)} nets={withLinked(options.nets, callout.net)} activity={links.activity} net={links.net}
      onChange={(change) => setLinks((current) => ({ ...current, ...change }))} /> : !failed && <CircularProgress aria-label="Loading the choices" />}
  </MemberDialog>;
}
