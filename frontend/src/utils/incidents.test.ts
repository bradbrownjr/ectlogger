import { describe, expect, it } from 'vitest';
import { answerTo, boardQuestions, currentPeriod, netsByPeriod, runOfNets, startsIn } from './incidents';

const periods = [{ id: 1, starts_at: '2026-12-19T11:00:00Z', ends_at: '2026-12-19T23:00:00Z' }, { id: 2, starts_at: '2026-12-19T23:00:00Z', ends_at: '2026-12-20T11:00:00Z' }];
const net = (id: number, period_id: number | null) => ({ id, period_id, name: '', status: 'closed', starts_at: null, team: { id: 1, name: '' }, check_ins: 0 });

describe('incidents', () => {
  it('makes a run of nets', () => {
    expect(runOfNets('2026-12-19T13:00:00Z', 2, 3)).toEqual(['2026-12-19T13:00:00.000Z', '2026-12-19T15:00:00.000Z', '2026-12-19T17:00:00.000Z']);
    expect(runOfNets('2026-12-19T13:00:00Z', 24, 1)).toHaveLength(1);
  });
  it('opens on the period in effect', () => {
    expect(currentPeriod(periods, Date.parse('2026-12-19T12:00:00Z'))).toBe(1);
    expect(currentPeriod(periods, Date.parse('2026-12-19T23:00:00Z'))).toBe(2);
    expect(currentPeriod(periods, Date.parse('2026-12-25T00:00:00Z'))).toBe(2);
    expect(currentPeriod(periods, Date.parse('2026-12-01T00:00:00Z'))).toBe(1);
    expect(currentPeriod([])).toBeNull();
  });
  it('keeps empty periods, and nets in none last', () => {
    expect(netsByPeriod({ periods, nets: [net(5, 2), net(6, null)] }).map((group) => [group.id, group.nets.length])).toEqual([[1, 0], [2, 1], [null, 1]]);
    expect(netsByPeriod({ periods, nets: [net(5, 1)] })).toHaveLength(2);
    expect(netsByPeriod({ periods: [], nets: [] })).toEqual([{ id: null, nets: [] }]);
  });
  it('shows an older question a report still answers', () => {
    const report = { id: 1, answers: [{ question: 'Power', answer: 'Backup' }], reported_by: null, reported_at: '', entered_by: null };
    expect(boardQuestions([{ question: 'EOC' }], [undefined, report])).toEqual(['EOC', 'Power']);
    expect(answerTo(report, 'Power')).toBe('Backup');
    expect(answerTo(undefined, 'Power')).toBe('');
  });
  it('counts down to a net', () => {
    const now = Date.parse('2026-12-19T12:50:00Z');
    expect(startsIn('2026-12-19T13:00:00Z', now)).toBe('in 10 minutes');
    expect(startsIn('2026-12-19T12:50:30Z', now)).toBe('in 1 minute');
    expect(startsIn('2026-12-19T12:49:00Z', now)).toBe('now');
  });
});
