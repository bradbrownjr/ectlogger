import { describe, expect, it } from 'vitest';
import { problemCount, reviewed, runtimeLine, revision } from './teamGuides';

describe('kit guides', () => {
  const guide = {
    kit_name: 'Kit',
    title: 'Setup',
    needs_review: true,
    reasons: [],
    reviewed_on: null,
    reviewer_callsign: null,
    contents: [],
    runtime: { label: 'Runtime not measured' },
  };
  it('uses singular only for one problem', () => {
    expect([0, 1, 2].map(problemCount)).toEqual(['0 open problems', '1 open problem', '2 open problems']);
  });
  it('does not infer runtime from capacity', () => {
    expect(runtimeLine({ runtime: { ...guide.runtime, battery: '10 Ah' } })).toBe(
      'Runtime not measured · Battery: 10 Ah',
    );
  });
  it('retains measured hours and conditions', () => {
    expect(runtimeLine({ runtime: { hours: 1, label: '1 hour', transmit_share: '15%', power_level: '5 W' } })).toBe(
      '1 hour · Transmit share: 15% · Power level: 5 W',
    );
  });
  it('distinguishes a saved page from an uploaded file', () => {
    expect(revision({ ...guide, kind: 'page', body: '', page_version: 2, saved_at: '2026-12-13' })).toBe(
      'Version 2 · Saved Dec 13, 2026',
    );
    expect(revision({ ...guide, kind: 'file', file_name: 'setup.pdf', uploaded_at: '2026-12-14' })).toBe(
      'Uploaded Dec 14, 2026',
    );
  });
  it('shows the kit review separately from the library revision', () => {
    expect(reviewed(guide)).toBe('Not reviewed for this kit');
    expect(reviewed({ reviewed_on: '2026-12-15', reviewer_callsign: 'N1DEMO' })).toBe(
      'Reviewed for this kit Dec 15, 2026 · N1DEMO',
    );
  });
});
