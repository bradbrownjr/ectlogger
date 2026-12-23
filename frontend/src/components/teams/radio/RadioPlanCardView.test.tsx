import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { RadioPlanVersion } from '../../../services/teamRadioPlans';
import RadioPlanCardView from './RadioPlanCardView';

const version = (state: RadioPlanVersion['state']): RadioPlanVersion => ({
  id: 1, number: 2, state, name: 'Storm activation', purpose: 'Storms', start_when: 'At 18:00 when called',
  windows: [{ when: 'Hourly', start: '18:00', end: '22:00' }], if_unheard: null, switch_authority: null, timezone: 'America/New_York',
  approved_by: 'Dana, County EMA', adopted_at: state === 'draft' ? null : '2026-12-24T02:00:00Z', adopted_by: null, updated_at: '2026-12-24T02:00:00Z', version: 1,
  entries: [
    { id: 1, role: 'primary', kind: 'radio', frequency_id: 1, channel: { frequency: '146.940', mode: 'FM', tx_tone: '100.0' },
      shared_now: { frequency: '146.940', mode: 'FM', tx_tone: '141.3' }, not_shared: false, detail: null, depends_on: ['Mount Hope'], switch_when: null, tested_on: null, test_result: null },
    { id: 2, role: 'contingency', kind: 'telephone', frequency_id: null, channel: null, shared_now: null, not_shared: false, detail: '207-555-0101',
      depends_on: ['mount hope'], switch_when: 'No reply by 19:00', tested_on: '2026-11-01', test_result: 'Loud' },
  ],
});
const card = (state: RadioPlanVersion['state']) => renderToStaticMarkup(
  <RadioPlanCardView id="card" teamName="County ARES" version={version(state)} printedAt="2026-12-24T02:30:00Z" />);

describe('RadioPlanCardView', () => {
  // The report footer prints the site's address.
  beforeAll(() => { vi.stubGlobal('window', { location: { host: 'logger.example.org' } }); });
  afterAll(() => { vi.unstubAllGlobals(); });

  it('is one page with the version, approval and zone, from the settings that were adopted', () => {
    const html = card('adopted');
    expect(html.match(/data-pdf-page/g)).toHaveLength(1);
    for (const text of ['Version 2, adopted Dec 23, 2026', 'Approved by Dana, County EMA', 'All times are Eastern time.', '18:00 to 22:00 ET',
      'At 18:00 when called (ET)', 'No reply by 19:00 (ET)', '9:30 PM ET', '207-555-0101', 'PL 100.0', 'Both depend on Mount Hope']) expect(html).toContain(text);
    expect(html).not.toContain('141.3');
    expect(html).not.toContain('DRAFT');
  });

  it('says DRAFT, not adopted, and claims no approval, on a draft', () => {
    const html = card('draft');
    expect(html).toContain('DRAFT, not adopted');
    expect(html).not.toContain('Approved by');
  });
});
