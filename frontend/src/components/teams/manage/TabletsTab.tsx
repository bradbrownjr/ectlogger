import { useState } from 'react';
import { Alert, Box, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControl, FormControlLabel, FormLabel, Radio, RadioGroup, Stack, TextField, Typography } from '@mui/material';
import { tagBoards } from '../../../services/teamTagBoards';
import { teamTablets, type PairingCode, type TagDevice } from '../../../services/teamTablets';
import { SensitiveText } from '../../shared/Sensitive';
import MemberDialog from '../MemberDialog';
import { recordDate } from '../MemberFields';
import { ManagementButton, ManagementFeedback, ManagementList, managementRow } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';

type Open = { kind: 'pair' } | { kind: 'rename' | 'revoke'; device: TagDevice };
const time = (value: string) => new Date(value).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
const dateAndTime = (value: string) => `${recordDate(value)}, ${time(value)}`;

// ========== SIGN-IN TABLETS ==========
export default function TabletsTab({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, teamTablets.list, 'Could not load the tablets.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [open, setOpen] = useState<Open>();
  const [name, setName] = useState('');
  const [code, setCode] = useState<PairingCode>();
  if (!data) return <ManagementFeedback error={loadError} label="Loading tablets" />;

  const show = (next: Open) => {
    setName(next.kind === 'pair' ? '' : next.device.name);
    setOpen(next);
  };
  const close = () => { setOpen(undefined); clearError(); };
  const submit = () => {
    if (!open) return;
    void run(open.kind, 'Could not save that.', async () => {
      if (open.kind === 'pair') {
        setCode(await teamTablets.makeCode(teamId, name));
        close();
        return;
      }
      if (open.kind === 'rename') await teamTablets.rename(teamId, open.device.id, name);
      else await teamTablets.revoke(teamId, open.device.id);
      close();
      reload();
    });
  };

  const choose = (meeting: number) => void run('choose', 'Could not save that.', async () => {
    await tagBoards(teamId).showOnTablets(meeting);
    reload();
  });
  const shown = data.meetings.find(meeting => meeting.shown);

  return (
    <Stack spacing={2}>
      <Typography>Put a tablet by the door and people can tag themselves in and out of a meeting without signing in.</Typography>
      {/* Shows while name search is off in Settings. */}
      {!data.search && <Alert severity="info">Name search is off, so a tablet shows only the meeting's QR code. To change that, turn on “Find people by name on sign-in tablets” in Settings.</Alert>}
      <Box><ManagementButton variant="contained" onClick={() => show({ kind: 'pair' })}>Pair a tablet</ManagementButton></Box>
      {/* ---------- Which meeting they show ---------- */}
      {/* Shows while more than one meeting or work session is open: with one, the tablets show that one. */}
      {!!data.devices.length && data.meetings.length > 1 && <FormControl disabled={Boolean(busy)}>
        <FormLabel id="tablet-meeting">Meeting on the tablets</FormLabel>
        {!shown && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>The tablets are waiting for one of these to be chosen.</Typography>}
        <RadioGroup aria-labelledby="tablet-meeting" value={shown?.id ?? ''} onChange={(_, value) => choose(Number(value))}>
          {data.meetings.map(meeting => <FormControlLabel key={meeting.id} value={meeting.id} control={<Radio />} sx={{ overflowWrap: 'anywhere' }}
            label={<>{meeting.name} · {meeting.keeper && <><SensitiveText text={meeting.keeper} /> · </>}{time(meeting.opened_at)}</>} />)}
        </RadioGroup>
        {!open && error && <Alert severity="error">{error}</Alert>}
      </FormControl>}
      <ManagementList items={data.devices} label="tablets" empty="No tablets are paired."
        matches={(device, query) => device.name.toLocaleLowerCase().includes(query)}
        render={device => <Box key={device.id} component="li" sx={managementRow}>
          <Box sx={{ minWidth: 0, flex: '1 1 210px' }}>
            <Typography component="div">{device.name}
              {/* Past 90 days unused the server refuses it. */}
              {device.unused && <Chip size="small" color="warning" label="Unused for 90 days: pair again" sx={{ ml: 1 }} />}
            </Typography>
            <Typography variant="body2" component="div" sx={{
              color: "text.secondary"
            }}>
              Paired by <SensitiveText text={device.paired_by ?? 'Unknown'} /> · {recordDate(device.paired_at)}
            </Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {device.last_used_at ? `Last used ${dateAndTime(device.last_used_at)}` : 'Not used yet'}
            </Typography>
          </Box>
          <Box sx={{ display: 'flex', gap: 1 }}>
            <ManagementButton variant="outlined" aria-label={`Rename ${device.name}`} onClick={() => show({ kind: 'rename', device })}>Rename</ManagementButton>
            <ManagementButton variant="outlined" color="error" aria-label={`Revoke ${device.name}`} onClick={() => show({ kind: 'revoke', device })}>Revoke</ManagementButton>
          </Box>
        </Box>} />

      {/* ---------- Name a new tablet, or rename one ---------- */}
      {open && open.kind !== 'revoke' && <MemberDialog title={open.kind === 'pair' ? 'Pair a tablet' : 'Rename tablet'}
        action={open.kind === 'pair' ? 'Get a code' : 'Save'} busy={Boolean(busy)} error={error} disabled={!name.trim()} onClose={close} onSubmit={submit}>
        <TextField label="Name" value={name} onChange={event => setName(event.target.value)} autoFocus fullWidth required
          placeholder="Fire station tablet" helperText="People tagged there are recorded under this name."
          slotProps={{
            htmlInput: { maxLength: 80 }
          }} />
      </MemberDialog>}
      {/* ---------- Revoke ---------- */}
      {open?.kind === 'revoke' && <MemberDialog title={`Revoke ${open.device.name}?`} action="Revoke" color="error"
        busy={Boolean(busy)} error={error} onClose={close} onSubmit={submit}>
        <Typography>It stops working straight away. People already tagged in there stay in. To use it again, pair it again.</Typography>
      </MemberDialog>}
      {/* ---------- The code, shown once ---------- */}
      {code && <CodeDialog code={code} onClose={() => { setCode(undefined); reload(); }} />}
    </Stack>
  );
}

function CodeDialog({ code, onClose }: { code: PairingCode; onClose: () => void }) {
  return (
    <Dialog open fullWidth maxWidth="xs" onClose={onClose} aria-labelledby="tablet-code-title">
      <DialogTitle id="tablet-code-title">Pairing code</DialogTitle>
      <DialogContent>
        <Stack
          spacing={2}
          sx={{
            alignItems: "center",
            overflowWrap: 'anywhere'
          }}>
          <Typography>On the tablet, scan this code, or open {code.url.split('#')[0]} and type it.</Typography>
          <Box component="img" src={code.image} alt="QR code that opens the pairing page"
            sx={{ width: '100%', maxWidth: 260, display: 'block', borderRadius: 1 }} />
          <Typography variant="h4" component="p" sx={{ fontFamily: 'monospace', whiteSpace: 'nowrap', fontSize: { xs: '1.6rem', sm: '2rem' } }}>{code.code}</Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>It works once, until {time(code.expires_at)}. Making another code cancels it.</Typography>
        </Stack>
      </DialogContent>
      <DialogActions><ManagementButton onClick={onClose}>Done</ManagementButton></DialogActions>
    </Dialog>
  );
}
