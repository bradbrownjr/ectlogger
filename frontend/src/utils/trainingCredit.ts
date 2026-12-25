import type { Planned } from '../services/teamPlanned';
import type { CreditOptions, TrainingCourseRef, TrainingSession } from '../services/teamTagBoards';
import { personLabel } from './tagBoard';

export function courseReference(course: TrainingCourseRef): TrainingCourseRef {
  return course.course_key ? { course_key: course.course_key } : { course_id: course.course_id };
}

export function creditCourseKey(course: TrainingCourseRef): string {
  return course.course_key ? `key:${course.course_key}` : `own:${course.course_id}`;
}

export function defaultCredit(options: CreditOptions) {
  return {
    people: options.people.filter(person => person.confirmed).map(person => person.membership_id),
    courses: options.courses.map(creditCourseKey),
  };
}

export function sessionTrainers(session: TrainingSession): string {
  const outside = [session.trainer_name, session.trainer_organization].filter(Boolean).join(', ');
  return [...session.trainers.map(personLabel), outside].filter(Boolean).join('; ');
}

export function comingTraining(plans: Planned[]): Planned[] {
  return plans.filter(plan => !plan.past && !plan.cancelled && plan.purposes.includes('training'));
}
