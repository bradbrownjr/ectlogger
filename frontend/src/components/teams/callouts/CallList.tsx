import { useState, type ReactNode } from 'react';
import { Box, Chip, Paper, Stack, Typography } from '@mui/material';
import AdminFilterBar from '../../admin/AdminFilterBar';
import ContactLink from '../../shared/ContactLink';
import { SensitiveText } from '../../shared/Sensitive';
import { ManagementButton, stripedRows } from '../manage/ManagementControls';
import type { Callout, CalloutListedPerson } from '../../../services/teamCallouts';
import { answered, answerSource, answerText, leftTeam, NO_ANSWER, reachedText, textedText, toCall, toCallReason, VOICES } from '../../../utils/callouts';
import { personLabel, teamTime } from '../../../utils/tagBoard';

const SEARCH_FROM = 10;

// ========== ONE PERSON ==========
// Their answer and the calls to them are two lines, since neither says anything about the other.
function PersonRow({ person, zone, asked, onRecord }: { person: CalloutListedPerson; zone: string; asked: number; onRecord: () => void }) {
  const name = personLabel(person);
  const latest = person.answers[0];
  const entries = [
    ...person.attempts.map((item) => ({ key: `call-${item.id}`, at: item.at, note: item.note, by: item.recorded_by,
      text: `${item.reached ? 'Reached' : 'Not reached'} by ${VOICES[item.channel].toLowerCase()}, ${teamTime(item.at, zone)}` })),
    ...person.answers.map((item) => ({ key: `answer-${item.id}`, at: item.at, note: item.note, by: null,
      text: `Answered: ${answerText(item, zone)}. ${answerSource(item, zone)}, to version ${item.revision}` })),
    // Their own words, which couldn't be read as an answer.
    ...person.replies.map((item) => ({ key: `reply-${item.id}`, at: item.at, note: item.note, by: null, text: `Texted back, not an answer. ${teamTime(item.at, zone)}` })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <Box component="li">
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', columnGap: 2, rowGap: 0.5, minWidth: 0 }}>
        <Box sx={{ flex: '1 1 240px', minWidth: 0, overflowWrap: 'anywhere' }}>
          <Typography variant="subtitle1" component="h4" sx={{ lineHeight: 1.4 }}>{name}</Typography>
          {person.county && <Typography variant="body2">{person.county} County</Typography>}
          <Typography variant="body2">{latest ? answerText(latest, zone) : NO_ANSWER}{latest && latest.revision < asked && ` (to version ${latest.revision})`}</Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{[reachedText(person, zone), person.emailed_at && `Emailed ${teamTime(person.emailed_at, zone)}`, textedText(person, zone)].filter(Boolean).join(' · ')}</Typography>
          {/* Shown in the open: somebody has to read it and call. */}
          {person.to_call && person.replies[0]?.note && <Typography variant="body2">Texted back: <SensitiveText text={person.replies[0].note} /></Typography>}
          {person.added_at && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>Added {teamTime(person.added_at, zone)}{person.added_by && ` by ${person.added_by}`}</Typography>}
        </Box>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 1.5, rowGap: 0.5, minWidth: 0 }}>
          {person.ok_to_call === false && <Chip size="small" color="warning" variant="outlined" label="Asked not to be called" />}
          {/* Each number under the record's own rules; running a callout shows nobody more. */}
          {person.phones?.map((phone) => <ContactLink key={phone.kind} kind="phone" value={phone.number} person={`${name}, ${phone.kind}`} />)}
          {person.phones?.length === 0 && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>No phone recorded</Typography>}
          {person.may_record && <ManagementButton variant="outlined" onClick={onRecord} aria-label={`Record a call to ${name}`}>Record</ManagementButton>}
        </Box>
      </Box>
      {entries.length > 0 && <Box component="details">
        <Typography
          component="summary"
          variant="body2"
          sx={{
            color: "text.secondary",
            cursor: 'pointer',
            py: 0.5
          }}>{person.text || person.replies.length ? 'Calls, texts and answers' : 'Calls and answers'} ({entries.length})</Typography>
        <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
          {entries.map((entry) => <Typography component="li" variant="body2" key={entry.key} sx={{ overflowWrap: 'anywhere' }}>
            {entry.text}{entry.by && `, recorded by ${entry.by}`}{entry.note && <>. {entry.key.startsWith('reply') ? 'They wrote' : 'Note'}: <SensitiveText text={entry.note} /></>}
          </Typography>)}
        </Box>
      </Box>}
    </Box>
  );
}

const Group = ({ title, children }: { title: ReactNode; children: ReactNode }) => <Box>
  <Typography variant="subtitle2" component="h3" sx={{ mt: 1 }}>{title}</Typography>
  <Stack component="ul" spacing={0.5} sx={stripedRows}>{children}</Stack>
</Box>;

// ========== WHO STILL NEEDS A CALL ==========
// People who asked for one, then no answer, then an answer to an earlier version only.
export function StillToCall({ callout, onRecord }: { callout: Callout; onRecord: (person: CalloutListedPerson) => void }) {
  const list = toCall(callout.people ?? []);
  const groups = [...new Set(list.map((person) => person.to_call))];
  // Nobody is called about a closed callout; the list is then the record of who had not answered it.
  const heading = callout.closed_at ? 'Had not answered' : 'Still to call';
  return (
    <Paper component="section" aria-label={heading} sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h6" component="h2">{heading} ({list.length})</Typography>
      {!list.length && <Typography sx={{
        color: "text.secondary"
      }}>Nobody.</Typography>}
      {groups.map((group) => {
        const people = list.filter((person) => person.to_call === group);
        const title = group === 'earlier' ? 'Answered an earlier version' : toCallReason(people[0]);
        return <Group key={group} title={`${title} (${people.length})`}>
          {people.map((person) => <PersonRow key={person.membership_id} person={person} zone={callout.timezone} asked={callout.asked_number} onRecord={() => onRecord(person)} />)}
        </Group>;
      })}
    </Paper>
  );
}

// ========== EVERYONE WHO HAS ANSWERED, AND WHOEVER HAS LEFT ==========
export function AnsweredList({ callout, onRecord }: { callout: Callout; onRecord: (person: CalloutListedPerson) => void }) {
  const [query, setQuery] = useState('');
  const all = answered(callout.people ?? []);
  const gone = leftTeam(callout.people ?? []);
  const wanted = query.trim().toLocaleLowerCase();
  const shown = all.filter((person) => `${personLabel(person)} ${answerText(person.answers[0], callout.timezone)}`.toLocaleLowerCase().includes(wanted));
  const row = (person: CalloutListedPerson) => <PersonRow key={person.membership_id} person={person} zone={callout.timezone} asked={callout.asked_number} onRecord={() => onRecord(person)} />;
  return (
    <Paper component="section" aria-label="Answered" sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h6" component="h2">Answered ({all.length})</Typography>
      {all.length > SEARCH_FROM && <AdminFilterBar value={query} onChange={setQuery} placeholder="Search by name or answer…" />}
      {!all.length && <Typography sx={{
        color: "text.secondary"
      }}>{NO_ANSWER}.</Typography>}
      {all.length > 0 && !shown.length && <Typography sx={{
        color: "text.secondary"
      }}>No matches for “{query.trim()}”.</Typography>}
      <Stack component="ul" spacing={0.5} sx={stripedRows}>{shown.map(row)}</Stack>
      {/* Their place and answers are kept, and they are counted with nobody. */}
      {gone.length > 0 && <Group title={`Left the team since (${gone.length})`}>{gone.map(row)}</Group>}
    </Paper>
  );
}
