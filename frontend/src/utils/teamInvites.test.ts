import { describe, expect, it } from 'vitest';
import { inviteStatusMessage } from './teamInvites';

describe('inviteStatusMessage', () => {
  it.each([
    ['held', 'Your request to link your account is waiting for review.'],
    ['used', 'This invite has already been used.'],
    ['expired', 'This invite has expired. Ask a team lead to send a new one.'],
    ['revoked', 'This invite was cancelled. Ask a team lead for a new one.'],
    ['declined', "A team lead didn't approve this link. Ask them about it."],
  ] as const)('shows the message for a %s invite', (status, message) => {
    expect(inviteStatusMessage(status)).toBe(message);
  });
});
