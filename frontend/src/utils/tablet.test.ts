import { describe, expect, it } from 'vitest';
import { codeFromHash, isTabletPath, noMatch, searchable, tabletFailure, tagDone, tagQuestion } from './tablet';

describe('the sign-in tablet', () => {
  it('has one address', () => {
    expect(['/tablet', '/tablet/'].map(isTabletPath)).toEqual([true, true]);
    expect(['/', '/tablets', '/teams/tablet', '/tablet/x'].map(isTabletPath)).toEqual([false, false, false, false]);
  });

  it('reads a code from the fragment and nothing else', () => {
    expect(codeFromHash('#ACDEF-GHJKM')).toBe('ACDEF-GHJKM');
    expect(codeFromHash('#acdefghjkm')).toBe('ACDEFGHJKM');
    for (const hash of ['', '#', '#main', '#ACDEF-GHJKM-X', '#<script>-aaaaa']) expect(codeFromHash(hash)).toBe('');
  });

  it('waits for two letters or digits', () => {
    expect(['av', 'K1', 'Zö', ' a b '].map(searchable)).toEqual([true, true, true, true]);
    expect(['', 'a', 'a.', "o'", '  '].map(searchable)).toEqual([false, false, false, false, false]);
  });

  it('asks with the full name and says what happened', () => {
    const avery = { name: 'Avery Stone', callsign: 'KC1AAA', action: 'in' as const };
    expect(tagQuestion(avery)).toBe('Tag in Avery Stone, KC1AAA?');
    expect(tagQuestion({ ...avery, callsign: null, action: 'out' })).toBe('Tag out Avery Stone?');
    expect(tagDone(avery)).toBe('Avery Stone tagged in');
    expect(tagDone({ name: null, callsign: 'KC1AAA', action: 'out' })).toBe('KC1AAA tagged out');
  });

  it('sends a person it cannot find to the keeper', () => {
    expect(noMatch('KC1OWN')).toBe('No match. See KC1OWN, who is running the meeting.');
    expect(noMatch(null)).toBe('No match. See whoever is running the meeting.');
  });

  it('forgets its key only when the server refuses it', () => {
    expect(tabletFailure({ response: { status: 401 } })).toMatchObject({ unpaired: true, offline: false });
    for (const error of [{}, null, { response: { status: 502 } }, { response: { status: 503 } }]) {
      expect(tabletFailure(error)).toMatchObject({ unpaired: false, offline: true });
    }
    expect(tabletFailure({ response: { status: 409, data: { detail: 'No meeting is open.' } } }))
      .toEqual({ unpaired: false, offline: false, message: 'No meeting is open.' });
    expect(tabletFailure({ response: { status: 429 } })).toMatchObject({ unpaired: false, offline: false });
    expect(tabletFailure({ response: { status: 422, data: { detail: [{ msg: 'x' }] } } }).message).toBe('That did not work. Try again.');
  });
});
