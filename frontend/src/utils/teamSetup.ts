import type { TeamSettingResponse } from '../services/api';
import type { HintStrength, SetupStepKey, SetupStepStatus, TeamHint } from '../services/teamSetup';
import { TRAINING_START_LABELS } from './teamHistory';

// ========== SETUP STEPS ==========
// Same steps in the same order as SETUP_STEPS in backend/app/teams/setup.py. `settings` are the policy
// settings the step shows; backend/tests/test_teams_setup.py reads this list, so a setting that is
// neither here nor on the Settings tab fails there.
export interface SetupStepInfo { key: SetupStepKey; title: string; settings: string[] }
export const SETUP_STEPS: SetupStepInfo[] = [
  { key: 'backup_leader', title: 'Backup leader', settings: [] },
  { key: 'appointment', title: 'Your appointment', settings: [] },
  { key: 'programs', title: 'Programs and country', settings: [] },
  { key: 'names', title: 'Time zone and units', settings: ['timezone', 'unit_level_names'] },
  { key: 'access', title: 'Access and records', settings: ['roster_visible_to_members', 'tag_board.who_may_open', 'retention.tag_whereabouts_days'] },
  { key: 'training', title: 'Training and reviews', settings: ['training.start', 'review_period_days'] },
];

export const setupStep = (key: string | null) => SETUP_STEPS.find((step) => step.key === key);

/** The first step nobody has done or skipped. */
export function nextStep(steps: readonly { key: SetupStepKey; status: SetupStepStatus | null }[]): SetupStepKey | undefined {
  return steps.find((step) => step.status === null)?.key;
}

/** The step after this one, or undefined after the last. */
export function stepAfter(key: SetupStepKey): SetupStepKey | undefined {
  return SETUP_STEPS[SETUP_STEPS.findIndex((step) => step.key === key) + 1]?.key;
}

export function stepBefore(key: SetupStepKey): SetupStepKey | undefined {
  return SETUP_STEPS[SETUP_STEPS.findIndex((step) => step.key === key) - 1]?.key;
}

// ========== VALUES IN WORDS ==========
const onOff = (on: string, off: string) => (value: unknown) => (value ? on : off);
const VALUE_TEXT: Record<string, (value: unknown) => string> = {
  roster_visible_to_members: onOff('Members see the directory', 'Staff only'),
  'tag_board.who_may_open': (value) => (value === 'staff' ? 'Staff' : 'Members'),
  'training.start': (value) => (value == null ? 'Not chosen' : TRAINING_START_LABELS[String(value)] ?? String(value)),
  review_period_days: (value) => (value == null ? 'Not set' : `Every ${String(value)} days`),
};

/** A setting's value as the summary and the decision log write it. */
export function settingText(key: string, value: unknown): string {
  if (VALUE_TEXT[key]) return VALUE_TEXT[key](value);
  if (key.startsWith('retention.')) return value == null ? 'Kept' : `${String(value)} days`;
  if (value == null || value === '') return 'None';
  if (typeof value === 'boolean') return value ? 'On' : 'Off';
  if (Array.isArray(value)) return value.join(', ');
  return String(value);
}

// Shorter than the settings' own labels, for the summary.
const SUMMARY_LABELS: Record<string, string> = {
  timezone: 'Time zone',
  unit_level_names: 'Unit levels',
  roster_visible_to_members: 'Directory',
  'tag_board.who_may_open': 'Who may start an activity',
  'retention.tag_whereabouts_days': 'Places, tasks and notes',
  'training.start': 'Training list',
  review_period_days: 'Record review',
};

/** The decision log's name for a setting. The training list has no field on Settings, so its register label is on no other screen. */
export const decisionLabel = (entry: { setting: string; label: string }) =>
  (entry.setting === 'training.start' ? SUMMARY_LABELS[entry.setting] : entry.label);

/** The summary's lines for a step's settings. */
export function settingLines(step: SetupStepInfo, settings: readonly Pick<TeamSettingResponse, 'key' | 'label' | 'value'>[]) {
  return step.settings.flatMap((key) => {
    const setting = settings.find((item) => item.key === key);
    return setting ? [{ label: SUMMARY_LABELS[key] ?? setting.label, value: settingText(key, setting.value) }] : [];
  });
}

// ========== HINTS ==========
// "Your team decides" must never read as a requirement, so each strength has its own word and icon.
export const STRENGTH_LABELS: Record<HintStrength, string> = {
  requirement: 'Requirement',
  recommendation: 'Recommendation',
  delegated: 'Your team decides',
  local_example: 'Local example',
};

export const hintFor = (hints: readonly TeamHint[], subject: string) => hints.find((hint) => hint.attaches_to === subject);

// ========== APPOINTMENTS ==========
// Titles to pick from, by the team's programs and kind; anything else can be typed. ARES names are the
// July 2025 ARES Plan's "ARES Staff Positions".
export function titleSuggestions(kind: string, programs: readonly string[]): string[] {
  if (!programs.includes('ares')) return [];
  return kind === 'section'
    ? ['Section Emergency Coordinator (SEC)', 'District Emergency Coordinator (DEC)']
    : ['Emergency Coordinator (EC)', 'Assistant Emergency Coordinator (AEC)'];
}

/**
 * Today for a title's dates. The server judges a title by the UTC day, so where the local day is ahead
 * of it the title would not count yet, or would still count after it ended.
 */
export function titleDay(now = new Date()): string {
  const local = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
  const utc = now.toISOString().slice(0, 10);
  return local < utc ? local : utc;
}
