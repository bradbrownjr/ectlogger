import type { TeamAgency, TeamLibraryItem } from '../services/api';
import type { BinderCopyPart, BinderRecords, BinderSection, TeamBinder } from '../services/teamBinder';
import type { RadioPlanVersion } from '../services/teamRadioPlans';
import { agencyKindLabel, agreementLine, CONTACT_ROLE_LABELS, contactHeading } from './teamAgencies';
import { buildEquipmentTree, CONDITION_LABELS, flattenEquipment, makeModelLine, personLabel, placeText, STATUS_LABELS as ASSET_STATUS_LABELS } from './teamEquipment';
import { STATUS_LABELS as COVERAGE_LABELS } from './teamCoverage';
import { adoptionFacts, groupByCategory, printedDetails } from './teamLibrary';
import { siteLineTested, siteLineText } from './siteRadio';
import { locationTypeLabel, radioFacts } from './teamLocations';

// ========== WHAT A BINDER HOLDS ==========
// The team's records turned into the parts of a printed binder. A part is what gets replaced when it changes: a library page, a
// radio plan, or a whole list. Its digest is taken from the words printed and nothing else, so an edit that doesn't reach the paper
// doesn't ask anyone to print it again. Drawn by components/teams/binder/BinderPages.tsx.

export const BINDER_SECTIONS: { id: BinderSection; label: string; empty: string }[] = [
  { id: 'roster', label: 'Roster and contacts', empty: 'No members yet' },
  { id: 'radio_plans', label: 'Radio plans', empty: 'No adopted plan yet' },
  { id: 'library', label: 'Library', empty: 'Nothing adopted yet' },
  { id: 'agencies', label: 'Agencies', empty: 'None yet' },
  { id: 'locations', label: 'Locations and coverage', empty: 'None yet' },
  { id: 'equipment', label: 'Equipment', empty: 'None yet' },
  { id: 'forms', label: 'Blank forms', empty: '' },
];
export const sectionLabel = (id: BinderSection) => BINDER_SECTIONS.find((section) => section.id === id)?.label ?? id;

export interface TableRow { cells: string[]; indent?: number }
export interface AgencyBlock { name: string; kind: string; facts: [string, string][]; contacts: TableRow[] }
export type BlankForm = '213' | '214' | '309';
export type PartContent =
  | { type: 'table'; columns: { label: string; width: string }[]; rows: TableRow[] }
  | { type: 'plan'; version: RadioPlanVersion }
  | { type: 'page'; item: TeamLibraryItem }
  | { type: 'agencies'; agencies: AgencyBlock[] }
  | { type: 'separate'; items: { title: string; what: string }[] }
  | { type: 'form'; form: BlankForm };
export interface BinderPart { key: string; section: BinderSection; title: string; digest: string; content: PartContent }

// ---------- Digest ----------
// cyrb53: tells two texts apart, nothing more. crypto.subtle is missing on a plain http address.
export function digestOf(value: unknown): string {
  const text = JSON.stringify(value);
  let a = 0xdeadbeef;
  let b = 0x41c6ce57;
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    a = Math.imul(a ^ code, 2654435761);
    b = Math.imul(b ^ code, 1597334677);
  }
  a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909);
  b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909);
  return (4294967296 * (2097151 & b) + (a >>> 0)).toString(16);
}

const lines = (...values: (string | null | undefined | false)[]) => values.filter(Boolean).join('\n');

// ---------- One function per list ----------
const STAGES_ON_TEAM = ['trainee', 'active', 'reserve'];

function rosterRows({ roster }: BinderRecords): TableRow[] {
  return roster.members.filter((m) => !m.stage || STAGES_ON_TEAM.includes(m.stage)).map((m) => ({ cells: [
    m.name ?? '', m.callsign ?? '', lines(m.titles?.join(', '), m.unit_number != null && `Unit ${m.unit_number}`),
    lines(m.phone_cell && `${m.phone_cell} (cell)`, m.phone_home && `${m.phone_home} (home)`, m.ok_to_call === false && 'Asked not to be called'),
    m.email ?? '',
  ] }));
}

function agencyBlock(agency: TeamAgency): AgencyBlock {
  const facts: [string, string | null | undefined][] = [
    ['Who may activate the team', agency.activation_by], ['What the team does for them', agency.mission_scope], ['Who the team reports to', agency.reporting_chain],
    ['May accept a request', agency.acceptors?.map(personLabel).join(', ')], // Never "review was due": the paper outlives the day.
    ['Agreement', agreementLine(agency, '0000').text], ['Notes', agency.notes]];
  return {
    name: agency.name, kind: agencyKindLabel(agency.kind), facts: facts.filter((fact): fact is [string, string] => Boolean(fact[1])),
    contacts: agency.contacts.map((c) => ({ cells: [
      contactHeading(c), lines(c.contact_role && CONTACT_ROLE_LABELS[c.contact_role], c.may_activate && 'May activate the team'),
      lines(c.phone, c.phone_alt), c.email ?? '', c.notes ?? ''] })),
  };
}

function locationRows({ locations, coverage }: BinderRecords): TableRow[] {
  const reached = new Map(coverage.locations.map((l) => [l.id, l.status]));
  return locations.locations.filter((l) => !l.archived).map((l) => {
    const status = reached.get(l.id);
    return { cells: [
      lines(l.name, locationTypeLabel(l.location_type)), status ? COVERAGE_LABELS[status] : '', lines(l.address, l.coordinates),
      lines(...l.radio_capabilities.map((line) => `${siteLineText(line)}: ${siteLineTested(line)}`), ...[...radioFacts(l), ...Object.entries(l.details ?? {})].map(([label, text]) => `${label}: ${text}`), l.notes)] };
  });
}

function equipmentRows({ equipment }: BinderRecords): TableRow[] {
  const tree = buildEquipmentTree(equipment.items.filter((item) => !item.retired));
  return flattenEquipment(tree, () => true).map(({ asset, depth }) => ({ indent: depth, cells: [
    lines(asset.name, makeModelLine(asset)), asset.holder ? personLabel(asset.holder) : '', placeText(asset),
    lines(asset.status !== 'in_service' && ASSET_STATUS_LABELS[asset.status], CONDITION_LABELS[asset.condition])] }));
}

// ---------- The library: its pages are printed, and everything else is listed to print by hand ----------
const inForce = (item: TeamLibraryItem) => item.status === 'adopted';

function separateItems(items: TeamLibraryItem[]): { title: string; what: string }[] {
  return items.filter((item) => item.kind !== 'page').map((item) => ({
    title: item.title,
    what: [...(item.kind === 'file' ? ['File', item.file?.file_name] : [item.kind === 'link' ? 'Link' : 'Shared reference', item.reference?.url ?? item.url]),
      item.adoption && item.kind === 'file' && `version ${item.adoption.number}`, ...printedDetails(item)].filter(Boolean).join(', '),
  }));
}

export const BLANK_FORMS: { form: BlankForm; title: string }[] = [
  { form: '213', title: 'ICS-213 General Message' }, { form: '214', title: 'ICS-214 Activity Log' }, { form: '309', title: 'ICS-309 Communications Log' },
];

const ROSTER_COLUMNS = [['Name', '20%'], ['Callsign', '11%'], ['Title', '15%'], ['Phone', '22%'], ['Email', '32%']];
const LOCATION_COLUMNS = [['Location', '27%'], ['Coverage', '18%'], ['Address', '24%'], ['Radio details and notes', '31%']];
const EQUIPMENT_COLUMNS = [['Item', '36%'], ['Who has it', '24%'], ['Kept at', '20%'], ['Condition', '20%']];

/** A table without the columns nobody has anything in, which a teammate's copy leaves out. */
function table(columns: string[][], rows: TableRow[]): PartContent {
  const used = columns.map((_, i) => i === 0 || rows.some((row) => row.cells[i]));
  const total = columns.reduce((sum, [, width], i) => sum + (used[i] ? parseFloat(width) : 0), 0);
  return { type: 'table', columns: columns.filter((_, i) => used[i]).map(([label, width]) => ({ label, width: `${(parseFloat(width) * 100) / total}%` })),
    rows: rows.map((row) => ({ ...row, cells: row.cells.filter((_, i) => used[i]) })) };
}

/** Every part the records can make, in the order they are printed. */
export function binderParts(records: BinderRecords): BinderPart[] {
  const part = (section: BinderSection, key: string, title: string, content: PartContent, printed: unknown = content): BinderPart =>
    ({ section, key, title, content, digest: digestOf([title, printed]) });
  const list = (section: BinderSection, title: string, columns: string[][], rows: TableRow[]) =>
    (rows.length ? [part(section, section, title, table(columns, rows), rows)] : []);
  const library = records.library.items.filter(inForce);
  const separate = separateItems(library);
  const agencies = records.agencies.agencies.filter((agency) => !agency.archived).map(agencyBlock);
  return [
    ...list('roster', 'Roster and contacts', ROSTER_COLUMNS, rosterRows(records)),
    ...records.plans.plans.flatMap(({ id, archived, adopted }) => (adopted && !archived
      // An adopted version is never written again.
      ? [part('radio_plans', `radio_plan:${id}`, adopted.name, { type: 'plan', version: adopted }, [adopted.id, adopted.number])] : [])),
    ...groupByCategory(library).flatMap((group) => group.items).filter((item) => item.kind === 'page').map((item) =>
      part('library', `library:${item.id}`, item.title, { type: 'page', item }, [item.updated_at ?? item.created_at, ...adoptionFacts(item.adoption, true), ...printedDetails(item)])),
    ...(separate.length ? [part('library', 'library', 'Print these separately', { type: 'separate', items: separate })] : []),
    ...(agencies.length ? [part('agencies', 'agencies', 'Agencies', { type: 'agencies', agencies })] : []),
    ...list('locations', 'Locations and coverage', LOCATION_COLUMNS, locationRows(records)),
    ...list('equipment', 'Equipment', EQUIPMENT_COLUMNS, equipmentRows(records)),
    ...BLANK_FORMS.map(({ form, title }) => part('forms', `form:${form}`, title, { type: 'form', form })),
  ];
}

// ========== WHAT WAS CHOSEN ==========
export interface BinderChoice { sections: BinderSection[]; leftOut: string[] }

/** The team's saved choice, or everything until one is saved. */
export const choiceOf = (binder: Pick<TeamBinder, 'sections' | 'left_out'>): BinderChoice =>
  ({ sections: binder.sections ?? BINDER_SECTIONS.map(({ id }) => id), leftOut: binder.left_out });

export const chosenParts = (parts: BinderPart[], choice: BinderChoice): BinderPart[] =>
  parts.filter((part) => choice.sections.includes(part.section) && !choice.leftOut.includes(part.key));

/** Only a library page or a radio plan can be left out by itself. */
export const separable = (part: BinderPart) => /^(library|radio_plan):/.test(part.key);

export const sameChoice = (a: BinderChoice, b: BinderChoice) => {
  const text = (choice: BinderChoice) => JSON.stringify([[...choice.sections].sort(), [...choice.leftOut].sort()]);
  return text(a) === text(b);
};

// ========== WHAT CHANGED SINCE A COPY WAS MADE ==========
export interface BinderChanges { replace: BinderPart[]; add: BinderPart[]; remove: BinderCopyPart[] }

export function changesSince(copy: BinderCopyPart[], now: BinderPart[]): BinderChanges {
  const had = new Map(copy.map((part) => [part.key, part]));
  const have = new Set(now.map((part) => part.key));
  return {
    replace: now.filter((part) => had.has(part.key) && had.get(part.key)?.digest !== part.digest),
    add: now.filter((part) => !had.has(part.key)),
    remove: copy.filter((part) => !have.has(part.key)),
  };
}
export const anyChange = (changes: BinderChanges) => changes.replace.length + changes.add.length + changes.remove.length > 0;

/** What a copy is remembered by. */
export const copyParts = (parts: BinderPart[]): BinderCopyPart[] => parts.map(({ key, title, digest }) => ({ key, title: title.slice(0, 250), digest }));
