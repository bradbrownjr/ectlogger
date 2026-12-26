import { useEffect, useState, type ReactNode } from 'react';
import { Alert, TextField, Typography } from '@mui/material';
import { teamApi, type TeamDetail } from '../../../services/api';
import { formatReportShortDate } from '../../../utils/dateUtils';
import MemberDialog from '../MemberDialog';

// Days between asking and the deletion (backend teams/deletion.py GRACE).
const GRACE_DAYS = 30;
const plain = (name: string) => name.trim().replace(/\s+/g, ' ');

// ========== DELETE A TEAM ==========
/** Says what goes, what stays and until when it can be undone, and asks for the team's name. */
export default function DeleteTeamDialog({ team, busy, error, onReload, onClose, onDelete, children }: {
  team: TeamDetail;
  busy: boolean;
  error: string;
  onReload: () => void;
  onClose: () => void;
  onDelete: (name: string) => void;
  children?: ReactNode;
}) {
  const [typed, setTyped] = useState('');
  // A Team only net keeps outsiders out after the team is gone, which its manager may not expect.
  const [teamOnly, setTeamOnly] = useState(false);
  useEffect(() => {
    let active = true;
    teamApi.linked(team.id).then(({ data }) => {
      if (active) setTeamOnly([...data.schedules, ...data.nets].some((item) => item.team_only));
    }).catch(() => undefined);
    return () => { active = false; };
  }, [team.id]);
  const day = formatReportShortDate(new Date(Date.now() + GRACE_DAYS * 86400000).toISOString());

  return (
    <MemberDialog title="Delete team" action="Delete" color="error" maxWidth="sm" busy={busy} error={error} onReload={onReload}
      disabled={plain(typed) !== plain(team.name)} onClose={onClose} onSubmit={() => onDelete(typed)}>
      <Typography>The team is archived today and deleted on {day}. Until then, an administrator can restore it.</Typography>
      <Typography>The roster, hours, training, equipment, library and all the team's other records are deleted, with their files. Export what you want to keep first.</Typography>
      <Typography>Its nets and schedules stay, without the team.</Typography>
      {teamOnly && <Alert severity="info">Some of them are Team only. Once the team is deleted, only the people running them can check in, until their manager turns Team only off.</Alert>}
      <Typography>Every administrator of this team gets an email about it.</Typography>
      {children}
      <TextField label="Team name" helperText={`Type ${team.name} to confirm.`} value={typed} autoComplete="off" autoFocus required
        disabled={busy} onChange={(event) => setTyped(event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
    </MemberDialog>
  );
}
