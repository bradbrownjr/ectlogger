import axios from 'axios';
import type {
  TeamImportCounts, TeamImportDetail, TeamImportItem, TeamImportMapping, TeamImportMeaning, TeamImportRow, TeamImportStatus,
  TeamImportSummary, TeamImportTarget, TeamImportValueNeed, TeamUnitResponse,
} from '../services/api';
import { getErrorMessage } from './apiErrors';
import { docsLink } from './docsLinks';
import type { SensitiveKind } from './sensitiveFields';
import { DEPLOYMENT_LABELS, DISPOSITION_LABELS, PARTICIPATION_LABELS, STAGE_LABELS, STALE_MEMBER_MESSAGE } from './teams';

// ========== ROSTER IMPORT HELPERS ==========
// Pure helpers for the import screens (pages/teams/TeamImports.tsx, TeamImportBatch.tsx and
// components/teams/imports/). They mirror the API in backend/app/teams/imports/ and hold no state.
// Nothing here logs, caches or puts a value from an uploaded file anywhere but its return value.

export const IMPORT_DEFAULT_SOURCE = 'Roster spreadsheet';
export const PAST_ACTIVITIES_GUIDE = docsLink('https://ectlogger.us/docs/team-leads/importing-past-activities/');
/** Whether a kind's records are matched by keys kept under a source name. Radio plans are matched by
 *  their own names, so their source says nothing and is not shown or asked for. */
export const importHasSource = (kind: string): boolean => kind !== 'radio_plans';
// Keep in step with backend/app/teams/imports/csvfile.py (MAX_BYTES, MAX_ROWS).
export const IMPORT_MAX_BYTES = 2 * 1024 * 1024;
export const IMPORT_MAX_ROWS = 2000;
export const IMPORT_PAGE_SIZE = 50;

// ========== ERRORS ==========
const IMPORT_STALE_PREFIX = 'Someone else changed this import.';

/** An import call's failure as the screen shows it. The server's words are shown as sent. A stale
 * version (409) becomes the one Reload sentence the other Teams screens use, so TeamError offers its
 * Reload button. A 413 with no text from the server (a proxy refused it first) names the file limit. */
export function importError(error: unknown, fallback: string): { message: string; reload: boolean } {
  const status = axios.isAxiosError(error) ? error.response?.status : undefined;
  const message = getErrorMessage(error, fallback);
  if (status === 409 && (message.startsWith(IMPORT_STALE_PREFIX) || message === STALE_MEMBER_MESSAGE)) {
    return { message: STALE_MEMBER_MESSAGE, reload: true };
  }
  if (status === 413 && message === fallback) {
    return { message: 'The file is larger than 2 MB. Split it into smaller files.', reload: false };
  }
  return { message, reload: false };
}

/** A reason to refuse a chosen file before uploading it, or null. The server decides; this only
 * spares a wait for a file that cannot be accepted. */
export function importFileProblem(file: { name: string; size: number }): string | null {
  if (file.size > IMPORT_MAX_BYTES) return 'The file is larger than 2 MB. Split it into smaller files.';
  if (file.size === 0) return 'The file is empty.';
  return null;
}

// ========== COUNTS AND LABELS ==========
const count = (value: unknown): number => (typeof value === 'number' && Number.isFinite(value) ? value : 0);
const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);

/** The counts as the screens read them: a draft's names (create, update, skip) and a committed
 * batch's names (created, updated, skipped) added together under one label. */
export function importCountParts(counts: TeamImportCounts) {
  return {
    added: count(counts.create) + count(counts.created),
    updated: count(counts.update) + count(counts.updated),
    unchanged: count(counts.unchanged),
    skipped: count(counts.skip) + count(counts.skipped),
    review: count(counts.review),
    errors: count(counts.error),
    conflicts: count(counts.conflict),
    unmapped: count(counts.unmapped),
  };
}

/** "12 added, 30 updated, 4 unchanged, 2 skipped, 1 needs review". Zero counts are left out.
 * A draft's counts are plans (create, update, skip), so they read "to add", "to update", "to skip";
 * a committed import's (created, updated, skipped) read as done. */
export function importCountsSentence(counts: TeamImportCounts): string {
  const p = importCountParts(counts);
  const done = (n: number | undefined) => count(n);
  const planned = { add: done(counts.create), update: done(counts.update), skip: done(counts.skip) };
  const parts = [
    p.added - planned.add > 0 && `${p.added - planned.add} added`,
    planned.add > 0 && `${planned.add} to add`,
    p.updated - planned.update > 0 && `${p.updated - planned.update} updated`,
    planned.update > 0 && `${planned.update} to update`,
    p.unchanged > 0 && `${p.unchanged} unchanged`,
    p.skipped - planned.skip > 0 && `${p.skipped - planned.skip} skipped`,
    planned.skip > 0 && `${planned.skip} to skip`,
    p.review > 0 && `${p.review} ${plural(p.review, 'needs', 'need')} review`,
    p.errors > 0 && `${p.errors} ${plural(p.errors, 'error', 'errors')}`,
    p.conflicts > 0 && `${p.conflicts} changed since review`,
    p.unmapped > 0 && `${p.unmapped} not mapped yet`,
  ].filter(Boolean);
  return parts.length ? parts.join(', ') : 'No rows';
}

/** "Reversed 40, kept 2" once an import has been reversed, otherwise null. */
export function importReversalSentence(counts: TeamImportCounts): string | null {
  return counts.reversal ? `Reversed ${count(counts.reversal.reversed)}, kept ${count(counts.reversal.kept)}` : null;
}

/** "Reconciled" or "Totals don't add up" for a finished import; a draft has nothing to reconcile. */
export function reconciledLabel(batch: Pick<TeamImportSummary, 'status' | 'reconciled'>): string | null {
  if (batch.status === 'draft') return null;
  return batch.reconciled ? 'Reconciled' : "Totals don't add up";
}

export const IMPORT_STATUS_LABELS: Record<TeamImportStatus, string> = { draft: 'Draft', committed: 'Imported', reversed: 'Reversed' };

export function importStatusLabel(status: string): string {
  return IMPORT_STATUS_LABELS[status as TeamImportStatus] ?? status;
}

const OUTCOME_LABELS: Record<string, string> = {
  create: 'Add', update: 'Update', unchanged: 'Unchanged', review: 'Needs review', skip: 'Skip', error: 'Error', unmapped: 'Not mapped',
  created: 'Added', updated: 'Updated', skipped: 'Skipped', conflict: 'Not imported', reversed: 'Reversed', kept: 'Kept',
};

export function outcomeLabel(outcome: string): string {
  return OUTCOME_LABELS[outcome] ?? outcome;
}

export type OutcomeColor = 'default' | 'success' | 'info' | 'warning' | 'error';

export function outcomeColor(outcome: string): OutcomeColor {
  switch (outcome) {
    case 'create': case 'created': return 'success';
    case 'update': case 'updated': return 'info';
    case 'review': case 'kept': return 'warning';
    case 'error': case 'conflict': return 'error';
    default: return 'default';
  }
}

/** What a "Not imported" row means, for the note under a finished import's counts. */
export const CONFLICT_NOTE = 'Changed by someone since you reviewed it; not imported';

export interface OutcomeFilter { outcome: string; label: string; count: number }

/** The filter chips over the rows. A draft always lists the six outcomes; a finished import lists the
 * ones it has. A reversed import counts reversed and kept rows in place of added and updated. */
export function outcomeFilters(counts: TeamImportCounts, status: string): OutcomeFilter[] {
  const p = importCountParts(counts);
  const filter = (outcome: string, n: number): OutcomeFilter => ({ outcome, label: outcomeLabel(outcome), count: n });
  if (status === 'draft') {
    return [
      filter('create', p.added), filter('update', p.updated), filter('unchanged', p.unchanged),
      filter('review', p.review), filter('skip', p.skipped), filter('error', p.errors),
      ...(p.unmapped > 0 ? [filter('unmapped', p.unmapped)] : []),
    ];
  }
  const reversed = status === 'reversed';
  return [
    ...(reversed ? [filter('reversed', count(counts.reversal?.reversed)), filter('kept', count(counts.reversal?.kept))]
      : [filter('created', p.added), filter('updated', p.updated)]),
    filter('unchanged', p.unchanged), filter('skipped', p.skipped), filter('review', p.review),
    filter('error', p.errors), filter('conflict', p.conflicts),
  ].filter((item) => item.count > 0);
}

/** What the Import confirmation says will happen: "Add 12 people, update 30. 3 rows will not be imported."
 * Unchanged rows need nothing, so they are not counted among the rows left out. */
export function commitSummary(counts: TeamImportCounts, kind: string = 'members'): string {
  const p = importCountParts(counts);
  const left = p.skipped + p.errors + p.review + p.unmapped;
  if (kind === 'past_activities') {
    const visits = p.added + p.updated;
    const included = visits > 0 ? `Add ${visits} ${plural(visits, 'visit', 'visits')}.` : 'Existing visits stay the same.';
    return left > 0 ? `${included} Leave out ${left} ${plural(left, 'row', 'rows')}.` : included;
  }
  const nouns: Record<string, [string, string]> = { members: ['person', 'people'], equipment: ['item', 'items'], assets: ['item', 'items'], sweeps: ['sweep', 'sweeps'], stations: ['station', 'stations'], capabilities: ['station capability', 'station capabilities'], radio_plans: ['line', 'lines'] };
  const [one, many] = nouns[kind] ?? ['record', 'records'];
  const people = (n: number) => `${n} ${plural(n, one, many)}`;
  let first: string;
  if (p.added > 0 && p.updated > 0) first = `Add ${people(p.added)}, update ${p.updated}.`;
  else if (p.added > 0) first = `Add ${people(p.added)}.`;
  else if (p.updated > 0) first = `Update ${people(p.updated)}.`;
  else first = 'Nothing will be added or updated.';
  return left > 0 ? `${first} ${left} ${plural(left, 'row will', 'rows will')} not be imported.` : first;
}

// ========== ROWS ==========
/** The header a target is mapped to, or undefined. */
function headerFor(columns: Record<string, string>, target: string): string | undefined {
  return Object.keys(columns).find((header) => columns[header] === target);
}

/** A row's name for the table, from the file's own cells (restricted data, shown on this page only);
 * the preview's name items stand in when the cells are gone. */
export function rowDisplayName(row: Pick<TeamImportRow, 'cells' | 'items'>, headers: readonly string[], columns: Record<string, string>): string {
  const fromCell = (target: string) => {
    const header = headerFor(columns, target);
    const index = header === undefined ? -1 : headers.indexOf(header);
    return index >= 0 ? (row.cells?.[index] ?? '').trim() : '';
  };
  const fromItem = (field: string) => {
    const value = row.items?.find((item) => item.field === field)?.new;
    return typeof value === 'string' ? value.trim() : '';
  };
  const first = fromCell('first_name') || fromItem('first_name');
  const last = fromCell('last_name') || fromItem('last_name');
  return [first, last].filter(Boolean).join(' ');
}

/** Rows to put in the review table when a row's decision changes: the server's recomputed row replaces the old one. */
export function replaceRow(rows: readonly TeamImportRow[], next: TeamImportRow): TeamImportRow[] {
  return rows.map((row) => (row.id === next.id ? next : row));
}

/** The matches a review row offers: "callsign", "email" and "name" become the reason. */
export function matchReason(by: readonly string[]): string {
  const words = by.map((item) => (item === 'name' ? 'same name' : `same ${item}`));
  return words.length ? words.join(', ') : 'possible match';
}

/** Which buttons a row offers while the import is a draft. Any row but a skipped one can be skipped. A
 * review or skipped row can take one of its suggested matches, or be added as a new person (for a skipped
 * row with a key, "Accept": the key may already name a record, and the server then updates that one). */
export function rowChoices(row: Pick<TeamImportRow, 'outcome' | 'suggestions' | 'key_value'>) {
  const open = row.outcome === 'review' || row.outcome === 'skip';
  return {
    skip: row.outcome !== 'skip' && row.outcome !== 'unmapped',
    useRecord: open ? (row.suggestions ?? []) : [],
    addNew: open,
    addNewLabel: row.outcome === 'skip' && row.key_value ? 'Accept' : 'Add as a new person',
  };
}

// ========== PREVIEW ITEMS ==========
const CODE_LABELS: Record<string, Record<string, string>> = {
  stage: STAGE_LABELS,
  historical_disposition: DISPOSITION_LABELS,
  deployment: DEPLOYMENT_LABELS,
  participation: PARTICIPATION_LABELS,
};

/** A code such as "not_willing" as words: "Not willing". */
export function choiceLabel(code: string): string {
  const text = code.replace(/_/g, ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** A current or new value in the preview. Blank cells are unknown, so they read "Blank". */
export function previewValueText(field: string, value: unknown): string {
  if (value === null || value === undefined || value === '') return 'Blank';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (Array.isArray(value)) return value.length ? value.map((entry) => previewValueText(field, entry)).join(', ') : 'Blank';
  if (field === 'combination' && typeof value === 'object' && value !== null) {
    return Object.values(value as Record<string, unknown>).filter((entry) => entry !== null && entry !== '').join(' · ');
  }
  if (typeof value === 'string') {
    if (CODE_LABELS[field]) return CODE_LABELS[field][value] ?? choiceLabel(value);
    if (field === 'background_check') return choiceLabel(value);
    return value;
  }
  return String(value);
}

/** The kind of contact detail a preview field holds, for Public mode (components/shared/Sensitive.tsx). */
export function sensitiveKindFor(field: string): SensitiveKind | null {
  if (field === 'email') return 'email';
  if (field === 'phone_cell' || field === 'phone_home') return 'phone';
  if (field === 'address') return 'address';
  return null;
}

/** Whether a field will be applied, in words, with the server's own note when it sent one. */
export function previewItemStatus(item: Pick<TeamImportItem, 'action' | 'applied' | 'note'>): { applied: boolean; label: string; note?: string } {
  if (item.applied) {
    return { applied: true, label: item.action === 'change' ? 'Will be replaced' : 'Will be set', note: item.note };
  }
  if (item.note) return { applied: false, label: 'Not applied', note: item.note };
  if (item.action === 'same') return { applied: false, label: 'No change' };
  return { applied: false, label: 'Not applied: fill in blanks only' };
}

// ========== COLUMNS STEP ==========
export const NOT_IMPORTED = 'ignore';
export const KEY_TARGET = 'key';

const GROUP_LABELS: Record<string, string> = {
  identity: 'Identity', roster: 'Membership', contact: 'Contact', address: 'Address', skills: 'Skills',
  background: 'Background check', restricted: 'Staff only', issued_items: 'Issued items', training: 'Training', team_fields: 'Team fields',
  radio_plan: 'Radio plan', key: 'Matching',
};
const GROUP_ORDER = ['radio_plan', 'identity', 'roster', 'contact', 'address', 'skills', 'background', 'restricted', 'issued_items', 'training', 'team_fields', 'key'];

export interface TargetGroup { group: string; label: string; targets: TeamImportTarget[] }

/** The targets a column can take, grouped by field group, with the key under "Matching". "Don't import"
 * is not in a group: the select offers it on its own. */
export function groupTargets(targets: readonly TeamImportTarget[]): TargetGroup[] {
  const groups = new Map<string, TargetGroup>();
  for (const target of targets) {
    if (target.key === NOT_IMPORTED) continue;
    const group = target.group ?? (target.key === KEY_TARGET ? 'key' : 'other');
    const found = groups.get(group) ?? { group, label: GROUP_LABELS[group] ?? choiceLabel(group), targets: [] };
    found.targets.push(target);
    groups.set(group, found);
  }
  const rank = (group: string) => (GROUP_ORDER.includes(group) ? GROUP_ORDER.indexOf(group) : GROUP_ORDER.length);
  return [...groups.values()].sort((a, b) => rank(a.group) - rank(b.group));
}

/** The mapping a page starts from: the saved one, or the server's suggestion for a file never mapped. */
export function startingMapping(detail: Pick<TeamImportDetail, 'mapping' | 'suggested_mapping'>): TeamImportMapping {
  return detail.mapping ?? detail.suggested_mapping;
}

/** header -> target, leaving out columns that are not imported. */
export function importedColumns(columns: Record<string, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(columns).filter(([, target]) => target && target !== NOT_IMPORTED));
}

/** Targets another column already holds. A target takes one column, so the select disables these. */
export function usedTargets(columns: Record<string, string>, exceptHeader: string): Set<string> {
  return new Set(Object.entries(columns).filter(([header, target]) => header !== exceptHeader && target !== NOT_IMPORTED).map(([, target]) => target));
}

/** Set what one column holds. "Don't import" (or an empty choice) removes it. */
export function setColumnTarget(columns: Record<string, string>, header: string, target: string): Record<string, string> {
  const next = { ...columns };
  if (!target || target === NOT_IMPORTED) delete next[header];
  else next[header] = target;
  return next;
}

export function keyColumnOf(columns: Record<string, string>): string | null {
  return headerFor(columns, KEY_TARGET) ?? null;
}

/** Make one column the key (null for none). A column that was the key stops importing. */
export function setKeyColumn(columns: Record<string, string>, header: string | null): Record<string, string> {
  const next = { ...columns };
  const old = keyColumnOf(next);
  if (old !== null) delete next[old];
  if (header !== null) next[header] = KEY_TARGET;
  return next;
}

/** Up to three sample values of one column, skipping blanks. */
export function columnSamples(headers: readonly string[], rows: readonly { cells: string[] }[], header: string, limit = 3): string[] {
  const index = headers.indexOf(header);
  if (index < 0) return [];
  return rows.map((row) => (row.cells[index] ?? '').trim()).filter(Boolean).slice(0, limit);
}

export const DATE_FORMATS: { value: TeamImportMapping['date_format']; label: string }[] = [
  { value: 'YYYY-MM-DD', label: 'YYYY-MM-DD' },
  { value: 'M/D/YYYY', label: 'M/D/YYYY' },
  { value: 'D/M/YYYY', label: 'D/M/YYYY' },
];

export const UPDATE_POLICIES: { value: TeamImportMapping['update_policy']; label: string; caption: string }[] = [
  { value: 'fill_blanks', label: 'Fill in blanks only', caption: 'Never change a value already on a record.' },
  { value: 'update', label: 'Update', caption: 'Replace values that differ.' },
];

/** The body to save for the columns step. Value maps are kept only for columns still mapped to a target
 * that takes one (the server refuses the rest), and entries are sent as the source text. */
export function mappingBody(
  state: { columns: Record<string, string>; dateFormat: TeamImportMapping['date_format']; updatePolicy: TeamImportMapping['update_policy'];
    valueMaps: TeamImportMapping['value_maps'] },
  targets: readonly TeamImportTarget[],
): Pick<TeamImportMapping, 'columns' | 'key_column' | 'date_format' | 'update_policy' | 'value_maps'> {
  const columns = importedColumns(state.columns);
  const mapped = new Set(Object.values(columns));
  const takesMaps = new Set(targets.filter((target) => ['stage', 'yesno', 'choice', 'participation', 'unit'].includes(target.kind)).map((target) => target.key));
  const valueMaps: TeamImportMapping['value_maps'] = {};
  for (const [target, values] of Object.entries(state.valueMaps)) {
    if (mapped.has(target) && takesMaps.has(target) && Object.keys(values).length) valueMaps[target] = values;
  }
  return { columns, key_column: keyColumnOf(columns), date_format: state.dateFormat, update_policy: state.updatePolicy, value_maps: valueMaps };
}

/** A source value as the server keys it (backend teams/imports/targets.py::value_key): trimmed, inner
 * spaces collapsed, case-insensitive. Used only to tell whether two value maps say the same thing. */
export function valueKey(text: string): string {
  return text.split(/\s+/).filter(Boolean).join(' ').toLowerCase();
}

const stableJson = (value: unknown): string => JSON.stringify(value, (_key, entry) => (
  entry && typeof entry === 'object' && !Array.isArray(entry)
    ? Object.fromEntries(Object.entries(entry as Record<string, unknown>).sort(([a], [b]) => a.localeCompare(b))) : entry));

/** Do two mappings say the same thing? An unchanged mapping is not saved again, because a save clears
 * the importer's row decisions. Value map keys compare as the server keys them. */
export function sameMapping(a: TeamImportMapping | null, b: TeamImportMapping | null): boolean {
  if (a === null || b === null) return a === b;
  const normal = (mapping: TeamImportMapping) => ({
    columns: importedColumns(mapping.columns), date_format: mapping.date_format, update_policy: mapping.update_policy,
    value_maps: Object.fromEntries(Object.entries(mapping.value_maps).map(([target, values]) => [
      target, Object.fromEntries(Object.entries(values).map(([source, meaning]) => [valueKey(source), meaning])),
    ]).filter(([, values]) => Object.keys(values as object).length)),
  });
  return stableJson(normal(a)) === stableJson(normal(b));
}

// ========== VALUES STEP ==========
/** The meanings chosen so far: {target: {source value: meaning}}. A value with no entry is unmapped. */
export type MeaningChoices = Record<string, Record<string, TeamImportMeaning>>;

/** A value's starting meaning: the one saved, else the server's suggestion, else none. A saved null
 * (blank) is not a choice the screens offer, so it starts as none. */
export function valueNeedDefault(entry: Pick<TeamImportValueNeed['values'][number], 'mapped' | 'maps_to' | 'suggestion'>): TeamImportMeaning | undefined {
  if (entry.mapped && entry.maps_to !== null && entry.maps_to !== undefined) return entry.maps_to;
  return entry.suggestion ?? undefined;
}

/** Every listed value's starting meaning, for the values step. */
export function initialMeaningChoices(needs: readonly TeamImportValueNeed[]): MeaningChoices {
  const choices: MeaningChoices = {};
  for (const need of needs) {
    for (const entry of need.values) {
      const meaning = valueNeedDefault(entry);
      if (meaning !== undefined) (choices[need.target] ??= {})[entry.value] = meaning;
    }
  }
  return choices;
}

/** Rows whose value has no meaning chosen. Those rows become errors; nothing else is blocked. */
export function unmappedValueRows(needs: readonly TeamImportValueNeed[], choices: MeaningChoices): number {
  let rows = 0;
  for (const need of needs) {
    for (const entry of need.values) {
      if (choices[need.target]?.[entry.value] === undefined) rows += entry.rows;
    }
  }
  return rows;
}

/** Set or clear one value's meaning without changing the input. */
export function setMeaning(choices: MeaningChoices, target: string, value: string, meaning: TeamImportMeaning | undefined): MeaningChoices {
  const forTarget = { ...(choices[target] ?? {}) };
  if (meaning === undefined) delete forTarget[value]; else forTarget[value] = meaning;
  return { ...choices, [target]: forTarget };
}

/** A stage meaning from the three selects. A disposition goes with Historical only, and participation
 * with the stages that take part (the server refuses a disposition on any other stage). */
export function stageMeaning(stage: string, disposition: string, participation: readonly string[]): Record<string, unknown> | undefined {
  if (!stage) return undefined;
  const meaning: Record<string, unknown> = { stage };
  if (stage === 'historical' && disposition) meaning.historical_disposition = disposition;
  if (stage !== 'historical' && participation.length) meaning.participation = [...participation];
  return meaning;
}

/** The three selects' values for a saved stage meaning. */
export function stageParts(meaning: TeamImportMeaning | undefined): { stage: string; disposition: string; participation: string[] } {
  const value = meaning && typeof meaning === 'object' && !Array.isArray(meaning) ? meaning as Record<string, unknown> : {};
  return {
    stage: typeof value.stage === 'string' ? value.stage : '',
    disposition: typeof value.historical_disposition === 'string' ? value.historical_disposition : '',
    participation: Array.isArray(value.participation) ? value.participation.filter((entry): entry is string => typeof entry === 'string') : [],
  };
}

/** A select's text for a single-choice meaning (yes or no, a choice, a unit), '' for none. */
export function encodeMeaning(meaning: TeamImportMeaning | undefined): string {
  if (typeof meaning === 'boolean') return meaning ? 'yes' : 'no';
  if (typeof meaning === 'string' || typeof meaning === 'number') return String(meaning);
  return '';
}

/** The meaning a select's text stands for, by the target's kind. */
export function decodeMeaning(kind: string, text: string): TeamImportMeaning | undefined {
  if (!text) return undefined;
  if (kind === 'yesno') return text === 'yes';
  if (kind === 'unit') return Number(text);
  return text;
}

/** The meanings to save, grouped by target: only values with a choice, in the source's own text. */
export function meaningValueMaps(choices: MeaningChoices): TeamImportMapping['value_maps'] {
  return Object.fromEntries(Object.entries(choices).filter(([, values]) => Object.keys(values).length));
}

/** Active units by their path, "Town A / Station 1", for the unit select. */
export function unitChoices(units: readonly TeamUnitResponse[]): { value: number; label: string }[] {
  const byId = new Map(units.map((unit) => [unit.id, unit]));
  const path = (unit: TeamUnitResponse): string => {
    const parent = unit.parent_id != null ? byId.get(unit.parent_id) : undefined;
    return parent ? `${path(parent)} / ${unit.name}` : unit.name;
  };
  return units.filter((unit) => !unit.archived_at).map((unit) => ({ value: unit.id, label: path(unit) }))
    .sort((a, b) => a.label.localeCompare(b.label));
}


export const IMPORT_KINDS = [
  { value: 'members', label: 'Members', record: 'member' },
  { value: 'equipment', label: 'Equipment', record: 'item' },
  { value: 'stations', label: 'Stations', record: 'station' },
  { value: 'capabilities', label: 'What works on each station', record: 'station capability' },
  { value: 'assets', label: 'Team equipment and kits', record: 'item' },
  { value: 'sweeps', label: 'Antenna sweeps', record: 'sweep' },
  { value: 'radio_plans', label: 'Radio plans', record: 'line' },
  { value: 'past_activities', label: 'Past activities', record: 'activity' },
] as const;

export function importKindLabel(kind: string): string {
  return IMPORT_KINDS.find((entry) => entry.value === kind)?.label ?? kind;
}

export function dependencyMessage(issue: { key: string; kind: string }): string {
  switch (issue.kind) {
    case 'member': return `Member key ${issue.key} was not found. Import the members file first.`;
    case 'station': return `Station key ${issue.key} was not found. Import the stations file first.`;
    case 'item': return `Item key ${issue.key} was not found. Import the equipment file first.`;
    case 'item_other': return `Item key ${issue.key} is not in this member's equipment. Import the equipment file first.`;
    default: return '';
  }
}

export function importRowName(kind: string, row: Pick<TeamImportRow, 'cells' | 'items' | 'applied'>, headers: readonly string[], columns: Record<string, string>): string {
  if (kind === 'members') return rowDisplayName(row, headers, columns);
  if (kind === 'past_activities') {
    // The activity and who was there, so a match by callsign can be checked without opening the row.
    // The activity's name may be on another row of the file, and a person who wasn't found has only what was typed.
    const cell = (field: string) => row.cells?.[headers.indexOf(headerFor(columns, field) ?? '')]?.trim() ?? '';
    const read = (field: string) => {
      const value = row.items?.find((entry) => entry.field === field)?.new ?? row.applied?.[field]?.[1];
      return typeof value === 'string' ? value : '';
    };
    return [cell('name') || read('name'), read('person') || cell('callsign') || cell('member_key')].filter(Boolean).join(' · ');
  }
  const fieldNames = kind === 'equipment' ? ['make_model'] : kind === 'sweeps' ? ['system', 'tested_on']
    : kind === 'capabilities' ? ['band', 'mode'] : kind === 'radio_plans' ? ['plan', 'role', 'frequency', 'network', 'detail'] : ['name'];
  return fieldNames.map((field) => {
    const index = headers.indexOf(headerFor(columns, field) ?? '');
    const cell = index < 0 ? '' : row.cells?.[index] ?? '';
    const item = row.items?.find((entry) => entry.field === field)?.new;
    return cell.trim() || (typeof item === 'string' ? item : '');
  }).filter(Boolean).join(' · ');
}


export function importPreviewValue(field: string, value: unknown, targets: readonly TeamImportTarget[], fileValue?: string): unknown {
  if (field === 'combination' && value && typeof value === 'object' && !Array.isArray(value)) {
    return Object.entries(value).map(([name, entry]) => {
      const choices = targets.find((target) => target.key === name)?.choices ?? [];
      return choices.find((choice) => choice.value === entry)?.label ?? entry;
    }).filter(Boolean).join(' · ');
  }
  if (field === 'item_ids' && Array.isArray(value)) {
    return fileValue || `${value.length} ${value.length === 1 ? 'item' : 'items'}`;
  }
  const choices = targets.find((target) => target.key === field)?.choices ?? [];
  return typeof value === 'string' ? choices.find((choice) => choice.value === value)?.label ?? value : value;
}
