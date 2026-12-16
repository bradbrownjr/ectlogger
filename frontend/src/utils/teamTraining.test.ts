import { describe, expect, it } from 'vitest';
import type { TeamTrainingCourse, TeamTrainingRecord, TeamTrainingRequirement } from '../services/api';
import {
  acceptedText, categoryLabel, checkedText, courseName, groupByLevel, isTask, levelProgressText, matchesCourseSearch,
  matchesPickerFilter, moveWithinLevel, needsTraining, notRecorded, pickerFilterFor, recordLine, requiredDoneText,
  rosterHasTraining, rosterTrainingChips, rosterTrainingLevel, rowMet, sortPickerCourses, sourceChipLabel,
  levelProgressSummary, levelSummaryText, manageOpenLevels, memberOpenLevels, certificateProblem, CERTIFICATE_ACCEPT,
} from './teamTraining';

const date = (value: string) => `<${value}>`;
const course = (extra: Partial<TeamTrainingCourse> = {}): TeamTrainingCourse =>
  ({ key: 'is-100', code: 'IS-100', title: 'Introduction to ICS', programs: ['nims', 'ares'], retired: false, ...extra });
const record = (extra: Partial<TeamTrainingRecord> = {}): TeamTrainingRecord => ({
  id: 1, course_key: 'is-100', completed_on: '2026-03-04', status: 'checked', expired: false, due_soon: false,
  current: true, may_change: true, version: 1, ...extra,
});
const row = (extra: Partial<TeamTrainingRequirement> = {}): TeamTrainingRequirement =>
  ({ id: 1, course_key: 'is-100', level: 'Basic', level_order: 0, sort_order: 0, required: true, version: 1, ...extra });

describe('levelProgressText', () => {
  it('counts required rows when the level has any', () => {
    expect(levelProgressText({ level: 'Basic', level_order: 0, required_total: 3, required_done: 2, listed_total: 6, listed_done: 4 }))
      .toBe('Basic: 2 of 3 required');
  });
  it('counts every row when nothing at the level is required', () => {
    expect(levelProgressText({ level: 'Intermediate', level_order: 1, required_total: 0, required_done: 0, listed_total: 20, listed_done: 1 }))
      .toBe('Intermediate: 1 of 20 done');
  });
  it('drops the name on a list with no levels', () => {
    expect(levelProgressText({ level: null, level_order: 0, required_total: 4, required_done: 4, listed_total: 4, listed_done: 4 }))
      .toBe('4 of 4 required');
  });
});

describe('recordLine', () => {
  it('names the course, the date and a check', () => {
    expect(recordLine(record(), course(), date)).toBe('IS-100 · <2026-03-04> · Checked');
    expect(recordLine(record({ checked_by: 'W1PINE', checked_at: '2026-03-05T12:00:00Z' }), course(), date))
      .toBe('IS-100 · <2026-03-04> · Checked by W1PINE, <2026-03-05T12:00:00Z>');
  });
  it('says Signed off for a task', () => {
    const task = course({ key: 'task-net-control', code: null, title: 'Serve as Net Control', kind: 'task' });
    expect(recordLine(record({ checked_by: 'W1PINE', checked_at: '2026-03-05' }), task, date))
      .toBe('Serve as Net Control · <2026-03-04> · Signed off by W1PINE, <2026-03-05>');
    expect(checkedText({ status: 'checked', checked_at: '2026-03-05' }, date, 'task')).toBe('Signed off <2026-03-05>');
    expect(checkedText({ status: 'reported', checked_by: 'W1PINE' }, date, 'task')).toBe('');
  });
  it('shows the expiry for a course that renews, and leaves Checked off a reported record', () => {
    const sky = course({ key: 'skywarn-basic', code: null, title: 'SKYWARN spotter' });
    expect(recordLine(record({ status: 'reported', expires_on: '2027-04-02' }), sky, date)).toBe('SKYWARN spotter · expires <2027-04-02>');
    expect(recordLine(record({ expires_on: '2025-01-02', expired: true }), sky, date)).toBe('SKYWARN spotter · expired <2025-01-02> · Checked');
  });
  it('says when the date is unknown', () => {
    expect(recordLine(record({ completed_on: null, status: 'reported' }), course(), date)).toBe('IS-100 · date unknown');
    expect(courseName(null)).toBe('Removed course');
  });
});

describe('picker filters', () => {
  it('opens on the starting point’s program', () => {
    expect(pickerFilterFor('ares_task_book')).toBe('ares');
    expect(pickerFilterFor('cert')).toBe('cert');
    expect(pickerFilterFor('nims')).toBe('nims');
    expect(pickerFilterFor('blank')).toBe('all');
    expect(pickerFilterFor(null)).toBe('all');
  });
  it('shows tasks under Tasks only, and own items of either kind under Our own', () => {
    const task = course({ key: 'task-net-control', kind: 'task', programs: ['ares'] });
    expect(matchesPickerFilter(task, 'tasks')).toBe(true);
    expect(matchesPickerFilter(task, 'ares')).toBe(false);
    expect(matchesPickerFilter(course(), 'tasks')).toBe(false);
    expect(matchesPickerFilter(course({ key: null, id: 5, programs: [], kind: 'task' }), 'own')).toBe(true);
    expect(matchesCourseSearch(course({ kind: 'task', category: 'leadership' }), 'leader')).toBe(true);
    expect(isTask(task) && !isTask(course())).toBe(true);
    expect(categoryLabel('proficiency')).toBe('Proficiency and skill');
    expect(categoryLabel(null)).toBe('');
  });
  it('matches by program, and Our own by id', () => {
    expect(matchesPickerFilter(course(), 'all')).toBe(true);
    expect(matchesPickerFilter(course(), 'nims')).toBe(true);
    expect(matchesPickerFilter(course(), 'skywarn')).toBe(false);
    expect(matchesPickerFilter(course(), 'own')).toBe(false);
    expect(matchesPickerFilter(course({ key: null, id: 4, programs: [] }), 'own')).toBe(true);
    expect(matchesPickerFilter(course({ key: null, id: 4, programs: [] }), 'ares')).toBe(false);
  });
  it('searches code, title, issuer and description', () => {
    expect(matchesCourseSearch(course({ issuer: 'FEMA' }), 'fema')).toBe(true);
    expect(matchesCourseSearch(course(), 'is-1')).toBe(true);
    expect(matchesCourseSearch(course(), 'skywarn')).toBe(false);
    expect(matchesCourseSearch(course(), '  ')).toBe(true);
  });
  it('sorts retired courses last', () => {
    const list = [course({ key: 'a', retired: true }), course({ key: 'b' }), course({ key: 'c', retired: true }), course({ key: 'd' })];
    expect(sortPickerCourses(list).map((c) => c.key)).toEqual(['b', 'd', 'a', 'c']);
  });
});

describe('list and member helpers', () => {
  it('groups the list by level in its own order', () => {
    const groups = groupByLevel([row({ id: 1 }), row({ id: 2 }), row({ id: 3, level: 'Advanced', level_order: 1 })]);
    expect(groups.map((g) => [g.level, g.rows.map((r) => r.id)])).toEqual([['Basic', [1, 2]], ['Advanced', [3]]]);
  });
  it('lists required courses with no current record once', () => {
    const rows = [row({ id: 1 }), row({ id: 2, course_key: 'is-700' }), row({ id: 3, course_key: 'is-200', required: false }),
      row({ id: 4, course_key: 'is-700', level: 'Advanced', level_order: 1 })];
    expect(notRecorded(rows, [record()]).map((r) => r.id)).toEqual([2]);
    expect(notRecorded(rows, [record({ expired: true })]).map((r) => r.id)).toEqual([1, 2]);
  });
  it('counts an accepted item for a row, and leaves tasks to their level', () => {
    const emcomm = row({ id: 5, course_key: 'arrl-basic-emcomm', accepts: [{ course_key: 'arrl-ec-001' }] });
    const task = row({ id: 6, course_key: 'task-join-ares-group', course: course({ kind: 'task' }) });
    expect(rowMet(emcomm, [record({ course_key: 'arrl-ec-001' })])).toBe(true);
    expect(rowMet(emcomm, [record({ course_key: 'arrl-ec-001', expired: true })])).toBe(false);
    expect(notRecorded([emcomm, task], [record({ course_key: 'arrl-ec-001' })])).toEqual([]);
    expect(notRecorded([emcomm, task], []).map((r) => r.id)).toEqual([5]);
    expect(acceptedText([{ course_key: 'arrl-ec-001', course: course({ code: 'EC-001' }) }, { course_id: 3, course: course({ code: null, title: 'County EmComm' }) }]))
      .toBe('Also accepted: EC-001, County EmComm');
    expect(acceptedText([])).toBe('');
  });
  it('moves a row within its level only', () => {
    const rows = [row({ id: 1 }), row({ id: 2 }), row({ id: 3, level: 'Advanced', level_order: 1 })];
    expect(moveWithinLevel(rows, 2, -1)).toEqual([2, 1, 3]);
    expect(moveWithinLevel(rows, 1, -1)).toBeNull();
    expect(moveWithinLevel(rows, 2, 1)).toBeNull();
    expect(moveWithinLevel(rows, 3, -1)).toBeNull();
  });
  it('words the level sign-off counts and the roster level', () => {
    expect(requiredDoneText({ level: 'Basic', level_order: 0, required_total: 6, required_done: 4, listed_total: 9, listed_done: 5 }))
      .toBe('4 of 6 required done');
    expect(requiredDoneText({ level: 'Basic', level_order: 0, required_total: 0, required_done: 0, listed_total: 9, listed_done: 5 })).toBe('');
    expect(requiredDoneText(undefined)).toBe('');
    expect(rosterTrainingLevel({ training_level: 'Intermediate' })).toBe('Intermediate');
    expect(rosterTrainingLevel({})).toBe('');
  });
  it('words the roster chips and filter', () => {
    expect(rosterTrainingChips({ training_missing: 2, training_due_soon: 1 })).toEqual(['Missing 2', 'Due soon']);
    expect(rosterTrainingChips({ training_missing: 0, training_due_soon: 0 })).toEqual([]);
    expect(rosterTrainingChips({})).toEqual([]);
    expect(needsTraining({ training_missing: 0, training_due_soon: 1 })).toBe(true);
    expect(needsTraining({ training_missing: null })).toBe(false);
    expect(rosterHasTraining([{}, { training_missing: null }])).toBe(true);
    expect(rosterHasTraining([{}])).toBe(false);
  });
});

describe('sourceChipLabel', () => {
  it('names the Task Book designation only for an ARES Task Book list', () => {
    expect(sourceChipLabel('ares_task_book', 'R')).toBe('Task Book: Required');
    expect(sourceChipLabel('ares_task_book', 'E')).toBe('Task Book: Encouraged');
    expect(sourceChipLabel('ares_task_book', null)).toBeNull();
    expect(sourceChipLabel('cert', 'R')).toBeNull();
    expect(sourceChipLabel('nims', 'R')).toBeNull();
  });
});

describe('folding levels', () => {
  const progress = (level: string, done: number, total: number) =>
    ({ level, level_order: 0, required_total: total, required_done: done, listed_total: 20, listed_done: done });
  const levels = ['Basic', 'Intermediate', 'Advanced'];
  it('summarises a level for the folded header', () => {
    expect(levelSummaryText([{ required: true }, { required: false }, { required: true }])).toBe('3 items, 2 required');
    expect(levelSummaryText([{ required: false }])).toBe('1 item');
    expect(levelProgressSummary(progress('Basic', 6, 6))).toBe('6 of 6 required');
    expect(levelProgressSummary(progress('Intermediate', 4, 0))).toBe('4 of 20 done');
    expect(levelProgressSummary(undefined)).toBe('');
  });
  it('opens the first level on Manage > Training, and nothing on a list with no levels', () => {
    expect([...manageOpenLevels(levels)]).toEqual(['Basic']);
    expect([...manageOpenLevels([null])]).toEqual([]);
  });
  it('opens the Task Book level the member is working on', () => {
    const opts = { taskBook: true, progress: [] };
    expect([...memberOpenLevels(levels, { ...opts, signed: [] })]).toEqual(['Basic']);
    expect([...memberOpenLevels(levels, { ...opts, signed: [{ level: 'Basic', outcome: 'recommended' }] })]).toEqual(['Intermediate']);
    // "Needs additional training" is still the level being worked on.
    expect([...memberOpenLevels(levels, { ...opts, signed: [{ level: 'Basic', outcome: 'needs_training' }] })]).toEqual(['Basic']);
    const all = levels.map((level) => ({ level, outcome: 'recommended' as const }));
    expect([...memberOpenLevels(levels, { ...opts, signed: all })]).toEqual([]);
  });
  it('opens the first level with something required not done on another list, else the first', () => {
    const cert = ['Members', 'Leaders'];
    expect([...memberOpenLevels(cert, { taskBook: false, signed: [], progress: [progress('Members', 1, 1), progress('Leaders', 0, 2)] })])
      .toEqual(['Leaders']);
    expect([...memberOpenLevels(cert, { taskBook: false, signed: [], progress: [progress('Members', 1, 1), progress('Leaders', 2, 2)] })])
      .toEqual(['Members']);
    expect([...memberOpenLevels([null], { taskBook: false, signed: [], progress: [] })]).toEqual([]);
  });
});

describe('certificateProblem', () => {
  const file = (name: string, size = 10) => new File([new Uint8Array(size)], name);
  it('takes a PDF, JPG or PNG up to 20 MB, as the server does', () => {
    expect(CERTIFICATE_ACCEPT).toBe('.pdf,.jpg,.jpeg,.png');
    for (const name of ['cert.pdf', 'photo.JPG', 'photo.jpeg', 'scan.png']) expect(certificateProblem(file(name))).toBeNull();
    expect(certificateProblem(null)).toBeNull();
  });
  it('refuses other types, an empty file and one over 20 MB', () => {
    expect(certificateProblem(file('cert.docx'))).toBe('Upload a PDF, JPG or PNG file.');
    expect(certificateProblem(file('cert.txt'))).toBe('Upload a PDF, JPG or PNG file.');
    expect(certificateProblem(file('cert'))).toBe('Upload a PDF, JPG or PNG file.');
    expect(certificateProblem(file('cert.pdf', 0))).toBe('The file is empty.');
    const big = file('cert.pdf');
    Object.defineProperty(big, 'size', { value: 20 * 1024 * 1024 + 1 });
    expect(certificateProblem(big)).toBe('The file is larger than 20 MB.');
  });
});
