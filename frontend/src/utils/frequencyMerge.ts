// ========== MERGING TWO SHARED FREQUENCY ENTRIES ==========
// The pure half of MergeFrequencyDialog.tsx: which fields the two entries
// differ on, which value ends up on the kept entry, and the request. The
// server does the merge (backend services/frequency_merge.py); a field the
// admin doesn't pick keeps the kept entry's value there too.

import { frequencyDetails, FrequencyRadioFields } from './channelPlan';

export interface MergeableFrequency extends FrequencyRadioFields {
  id: number;
  frequency?: string | null;
  mode: string;
  network?: string | null;
  talkgroup?: string | null;
  description?: string | null;
}

export type MergeField =
  | 'frequency' | 'mode' | 'network' | 'talkgroup' | 'description'
  | 'offset' | 'tx_tone' | 'rx_tone' | 'bandwidth';

export type MergeSide = 'keep' | 'drop';

export type MergeChoices = Partial<Record<MergeField, MergeSide>>;

/** Every field the admin can pick between (backend frequency_merge.MERGE_FIELDS), in table order. */
export const MERGE_FIELDS: { field: MergeField; label: string }[] = [
  { field: 'frequency', label: 'Frequency' },
  { field: 'mode', label: 'Mode' },
  { field: 'network', label: 'Network' },
  { field: 'talkgroup', label: 'Talkgroup/Room' },
  { field: 'description', label: 'Description' },
  { field: 'offset', label: 'Offset' },
  { field: 'tx_tone', label: 'TX tone' },
  { field: 'rx_tone', label: 'RX tone' },
  { field: 'bandwidth', label: 'N/W' },
];

const text = (f: MergeableFrequency, field: MergeField) => (f[field] ?? '').toString().trim();

/** The fields whose values differ between the two entries. A blank and a value differ. */
export const differingFields = (keep: MergeableFrequency, drop: MergeableFrequency): MergeField[] =>
  MERGE_FIELDS.map(({ field }) => field).filter((field) => text(keep, field) !== text(drop, field));

/** Which entry's value the kept entry ends up with. Untapped, a value only
 * the other entry has fills the kept entry's blank, as in the account merge,
 * so keeping an old entry doesn't lose the offset and tone a newer copy has. */
export const sideUsed = (keep: MergeableFrequency, drop: MergeableFrequency, field: MergeField, choices: MergeChoices): MergeSide => {
  if (text(keep, field) === text(drop, field)) return 'keep';
  if (choices[field]) return choices[field] as MergeSide;
  return text(keep, field) === '' && text(drop, field) !== '' ? 'drop' : 'keep';
};

/** The merge request: the side used for every field that differs. */
export const buildMergeRequest = (keep: MergeableFrequency, drop: MergeableFrequency, choices: MergeChoices) => ({
  keep_id: keep.id,
  drop_id: drop.id,
  choices: Object.fromEntries(
    differingFields(keep, drop).map((field) => [field, sideUsed(keep, drop, field, choices)]),
  ),
});

/** "146.700 FM −0.600 PL 88.5 (K1JEK - Northwood, NH)", for the entry pickers and messages. */
export const frequencyLabel = (f: MergeableFrequency): string => {
  const parts = [f.frequency || f.network || '', f.mode];
  if (f.frequency && f.network) parts.push(f.network);
  if (f.talkgroup) parts.push(`TG ${f.talkgroup}`);
  parts.push(frequencyDetails(f));
  const label = parts.filter(Boolean).join(' ');
  return f.description ? `${label} (${f.description})` : label;
};

/** How a value reads in the comparison table. */
export const displayValue = (f: MergeableFrequency, field: MergeField): string => {
  const value = text(f, field);
  if (!value) return 'None';
  if (field === 'bandwidth') return value === 'N' ? 'Narrow' : value === 'W' ? 'Wide' : value;
  return value;
};

/**
 * Groups of possible duplicates (each entry's possible_duplicate_ids plus
 * itself), each listed once, for the "Possible duplicates" filter's count.
 */
export const duplicateGroups = (rows: { id: number; possible_duplicate_ids?: number[] }[]): number[][] => {
  const seen = new Set<string>();
  const groups: number[][] = [];
  for (const row of rows) {
    if (!row.possible_duplicate_ids?.length) continue;
    const group = [row.id, ...row.possible_duplicate_ids].sort((a, b) => a - b);
    const key = group.join(',');
    if (!seen.has(key)) {
      seen.add(key);
      groups.push(group);
    }
  }
  return groups;
};
