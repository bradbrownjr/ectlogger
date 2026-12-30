import { describe, expect, it } from 'vitest';
import { emptyPostOffice, emptyStation, isStationCallsign, stationProblem, movePostOffice, POST_OFFICE_KINDS, postOfficeConfirmation, postOfficeDetails, postOfficeStatus, postOfficeProblem, sharedPostOffices } from './postOffices';

const node = { ...emptyPostOffice(), callsign: 'W1AW-1' };

describe('post offices', () => {
  it('names the three kinds', () => {
    expect(POST_OFFICE_KINDS).toEqual({
      winlink: 'Winlink post office', pickup: 'Winlink radio-only pickup station', bbs: 'Packet BBS',
    });
  });

  it('requires a date to show confirmation', () => {
    expect(postOfficeConfirmation({ ...node, no_internet_by: 'K1ABC', tested_on: '2026-12-21' }))
      .toBe('Not confirmed to work without internet');
    expect(postOfficeConfirmation({ ...node, no_internet_on: '2026-12-20', no_internet_by: 'K1ABC' }))
      .toBe('Works without internet, confirmed Dec 20, 2026 by K1ABC');
    expect(postOfficeConfirmation({ ...node, no_internet_on: '2026-12-20' }))
      .toBe('Works without internet, confirmed Dec 20, 2026');
  });

  it('skips what is not stated', () => {
    expect(postOfficeDetails({ ...node, reach: '145.01 MHz\n1200 baud', check: 'daily' })).toBe('145.01 MHz 1200 baud · Checked daily');
    expect(postOfficeDetails(node)).toBe('');
    expect(postOfficeStatus({ ...node, tested_on: '2026-12-21' })).toBe('Not confirmed to work without internet · Tested Dec 21, 2026');
  });

  it('moves nodes in either direction without mutating the list', () => {
    const other = { ...node, callsign: 'K1ABC' };
    const nodes = [node, other];
    expect(movePostOffice(nodes, 1, -1)).toEqual([other, node]);
    expect(movePostOffice(nodes, 0, 1)).toEqual([other, node]);
    expect(movePostOffice(nodes, 0, -1)).toBe(nodes);
    expect(movePostOffice(nodes, 1, 1)).toBe(nodes);
    expect(nodes).toEqual([node, other]);
  });

  it('checks the limit, callsigns, and duplicate callsign and kind pairs', () => {
    expect(postOfficeProblem([node, { ...node, kind: 'bbs' }])).toBe('');
    expect(postOfficeProblem([node, { ...node, callsign: ' w1aw-1 ' }])).toContain('once');
    expect(postOfficeProblem([emptyPostOffice()])).toContain('callsign');
    expect(postOfficeProblem(Array(11).fill(node))).toContain('10');
  });

  it('checks the team stations', () => {
    const station = { ...emptyStation(), callsign: 'W1AW' };
    expect(stationProblem([])).toBe('');
    expect(stationProblem([{ ...station, packet_address: 'w1aw @ w1aw.#area.ct.usa.noam' }, { ...station, callsign: 'W1AW/HF' }])).toBe('');
    expect(stationProblem([station, { ...station, callsign: ' w1aw' }])).toContain('once');
    expect(stationProblem([emptyStation()])).toContain('callsign');
    expect(stationProblem([{ ...station, packet_address: 'W1AW' }])).toContain('packet address');
    expect(['W1AW', 'w1aw/hf', 'W1 AW', 'W1AW/', 'AB'].map(isStationCallsign)).toEqual([true, true, false, false, false]);
  });

  it('counts only callsigns shared by different counties, ignoring kind and case', () => {
    const first = { name: 'First', nodes: [node, { ...node, kind: 'pickup' as const }, { ...node, callsign: 'W2AW' }] };
    const second = { name: 'Second', nodes: [{ ...node, callsign: 'w1aw-1', kind: 'bbs' as const }] };
    const third = { name: 'Third', nodes: [{ ...node, callsign: 'W1AW' }] };
    expect([...sharedPostOffices([first, second, third])]).toEqual([['W1AW-1', [first, second]]]);
    expect(sharedPostOffices([first]).size).toBe(0);
  });
});
