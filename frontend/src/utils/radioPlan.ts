import type {
  RadioPlan, RadioPlanChannel, RadioPlanContent, RadioPlanEntry, RadioPlanEntryInput, RadioPlanKind, RadioPlanNetChannel,
  RadioPlanVersion, RadioPlanVersionSummary, RadioPlanWindow,
} from '../services/teamRadioPlans';
import { formatOffset, formatTone, frequencyDetails, planRoleLabel, PLAN_ROLES, type PlanRole } from './channelPlan';
import { zoneName } from './tagBoard';

// ========== TEAM RADIO PLANS ==========
// How a plan reads on its page, in the editor, on the printed card and in a net's frequency list.
// Pure, so the rules are unit-tested (radioPlan.test.ts).

// The server's limits (backend/app/schemas.py, TEAM RADIO PLANS).
export const PLAN_LIMITS = { name: 100, text: 250, windows: 4, when: 80, entries: 12, detail: 100, dependencies: 4, dependency: 50, switchWhen: 100, testResult: 60 };

export const PLAN_KINDS: Record<RadioPlanKind, string> = { radio: 'Radio', telephone: 'Telephone', winlink: 'Winlink', other: 'Other' };

// ========== CHANNELS ==========

/** "146.940 FM", "Brandmeister DMR TG 3123". The offset and tones are channelLine's. */
export const channelTitle = (channel: RadioPlanChannel): string =>
  [channel.frequency || channel.network, channel.mode, channel.talkgroup ? `TG ${channel.talkgroup}` : ''].filter(Boolean).join(' ');

/** "−0.600 PL 100.0 W, Club repeater", or blank. */
export const channelLine = (channel: RadioPlanChannel): string =>
  [frequencyDetails(channel), channel.description].filter(Boolean).join(', ');

type Line = Pick<RadioPlanEntry, 'kind' | 'channel' | 'detail'>;

/** A line's name in a sentence. A telephone or address is left out, so Public mode has nothing to hide. */
export const entryName = (entry: Line): string =>
  entry.kind === 'radio' ? (entry.channel ? channelTitle(entry.channel) : 'a radio line') : PLAN_KINDS[entry.kind].toLowerCase();

const CHANNEL_FIELDS: { key: keyof RadioPlanChannel; label: string; show?: (value: string) => string }[] = [
  { key: 'frequency', label: 'frequency' },
  { key: 'mode', label: 'mode' },
  { key: 'network', label: 'network' },
  { key: 'talkgroup', label: 'talkgroup' },
  { key: 'offset', label: 'offset', show: formatOffset },
  { key: 'tx_tone', label: 'TX tone', show: formatTone },
  { key: 'rx_tone', label: 'RX tone', show: formatTone },
  { key: 'bandwidth', label: 'N/W' },
  { key: 'description', label: 'description' },
];

/** What the shared list says differently: "TX tone is PL 141.3 (PL 100.0 in this plan)". */
export function channelChanges(saved: RadioPlanChannel, shared: RadioPlanChannel): string[] {
  return CHANNEL_FIELDS.flatMap(({ key, label, show }) => {
    // Compared as they read, so an old "-0.6" beside "-0.600" is no change.
    const text = (value: unknown) => (typeof value === 'string' && value ? show?.(value) || value : 'blank');
    const [was, now] = [text(saved[key]), text(shared[key])];
    return was === now ? [] : [`${label} is ${now} (${was} in this plan)`];
  });
}

// ========== NOTES ON LINES THAT WOULD FAIL TOGETHER ==========

const joined = (names: string[]) => (names.length < 3 ? names.join(' and ') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`);

type NoteLine = Line & Pick<RadioPlanEntry, 'role' | 'depends_on' | 'frequency_id'>;

/**
 * "Both depend on Mount Hope: 146.940 FM and 147.090 FM." and "146.940 FM is listed as primary and
 * alternate." Names are compared trimmed and ignoring case. A note, never a refusal: a team may have
 * nothing else to use.
 */
export function sharedNotes(entries: readonly NoteLine[]): string[] {
  const depending = new Map<string, { name: string; lines: string[] }>();
  const channels = new Map<string, NoteLine[]>();
  for (const entry of entries) {
    const seen = new Set<string>();
    for (const typed of entry.depends_on) {
      const name = typed.trim();
      const key = name.toLowerCase();
      if (!key || seen.has(key)) continue;
      seen.add(key);
      const found = depending.get(key) ?? { name, lines: [] };
      found.lines.push(entryName(entry));
      depending.set(key, found);
    }
    // By the shared entry; one that has been deleted, by the settings the plan saved.
    if (entry.kind === 'radio' && entry.channel) {
      const key = entry.frequency_id != null ? `id ${entry.frequency_id}`
        : CHANNEL_FIELDS.map((field) => entry.channel?.[field.key] || '').join('|');
      channels.set(key, [...(channels.get(key) ?? []), entry]);
    }
  }
  return [
    ...[...depending.values()].filter(({ lines }) => lines.length > 1)
      .map(({ name, lines }) => lines.length > 2 && lines.length === entries.length ? `Every line depends on ${name}.`
        : `${lines.length === 2 ? 'Both' : `All ${lines.length}`} depend on ${name}: ${joined(lines)}.`),
    ...[...channels.values()].filter((lines) => lines.length > 1)
      .map((lines) => `${entryName(lines[0])} is listed ${lines.length === 2 ? 'twice' : `${lines.length} times`}, as ${joined(lines.map((line) => planRoleLabel(line.role).toLowerCase()))}.`),
  ];
}

// ========== TIMES ==========

/** "ET" for America/New_York all year (Intl "shortGeneric", MDN Intl.DateTimeFormat timeZoneName). */
export function zoneCode(timeZone: string): string {
  if (timeZone === 'UTC' || timeZone === 'Etc/UTC') return 'UTC';
  const options = { timeZone, timeZoneName: 'shortGeneric' } as unknown as Intl.DateTimeFormatOptions;
  return new Intl.DateTimeFormat('en-US', options).formatToParts(new Date()).find((part) => part.type === 'timeZoneName')?.value ?? timeZone;
}

/** "All times are Eastern time." */
export const zoneSentence = (timeZone: string): string => `All times are ${zoneName(timeZone)}.`;

// A clock time as people write one: 18:00, 6 pm, 6:30 p.m., noon, 1800 hours. "15 minutes" is not one.
const CLOCK_TIME = /\b(?:[01]?\d|2[0-3]):[0-5]\d\b|\b(?:1[0-2]|[1-9])\s?[ap]\.?m\b|\b(?:noon|midnight)\b|\b(?:[01]\d|2[0-3])[0-5]\d\s?(?:hours|hrs?)\b/i;
const NAMES_A_ZONE = /\b(?:UTC|GMT|Zulu|local|[ECMP][SD]?T|A[SDK][SD]?T|HS?T|(?:Eastern|Central|Mountain|Pacific|Atlantic|Alaska|Hawaii)\s+(?:standard |daylight )?time)\b|\d{4}Z\b/i;

/** Text someone typed, with the zone after any line that has a clock time and names no zone itself. */
export function withZone(text: string, timeZone: string): string {
  return text.split('\n').map((line) => (CLOCK_TIME.test(line) && !NAMES_A_ZONE.test(line) ? `${line.trimEnd()} (${zoneCode(timeZone)})` : line)).join('\n');
}

/** "First ten minutes of each hour, 18:00 to 22:00 ET" */
export function windowText(window: RadioPlanWindow, timeZone: string): string {
  const range = window.start && `${window.end ? `${window.start} to ${window.end}` : `from ${window.start}`} ${zoneCode(timeZone)}`;
  return [window.when && withZone(window.when, timeZone), range].filter(Boolean).join(', ');
}

const planDate = (at: string, timeZone: string) =>
  new Date(at).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric', timeZone });

/** "Version 2, adopted Dec 23, 2026": the day it was in the plan's own zone. */
export const versionLine = (version: Pick<RadioPlanVersion, 'number' | 'adopted_at'>, timeZone: string): string =>
  version.adopted_at ? `Version ${version.number}, adopted ${planDate(version.adopted_at, timeZone)}` : `Version ${version.number}, draft`;

export const approvalLine = (version: Pick<RadioPlanVersionSummary, 'approved_by'>): string =>
  version.approved_by ? `Approved by ${version.approved_by}` : 'Approval not recorded';

// ========== READING A PLAN ==========

/** The lines under each role that has any, in PACE order. */
export const byRole = <T extends { role: PlanRole }>(entries: readonly T[]): { role: PlanRole; label: string; entries: T[] }[] =>
  PLAN_ROLES.map(({ value, label }) => ({ role: value, label, entries: entries.filter((entry) => entry.role === value) }))
    .filter((group) => group.entries.length > 0);

/** The version a plan's card in the list describes: the one in force, or the draft before there is one. */
export const shownVersion = (plan: RadioPlan): RadioPlanVersion | null => plan.adopted ?? plan.draft;

/** "2 plans, 1 draft" on the team's page; a member is only told of adopted ones. */
export function radioPlansTileText(plans: readonly RadioPlan[] | undefined): string {
  if (!plans) return 'Channels and backups';
  if (!plans.length) return 'None yet';
  const adopted = plans.filter((plan) => plan.adopted).length;
  const drafts = plans.filter((plan) => plan.draft).length;
  return [adopted > 0 && `${adopted} ${adopted === 1 ? 'plan' : 'plans'}`, drafts > 0 && `${drafts} ${drafts === 1 ? 'draft' : 'drafts'}`].filter(Boolean).join(', ');
}

// ========== THE EDITOR ==========

/** A line being edited. key keeps React's rows still while they move; channel is what the list or the plan has. */
export type EntryDraft = RadioPlanEntryInput & { key: number; channel: RadioPlanChannel | null };
export interface PlanDraft extends Omit<RadioPlanContent, 'entries'> { entries: EntryDraft[] }

export const newEntry = (key: number, role: PlanRole, kind: RadioPlanKind = 'radio'): EntryDraft => ({
  key, id: null, role, kind, frequency_id: null, channel: null, detail: null, depends_on: [], switch_when: null, tested_on: null, test_result: null,
});

/** The editor's copy of a version. A line shows what the shared list says now, which is what saving keeps. */
export function planDraft(version?: RadioPlanVersion | null): PlanDraft {
  return {
    name: version?.name ?? '', purpose: version?.purpose ?? null, start_when: version?.start_when ?? null,
    windows: version?.windows ?? [], if_unheard: version?.if_unheard ?? null, switch_authority: version?.switch_authority ?? null,
    entries: (version?.entries ?? []).map((entry) => ({
      key: entry.id, id: entry.id, role: entry.role, kind: entry.kind, frequency_id: entry.frequency_id,
      channel: entry.shared_now ?? entry.channel, detail: entry.detail, depends_on: entry.depends_on,
      switch_when: entry.switch_when, tested_on: entry.tested_on, test_result: entry.test_result,
    })),
  };
}

const text = (value: string | null) => value?.trim() || null;

/** What is still needed before the draft can be saved, or null. */
export function planProblem(draft: PlanDraft): string | null {
  if (!draft.name.trim()) return 'Enter a name for the plan.';
  if (draft.windows.some((window) => !text(window.when) && !window.start)) return 'Say when each listening window is, or remove it.';
  if (draft.entries.some((entry) => entry.kind === 'radio' && !entry.channel)) return 'Choose a frequency for each radio line.';
  if (draft.entries.some((entry) => entry.kind !== 'radio' && !text(entry.detail))) return 'Enter the number, address or method for each other line.';
  return null;
}

/** The draft as the API takes it: blank text as null, and only the fields a line's kind has. */
export function planPayload(draft: PlanDraft): RadioPlanContent {
  return {
    name: draft.name.trim(), purpose: text(draft.purpose), start_when: text(draft.start_when),
    windows: draft.windows.map((window) => ({ when: text(window.when), start: window.start || null, end: (window.start && window.end) || null })),
    if_unheard: text(draft.if_unheard), switch_authority: text(draft.switch_authority),
    entries: draft.entries.map((entry) => ({
      id: entry.id, role: entry.role, kind: entry.kind,
      frequency_id: entry.kind === 'radio' ? entry.frequency_id : null, detail: entry.kind === 'radio' ? null : text(entry.detail),
      depends_on: entry.depends_on.map((name) => name.trim()).filter(Boolean),
      switch_when: text(entry.switch_when), tested_on: entry.tested_on || null, test_result: text(entry.test_result),
    })),
  };
}

// ========== A NET'S FREQUENCY LIST ==========

/** "Primary, Storm activation" for each plan that uses the channel. */
export const planUses = (channel: Pick<RadioPlanNetChannel, 'uses'>): string =>
  channel.uses.map((use) => `${planRoleLabel(use.role)}, ${use.plan}`).join('; ');

/**
 * The list with the plans' channels first, in the plans' order, and everything else after them as it
 * was. With no plan channels the same array comes back, so a net with no team lists as it always has.
 */
export function planChannelsFirst<T extends { id?: number }>(rows: T[], planIds: readonly number[]): { rows: T[]; planned: number } {
  if (!planIds.length) return { rows, planned: 0 };
  const byId = new Map(rows.map((row) => [row.id, row]));
  const first = planIds.map((id) => byId.get(id)).filter((row): row is T => row !== undefined);
  const placed = new Set(first);
  return { rows: [...first, ...rows.filter((row) => !placed.has(row))], planned: first.length };
}
