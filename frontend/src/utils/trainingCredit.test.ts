import { describe, expect, it } from 'vitest';
import type { Planned } from '../services/teamPlanned';
import { planEvent } from './planned';
import { comingTraining, courseReference, defaultCredit, sessionTrainers } from './trainingCredit';

describe('activity training', () => {
  const trainer = { membership_id: 1, name: 'Lee Operator', callsign: 'N1LEE' };
  const session = {
    courses: [{ course_key: 'is-100', name: 'IS-100' }, { course_id: 42, name: 'Winlink' }],
    trainer_ids: [1], trainers: [trainer], trainer_name: 'Jo', trainer_organization: 'County EMA',
  };

  it('selects the courses and confirmed people, including a member trainer', () => {
    expect(defaultCredit({
      courses: session.courses,
      people: [
        { ...trainer, confirmed: true, taught: true },
        { ...trainer, membership_id: 2, confirmed: true, taught: false },
        { ...trainer, membership_id: 3, confirmed: false, taught: false },
      ],
    })).toEqual({ people: [1, 2], courses: ['key:is-100', 'own:42'] });
    expect(session.courses.map(courseReference)).toEqual([{ course_key: 'is-100' }, { course_id: 42 }]);
    expect(sessionTrainers(session)).toContain('N1LEE');
    expect(sessionTrainers(session)).toContain('Jo, County EMA');
  });

  it('lists coming training and adds its courses to a personal calendar download', () => {
    const plan = {
      id: 1, name: 'Training', starts_at: '2026-12-25T19:00:00Z', ends_at: '2026-12-25T21:00:00Z',
      purposes: ['training'], place: 'Station', details: 'Bring a radio', training_session: session,
    } as Planned;
    expect(comingTraining([plan, { ...plan, cancelled: true }, { ...plan, past: true },
      { ...plan, purposes: ['exercise'] }])).toEqual([plan]);
    expect(planEvent(2, plan, 'https://example.test').description).toBe('Bring a radio\nIS-100\nWinlink');
    expect(planEvent(2, { ...plan, training_session: null }, 'https://example.test').description).toBe('Bring a radio');
  });
});
