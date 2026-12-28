import { Box } from '@mui/material';
import ReportPaper from '../../report/ReportPaper';
import ReportMasthead from '../../report/ReportMasthead';
import ReportFooter from '../../report/ReportFooter';
import { PRINT_PAGE_WIDTH } from '../../traffic/print/printStyles';
import type { Callout, CalloutListedPerson } from '../../../services/teamCallouts';
import { answered, answerText, audienceText, countItems, EXERCISE_HEADING, EXERCISE_TEXT, leftTeam, peopleText, reachedText, requestLines, STAGES, timeLines, toCall, toCallReason, zoneNote } from '../../../utils/callouts';
import { personLabel, teamTime } from '../../../utils/tagBoard';
import { PROGRAMS } from '../../../utils/teams';

// ========== PRINTED CALL LIST ==========
// A paper copy to work from when the internet is out: what is asked, who to call and room to write. It has the
// phone numbers this viewer sees on the page, and never a note. Every sheet repeats the title and, for an
// exercise, says so in words. Drawn on the report parts and captured off screen by utils/calloutPdf.tsx.
const FIRST_PAGE = 12;
const OTHER_PAGES = 20;
const cell = { p: '6px 8px 6px 0', verticalAlign: 'top', textAlign: 'left', borderBottom: 1, borderColor: 'divider', overflowWrap: 'anywhere' } as const;
const COLUMNS = [['Name', '25%'], ['Phone', '19%'], ['Answer so far', '27%'], ['Time, reached, answer', '29%']] as const;

/** People in the order to call them, split over sheets. The first holds fewer, below what is asked. */
export function callListPages(callout: Pick<Callout, 'people'>): CalloutListedPerson[][] {
  const people = callout.people ?? [];
  const order = [...toCall(people), ...answered(people), ...leftTeam(people)];
  const pages = [order.slice(0, FIRST_PAGE)];
  for (let start = FIRST_PAGE; start < order.length; start += OTHER_PAGES) pages.push(order.slice(start, start + OTHER_PAGES));
  return pages;
}

export default function CallListPrint({ id, teamName, callout, printedAt }: { id: string; teamName: string; callout: Callout; printedAt: string }) {
  const { revision, timezone: zone, counts } = callout;
  const now = new Date(printedAt);
  const when = (time: string) => teamTime(time, zone, now);
  const pages = callListPages(callout);
  const printed = now.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone: zone });
  const facts = [
    ...timeLines(revision, zone, now), ...requestLines(callout.request, zone, now),
    ...(revision.radio_plan ? [{ label: 'Radio plan', text: `${revision.radio_plan.name}, version ${revision.radio_plan.number}` }] : []),
    ...(revision.audience ? [{ label: 'To', text: audienceText(revision.audience) }] : []),
  ];
  return <div id={id} style={{ width: PRINT_PAGE_WIDTH, backgroundColor: '#ffffff' }}>
    {pages.map((people, index) => <div data-pdf-page key={index}>
      <ReportPaper id={`${id}-${index}`}>
        {callout.exercise && <Box data-testid="callout-exercise" sx={{ mb: 2, py: 1, border: 3, borderColor: 'text.primary', textAlign: 'center' }}>
          <Box sx={{ fontSize: 24, fontWeight: 800, letterSpacing: '0.04em' }}>{EXERCISE_HEADING}</Box>
          <Box sx={{ fontSize: 13 }}>{EXERCISE_TEXT}</Box>
        </Box>}
        <ReportMasthead compact eyebrow={`${teamName} call list`} title={revision.title}
          when={[STAGES[revision.stage].label, revision.program && (PROGRAMS[revision.program] ?? revision.program), `version ${revision.number}`].filter(Boolean).join(', ')}
          whenDetail={when(revision.created_at)} />
        {index === 0 && <>
          <Box sx={{ fontSize: 14, fontWeight: 700 }}>{STAGES[revision.stage].asks}</Box>
          <Box sx={{ fontSize: 14, whiteSpace: 'pre-wrap', my: 1 }}>{revision.instructions}</Box>
          <Box component="table" sx={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, mb: 1.5 }}><tbody>
            {facts.map(({ label, text }) => <tr key={label}>
              <Box component="th" scope="row" sx={{ ...cell, p: '3px 8px 3px 0', width: '22%' }}>{label}</Box><Box component="td" sx={{ ...cell, p: '3px 8px 3px 0' }}>{text}</Box>
            </tr>)}
          </tbody></Box>
          {counts && <Box sx={{ fontSize: 12, mb: 1 }}>{[peopleText(counts), ...countItems(counts).map(({ label, value }) => `${label}: ${value}`)].join(' · ')}</Box>}
        </>}
        <Box component="table" sx={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, lineHeight: 1.35, tableLayout: 'fixed' }}>
          <thead><tr>{COLUMNS.map(([label, width]) => <Box key={label} component="th" scope="col" sx={{ ...cell, width, fontSize: 11, fontWeight: 700 }}>{label}</Box>)}</tr></thead>
          <tbody>{people.map((person) => <tr key={person.membership_id}>
            <Box component="td" sx={{ ...cell, fontWeight: 700 }}>{personLabel(person)}{person.county && `, ${person.county} County`}</Box>
            <Box component="td" sx={cell}>
              {person.phones === null ? '' : person.phones.length ? person.phones.map((phone) => <div key={phone.kind}>{phone.number} ({phone.kind})</div>) : 'None recorded'}
              {person.ok_to_call === false && <div>Asked not to be called</div>}
            </Box>
            <Box component="td" sx={cell}>
              <div>{person.left_team ? 'Left the team' : person.to_call ? toCallReason(person) : answerText(person.answers[0], zone, now)}</div>
              <div>{reachedText(person, zone, now)}</div>
            </Box>
            <Box component="td" sx={cell} />
          </tr>)}</tbody>
        </Box>
        <ReportFooter generatedAt={`${printed}. ${zoneNote(zone)} Page ${index + 1} of ${pages.length}`} credit="From ECTLogger" />
      </ReportPaper>
    </div>)}
  </div>;
}
