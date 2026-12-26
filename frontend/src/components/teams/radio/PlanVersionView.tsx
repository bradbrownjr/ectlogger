import type { ReactNode } from 'react';
import { Alert, Box, Divider, Paper, Stack, Typography } from '@mui/material';
import { MemberFieldValue, recordDate } from '../MemberFields';
import Sensitive, { SensitiveText } from '../../shared/Sensitive';
import type { RadioPlanEntry, RadioPlanVersion } from '../../../services/teamRadioPlans';
import { byRole, channelChanges, channelLine, channelTitle, PLAN_KINDS, sharedNotes, windowText, withZone, zoneSentence } from '../../../utils/radioPlan';

// ========== THE NUMBER, ADDRESS OR METHOD OF A LINE THAT ISN'T RADIO ==========
// Hidden in Public mode like any contact detail.
export function MethodDetail({ entry }: { entry: Pick<RadioPlanEntry, 'kind' | 'detail'> }) {
  if (entry.kind === 'telephone') return <Sensitive kind="phone" value={entry.detail} />;
  if (entry.kind === 'winlink') return <Sensitive kind="email" value={entry.detail} />;
  return <SensitiveText text={entry.detail} />;
}

// ========== ONE LINE OF THE PLAN ==========
function EntryLine({ entry, timeZone }: { entry: RadioPlanEntry; timeZone: string }) {
  const { channel } = entry;
  const changes = channel && entry.shared_now ? channelChanges(channel, entry.shared_now) : [];
  const facts = [
    entry.switch_when && `Switch to it when: ${withZone(entry.switch_when, timeZone)}`,
    entry.depends_on.length > 0 && `Depends on: ${entry.depends_on.join(', ')}`,
    (entry.tested_on || entry.test_result) && `Last test: ${[entry.tested_on && recordDate(entry.tested_on), entry.test_result && withZone(entry.test_result, timeZone)].filter(Boolean).join(', ')}`,
  ].filter((fact): fact is string => Boolean(fact));
  return (
    <Box component="li" sx={{ py: 1, minWidth: 0, overflowWrap: 'anywhere', '&:not(:last-of-type)': { borderBottom: 1, borderColor: 'divider' } }}>
      <Typography sx={{ fontWeight: 500 }}>
        {channel ? channelTitle(channel) : <>{PLAN_KINDS[entry.kind]}: <MethodDetail entry={entry} /></>}
      </Typography>
      {channel && channelLine(channel) && <Typography variant="body2">{channelLine(channel)}</Typography>}
      {facts.map((fact) => <Typography key={fact} variant="body2" sx={{
        color: "text.secondary"
      }}>{fact}</Typography>)}
      {/* The plan keeps the settings it was saved with; these say when the shared list has moved on. */}
      {changes.length > 0 && <Typography variant="body2" sx={{
        color: "warning.main"
      }}>
        The shared list has changed: {changes.join('; ')}.
      </Typography>}
      {entry.not_shared && <Typography variant="body2" sx={{
        color: "warning.main"
      }}>No longer in the shared list.</Typography>}
    </Box>
  );
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => <Box component="section" aria-label={title}>
  <Typography variant="h6" component="h2">{title}</Typography>
  {children}
</Box>;

// ========== NOTES: LINES THAT WOULD FAIL TOGETHER ==========
export function SharedNotes({ entries }: { entries: Parameters<typeof sharedNotes>[0] }) {
  const notes = sharedNotes(entries);
  if (!notes.length) return null;
  return <Alert severity="info">{notes.map((note) => <Box key={note}>{note}</Box>)}</Alert>;
}

// ========== A VERSION OF A RADIO PLAN, AS IT READS ==========
// The adopted plan, a draft or an earlier version: when it is used, then the lines in PACE order.
export default function PlanVersionView({ version }: { version: RadioPlanVersion }) {
  const zone = version.timezone;
  const written = (value: string) => <SensitiveText text={withZone(value, zone)} />;
  return (
    <Paper sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={2}>
      {/* ---------- When it is used ---------- */}
      {version.purpose && <MemberFieldValue label="For">{written(version.purpose)}</MemberFieldValue>}
      {version.start_when && <MemberFieldValue label="Start listening">{written(version.start_when)}</MemberFieldValue>}
      {version.windows.length > 0 && <MemberFieldValue label="Listen">
        {version.windows.map((window, index) => <Box key={index}>{windowText(window, zone)}</Box>)}
      </MemberFieldValue>}
      {version.if_unheard && <MemberFieldValue label="If nobody is heard">{written(version.if_unheard)}</MemberFieldValue>}
      {version.switch_authority && <MemberFieldValue label="Who may order a switch">{written(version.switch_authority)}</MemberFieldValue>}
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{zoneSentence(zone)}</Typography>
      <Divider />
      {/* ---------- The lines, by role ---------- */}
      <SharedNotes entries={version.entries} />
      {version.entries.length === 0 && <Typography sx={{
        color: "text.secondary"
      }}>No channels yet.</Typography>}
      {byRole(version.entries).map((group) => <Section key={group.role} title={group.label}>
        <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
          {group.entries.map((entry) => <EntryLine key={entry.id} entry={entry} timeZone={zone} />)}
        </Box>
      </Section>)}
    </Stack></Paper>
  );
}
