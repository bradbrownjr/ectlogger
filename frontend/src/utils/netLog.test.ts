import { describe, expect, it } from 'vitest';
import { canArchiveNet, canRecordHeard, chatGraceMinutes, isLogHeld, isLogOpen, ncsCreditLine, whoRanChoices, canReopenNet, closedAsBefore, isLogDue, logDueRecheckDelay, logDueTime } from './netLog';

const held = { status: 'closed', log_held_since: '2026-10-24T18:00:00', chat_grace_period_minutes: 30 };
const sent = { status: 'closed', log_held_since: null, chat_grace_period_minutes: 30 };

describe('netLog', () => {
  it('offers what a station heard on a checked-out row only while the log is being finished', () => {
    expect(canRecordHeard({ status: 'active' }, 'checked_in')).toBe(true);
    expect(canRecordHeard({ status: 'active' }, 'checked_out')).toBe(false);
    expect(canRecordHeard(held, 'checked_out')).toBe(true);
    expect(canRecordHeard(sent, 'checked_in')).toBe(false);
  });
  it('treats a closed net with a held log as still open to net control', () => {
    expect(isLogHeld(held)).toBe(true);
    expect(isLogOpen(held)).toBe(true);
    expect(isLogOpen(sent)).toBe(false);
    expect(isLogOpen({ status: 'active' })).toBe(true);
    expect(isLogOpen({ status: 'archived' })).toBe(false);
  });

  it('holds archive until the log is sent', () => {
    expect(canArchiveNet(held)).toBe(false);
    expect(canArchiveNet(sent)).toBe(true);
    expect(canArchiveNet({ status: 'active' })).toBe(false);
  });

  it('gives a held net no chat grace window', () => {
    expect(chatGraceMinutes(held)).toBeUndefined();
    expect(chatGraceMinutes(sent)).toBe(30);
  });

  it('says Not recorded only once an ended net has no NCS', () => {
    expect(ncsCreditLine({ status: 'closed', ncs_callsign: 'W1AW, N1GST' })).toBe('W1AW, N1GST');
    expect(ncsCreditLine({ status: 'archived', ncs_callsign: null })).toBe('Not recorded');
    expect(ncsCreditLine({ status: 'active', ncs_callsign: null })).toBeNull();
  });

  it('offers each checked-in station once', () => {
    const rows = [{ id: 1, callsign: 'W1AW' }, { id: 2, callsign: 'w1aw' }, { id: 3, callsign: 'N1GST' }];
    expect(whoRanChoices(rows).map((r) => r.id)).toEqual([1, 3]);
  });
});

describe('reopening', () => {
  const now = new Date('2026-12-24T20:00:00Z');
  it('is offered on a closed net for 24 hours', () => {
    expect(canReopenNet({ status: 'closed', reopen_until: '2026-12-24T20:00:00' }, now)).toBe(true);
    expect(canReopenNet({ status: 'closed', reopen_until: '2026-12-24T19:59:59' }, now)).toBe(false);
    expect(canReopenNet({ status: 'archived', reopen_until: '2026-12-25T19:00:00' }, now)).toBe(false);
    expect(canReopenNet({ status: 'active', reopen_until: null }, now)).toBe(false);
    // Closed before nets could be reopened, or an older server
    expect(canReopenNet({ status: 'closed' }, now)).toBe(false);
  });
  it('knows a close that sent no second log', () => {
    expect(closedAsBefore({ reopened_at: '2026-12-24T19:10:00', log_sent_at: '2026-12-24T19:00:00' })).toBe(true);
    expect(closedAsBefore({ reopened_at: '2026-12-24T19:10:00', log_sent_at: '2026-12-24T19:30:00' })).toBe(false);
    expect(closedAsBefore({ reopened_at: null, log_sent_at: '2026-12-24T19:00:00' })).toBe(false);
  });
});

describe('a log about to go out', () => {
  const due = { status: 'closed', log_held_since: null, log_due_at: '2026-12-26T03:45:10', reopen_until: '2026-12-27T03:40:10' };
  const now = new Date('2026-12-26T03:41:10Z');

  it('offers Undo in place of Reopen until it goes', () => {
    expect(isLogDue(due)).toBe(true);
    expect(canReopenNet(due, now)).toBe(false);
    const gone = { ...due, log_due_at: null };
    expect(isLogDue(gone)).toBe(false);
    expect(canReopenNet(gone, now)).toBe(true);
  });

  it('can be archived, unlike a held log, and is not being worked on', () => {
    expect(canArchiveNet(due)).toBe(true);
    expect(isLogOpen(due)).toBe(false);
    expect(isLogHeld(due)).toBe(false);
    expect(isLogDue({ ...due, status: 'archived' })).toBe(false);
  });

  it('says when, and looks again shortly after', () => {
    expect(logDueTime(due.log_due_at, true)).toMatch(/^3:45\sAM UTC$/);
    expect(logDueRecheckDelay(due.log_due_at, now)).toBe(4 * 60_000 + 20_000);
    expect(logDueRecheckDelay(due.log_due_at, new Date('2026-12-26T05:00:00Z'))).toBe(20_000);
  });
});
