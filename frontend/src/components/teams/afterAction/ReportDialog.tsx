import { useState } from 'react';
import { Alert, Box, MenuItem, TextField, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import { afterActionApi, type AfterActionPage, type AfterActionReport } from '../../../services/teamIncidents';
import { AttachButton } from './ReportFiles';
import { draftOf, ReportFields, saveOf } from './ReportFields';

const OTHER = 'other';

// ========== WRITING A REPORT, OR ENTERING ONE THAT CAME ANOTHER WAY ==========
// received: null adds one, a report changes it. Left out, this is the team's own.
export default function ReportDialog({ teamId, page, received, onSaved, onClose }: {
  teamId: number; page: AfterActionPage; received?: AfterActionReport | null; onSaved: (page: AfterActionPage) => void; onClose: () => void;
}) {
  const entering = received !== undefined;
  const start = entering ? received : page.own;
  const [draft, setDraft] = useState(() => draftOf(start ?? (entering ? null : page.blank)));
  const [group, setGroup] = useState(start?.group_name ?? (entering ? '' : page.blank?.group_name ?? ''));
  const [county, setCounty] = useState(received?.county_id ? String(received.county_id) : received ? OTHER : '');
  const [files, setFiles] = useState<File[]>([]);
  // Once a new entry is in, a file that fails is tried again on it.
  const [kept, setKept] = useState(start ? { id: start.id, version: start.version } : undefined);
  const [problem, setProblem] = useState('');
  const { busy, error, run } = useManagementMutation();
  const { incident } = page;
  // The entry's own county is no longer among those without a report.
  const counties = [...page.counties, ...(received?.county_id && !page.counties.some(({ id }) => id === received.county_id)
    ? [{ id: received.county_id, name: received.group_name }] : [])];
  const pickCounty = (value: string) => {
    const name = counties.find(({ id }) => String(id) === value)?.name;
    // The county's name, until somebody types their own.
    if (!group.trim() || counties.some((item) => item.name === group)) setGroup(name ?? '');
    setCounty(value);
  };
  const submit = () => void run('save', 'Could not save the report.', async () => {
    const api = afterActionApi(teamId, incident.id);
    const data = { ...saveOf(draft), group_name: group.trim(), version: kept?.version ?? 0 };
    if (!entering) {
      onSaved((await api.save(data)).data);
      onClose();
      return;
    }
    const known = new Set(page.received.map(({ id }) => id));
    const entry = { ...data, county_id: county && county !== OTHER ? Number(county) : null };
    let next = (await (kept ? api.change(kept.id, entry) : api.enter(entry))).data;
    const row = next.received.find(({ id }) => kept ? id === kept.id : !known.has(id))!;
    setKept({ id: row.id, version: row.version });
    onSaved(next);
    for (const file of files) {
      next = (await api.addFile(row.id, file)).data;
      onSaved(next);
      setFiles((now) => now.filter((item) => item !== file));
    }
    onClose();
  });

  return <MemberDialog title={entering ? received ? 'Change the report' : 'Add a report' : 'After-action report'} action="Save" maxWidth="sm" busy={Boolean(busy)} error={error || problem}
    disabled={!group.trim() || (entering && !county)} onClose={onClose} onSubmit={submit}>
    {!entering && page.own?.sent_at && <Alert severity="info">This report has been sent. {incident.team.name} sees your changes when you save.</Alert>}
    {!entering && !page.own && page.blank?.starts_from && <Alert severity="info">Started from the report on {page.blank.starts_from.name}. Check it before you save.</Alert>}
    {entering && !received && <Typography variant="body2" sx={{ color: 'text.secondary' }}>For a report that reached you by email, radio or on paper. Type it in, attach it, or both.</Typography>}
    <ReportFields draft={draft} onChange={setDraft} event={incident.name}
      before={<>
        {entering && <TextField select label="From" required value={county} onChange={(e) => pickCounty(e.target.value)} fullWidth>
          {counties.map(({ id, name }) => <MenuItem key={id} value={String(id)}>{name}</MenuItem>)}
          <MenuItem value={OTHER}>Another group</MenuItem>
        </TextField>}
        <TextField label="Group name" required value={group} onChange={(e) => setGroup(e.target.value)} fullWidth slotProps={{ htmlInput: { maxLength: 200 } }} />
      </>}
      after={entering && !received && <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
        <AttachButton label="Attach files" describes="Attach files to the report" onFiles={(more) => { setProblem(''); setFiles((now) => [...now, ...more]); }} onProblem={setProblem} />
        {files.length > 0 && <Typography variant="body2">{files.map(({ name }) => name).join(', ')}</Typography>}
      </Box>} />
  </MemberDialog>;
}
