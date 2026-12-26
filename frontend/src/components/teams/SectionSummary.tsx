import { Box, Paper, Stack, Typography } from '@mui/material';
import Sensitive from '../shared/Sensitive';
import type { TeamSectionPerson, TeamSectionShare } from '../../services/api';

// ========== SECTION SHARE ==========
function SharedPeople({ title, people }: { title: string; people: TeamSectionPerson[] }) {
  return (
    <Paper component="section" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h6" component="h2" sx={{ mb: 1 }}>{title}</Typography>
      {people.length ? <Stack component="ul" spacing={1} sx={{ listStyle: 'none', p: 0, m: 0, overflowWrap: 'anywhere' }}>
        {people.map((person, index) => <Box component="li" key={index}>
          <Typography>{person.name || person.callsign}</Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{[person.name && person.callsign, ...person.titles].filter(Boolean).join(' · ')}</Typography>
          {/* Contact details appear only when included in the share. */}
          {person.contact && <>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{[
              person.contact.email && <Sensitive key="email" kind="email" value={person.contact.email} />,
              person.contact.phone_cell && <Sensitive key="cell" kind="phone" value={person.contact.phone_cell} />,
              person.contact.phone_home && <Sensitive key="home" kind="phone" value={person.contact.phone_home} />,
            ].filter(Boolean).map((part, index) => <span key={index}>{index > 0 && ' · '}{part}</span>)}</Typography>
            {(person.contact.ok_to_text != null || person.contact.ok_to_call != null) && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {[person.contact.ok_to_text == null ? null : `Text: ${person.contact.ok_to_text ? 'Yes' : 'No'}`, person.contact.ok_to_call == null ? null : `Call: ${person.contact.ok_to_call ? 'Yes' : 'No'}`].filter(Boolean).join(' · ')}
            </Typography>}
          </>}
        </Box>)}
      </Stack> : <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>No {title.toLowerCase()} listed.</Typography>}
    </Paper>
  );
}

export default function SectionSummary({ share }: { share: TeamSectionShare }) {
  return <>
    {/* A field omitted by the API is not shared with this viewer. */}
    {share.leadership && <SharedPeople title="Leadership" people={share.leadership} />}
    {share.member_list && <SharedPeople title="Members" people={share.member_list} />}
  </>;
}
