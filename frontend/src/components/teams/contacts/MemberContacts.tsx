import { useEffect, useState } from 'react';
import { Alert, Box, CircularProgress, Stack, Typography } from '@mui/material';
import AdminFilterBar from '../../admin/AdminFilterBar';
import { teamContactsApi, type TeamMemberContact } from '../../../services/teamContacts';
import { getErrorMessage } from '../../../utils/apiErrors';
import { matchesContact } from '../../../utils/teamContacts';
import ReachLines from './ReachLines';

// ========== THE MEMBERS ==========
// The same for every viewer: a member's details are here while they share them with the team.
export default function MemberContacts({ teamId }: { teamId: number }) {
  const [members, setMembers] = useState<TeamMemberContact[]>();
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');

  useEffect(() => {
    let active = true;
    teamContactsApi.members(teamId).then(({ data }) => { if (active) setMembers(data); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load the members.')); });
    return () => { active = false; };
  }, [teamId]);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!members) return <CircularProgress aria-label="Loading members" />;
  const found = members.filter((member) => matchesContact(member, query));
  return <Stack spacing={1.5}>
    <Typography variant="body2" sx={{ color: 'text.secondary' }}>
      Members choose whether to share their details, on the Contact and sharing tab of their record.
    </Typography>
    <AdminFilterBar value={query} onChange={setQuery} placeholder="Search members" />
    {!found.length && <Typography>No one matches.</Typography>}
    <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
      {found.map((member) => <Box key={member.id} component="li" sx={{
        display: 'grid', columnGap: 2, rowGap: 0.5, gridTemplateColumns: { xs: 'minmax(0, 1fr)', sm: 'minmax(0, 2fr) minmax(0, 3fr)' },
        py: 1.25, borderTop: 1, borderColor: 'divider', overflowWrap: 'anywhere',
      }}>
        <Box>
          <Typography component="span" sx={{ fontWeight: 600 }}>{member.name || member.callsign || 'Member'}</Typography>
          {member.name && member.callsign && <Typography component="span"> · {member.callsign}</Typography>}
          {member.titles.length > 0 && <Typography variant="body2" sx={{ color: 'text.secondary' }}>{member.titles.join(', ')}</Typography>}
        </Box>
        <MemberReach member={member} />
      </Box>)}
    </Box>
  </Stack>;
}

function MemberReach({ member }: { member: TeamMemberContact }) {
  const wishes = [
    member.ok_to_call === false && "Don't call", member.ok_to_text === false && "Don't text", member.ok_to_text === true && 'Okay to text',
  ].filter(Boolean).join(', ');
  const any = member.email || member.phone_cell || member.phone_home || member.winlink_address || member.packet_address || member.ham_extensions?.length;
  if (!any) return <Typography variant="body2" sx={{ color: 'text.secondary' }}>{member.shared ? 'No details entered' : 'Not shared'}</Typography>;
  return <Typography component="div" variant="body2" sx={{ '& > span': { display: 'block' } }}>
    <ReachLines emails={[member.email]} phones={[['Cell', member.phone_cell], ['Home', member.phone_home]]} winlink={member.winlink_address}
      packet={member.packet_address} extensions={member.ham_extensions} person={member.name || member.callsign || 'member'} />
    {(member.phone_cell || member.phone_home) && wishes && <span>{wishes}</span>}
  </Typography>;
}
