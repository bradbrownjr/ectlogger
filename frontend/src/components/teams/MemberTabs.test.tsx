import { describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { TeamMemberResponse } from '../../services/api';
import { ContactTab, type ProfileForm } from './MemberTabs';

vi.mock('../../contexts/AuthContext', () => ({ useAuth: () => ({ user: null }) }));

// Only the member may have the team use their sign-in address (security finding A3).
const contact = (email_mode: 'own' | 'account', use_account_email?: boolean) => {
  const member = { id: 1, has_account: true, email: 'dana@example.org', email_mode, actions: { use_account_email } } as TeamMemberResponse;
  const form = {
    member, busy: false, requestNeeded: false, asked: false, setAsked: () => {}, set: () => {}, setCustom: () => {}, customValue: () => null,
    value: (key: keyof TeamMemberResponse) => member[key], canEdit: () => true,
  } as unknown as ProfileForm;
  return renderToStaticMarkup(<ContactTab form={form} teamId={1} own={false} onBackgroundSent={() => {}} />);
};

describe('the team email field', () => {
  it('gives the member the choice of address', () => {
    expect(contact('own', true)).toContain('Email for the team');
    expect(contact('account', true)).toContain('Use my sign-in address');
  });
  it('gives staff only the address when it is not the sign-in one', () => {
    const html = contact('own');
    expect(html).not.toContain('Email for the team');
    expect(html).toContain('dana@example.org');
  });
  it('shows staff that a record follows the sign-in address', () => {
    expect(contact('account')).toContain('Use the member\u2019s sign-in address');
  });
});
