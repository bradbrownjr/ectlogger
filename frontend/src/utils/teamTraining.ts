import type {
  TeamMemberResponse, TeamTrainingCategory, TeamTrainingCourse, TeamTrainingLevelOutcome, TeamTrainingLevelProgress,
  TeamTrainingLevelRecord,
  TeamTrainingNeeded, TeamTrainingProgram, TeamTrainingRecord, TeamTrainingRequirement, TeamTrainingStart,
} from '../services/api';
import { fileProblem } from './teamLibrary';

// ========== TRAINING ==========
// Pure helpers for Manage > Training and a member's Training section (backend app/teams/training.py
// and training_catalog.py hold the rules; these only word and sort what the API sent).

/** A course's short name: its code (IS-100) when it has one, else its title. */
export const courseName = (course?: Pick<TeamTrainingCourse, 'code' | 'title'> | null) =>
  course ? course.code || course.title : 'Removed course';

// ---------- Courses and tasks ----------
/** Whether an item is a task (signed off by staff) rather than a course. */
export const isTask = (course?: Pick<TeamTrainingCourse, 'kind'> | null) => course?.kind === 'task';

/** A task's category, as the Task Book heads its groups. */
export const CATEGORY_LABELS: Record<TeamTrainingCategory, string> = {
  participation: 'Participation',
  proficiency: 'Proficiency and skill',
  leadership: 'Leadership',
};
export const categoryLabel = (category?: TeamTrainingCategory | null) => (category ? CATEGORY_LABELS[category] : '');

// ---------- Per-level progress ----------
/** "Basic: 2 of 3 required" when the team ticked Required on any row at the level, otherwise
 * "Intermediate: 1 of 7 done". A list with no levels drops the name. Rows are courses and tasks. */
export function levelProgressText(level: TeamTrainingLevelProgress): string {
  const counted = level.required_total > 0
    ? `${level.required_done} of ${level.required_total} required`
    : `${level.listed_done} of ${level.listed_total} done`;
  return level.level ? `${level.level}: ${counted}` : counted;
}

// ---------- One record's line ----------
type RecordFields = Pick<TeamTrainingRecord, 'completed_on' | 'expires_on' | 'expired' | 'status' | 'checked_by' | 'checked_at'>;

/** "IS-100 · Mar 4, 2026 · Checked by W1PINE, Mar 5, 2026", or for a course that renews
 * "SKYWARN Basic · expires Apr 2, 2027". An unknown date says so; a reported record leaves the check
 * off (the page shows a Reported chip). A task says "Signed off" instead of "Checked". */
export function recordLine(record: RecordFields,
  course: Pick<TeamTrainingCourse, 'code' | 'title' | 'kind'> | null | undefined, formatDate: (value: string) => string): string {
  return `${courseName(course)} · ${recordDetail(record, formatDate, course?.kind)}`;
}

/** Who checked a record, and when: "Checked by W1PINE, Mar 5, 2026", or "Signed off by ..." for a
 * task. Either part is left out when the API has none (an account since deleted). Empty while reported. */
export function checkedText(record: Pick<TeamTrainingRecord, 'status' | 'checked_by' | 'checked_at'>,
  formatDate: (value: string) => string, kind?: TeamTrainingCourse['kind']): string {
  if (record.status !== 'checked') return '';
  const verb = kind === 'task' ? 'Signed off' : 'Checked';
  const who = record.checked_by ? ` by ${record.checked_by}` : '';
  const when = record.checked_at ? formatDate(record.checked_at) : '';
  return `${verb}${who}${when ? `${who ? ',' : ''} ${when}` : ''}`;
}

/** The line after the course name (the page links the name to the course page). */
export function recordDetail(record: RecordFields, formatDate: (value: string) => string,
  kind?: TeamTrainingCourse['kind']): string {
  const parts = [];
  if (record.expires_on) parts.push(`${record.expired ? 'expired' : 'expires'} ${formatDate(record.expires_on)}`);
  else parts.push(record.completed_on ? formatDate(record.completed_on) : 'date unknown');
  const checked = checkedText(record, formatDate, kind);
  if (checked) parts.push(checked);
  return parts.join(' · ');
}

/** The key a record, a list row or a course is matched on: "key:is-100" or "own:12". */
export const courseRef = (item: { course_key?: string | null; course_id?: number | null; key?: string | null; id?: number | null }) =>
  (item.course_key ?? item.key) ? `key:${item.course_key ?? item.key}` : `own:${item.course_id ?? item.id}`;

// ---------- The list, by level ----------
export interface TrainingLevelGroup { level: string | null; rows: TeamTrainingRequirement[] }

/** The team's list in its own order (the API sorts it by level, then position), one group per level. */
export function groupByLevel(rows: readonly TeamTrainingRequirement[]): TrainingLevelGroup[] {
  const groups: TrainingLevelGroup[] = [];
  for (const row of rows) {
    const last = groups[groups.length - 1];
    if (last && last.level === (row.level ?? null)) last.rows.push(row);
    else groups.push({ level: row.level ?? null, rows: [row] });
  }
  return groups;
}

/** The source's own word for a row: the Task Book's R, E and O. */
export const DESIGNATION_LABELS = { R: 'Required', E: 'Encouraged', O: 'Optional' } as const;

/** The chip naming what the source document says about a course. Only the
 * ARES Task Book marks courses Required, Encouraged or Optional; the CERT and
 * NIMS starting points are our own grouping, so they get no chip. Prefixed
 * with "Task Book" so it never reads as the team's own Required box. */
export function sourceChipLabel(start: string | null | undefined, designation: string | null | undefined): string | null {
  if (start !== 'ares_task_book' || !designation) return null;
  const label = DESIGNATION_LABELS[designation as keyof typeof DESIGNATION_LABELS];
  return label ? `Task Book: ${label}` : null;
}

/** A row's own item, then the items it accepts in its place. */
export const rowRefs = (row: Pick<TeamTrainingRequirement, 'course_key' | 'course_id' | 'accepts'>) =>
  [courseRef(row), ...(row.accepts ?? []).map(courseRef)];

/** Whether a member's records meet a row: a current, unexpired record of its item or of any item it accepts. */
export function rowMet(row: Pick<TeamTrainingRequirement, 'course_key' | 'course_id' | 'accepts'>,
  records: readonly TeamTrainingRecord[]): boolean {
  const held = new Set(records.filter((r) => r.current && !r.expired).map(courseRef));
  return rowRefs(row).some((ref) => held.has(ref));
}

/** Required course rows at a level with no current record (its own or an accepted item's): shown on
 * the member's page as "Not recorded". Tasks are left out: the page lists them under their level. */
export function notRecorded(rows: readonly TeamTrainingRequirement[], records: readonly TeamTrainingRecord[]): TeamTrainingRequirement[] {
  const seen = new Set<string>();
  return rows.filter((row) => {
    const ref = courseRef(row);
    if (!row.required || isTask(row.course) || seen.has(ref) || rowMet(row, records)) return false;
    seen.add(ref);
    return true;
  });
}

/** "Also accepted: EC-001, County EmComm" for a row that accepts other items, else ''. */
export function acceptedText(accepts: readonly TeamTrainingNeeded[] | undefined): string {
  if (!accepts?.length) return '';
  return `Also accepted: ${accepts.map((item) => courseName(item.course)).join(', ')}`;
}

/** The new order of every row after moving one up (-1) or down (+1) within its level, or null when
 * it is already first or last there (levels keep their own order on the server). */
export function moveWithinLevel(rows: readonly TeamTrainingRequirement[], rowId: number, step: -1 | 1): number[] | null {
  const index = rows.findIndex((row) => row.id === rowId);
  const other = index + step;
  if (index < 0 || other < 0 || other >= rows.length || (rows[other].level ?? null) !== (rows[index].level ?? null)) return null;
  const ids = rows.map((row) => row.id);
  [ids[index], ids[other]] = [ids[other], ids[index]];
  return ids;
}

// ---------- Task Book level records ----------
/** The Task Book's levels, in order (backend training_catalog.TASK_BOOK_LEVELS). */
export const TASK_BOOK_LEVELS = ['Basic', 'Intermediate', 'Advanced'] as const;

/** The completion record's two outcomes, in the Task Book's words (pp. 8, 12, 14). */
export const LEVEL_OUTCOME_LABELS: Record<TeamTrainingLevelOutcome, string> = {
  recommended: 'Recommended as certified for this level',
  needs_training: 'Needs additional training',
};

/** "5 of 7 required done" for the sign-off dialog, from the level's progress; '' when the level
 * has nothing ticked Required. */
export function requiredDoneText(progress: TeamTrainingLevelProgress | undefined): string {
  if (!progress || progress.required_total === 0) return '';
  return `${progress.required_done} of ${progress.required_total} required done`;
}

// ---------- The Add course picker ----------
export const PICKER_FILTERS = [
  { id: 'all', label: 'All' },
  { id: 'ares', label: 'ARES' },
  { id: 'cert', label: 'CERT' },
  { id: 'nims', label: 'NIMS and ICS' },
  { id: 'skywarn', label: 'SKYWARN' },
  { id: 'comms_unit', label: 'Comms unit' },
  { id: 'tasks', label: 'Tasks' },
  { id: 'own', label: 'Our own' },
] as const;
export type PickerFilter = typeof PICKER_FILTERS[number]['id'];

const START_FILTERS: Record<TeamTrainingStart, PickerFilter> = { ares_task_book: 'ares', cert: 'cert', nims: 'nims', blank: 'all' };

/** The chip the picker opens on: the program of the team's starting point. */
export const pickerFilterFor = (start?: TeamTrainingStart | null): PickerFilter => (start ? START_FILTERS[start] : 'all');

/** Whether an item shows under a chip. The program chips show courses; Tasks shows every task;
 * Our own shows the team's own items of either kind (they carry an id and no programs). */
export function matchesPickerFilter(course: Pick<TeamTrainingCourse, 'id' | 'programs' | 'kind'>, filter: PickerFilter): boolean {
  if (filter === 'all') return true;
  if (filter === 'own') return course.id != null;
  if (filter === 'tasks') return isTask(course);
  return !isTask(course) && course.programs.includes(filter as TeamTrainingProgram);
}

/** Search text: code, title, issuer, description and a task's category. */
export function matchesCourseSearch(course: TeamTrainingCourse, query: string): boolean {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return true;
  return [course.code, course.title, course.issuer, course.description, categoryLabel(course.category)]
    .some((text) => text?.toLocaleLowerCase().includes(needle));
}

/** Retired courses last; otherwise the order they came in (the catalog's own order). */
export function sortPickerCourses<T extends Pick<TeamTrainingCourse, 'retired'>>(courses: readonly T[]): T[] {
  return [...courses].sort((a, b) => Number(a.retired) - Number(b.retired));
}

// ---------- Roster ----------
/** The chips on a staff roster row: "Missing 2" and "Due soon". None for a team that never chose. */
export function rosterTrainingChips(member: Pick<TeamMemberResponse, 'training_missing' | 'training_due_soon'>): string[] {
  return [member.training_missing ? `Missing ${member.training_missing}` : '', member.training_due_soon ? 'Due soon' : '']
    .filter(Boolean);
}

/** The member's Task Book level for the roster chip ("Basic"), or '' when none is signed. */
export const rosterTrainingLevel = (member: Pick<TeamMemberResponse, 'training_level'>) => member.training_level ?? '';

/** The "Training needed" roster filter. */
export const needsTraining = (member: Pick<TeamMemberResponse, 'training_missing' | 'training_due_soon'>) =>
  Boolean(member.training_missing || member.training_due_soon);

/** Whether the roster carries training counts (staff, on a team that chose its training). */
export const rosterHasTraining = (members: readonly Pick<TeamMemberResponse, 'training_missing'>[]) =>
  members.some((member) => member.training_missing !== undefined);

// ---------- Folding levels ----------
// Each level on Manage > Training and on a member's Training section is a folding section, so a
// Task Book list with its tasks doesn't run to dozens of rows (DESIGN.md "Folding Form Sections").
// Which levels start open is decided here, once the data loads; after that the page keeps the
// user's choice and never folds a section shut by itself.

/** The folded header's summary on Manage > Training: "20 items, 2 required". */
export function levelSummaryText(rows: readonly Pick<TeamTrainingRequirement, 'required'>[]): string {
  const required = rows.filter((row) => row.required).length;
  const items = `${rows.length} ${rows.length === 1 ? 'item' : 'items'}`;
  return required ? `${items}, ${required} required` : items;
}

/** The folded header's summary on a member's record: "6 of 6 required", or "4 of 20 done". */
export const levelProgressSummary = (progress: TeamTrainingLevelProgress | undefined) =>
  (progress ? levelProgressText({ ...progress, level: null }) : '');

/** Manage > Training: the first level starts open. A list with no levels isn't folded. */
export function manageOpenLevels(levels: readonly (string | null)[]): Set<string> {
  const first = levels.find((level): level is string => level != null);
  return new Set(first ? [first] : []);
}

/** A member's record: only the level they are working on starts open.
 * - On a Task Book list, the first level without a "recommended" sign-off (none once all are signed).
 * - On another list with levels, the first level with a required item not done, else the first level.
 * A list with no levels isn't folded. */
export function memberOpenLevels(levels: readonly (string | null)[], options: {
  taskBook: boolean;
  progress: readonly TeamTrainingLevelProgress[];
  signed: readonly Pick<TeamTrainingLevelRecord, 'level' | 'outcome'>[];
}): Set<string> {
  const named = levels.filter((level): level is string => level != null);
  if (options.taskBook) {
    const working = named.find((level) => !options.signed.some((record) => record.level === level && record.outcome === 'recommended'));
    return new Set(working ? [working] : []);
  }
  const short = named.find((level) => {
    const progress = options.progress.find((item) => item.level === level);
    return progress != null && progress.required_done < progress.required_total;
  });
  const open = short ?? named[0];
  return new Set(open ? [open] : []);
}

// ========== CERTIFICATES ==========
// Mirrors backend/app/teams/library.py CERTIFICATE_TYPES: a PDF, or a photo of a paper certificate.
// The server decides; this only spares an upload that is certain to be refused.
export const CERTIFICATE_EXTENSIONS = ['pdf', 'jpg', 'jpeg', 'png'] as const;
export const CERTIFICATE_ACCEPT = CERTIFICATE_EXTENSIONS.map((ext) => `.${ext}`).join(',');
export const CERTIFICATE_REFUSED = 'Upload a PDF, JPG or PNG file.';
export const CERTIFICATE_HINT = 'PDF, JPG or PNG, up to 20 MB.';

/** Why this certificate file would be refused, or null when it may be sent. */
export function certificateProblem(file: File | null): string | null {
  return file ? fileProblem(file.name, file.size, CERTIFICATE_EXTENSIONS, CERTIFICATE_REFUSED) : null;
}
