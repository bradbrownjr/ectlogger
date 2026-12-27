import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import CheckInRowActions, { actionSlotsFor, tableSlotsFor } from './CheckInRowActions';

const net = { status: 'active', propagation_logging_enabled: true };
const station = { id: 5, user_id: 9, callsign: 'W1PINE', status: 'checked_in', hand_raised: false };
const staff = { net, user: { id: 1 }, canManage: true, canReportCanHear: true, canEditOwn: false, staffOnly: true };
const rows = (row: any) => [{ row, rows: [row] }] as any[];

const draw = (context: typeof staff, checkIn: any, compact: boolean) => renderToStaticMarkup(
  <CheckInRowActions
    touch compact={compact} checkIn={checkIn} groupIds={[checkIn.id]}
    tableSlots={tableSlotsFor(rows(checkIn), context)} rowSlots={actionSlotsFor(checkIn, context)}
    isActiveSpeaker={false} hasHeardReports={false}
    onStatusChange={() => {}} onToggleHand={() => {}} onSetActiveSpeaker={() => {}} onDelete={() => {}} onOpenCanHear={() => {}}
  />,
);

describe('phone list actions', () => {
  it('gives net control the desktop list\'s controls on every station', () => {
    expect(tableSlotsFor(rows(station), staff)).toEqual(['away', 'hand', 'speaker', 'delete', 'hear']);
    const wide = draw(staff, station, false);
    for (const label of ['Step away', 'Raise hand', 'Mark as active speaker', 'Delete check-in', 'Who can this station hear?']) {
      expect(wide).toContain(`title="${label}"`);
    }
    expect(wide).not.toContain('Actions for W1PINE');
  });

  it('keeps active speaker on the row and opens the rest from a menu when there is no room', () => {
    const narrow = draw(staff, station, true);
    expect(narrow).toContain('title="Mark as active speaker"');
    expect(narrow).toContain('aria-label="Actions for W1PINE"');
    expect(narrow).not.toContain('title="Delete check-in"');
  });

  it('uses no menu when the net leaves only two buttons', () => {
    const closed = { ...staff, net: { ...net, status: 'closed', log_held_since: '2026-12-27T00:00:00' } };
    expect(tableSlotsFor(rows(station), closed)).toEqual(['delete', 'hear']);
    expect(draw(closed, station, true)).toContain('title="Delete check-in"');
  });

  it('adds nothing to a participant\'s own row, whose controls are in the toolbar', () => {
    const own = { ...staff, user: { id: 9 }, canManage: false, canReportCanHear: false };
    expect(tableSlotsFor(rows(station), own)).toEqual([]);
    expect(tableSlotsFor(rows(station), { ...own, staffOnly: false, canEditOwn: true })).toEqual(['edit', 'away', 'hand', 'hear']);
  });
});
