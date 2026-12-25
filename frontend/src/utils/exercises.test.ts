import { describe, expect, it } from 'vitest';
import type { ExerciseLine } from '../services/teamExercises';
import { exerciseSummary, messagesText, progressText } from './exercises';

const line: ExerciseLine = {
  name: 'Fall drill', date: '2026-10-03', status: 'finished', exercise_type: 'functional', modes: ['deployed', 'from_home'],
  took_part: 6, message_goal: 20, messages_passed: 18, report_written: false, to_fix: 2,
};

describe('exercise words', () => {
  it('tells zero from blank', () => {
    expect(messagesText({ messages_passed: 0, message_goal: 5 })).toBe('0 of 5');
    expect(messagesText({ messages_passed: 0, message_goal: null })).toBe('0');
    expect(messagesText({ messages_passed: null, message_goal: 5 })).toBe('Goal 5');
    expect(messagesText({ messages_passed: null, message_goal: null })).toBe('');
    expect(progressText(3, null)).toBe('3');
    expect(progressText(0, 4)).toBe('0 of 4');
    expect(progressText(4, 4)).toBe('4 of 4');
    expect(progressText(5, 4)).toBe('5 (goal 4)');
  });

  it('puts one exercise on a line and leaves out what nobody entered', () => {
    expect(exerciseSummary(line)).toBe(
      'Functional · Deployed, On the air from home · 6 took part · Messages: 18 of 20 · Report: not yet · 2 to fix');
    expect(exerciseSummary({ ...line, status: 'planned', exercise_type: null, modes: [], took_part: 0, message_goal: null,
      messages_passed: null, report_written: null, to_fix: 0 })).toBe('Planned');
    expect(exerciseSummary({ ...line, status: 'planned', messages_passed: null, report_written: null, to_fix: 0 }))
      .toBe('Planned · Functional · Deployed, On the air from home · Message goal: 20');
  });
});
