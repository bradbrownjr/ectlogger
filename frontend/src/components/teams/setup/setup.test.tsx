import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import type { TeamDetail, TeamMemberResponse, TeamSettingResponse } from '../../../services/api';
import type { HintStrength, TeamDecision, TeamHint, TeamSetupState } from '../../../services/teamSetup';
import { SETUP_STEPS, setupStep } from '../../../utils/teamSetup';
import { DecisionRow } from './DecisionLog';
import HintNote from './HintNote';
import { AppointmentStep, BackupStep } from './PeopleSteps';
import SettingsStep from './SettingsStep';
import SetupSummary, { type SummaryLines } from './SetupSummary';

const render = (node: ReactElement) => renderToStaticMarkup(<MemoryRouter>{node}</MemoryRouter>);
const hint = (over: Partial<TeamHint> = {}): TeamHint => ({
  key: 'h', attaches_to: 'unit_level_names', strength: 'recommendation', text: 'What the source says.', source_title: 'A source',
  edition: 'March 2018', url: 'https://example.org/source', reviewed: '2026-12-23', stale: false, conflict: null, ...over,
});
const state: TeamSetupState = {
  steps: SETUP_STEPS.map(({ key }) => ({ key, status: null })), finished: false, may_change: true,
  my_membership_id: 1, backup: null, backup_title: 'Backup leader',
};
const step = { onDone: vi.fn(), onSkip: vi.fn(), onDirty: vi.fn(), teamId: 5 };
const member = (id: number, name: string, stage = 'active') => (({
  id,
  name,
  stage,
  has_account: true,
  version: 1
}) as TeamMemberResponse);

// ========== HINTS ==========
describe('HintNote', () => {
  it.each<[HintStrength, string]>([
    ['requirement', 'Requirement'], ['recommendation', 'Recommendation'], ['delegated', 'Your team decides'], ['local_example', 'Local example'],
  ])('shows %s as a word and an icon', (strength, word) => {
    const html = render(<HintNote hint={hint({ strength })} />);
    expect(html).toContain(word);
    expect(html).toContain('<svg');
    expect(html).toContain('What the source says.');
    expect(html).toContain('href="https://example.org/source"');
  });

  it('is one line in Settings until opened', () => {
    const html = render(<HintNote hint={hint()} folded />);
    expect(html).toContain('Recommendation');
    expect(html).toContain('aria-expanded="false"');
    expect(html).not.toContain('What the source says.');
  });

  it('says when it was last checked only once that is over a year ago, and where sources differ', () => {
    expect(render(<HintNote hint={hint()} />)).not.toContain('over a year ago');
    const old = render(<HintNote hint={hint({ stale: true, reviewed: '2025-01-05', conflict: 'The Plan says otherwise.' })} />);
    expect(old).toContain('Jan 5, 2025, over a year ago');
    expect(old).toContain('The Plan says otherwise.');
  });

  it('renders nothing without a hint', () => { expect(render(<HintNote />)).toBe(''); });
});

// ========== STEPS ==========
describe('setup steps', () => {
  it('says so when nobody else is on the roster, and can still be skipped', () => {
    const html = render(<BackupStep {...step} state={state} members={[member(1, 'Alex Founder'), member(2, 'Old Member', 'historical')]} grants={[]} hints={[]} onSaved={vi.fn()} />);
    expect(html).toContain('Nobody else is on the roster yet');
    expect(html).toContain('Skip');
  });

  it('asks for a member and never mentions a permission as given', () => {
    const html = render(<BackupStep {...step} state={state} members={[member(1, 'Alex Founder'), member(2, 'Sam Backup')]} grants={[]} hints={[]} onSaved={vi.fn()} />);
    expect(html).toContain('Backup leader');
    expect(html).toContain('It gives no permissions.');
    expect(html).not.toContain('Make administrator');
  });

  it('says an appointment is recorded, not made', () => {
    const html = render(<AppointmentStep {...step} team={{ id: 5, kind: 'team', programs: ['ares'] } as unknown as TeamDetail} state={state}
      me={{ ...member(1, 'Alex Founder'), appointments: [] }} hints={[]} today="2026-12-23" onSaved={vi.fn()} />);
    expect(html).toContain('ECTLogger records an appointment.');
    expect(html).toContain('Appointed by');
    expect(html).toContain('Effective date');
  });

  it('shows Why only beside a setting with a hint', () => {
    const settings = [
      { key: 'timezone', label: 'Team time zone', value: 'UTC', default: null, may_change: true, version: 1 },
      { key: 'unit_level_names', label: 'Unit level names', value: ['District'], default: [], may_change: true, version: 1 },
    ] as unknown as TeamSettingResponse[];
    const props = { ...step, step: setupStep('names')!, settings, onSaved: vi.fn(), onReload: vi.fn() };
    expect(render(<SettingsStep {...props} hints={[]} />)).not.toContain('Why (optional)');
    expect(render(<SettingsStep {...props} hints={[hint()]} />).split('</label>').filter((part) => part.endsWith('Why (optional)'))).toHaveLength(1);
  });
});

// ========== SUMMARY AND DECISIONS ==========
describe('SetupSummary', () => {
  const lines = Object.fromEntries(SETUP_STEPS.map(({ key }) => [key, [{ value: `value of ${key}` }]])) as SummaryLines;
  it('has Edit beside every step, and none on an archived team', () => {
    expect(render(<SetupSummary steps={state.steps} lines={lines} mayChange onEdit={vi.fn()} />).match(/>Edit</g)).toHaveLength(SETUP_STEPS.length);
    const archived = render(<SetupSummary steps={state.steps} lines={lines} mayChange={false} onEdit={vi.fn()} />);
    expect(archived).not.toContain('>Edit<');
    expect(archived).toContain('value of training');
  });
});

describe('DecisionRow', () => {
  const entry: TeamDecision = {
    id: 1, created_at: '2026-12-23T15:00:00Z', actor_label: 'W1TST', setting: 'retention.tag_whereabouts_days', label: 'Places, tasks and notes',
    previous: 90, value: 30, hint: hint(), reason: 'County counsel asked for it.',
  };
  it('shows the change, the reason, who, and the source', () => {
    const html = render(<DecisionRow entry={entry} />);
    for (const text of ['30 days', 'was 90 days', 'County counsel asked for it.', 'W1TST', 'A source', 'March 2018']) expect(html).toContain(text);
  });
  it('names the training list as the other screens do', () => {
    const html = render(<DecisionRow entry={{ ...entry, setting: 'training.start', label: 'Adopted training baseline', previous: null, value: 'cert' }} />);
    expect(html).toContain('Training list');
    expect(html).not.toContain('Adopted training baseline');
  });
  it('has nothing to compare when the value was kept', () => {
    expect(render(<DecisionRow entry={{ ...entry, value: 90 }} />)).not.toContain('was 90');
  });
});
