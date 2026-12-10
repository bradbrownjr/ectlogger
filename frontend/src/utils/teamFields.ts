import type {
  TeamCustomChoice, TeamCustomField, TeamCustomFieldAudience, TeamCustomFieldCreate, TeamCustomFieldEditors,
  TeamCustomFieldKind, TeamCustomFieldSettings,
} from '../services/api';

// ========== TEAM FIELD HELPERS ==========
// Pure helpers for Manage > More fields and the Team fields section of a member's record.
// The server holds the rules (TEAM fields in backend/app/teams/access.py); these only shape the form.

export const FIELD_KIND_LABELS: Record<TeamCustomFieldKind, string> = {
  text: 'Text',
  choice: 'Choice from a list',
  yes_no: 'Yes or no',
  date: 'Date',
  number: 'Number',
};

export const FIELD_AUDIENCE_LABELS: Record<TeamCustomFieldAudience, string> = {
  staff: 'Staff only',
  member: 'Staff and the member',
  team: 'Everyone on the team',
};

export const FIELD_EDITOR_LABELS: Record<TeamCustomFieldEditors, string> = {
  staff: 'Staff',
  member: 'Staff and the member',
};

/** Choice codes are what a record stores; a choice keeps its code when its label changes. */
export interface ChoiceDraft {
  code?: string;
  label: string;
}

export interface FieldDraft {
  label: string;
  help: string;
  kind: TeamCustomFieldKind;
  choices: ChoiceDraft[];
  audience: TeamCustomFieldAudience;
  editors: TeamCustomFieldEditors;
  exportable: boolean;
  contact_detail: boolean;
}

export function emptyFieldDraft(): FieldDraft {
  return {
    label: '', help: '', kind: 'text', choices: [], audience: 'staff', editors: 'staff',
    exportable: true, contact_detail: false,
  };
}

export function draftFromField(field: TeamCustomField): FieldDraft {
  return {
    label: field.label,
    help: field.help ?? '',
    kind: field.kind,
    choices: field.choices.map((choice) => ({ ...choice })),
    audience: field.audience,
    editors: field.editors,
    exportable: field.exportable ?? true,
    contact_detail: field.contact_detail ?? false,
  };
}

/** A code made from a label: lower case letters, digits and underscores, up to 40 characters. */
export function choiceCodeFrom(label: string): string {
  const code = label.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40);
  return code || 'choice';
}

/** Every choice with a code: existing ones keep theirs, new ones get a free one from the label. */
export function withChoiceCodes(choices: readonly ChoiceDraft[]): TeamCustomChoice[] {
  const kept = choices.filter((choice) => choice.label.trim());
  const taken = new Set(kept.flatMap((choice) => (choice.code ? [choice.code] : [])));
  return kept.map((choice) => {
    if (choice.code) return { code: choice.code, label: choice.label.trim() };
    const base = choiceCodeFrom(choice.label);
    let code = base;
    for (let n = 2; taken.has(code); n += 1) code = `${base.slice(0, 36)}_${n}`;
    taken.add(code);
    return { code, label: choice.label.trim() };
  });
}

/** What stops the form from saving, in plain words. Empty when it can save. */
export function fieldDraftIssues(draft: FieldDraft): string[] {
  const issues: string[] = [];
  if (!draft.label.trim()) issues.push('Enter a label.');
  if (draft.kind === 'choice') {
    const labels = draft.choices.map((choice) => choice.label.trim().toLowerCase()).filter(Boolean);
    if (!labels.length) issues.push('Add at least one choice.');
    if (new Set(labels).size !== labels.length) issues.push('Give each choice its own name.');
  }
  if (draft.audience === 'staff' && draft.editors === 'member') {
    issues.push('A field the member changes must be one the member can see.');
  }
  return issues;
}

function draftSettings(draft: FieldDraft): Required<TeamCustomFieldSettings> {
  return {
    label: draft.label.trim(),
    help: draft.help.trim() || null,
    kind: draft.kind,
    choices: draft.kind === 'choice' ? withChoiceCodes(draft.choices) : [],
    audience: draft.audience,
    // The member can change only a field they can see.
    editors: draft.audience === 'staff' ? 'staff' : draft.editors,
    exportable: draft.exportable,
    contact_detail: draft.contact_detail,
  };
}

export function newFieldBody(draft: FieldDraft): TeamCustomFieldCreate {
  return draftSettings(draft);
}

/** Only the settings that differ from the saved field, so an unchanged form sends nothing new. */
export function changedFieldSettings(field: TeamCustomField, draft: FieldDraft): TeamCustomFieldSettings {
  const next = draftSettings(draft);
  const current: Required<TeamCustomFieldSettings> = {
    label: field.label, help: field.help ?? null, kind: field.kind, choices: field.choices,
    audience: field.audience, editors: field.editors,
    exportable: field.exportable ?? true, contact_detail: field.contact_detail ?? false,
  };
  const changes: TeamCustomFieldSettings = {};
  for (const key of Object.keys(next) as (keyof TeamCustomFieldSettings)[]) {
    if (JSON.stringify(next[key]) !== JSON.stringify(current[key])) Object.assign(changes, { [key]: next[key] });
  }
  return changes;
}

/** The active fields first, in order, then the archived ones. */
export function splitFields(fields: readonly TeamCustomField[]) {
  const byOrder = (a: TeamCustomField, b: TeamCustomField) => a.sort_order - b.sort_order || a.id - b.id;
  return {
    active: fields.filter((field) => !field.archived).sort(byOrder),
    archived: fields.filter((field) => field.archived).sort(byOrder),
  };
}

/** The ids with the one at `index` moved by `delta` places; unchanged when it would leave the list. */
export function moveId(ids: readonly number[], index: number, delta: -1 | 1): number[] {
  const target = index + delta;
  if (index < 0 || index >= ids.length || target < 0 || target >= ids.length) return [...ids];
  const next = [...ids];
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

/** One line for the list: kind, who sees it, who changes it. */
export function fieldSummary(field: Pick<TeamCustomField, 'kind' | 'audience' | 'editors'>): string {
  return [
    FIELD_KIND_LABELS[field.kind],
    `Seen by: ${FIELD_AUDIENCE_LABELS[field.audience]}`,
    `Changed by: ${FIELD_EDITOR_LABELS[field.audience === 'staff' ? 'staff' : field.editors]}`,
  ].join(' · ');
}

// ========== VALUES ON A RECORD ==========
/** A record's value as the form sends it: null for unknown, trimmed text otherwise. */
export function customValueToSend(value: string | null | undefined): string | null {
  const text = (value ?? '').trim();
  return text ? text : null;
}

export function sameCustomValue(a: string | null | undefined, b: string | null | undefined): boolean {
  return customValueToSend(a) === customValueToSend(b);
}
