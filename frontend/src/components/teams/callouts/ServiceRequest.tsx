import { useEffect, useState } from 'react';
import { Box, MenuItem, Paper, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { FieldGrid, Full } from '../MemberFields';
import { ManagementButton, managementRow } from '../manage/ManagementControls';
import { useManagementMutation } from '../manage/managementRequests';
import { SensitiveText } from '../../shared/Sensitive';
import { teamAgencyApi, type TeamAgency } from '../../../services/api';
import type { ServiceRequest, ServiceRequestInput } from '../../../services/teamCallouts';
import { METHODS, requestDraft, requestInput, requestLines, zoneNote, type RequestDraft } from '../../../utils/callouts';
import { teamTime } from '../../../utils/tagBoard';

// ========== WHO ASKED FOR THE TEAM ==========
// The same record on a callout and on an activity: who asked, who authorized it, when and how. Every field may
// be blank, and nothing waits for one.

export function RequestFields({ teamId, draft, onChange, zone, saved }: {
  teamId: number;
  draft: RequestDraft;
  onChange: (draft: RequestDraft) => void;
  zone: string;
  /** The agency already on the record, which may since be archived. */
  saved?: { id: number; name: string };
}) {
  const [agencies, setAgencies] = useState<Pick<TeamAgency, 'id' | 'name'>[]>(saved ? [saved] : []);
  const savedId = saved?.id;
  const savedName = saved?.name;
  useEffect(() => {
    let active = true;
    teamAgencyApi.list(teamId).then(({ data }) => {
      if (!active) return;
      const kept = savedId !== undefined && !data.agencies.some((agency) => agency.id === savedId) ? [{ id: savedId, name: savedName ?? '' }] : [];
      setAgencies([...kept, ...data.agencies]);
    }).catch(() => undefined);
    return () => { active = false; };
  }, [teamId, savedId, savedName]);
  const field = (key: keyof RequestDraft, label: string, max = 200) => <TextField label={label} value={draft[key]} fullWidth
    onChange={(e) => onChange({ ...draft, [key]: e.target.value })} slotProps={{
    htmlInput: { maxLength: max }
  }} />;
  const time = (key: 'requested_at' | 'authorized_at', label: string) => <TextField label={label} type="datetime-local" value={draft[key]} fullWidth
    onChange={(e) => onChange({ ...draft, [key]: e.target.value })} slotProps={{
    inputLabel: { shrink: true }
  }} />;
  return (
    <>
      <FieldGrid>
        {field('requested_by', 'Requested by')}
        <TextField select label="Agency" value={agencies.some((agency) => String(agency.id) === draft.agency_id) ? draft.agency_id : ''} fullWidth
          onChange={(e) => onChange({ ...draft, agency_id: e.target.value })}>
          <MenuItem value="">Not recorded</MenuItem>
          {agencies.map((agency) => <MenuItem key={agency.id} value={String(agency.id)}>{agency.name}</MenuItem>)}
        </TextField>
        {time('requested_at', 'Request made')}
        <TextField select label="How" value={draft.method} fullWidth onChange={(e) => onChange({ ...draft, method: e.target.value })}>
          <MenuItem value="">Not recorded</MenuItem>
          {Object.entries(METHODS).map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
        </TextField>
        {field('authorized_by', 'Authorized by')}
        {time('authorized_at', 'Authorized at')}
        <Full>{field('incident_number', "The agency's incident number", 100)}</Full>
        <Full><TextField label="Limits" value={draft.limits} fullWidth multiline minRows={2} placeholder="Where, how long, and what the team may not do"
          onChange={(e) => onChange({ ...draft, limits: e.target.value })} slotProps={{
          htmlInput: { maxLength: 1000 }
        }} /></Full>
      </FieldGrid>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{zoneNote(zone)} Leave blank whatever you don't know yet.</Typography>
    </>
  );
}

function RequestDialog({ teamId, request, zone, save, onClose, onReload }: {
  teamId: number; request: ServiceRequest | null; zone: string; save: (data: ServiceRequestInput) => Promise<void>; onClose: () => void; onReload: () => void;
}) {
  // The page may refresh behind this dialog; what is saved is against the record it opened with.
  const [opened] = useState(request);
  const [draft, setDraft] = useState(() => requestDraft(request, zone));
  const { busy, error, run } = useManagementMutation();
  return <MemberDialog title="Who asked for the team" action="Save" maxWidth="sm" busy={Boolean(busy)} error={error} onClose={onClose} onReload={onReload}
    onSubmit={() => void run('save', 'Could not save the request.', async () => {
      await save({ version: opened?.version ?? null, ...requestInput(draft, zone) });
      onClose();
    })}>
    <RequestFields teamId={teamId} draft={draft} onChange={setDraft} zone={zone}
      saved={opened?.agency_id != null ? { id: opened.agency_id, name: opened.agency ?? '' } : undefined} />
  </MemberDialog>;
}

export default function ServiceRequestCard({ teamId, request, zone, authority, save, onReload }: {
  teamId: number;
  request: ServiceRequest | null;
  zone: string;
  /** Who authorized it as the activity itself says, read while the request names nobody. */
  authority?: string;
  /** Absent when this viewer may not change it. */
  save?: (data: ServiceRequestInput) => Promise<void>;
  onReload: () => void;
}) {
  const [editing, setEditing] = useState(false);
  return (
    <Paper component="section" aria-label="Who asked for the team" variant="outlined" sx={{ p: 2 }}>
      <Box sx={managementRow}>
        <Typography variant="h6" component="h2">Who asked for the team</Typography>
        {save && <ManagementButton variant="outlined" onClick={() => setEditing(true)}>{request ? 'Edit' : 'Record'}</ManagementButton>}
      </Box>
      <Box component="dl" sx={{ m: 0, mt: 1, display: 'grid', gridTemplateColumns: 'max-content minmax(0, 1fr)', columnGap: 1.5, rowGap: 0.5 }}>
        {requestLines(request, zone, undefined, authority).map(({ label, text }) => <Box key={label} sx={{ display: 'contents' }}>
          <Typography component="dt" variant="body2" sx={{
            color: "text.secondary"
          }}>{label}</Typography>
          <Typography component="dd" variant="body2" sx={{ m: 0, overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}><SensitiveText text={text} /></Typography>
        </Box>)}
      </Box>
      {request?.recorded_by && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Recorded by {request.recorded_by}, {teamTime(request.recorded_at, zone)}</Typography>}
      {editing && <RequestDialog teamId={teamId} request={request} zone={zone} save={save!} onClose={() => setEditing(false)}
        onReload={() => { setEditing(false); onReload(); }} />}
    </Paper>
  );
}
