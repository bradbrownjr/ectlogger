import type { TeamAgency, TeamLibraryItemCreate, TeamLocation } from '../services/api';
import type { RadioPlanVersion } from '../services/teamRadioPlans';
import { byRole, channelLine, channelTitle, PLAN_KINDS, windowText, withZone } from './radioPlan';
import { locationTypeLabel } from './teamLocations';

// ========== QUICK-START PLAN ==========
// A Library page started from a team's own records, for the team to finish. The July 2025 ARES Plan (page 5) asks
// the EC for "a basic 'Quick-Start' plan for each scenario" that includes "each served partner agency, expected
// operating frequencies, how each will be utilized, what liaisons will be required, and how stations will be
// prioritized and assigned". The page has a heading for each of those, in that order.
// https://www.arrl.org/files/file/ARES%20Plan%20July%202025.pdf
//
// What the records don't say is left blank to write in; nothing is guessed. Phone numbers are left out, since the
// page is a copy: it would go out of date, and a team can make a page public.

export interface QuickStartSource {
  scenario: string;
  agencies: readonly TeamAgency[];
  /** The adopted version of the radio plan to use, if any. */
  plan: RadioPlanVersion | null;
  /** The places the team supports. */
  stations: readonly TeamLocation[];
}

const BLANK = '\\_\\_\\_\\_\\_\\_';

/** One line of typed text, safe inside a Markdown line or table cell. */
export const plain = (text: string | null | undefined): string =>
  (text ?? '').trim().replace(/\s+/g, ' ').replace(/([\\`*_[\]<>|~])/g, '\\$1');

const table = (heads: string[], rows: string[][]): string[] => [
  `| ${heads.join(' | ')} |`, `|${heads.map(() => '---|').join('')}`, ...rows.map((row) => `| ${row.join(' | ')} |`), '',
];

const names = (people: readonly { name: string | null; more?: string | null }[]): string =>
  people.map(({ name, more }) => [plain(name), more && `(${plain(more)})`].filter(Boolean).join(' ')).filter(Boolean).join(', ');

function agencySection(agency: TeamAgency): string[] {
  const activates = [
    names(agency.contacts.filter((contact) => contact.may_activate).map((contact) => ({ name: contact.name, more: contact.title }))),
    plain(agency.activation_by),
  ].filter(Boolean).join('. ');
  const accepts = names((agency.acceptors ?? []).map((person) => (
    person.name ? { name: person.name, more: person.callsign } : { name: person.callsign })));
  return [
    `### ${plain(agency.name)}`, '',
    `- **What we do for them:** ${plain(agency.mission_scope) || BLANK}`,
    `- **Who may activate us:** ${activates || BLANK}`,
    `- **Who may accept for the team:** ${accepts || BLANK}`,
    `- **Who we report to there:** ${plain(agency.reporting_chain) || BLANK}`, '',
  ];
}

function frequencySection(plan: RadioPlanVersion | null): string[] {
  const heads = ['Order', 'Channel', 'Used for', 'Change to it when'];
  if (!plan) return table(heads, [1, 2, 3].map(() => [BLANK, BLANK, BLANK, BLANK]));
  const rows = byRole(plan.entries).flatMap(({ label, entries }) => entries.map((entry) => [
    label,
    entry.channel ? [channelTitle(entry.channel), channelLine(entry.channel)].filter(Boolean).map(plain).join(', ') : PLAN_KINDS[entry.kind],
    BLANK,
    plain(entry.switch_when) || BLANK,
  ]));
  const listen = plan.windows.map((window) => plain(windowText(window, plan.timezone))).filter(Boolean).join('; ');
  return [
    `From the radio plan ${plain(plan.name)}, version ${plan.number}.`, '',
    ...table(heads, rows),
    ...(listen ? [`- **When to listen:** ${listen}`] : []),
    ...(plan.if_unheard ? [`- **If nobody answers:** ${plain(withZone(plan.if_unheard, plan.timezone))}`] : []),
    ...(plan.switch_authority ? [`- **Who may change channel:** ${plain(plan.switch_authority)}`] : []),
    '',
  ];
}

export function quickStartBody({ agencies, plan, stations }: Omit<QuickStartSource, 'scenario'>): string {
  const starts = [plan?.purpose, plan?.start_when && withZone(plan.start_when, plan.timezone)].map(plain).filter(Boolean);
  return [
    '## When to use this plan', '', ...(starts.length ? starts.flatMap((line) => [line, '']) : [BLANK, '']),
    '## Agencies we serve', '', ...(agencies.length ? agencies.flatMap(agencySection) : [BLANK, '']),
    '## Frequencies and how each is used', '', ...frequencySection(plan),
    '## Liaisons', '',
    ...table(['Agency', 'Liaison', 'Backup', 'Works from'], (agencies.length ? agencies.map((agency) => plain(agency.name)) : [BLANK])
      .map((name) => [name, BLANK, BLANK, BLANK])),
    '## Stations, in the order to staff them', '',
    ...table(['Order', 'Station', 'Assigned to'], stations.length
      ? stations.map((place) => [BLANK, `${plain(place.name)} (${locationTypeLabel(place.location_type)})`, BLANK])
      : [1, 2, 3].map(() => [BLANK, BLANK, BLANK])),
  ].join('\n').trimEnd() + '\n';
}

/** A draft, read by library editors until it is adopted. */
export function quickStartPage(source: QuickStartSource): TeamLibraryItemCreate {
  return {
    kind: 'page', title: `Quick-start plan: ${source.scenario.trim()}`, category: 'procedure', body: quickStartBody(source),
    description: null, edition: null, effective_on: null, review_on: null, owner_membership_id: null, deputy_membership_id: null,
    status: 'draft', superseded_by_id: null, visibility: 'members',
  };
}
