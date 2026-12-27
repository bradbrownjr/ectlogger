import api from '../services/api';

// ========== WHO A CHECK-IN IS FOR, ON A SECTION'S NET ==========
// A section's net asks which county a station is checking in for (backend
// services/section_check_ins.py). Every other net has none of this.

export type RepresentsAs = 'agency' | 'member' | 'iss' | 'general';

export interface Represents {
  represents?: string | null;
  represents_county_id?: number | null;
  represents_as?: RepresentsAs | null;
  represents_remote?: boolean | null;
}

export interface SectionNetChoices {
  section: string;
  counties: { county_id: number | null; name: string }[];
  /** What the station said the last time, used when this check-in doesn't say. */
  last: Represents | null;
}

export const KIND_LABELS: Record<RepresentsAs, string> = {
  agency: 'Agency', member: 'Team member', iss: 'Independent support station', general: 'General',
};

/** "York County, team member, remote". */
export function representsText(row: Represents | null | undefined): string {
  if (!row?.represents_as) return '';
  const { represents, represents_as: kind } = row;
  const said = !represents ? KIND_LABELS[kind] : kind === 'agency' ? represents : `${represents}, ${KIND_LABELS[kind].toLowerCase()}`;
  return row.represents_remote ? `${said}, remote` : said;
}

export const NONE_SAID = { represents: undefined, represents_county_id: undefined, represents_as: undefined, represents_remote: undefined };
const FIELDS = ['represents', 'represents_county_id', 'represents_as', 'represents_remote'] as const;

export const representsOf = (row: Represents): Required<Represents> => ({
  represents: row.represents ?? null, represents_county_id: row.represents_county_id ?? null,
  represents_as: row.represents_as ?? null, represents_remote: row.represents_remote ?? null,
});

/** The fields to send with an edit: all of them once any one changed, else none. */
export function representsEdit(before: Represents, after: Represents): Represents {
  if (!('represents_as' in after)) return {};
  const [was, is] = [representsOf(before), representsOf(after)];
  return FIELDS.some((field) => was[field] !== is[field]) ? is : {};
}

/** What picking or typing in the box means. A county is there for its agency until "Team member" is turned on. */
export function pickRepresents(prev: Represents, choice: string | null, counties: SectionNetChoices['counties']): Required<Represents> {
  const name = (choice ?? '').trim();
  const remote = prev.represents_remote ?? null;
  if (!name) return { represents: null, represents_county_id: null, represents_as: null, represents_remote: null };
  const alone = (['iss', 'general'] as const).find((kind) => KIND_LABELS[kind].toLowerCase() === name.toLowerCase());
  if (alone) return { represents: null, represents_county_id: null, represents_as: alone, represents_remote: remote };
  const county = counties.find((row) => row.name.toLowerCase() === name.toLowerCase());
  return { represents: county?.name ?? name, represents_county_id: county?.county_id ?? null,
    represents_as: prev.represents_as === 'member' ? 'member' : 'agency', represents_remote: remote };
}

export const sectionNetApi = {
  choices: (netId: number, callsign?: string) =>
    api.get<SectionNetChoices | null>(`/check-ins/nets/${netId}/section-choices`, { params: { callsign: callsign || undefined } }),
};
