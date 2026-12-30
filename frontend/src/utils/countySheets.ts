import { emptySiteRadio, siteLineText } from './siteRadio';
import type { CountyMissing, CountySheet, CountySheetFields, SectionCountyFields, SectionCountyRow, TeamSectionPerson } from '../services/api';

// ========== COUNTY INFORMATION SHEETS (backend app/teams/county_sheets.py) ==========
export const NOT_STATED = 'Not stated';
export const NOT_SHARED = 'Not shared';

export const MISSING_LABELS: Record<CountyMissing, string> = {
  ec: 'EC', alternate: 'alternate', nets: 'nets', repeaters: 'repeaters', eoc_radio: 'EOC radio', confirmed: 'confirmed in the last year',
};

/** The typed lines, in the order the sheet and its forms show them. */
export const SHEET_FIELDS: { key: keyof CountySheetFields; label: string; help?: string; link?: boolean; max: number }[] = [
  { key: 'other_nets', label: 'Other nets', help: "Nets that aren't on ECTLogger: name, when and frequency", max: 2000 },
  { key: 'repeaters', label: 'Repeaters', help: 'One on each line, with its offset and tone', max: 2000 },
  { key: 'meetings', label: 'Team and club meetings', help: 'When and where', max: 2000 },
  { key: 'meeting_link', label: 'Online meeting link', link: true, max: 500 },
  { key: 'website', label: 'Website', link: true, max: 500 },
  { key: 'events', label: 'Supported events', help: 'Races, parades and other events each year', max: 2000 },
];
export const SECTION_FIELDS: { key: Exclude<keyof SectionCountyFields, keyof CountySheetFields | 'eoc_radio' | 'post_offices' | 'stations'>; label: string; help?: string; max: number }[] = [
  { key: 'ec', label: 'EC', help: 'Name and callsign', max: 200 },
  { key: 'alternate', label: 'Alternate', help: 'Name and callsign', max: 200 },
  { key: 'contact', label: 'Contact', help: 'Phone or email', max: 200 },
  { key: 'agencies', label: 'Supported agencies', max: 2000 },
];

export const EMPTY_SHEET: CountySheetFields = { website: '', meetings: '', meeting_link: '', other_nets: '', repeaters: '', events: '' };
export const EMPTY_COUNTY: SectionCountyFields = { ...EMPTY_SHEET, ec: '', alternate: '', contact: '', agencies: '', eoc_radio: emptySiteRadio() };

/** The day somebody confirmed it, where the reader is. */
export const confirmedDay = (at: string): string => new Date(at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

export const badLink = (value: string): boolean => value.trim() !== '' && !/^https?:\/\/[^\s/]+/i.test(value.trim());

// The server's rule (app/teams/titles.py is_ec_title), with the same table of spellings in countySheets.test.ts.
const COORDINATOR = '(?:emergency coordinator|ec)';
const EC = new RegExp(`\\b${COORDINATOR}\\b`);
const ASSISTANT = new RegExp(`\\baec\\b|\\b(?:assistant|asst|associate|deputy|alternate|alt|vice) (?:county |ares |races )*${COORDINATOR}\\b`);
const NOT_THIS = /\b(?:district|section|state|division|dec|sec|adec|asec|former|past|retired|emeritus)\b/;
export function isEcTitle(title: string): boolean {
  const said = title.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  return EC.test(said) && !ASSISTANT.test(said) && !NOT_THIS.test(said);
}
export const isEc = (person: Pick<TeamSectionPerson, 'titles'>): boolean => person.titles.some(isEcTitle);
export const personLine = (person: TeamSectionPerson): string => [person.name, person.callsign].filter(Boolean).join(', ');

/** The EC on one line of the list. */
export function ecText(row: SectionCountyRow): string {
  if (row.source === 'not_shared') return "EC: the team doesn't share its sheet";
  if (row.sheet) {
    if (!row.sheet.leaders) return `EC: ${NOT_SHARED.toLowerCase()}`;
    const found = row.sheet.leaders.filter(isEc).map(personLine).join('; ');
    if (found) return `EC: ${found}`;
  } else if (!row.vacant && row.section_fields?.ec) return `EC: ${row.section_fields.ec}`;
  return row.vacant ? 'EC: vacant' : `EC: ${NOT_STATED.toLowerCase()}`;
}

/** What the sheet doesn't say yet, or nothing. A vacant EC is known, so it isn't listed. */
export function missingText(row: Pick<SectionCountyRow, 'missing' | 'vacant'>): string {
  const names = row.missing.filter((key) => key !== 'confirmed' && !(key === 'ec' && row.vacant)).map((key) => MISSING_LABELS[key]);
  return names.length ? `${NOT_STATED}: ${names.join(', ')}` : '';
}

export function countyMatches(row: SectionCountyRow, query: string): boolean {
  const text = [row.name, row.team_name, ecText(row), row.sheet?.fields.repeaters, row.section_fields?.repeaters,
    ...[...(row.sheet?.eocs ?? []), ...(row.section_fields ? [row.section_fields.eoc_radio] : [])].flatMap((eoc) => eoc.lines.map(siteLineText)),
    ...(row.sheet?.nets.map((net) => net.name) ?? []), ...(row.sheet?.leaders?.map(personLine) ?? [])].join(' ').toLowerCase();
  return text.includes(query.trim().toLowerCase());
}

export function countiesTileText(rows: SectionCountyRow[] | null): string {
  if (!rows) return 'EC, nets and repeaters by county';
  if (!rows.length) return 'None listed yet';
  const gaps = rows.filter((row) => missingText(row) || row.source === 'not_shared').length;
  return [`${rows.length} ${rows.length === 1 ? 'county' : 'counties'}`, gaps ? `${gaps} with something missing` : ''].filter(Boolean).join(', ');
}

/** A team's own sheet, as a directory row, so both pages draw it the same way. */
export const rowOfSheet = (sheet: CountySheet): SectionCountyRow => ({
  id: null, version: null, name: sheet.team_name, vacant: false, team_id: sheet.team_id, team_name: null, source: 'team',
  section_fields: null, sheet, confirmed_at: sheet.confirmed_at, missing: sheet.missing, typed_months: 0,
});
