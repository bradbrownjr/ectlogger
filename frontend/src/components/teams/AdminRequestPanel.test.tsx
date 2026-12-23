import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { AdminRequestView } from './AdminRequestPanel';
import type { AdminRequest } from '../../services/teamAdminRequests';

const request: AdminRequest = {
  id: 1, team_id: 2, team_name: 'County', person: { membership_id: 3, name: 'Pat Example', callsign: 'KC1AAA' }, reason: 'Not answering',
  requested_at: '2026-12-01T12:00:00Z', requested_by: 'KC1BBB', waits_until: '2026-12-08T12:00:00Z', version: 1,
  may_approve: false, needs_early_reason: true, may_decline: false, may_withdraw: false,
};
const render = (over: Partial<AdminRequest> = {}) => renderToStaticMarkup(<AdminRequestView request={{ ...request, ...over }} onAct={() => undefined} />);

describe('AdminRequestView', () => {
  it('says who asked, for whom, why and until when', () => {
    const html = render();
    for (const text of ['KC1BBB', 'KC1AAA', 'Not answering', 'Dec 8, 2026']) expect(html).toContain(text);
    expect(html).not.toContain('<button');
  });
  it('offers only what the server allows', () => {
    expect(render({ may_withdraw: true })).toContain('Withdraw');
    const deciding = render({ may_approve: true, may_decline: true });
    expect(deciding).toContain('Approve');
    expect(deciding).toContain('Decline');
  });
  it('says there is nobody to wait for', () => {
    expect(render({ waits_until: null })).toContain('no administrator who can sign in');
  });
});
