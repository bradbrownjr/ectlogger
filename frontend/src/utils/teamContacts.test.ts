import { describe, expect, it } from 'vitest';
import { callsignBeside, emptyDesk, emptyPostOffice, emptyStation, extensionProblem, matchesContact, isStationCallsign, stationProblem, movePostOffice, POST_OFFICE_KINDS, postOfficeConfirmation, postOfficeDetails, postOfficeStatus, postOfficeProblem, sharedPostOffices } from './teamContacts';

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
    expect(stationProblem([station, { ...station, callsign: ' w1aw' }])).toContain('own name');
    expect(stationProblem([station, { ...station, name: 'W1AW Annex' }])).toBe('');
    expect(stationProblem([emptyStation()])).toContain('callsign');
    expect(stationProblem([{ ...station, packet_address: 'W1AW' }])).toContain('packet address');
    expect(['W1AW', 'w1aw/hf', 'W1 AW', 'W1AW/', 'AB'].map(isStationCallsign)).toEqual([true, true, false, false, false]);
  });

  it('checks desks, email and extensions', () => {
    const station = { ...emptyStation(), callsign: 'W1AW' };
    const desk = { ...emptyDesk(), name: 'HF' };
    expect(stationProblem([{ ...station, desks: [desk, { ...desk, name: 'VHF and UHF', callsign: 'W1AW/VHF' }] }])).toBe('');
    expect(stationProblem([{ ...station, desks: [emptyDesk()] }])).toContain('name for each desk');
    expect(stationProblem([{ ...station, desks: [desk, { ...desk, name: 'hf ' }] }])).toContain('each desk');
    expect(stationProblem([{ ...station, email: 'eoc' }])).toContain('email');
    const extension = { service: 'Hams Over IP', extension: '0100' };
    expect(extensionProblem([extension, { ...extension, service: 'HamGate PBX' }])).toBe('');
    expect(extensionProblem([extension, { ...extension }])).toContain('once');
    expect(extensionProblem([{ ...extension, extension: '10 0' }])).toContain('spaces');
    expect(stationProblem([{ ...station, desks: [{ ...desk, extensions: [{ ...extension, service: '' }] }] }])).toContain('service');
  });

  it('names a callsign once, and finds a member by what they share', () => {
    expect(callsignBeside({ name: 'W1AW Newington', callsign: 'W1AW' })).toBe('');
    expect(callsignBeside({ name: 'HF', callsign: 'W1AW/HF' })).toBe('W1AW/HF');
    const member = { id: 1, name: 'Ann Oak', callsign: 'K1ABC', titles: ['AEC'], shared: true, email: null, phone_cell: null, phone_home: null, ok_to_text: null,
      ok_to_call: null, winlink_address: null, packet_address: null, ham_extensions: [{ service: 'Hams Over IP', extension: '10023' }] };
    expect(['', 'oak k1abc', 'aec', '10023', 'pine'].map((query) => matchesContact(member, query))).toEqual([true, true, true, true, false]);
  });

  it('counts only callsigns shared by different counties, ignoring kind and case', () => {
    const first = { name: 'First', nodes: [node, { ...node, kind: 'pickup' as const }, { ...node, callsign: 'W2AW' }] };
    const second = { name: 'Second', nodes: [{ ...node, callsign: 'w1aw-1', kind: 'bbs' as const }] };
    const third = { name: 'Third', nodes: [{ ...node, callsign: 'W1AW' }] };
    expect([...sharedPostOffices([first, second, third])]).toEqual([['W1AW-1', [first, second]]]);
    expect(sharedPostOffices([first]).size).toBe(0);
  });
});
