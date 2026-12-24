// ========== THE RADIO A STATION USED ==========
// How it was set up, which radio, and its output. On a check-in (the coverage
// dialog) and on a coverage result typed in on a team's Coverage page. The
// values match RadioPlacement in backend/app/schemas.py.

export type RadioPlacement = 'installed' | 'mobile' | 'portable' | 'handheld';

export const RADIO_PLACEMENT_LABELS: Record<RadioPlacement, string> = {
  installed: 'Installed there',
  mobile: 'In a vehicle',
  portable: 'Set up for the day',
  handheld: 'Handheld',
};
export const RADIO_PLACEMENTS = Object.keys(RADIO_PLACEMENT_LABELS) as RadioPlacement[];

/** As the form holds it: '' for not recorded. */
export interface RadioDraft { radio_placement: RadioPlacement | ''; radio_model: string; power: string }

type RadioRecord = { radio_placement?: string | null; radio_model?: string | null; power?: string | null };

export const radioDraftFrom = (row: RadioRecord): RadioDraft => ({
  radio_placement: (RADIO_PLACEMENTS.find((p) => p === row.radio_placement) ?? ''), radio_model: row.radio_model ?? '', power: row.power ?? '',
});

/** What the API takes: null for anything left blank. */
export const radioPayload = (draft: RadioDraft) => ({
  radio_placement: draft.radio_placement || null, radio_model: draft.radio_model.trim() || null, power: draft.power.trim() || null,
});

/** Only what differs between two drafts, as the API takes it. */
export const radioChanges = (before: RadioDraft, after: RadioDraft): Partial<ReturnType<typeof radioPayload>> => {
  const was = radioPayload(before);
  return Object.fromEntries(Object.entries(radioPayload(after)).filter(([field, value]) => was[field as keyof typeof was] !== value));
};

/** "FT-991A, 50W, installed there", or '' when nothing was recorded. */
export function describeRadio(row: RadioRecord): string {
  const placement = RADIO_PLACEMENT_LABELS[row.radio_placement as RadioPlacement];
  const parts = [row.radio_model, row.power, placement].filter(Boolean) as string[];
  if (parts.length > 1 && placement) parts[parts.length - 1] = placement.toLowerCase();
  return parts.join(', ');
}
