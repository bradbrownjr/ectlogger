import { describe, expect, it } from 'vitest';
import { activeNcsRoles, mergeStationRoles } from '../../utils/stationRoles';
import { getCheckInStatusHelpers, isPrimaryNcsCheckedIn } from './checkInStatusHelpers';
import { NCS_COLORS, ncsColorFor, ncsColorForFrequency } from './ncsColors';

const role = (id: number, user_id: number, name: string, extra: object = {}) => ({
  id, user_id, role: name, callsign: `N${user_id}AAA`, is_active: true, assigned_at: `2026-12-25T12:0${id}:00`, ...extra,
});
const checkIn = (user_id: number, status = 'checked_in') => ({ id: user_id, user_id, callsign: `N${user_id}AAA`, status });
const helpers = (roles: any[], checkIns: any[]) => {
  const netRoles = mergeStationRoles(roles, []);
  const ncsRoles = activeNcsRoles(netRoles);
  return { ncsRoles, ...getCheckInStatusHelpers({ netRoles, ncsRoles, primaryNcsCheckedIn: isPrimaryNcsCheckedIn(ncsRoles, checkIns) }) };
};

describe('the NCS crown', () => {
  const roles = [role(1, 1, 'NCS'), role(2, 2, 'NCS')];

  it('goes to the first NCS while they are checked in', () => {
    const all = [checkIn(1), checkIn(2)];
    const { getNcsIcon, getStatusIcon } = helpers(roles, all);
    expect(getNcsIcon(all[0])).toBe('👑');
    expect(getNcsIcon(all[1])).toBe('🤴');
    expect(getStatusIcon('checked_in', all[1])).toBe('🤴');
  });

  it('goes to the second NCS when the first is checked out or was never here', () => {
    for (const all of [[checkIn(1, 'checked_out'), checkIn(2)], [checkIn(2)]]) {
      expect(helpers(roles, all).getNcsIcon(checkIn(2))).toBe('👑');
    }
  });

  it('is nobody when the net has no NCS', () => {
    expect(isPrimaryNcsCheckedIn([], [checkIn(1)])).toBe(false);
  });
});

describe('NCS colors', () => {
  it('follow the order of assignment, for stations and claimed frequencies', () => {
    const { ncsRoles } = helpers([role(1, 1, 'NCS', { active_frequency_id: 7 }), role(2, 2, 'NCS', { active_frequency_id: 9 })], []);
    expect(ncsColorFor(ncsRoles, checkIn(1))).toBe(NCS_COLORS[0]);
    expect(ncsColorFor(ncsRoles, checkIn(2))).toBe(NCS_COLORS[1]);
    expect(ncsColorFor(ncsRoles, checkIn(3))).toBeNull();
    expect(ncsColorForFrequency(ncsRoles, 9)).toBe(NCS_COLORS[1]);
    expect(ncsColorForFrequency(ncsRoles, 8)).toBeNull();
  });
});
