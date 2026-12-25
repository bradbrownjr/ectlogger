import type { ExerciseCounty, ExerciseLine, ExerciseMode, ExerciseType } from '../services/teamExercises';

// ========== WORDS FOR AN EXERCISE ==========
// In the order of FEMA's HSEEP doctrine (January 2020), tables 2.3 to 2.9, each with its definition in brief:
// https://www.fema.gov/sites/default/files/2020-04/Homeland-Security-Exercise-and-Evaluation-Program-Doctrine-2020-Revision-2-2-25.pdf
export const exerciseTypes: Record<ExerciseType, { label: string; about: string }> = {
  seminar: { label: 'Seminar', about: 'An overview of plans, policies or procedures' },
  workshop: { label: 'Workshop', about: 'A group develops a plan, policy or procedure' },
  tabletop: { label: 'Tabletop', about: 'A discussion of a scenario' },
  game: { label: 'Game', about: 'Players make decisions in a scenario, by set rules' },
  drill: { label: 'Drill', about: 'One operation or function' },
  functional: { label: 'Functional', about: 'Several functions in real time, with resources usually simulated' },
  'full-scale': { label: 'Full-scale', about: 'Real movement of resources, often with other agencies' },
};
export const exerciseModes: Record<ExerciseMode, string> = {
  at_table: 'At a table', from_home: 'On the air from home', deployed: 'Deployed',
};

export const typeLabel = (type: ExerciseType | null) => type ? exerciseTypes[type].label : '';

/** "18 of 20", "18", "Goal 20", or nothing when neither is known. */
export function messagesText({ messages_passed: passed, message_goal: goal }: Pick<ExerciseLine, 'messages_passed' | 'message_goal'>) {
  if (passed === null) return goal === null ? '' : `Goal ${goal}`;
  return goal === null ? String(passed) : `${passed} of ${goal}`;
}

/** The same with its label, for a line with no column headings: "Messages: 18 of 20", "Message goal: 20". */
export function messagesLine(line: Pick<ExerciseLine, 'messages_passed' | 'message_goal'>) {
  if (line.messages_passed === null) return line.message_goal === null ? '' : `Message goal: ${line.message_goal}`;
  return `Messages: ${messagesText(line)}`;
}

export const reportText = (written: boolean | null) => written === null ? '' : written ? 'Written' : 'Not yet';

/** "3 of 4", "5 (goal 4)" once past it, or "3" with no goal. */
export const progressText = (count: number, goal: number | null) =>
  goal === null ? String(count) : count > goal ? `${count} (goal ${goal})` : `${count} of ${goal}`;

export const countyStatus: Record<ExerciseCounty['status'], string> = { shared: 'Shared', not_shared: 'Not shared', no_team: 'No team' };

/** One exercise on one line, for a list with no columns. Blank parts are left out. */
export function exerciseSummary(line: ExerciseLine) {
  const planned = line.status === 'planned';
  return [
    planned ? 'Planned' : line.status === 'started' && 'In progress',
    typeLabel(line.exercise_type), line.modes.map((mode) => exerciseModes[mode]).join(', '),
    !planned && `${line.took_part} took part`,
    messagesLine(line),
    line.report_written !== null && `Report: ${reportText(line.report_written).toLowerCase()}`,
    line.to_fix > 0 && `${line.to_fix} to fix`,
  ].filter(Boolean).join(' · ');
}
