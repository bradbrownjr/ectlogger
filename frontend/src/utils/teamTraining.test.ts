import { describe, expect, it } from 'vitest';
import type { TeamTrainingCourse, TeamTrainingRecord, TeamTrainingRequirement } from '../services/api';
import {
  courseName, groupByLevel, levelProgressText, matchesCourseSearch, matchesPickerFilter, needsTraining, notRecorded,
  pickerFilterFor, recordLine, rosterHasTraining, rosterTrainingChips, sortPickerCourses, sourceChipLabel,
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
  it('counts every course when nothing at the level is required', () => {
    expect(levelProgressText({ level: 'Intermediate', level_order: 1, required_total: 0, required_done: 0, listed_total: 7, listed_done: 1 }))
      .toBe('Intermediate: 1 of 7 courses');
    expect(levelProgressText({ level: 'Extra', level_order: 2, required_total: 0, required_done: 0, listed_total: 1, listed_done: 0 }))
      .toBe('Extra: 0 of 1 course');
  });
  it('drops the name on a list with no levels', () => {
    expect(levelProgressText({ level: null, level_order: 0, required_total: 4, required_done: 4, listed_total: 4, listed_done: 4 }))
      .toBe('4 of 4 required');
  });
});

describe('recordLine', () => {
  it('names the course, the date and a check', () => {
    expect(recordLine(record(), course(), date)).toBe('IS-100 · <2026-03-04> · Checked');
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
  it('matches by program, and Our courses by id', () => {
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
