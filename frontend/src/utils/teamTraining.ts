import type {
  TeamMemberResponse, TeamTrainingCourse, TeamTrainingLevelProgress, TeamTrainingProgram, TeamTrainingRecord,
  TeamTrainingRequirement, TeamTrainingStart,
} from '../services/api';

// ========== TRAINING ==========
// Pure helpers for Manage > Training and a member's Training section (backend app/teams/training.py
// and training_catalog.py hold the rules; these only word and sort what the API sent).

/** A course's short name: its code (IS-100) when it has one, else its title. */
export const courseName = (course?: Pick<TeamTrainingCourse, 'code' | 'title'> | null) =>
  course ? course.code || course.title : 'Removed course';

// ---------- Per-level progress ----------
/** "Basic: 2 of 3 required" when the team ticked Required on any row at the level, otherwise
 * "Intermediate: 1 of 7 courses". A list with no levels drops the name. */
export function levelProgressText(level: TeamTrainingLevelProgress): string {
  const counted = level.required_total > 0
    ? `${level.required_done} of ${level.required_total} required`
    : `${level.listed_done} of ${level.listed_total} ${level.listed_total === 1 ? 'course' : 'courses'}`;
  return level.level ? `${level.level}: ${counted}` : counted;
}

// ---------- One record's line ----------
/** "IS-100 · Mar 4, 2026 · Checked", or for a course that renews "SKYWARN Basic · expires Apr 2, 2027".
 * An unknown date says so; a reported record leaves "Checked" off (the page shows a Reported chip). */
export function recordLine(record: Pick<TeamTrainingRecord, 'completed_on' | 'expires_on' | 'expired' | 'status'>,
  course: Pick<TeamTrainingCourse, 'code' | 'title'> | null | undefined, formatDate: (value: string) => string): string {
  return `${courseName(course)} · ${recordDetail(record, formatDate)}`;
}

/** The line after the course name (the page links the name to the course page). */
export function recordDetail(record: Pick<TeamTrainingRecord, 'completed_on' | 'expires_on' | 'expired' | 'status'>,
  formatDate: (value: string) => string): string {
  const parts = [];
  if (record.expires_on) parts.push(`${record.expired ? 'expired' : 'expires'} ${formatDate(record.expires_on)}`);
  else parts.push(record.completed_on ? formatDate(record.completed_on) : 'date unknown');
  if (record.status === 'checked') parts.push('Checked');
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

/** Required rows at a level with no current record: shown on the member's page as "Not recorded". */
export function notRecorded(rows: readonly TeamTrainingRequirement[], records: readonly TeamTrainingRecord[]): TeamTrainingRequirement[] {
  const held = new Set(records.filter((r) => r.current && !r.expired).map(courseRef));
  const seen = new Set<string>();
  return rows.filter((row) => {
    const ref = courseRef(row);
    if (!row.required || held.has(ref) || seen.has(ref)) return false;
    seen.add(ref);
    return true;
  });
}

// ---------- The Add course picker ----------
export const PICKER_FILTERS = [
  { id: 'all', label: 'All' },
  { id: 'ares', label: 'ARES' },
  { id: 'cert', label: 'CERT' },
  { id: 'nims', label: 'NIMS and ICS' },
  { id: 'skywarn', label: 'SKYWARN' },
  { id: 'comms_unit', label: 'Comms unit' },
  { id: 'own', label: 'Our courses' },
] as const;
export type PickerFilter = typeof PICKER_FILTERS[number]['id'];

const START_FILTERS: Record<TeamTrainingStart, PickerFilter> = { ares_task_book: 'ares', cert: 'cert', nims: 'nims', blank: 'all' };

/** The chip the picker opens on: the program of the team's starting point. */
export const pickerFilterFor = (start?: TeamTrainingStart | null): PickerFilter => (start ? START_FILTERS[start] : 'all');

/** Whether a course shows under a chip. Own courses carry an id and no programs. */
export function matchesPickerFilter(course: Pick<TeamTrainingCourse, 'id' | 'programs'>, filter: PickerFilter): boolean {
  if (filter === 'all') return true;
  if (filter === 'own') return course.id != null;
  return course.programs.includes(filter as TeamTrainingProgram);
}

/** Search text: code, title, issuer and description. */
export function matchesCourseSearch(course: TeamTrainingCourse, query: string): boolean {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return true;
  return [course.code, course.title, course.issuer, course.description]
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

/** The "Training needed" roster filter. */
export const needsTraining = (member: Pick<TeamMemberResponse, 'training_missing' | 'training_due_soon'>) =>
  Boolean(member.training_missing || member.training_due_soon);

/** Whether the roster carries training counts (staff, on a team that chose its training). */
export const rosterHasTraining = (members: readonly Pick<TeamMemberResponse, 'training_missing'>[]) =>
  members.some((member) => member.training_missing !== undefined);
