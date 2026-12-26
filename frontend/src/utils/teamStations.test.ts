import { describe, expect, it } from 'vitest';
import type { TeamStationSearchMember, TeamStationTest } from '../services/api';
import {
  backupText, changedText, combinationText, combinationToSend, emptyRequirement, emptySearch, groupBySearch,
  hasCanDoParams, isWinlink, listOrNotStated, memberReason, readinessChip, requirementActive, sameCombination,
  searchFromCanDoParams, searchToSend, STATION_BANDS, testLine, testsSummary, toggleChoice, wattsText,
} from './teamStations';

const date = (day: string) => `on ${day}`;

describe('station text', () => {
  it('shows an empty list as not stated, never none', () => {
    expect(listOrNotStated([])).toBe('Not stated');
    expect(listOrNotStated(['2m', '70cm'])).toBe('2m, 70cm');
    expect(wattsText(null)).toBe('Not stated');
    expect(wattsText(5)).toBe('5 W');
    expect(backupText(null)).toBeNull();
    expect(backupText(1)).toBe('1 hour on backup power');
  });

  it('keeps chosen bands in the fixed order', () => {
    expect(toggleChoice(['2m'], '40m', STATION_BANDS)).toEqual(['40m', '2m']);
    expect(toggleChoice(['40m', '2m'], '40m', STATION_BANDS)).toEqual(['2m']);
  });
});

describe('combinations', () => {
  it('reads as band, mode, function and path', () => {
    expect(combinationText({ band: '2m', mode: 'FM voice', function: 'net_control', path: null })).toBe('2m · FM voice · Voice net control');
    expect(combinationText({ band: '2m', mode: 'VARA', function: 'winlink_client', path: 'rf_peer' }))
      .toBe('2m · VARA · Winlink client · RF peer-to-peer');
    expect(combinationText({ band: '40m', mode: 'SSB', function: null, path: null })).toBe('40m · SSB');
  });

  it('gives a path only to a Winlink combination', () => {
    expect(isWinlink('Winlink', null)).toBe(true);
    expect(isWinlink('VARA', 'winlink_rms')).toBe(true);
    expect(isWinlink('FM voice', 'relay')).toBe(false);
    expect(combinationToSend({ id: 4, band: '2m', mode: 'FM voice', function: 'relay', path: 'telnet' }))
      .toEqual({ id: 4, band: '2m', mode: 'FM voice', function: 'relay', path: null });
    expect(combinationToSend({ band: '2m', mode: 'Winlink', function: null, path: 'rf_gateway' }))
      .toEqual({ band: '2m', mode: 'Winlink', function: null, path: 'rf_gateway' });
  });

  it('spots the same combination twice', () => {
    expect(sameCombination({ band: '2m', mode: 'APRS', function: null, path: null },
      { band: '2m', mode: 'APRS', function: null, path: null })).toBe(true);
    expect(sameCombination({ band: '2m', mode: 'APRS', function: null, path: null },
      { band: '2m', mode: 'APRS', function: 'aprs', path: null })).toBe(false);
  });
});

describe('readiness and tests', () => {
  const ready = (state: string, extra = {}) => (({
    state,
    worked_on: '2026-03-04',
    reviewed: false,
    last_tested_on: '2026-03-09',
    changed: [],
    ...extra
  }) as never);
  it('names each state', () => {
    expect(readinessChip(ready('worked'), date)).toEqual({ label: 'Worked on 2026-03-04', color: 'success' });
    expect(readinessChip(ready('partial'), date)).toEqual({ label: 'Partly worked on 2026-03-09', color: 'warning' });
    expect(readinessChip(ready('failed'), date)).toEqual({ label: 'Last test failed', color: 'error' });
    expect(readinessChip(ready('retest'), date)).toEqual({ label: 'Retest needed', color: 'warning' });
    expect(readinessChip(ready('not_tested'), date)).toEqual({ label: 'Not tested', color: 'default' });
  });

  it('says what changed since the last test', () => {
    expect(changedText([])).toBeNull();
    expect(changedText(['bands', 'antenna'])).toBe('Changed since the last test: band list, antenna');
  });

  it('reads a test and the history summary', () => {
    const test = {
      id: 1, combination_id: 2, combination: { band: '2m', mode: 'VARA', function: 'winlink_client', path: null },
      tested_on: '2026-03-04', result: 'worked', path: 'rf_peer', endpoint: null, notes: null, status: 'reported',
      recorded_by: null, reviewed_by: null, reviewed_at: null, may_change: true, version: 1,
    } as TeamStationTest;
    expect(testLine(test, date)).toBe('on 2026-03-04 · Worked · 2m · VARA · Winlink client · RF peer-to-peer');
    expect(testsSummary([test, { ...test, status: 'reviewed' }])).toBe('2 tests, 1 not reviewed');
    expect(testsSummary([{ ...test, status: 'reviewed' }])).toBe('1 test');
  });
});

describe('the station search', () => {
  it('sends only lines that ask something', () => {
    expect(searchToSend(emptySearch())).toBeNull();
    expect(requirementActive(emptyRequirement())).toBe(false);
    const search = { ...emptySearch(), reviewed: true, lines: [emptyRequirement(), { ...emptyRequirement(), band: '2m' }] };
    expect(searchToSend(search)).toEqual({ ...search, tested: true, lines: [{ ...emptyRequirement(), band: '2m' }] });
    expect(searchToSend({ ...emptySearch(), training: 'checked' })?.lines).toEqual([]);
  });

  it('turns an old Can do link into requirement lines', () => {
    const params = (text: string) => new URLSearchParams(text);
    expect(hasCanDoParams(params('view=all'))).toBe(false);
    expect(searchFromCanDoParams(params('view=all'))).toBeNull();
    // One station, one band and one mode: one line.
    expect(searchFromCanDoParams(params('bands=2m&modes=FM%20voice&kinds=portable&together=one'))?.lines)
      .toEqual([{ ...emptyRequirement(), kinds: ['portable'], band: '2m', mode: 'FM voice' }]);
    // Across stations: one line per value, joined by all.
    const across = searchFromCanDoParams(params('bands=2m&bands=40m&together=across'));
    expect(across?.join).toBe('all');
    expect(across?.lines).toEqual([{ ...emptyRequirement(), band: '2m' }, { ...emptyRequirement(), band: '40m' }]);
    // Kinds alone, and an unknown value dropped.
    expect(searchFromCanDoParams(params('kinds=vehicle&bands=11m'))?.lines).toEqual([{ ...emptyRequirement(), kinds: ['vehicle'] }]);
  });

  const line = (result: 'match' | 'confirm' | 'no', extra = {}) => (({
    result,
    stations: result === 'no' ? [] : [{ id: 1, name: 'Go kit', kind: 'portable', combination_ids: [] }],
    missing: [],
    unstated: [],
    no_combination: false,
    lists_only: false,
    from_lists: false,
    test: null,
    changed: [],
    ...extra
  }) as TeamStationSearchMember['lines'][number]);
  const member = (group: TeamStationSearchMember['group'], lines: TeamStationSearchMember['lines'], training = null) =>
    (({
      membership_id: 1,
      group,
      lines,
      training
    }) as TeamStationSearchMember);

  it('says why a member is in their group', () => {
    expect(memberReason(member('matches', [line('match')]))).toBe('Go kit (portable)');
    expect(memberReason(member('matches', [line('match', { from_lists: true })]))).toBe('Go kit (portable), from its band and mode lists');
    expect(memberReason(member('needs_confirmation', [line('confirm', { lists_only: true, no_combination: true })])))
      .toBe('Go kit (portable): only its band and mode lists show this');
    expect(memberReason(member('needs_confirmation', [line('confirm', { test: 'failed', changed: ['antenna'] })])))
      .toBe('Go kit (portable): last test failed; changed since the last test: antenna');
    expect(memberReason(member('needs_confirmation', [line('match'), line('confirm', { unstated: ['power', 'path'] })])))
      .toBe('Line 2: Go kit (portable): not stated: power source, Winlink path');
    expect(memberReason(member('does_not_match', [line('no', { missing: ['kind', 'band'] })]))).toBe('Missing: station type, band');
    expect(memberReason(member('does_not_match', [line('match')], { result: 'no', missing: 2, unchecked: 0 } as never)))
      .toBe('Required training: 2 missing');
    expect(memberReason(member('not_stated', []))).toBe('No stations stated');
  });

  it('groups the rows the other filters keep, and leaves out rows not searched', () => {
    const rows = [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }];
    const groups = groupBySearch(rows, {
      not_searched: 0, members: [
        { ...member('matches', [line('match')]), membership_id: 2 },
        { ...member('not_stated', []), membership_id: 3 },
        { ...member('does_not_match', [line('no', { missing: ['band'] })]), membership_id: 4 },
        { ...member('matches', [line('match')]), membership_id: 9 },
      ],
    });
    expect(groups.matches.map((entry) => entry.row.id)).toEqual([2]);
    expect(groups.not_stated.map((entry) => entry.row.id)).toEqual([3]);
    expect(groups.does_not_match[0].reason).toBe('Missing: band');
    expect(groups.needs_confirmation).toEqual([]);
  });
});
