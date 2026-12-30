import { describe, expect, it } from 'vitest';
import { askedText, askLines, skippedGroups } from './teamAskUpdate';
import { attentionRows, matchesRosterView } from './teams';

describe('asking members to update', () => {
  it('says who gets which email', () => {
    expect(askLines({ invites: 1, asks: 0 })).toEqual(['1 person without an account: an invite to create one and join the team.']);
    expect(askLines({ invites: 2, asks: 30 })).toHaveLength(2);
    expect(askLines({ invites: 0, asks: 0 })).toEqual([]);
  });
  it('groups the people left out by reason', () => {
    const names: Record<number, string> = { 1: 'Pat', 2: 'Dana', 3: 'Lee' };
    expect(skippedGroups([{ membership_id: 1, reason: 'recent' }, { membership_id: 2, reason: 'no_email' }, { membership_id: 3, reason: 'no_email' }], (id) => names[id])
      .map((group) => [group.reason, group.names])).toEqual([['no_email', ['Dana', 'Lee']], ['recent', ['Pat']]]);
  });
  it('shows when a member was asked, and when the email did not go out', () => {
    expect(askedText({})).toBe('');
    expect(askedText({ update_asked_at: '2026-12-30T15:00:00Z', update_ask_status: 'waiting' }, true)).toMatch(/^Asked .*2026/);
    expect(askedText({ update_asked_at: '2026-12-30T15:00:00Z', update_ask_status: 'not_sent' })).toBe('Request email not sent');
  });
  it('lists who was asked and who has no account', () => {
    expect(matchesRosterView({ stage: 'active', update_ask_status: 'waiting' }, 'asked')).toBe(true);
    expect(matchesRosterView({ stage: 'active' }, 'asked')).toBe(false);
    expect(matchesRosterView({ stage: 'reserve', has_account: false }, 'no_account')).toBe(true);
    expect(matchesRosterView({ stage: 'historical', has_account: false }, 'no_account')).toBe(false);
    expect(matchesRosterView({ stage: 'active', has_account: true }, 'no_account')).toBe(false);
  });
  it('sends the member to their own record', () => {
    expect(attentionRows(4, [{ kind: 'own_asked', on: '2026-12-30', membership_id: 9 }])[0])
      .toMatchObject({ to: '/teams/4/members/9', text: 'Your team asked you to check your record' });
  });
});
