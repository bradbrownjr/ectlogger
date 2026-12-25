import api, { type SiteRadioLine, type TeamStationFunction, type TeamStationPath } from './api';

export interface CapabilitySearch {
  bands: string[];
  modes: string[];
  function: TeamStationFunction | null;
  path: TeamStationPath | null;
  backup_power: boolean;
  tested: boolean;
}

export interface CapabilityCounts {
  reported: number;
  tested: number;
  needs_confirmation: number;
  not_stated: number;
}

export interface CapabilityHeading {
  label: string;
  definition: string;
}

export interface CapabilityShare {
  active_members: number;
  headings: CapabilityHeading[];
  counts: CapabilityCounts[];
}

type LineStatus = 'reported' | 'tested' | 'not_sure';
export interface CapabilityEoc {
  name: string;
  status: LineStatus | 'not_stated' | 'none_reported';
  backup_power: 'none' | 'generator_spot' | 'generator_inlet' | 'fixed' | null;
  lines: (SiteRadioLine & { status: LineStatus })[];
}

export interface CapabilityCell {
  members: CapabilityCounts | null;
  eocs: CapabilityEoc[] | null;
}

export interface CapabilityCounty {
  county_id: number | null;
  team_id: number | null;
  name: string;
  member_status: 'shared' | 'not_shared' | 'no_team';
  active_members: number | null;
  cells: CapabilityCell[];
}

export interface SectionCapabilities {
  section_name: string;
  made_on: string;
  headings: CapabilityHeading[];
  counties: CapabilityCounty[];
}

export function sectionCapabilitiesApi(sectionId: number, params: { q: string } | { backup_power: boolean; tested: boolean }) {
  const path = `/teams/${sectionId}/capabilities`;
  return {
    get: () => api.get<SectionCapabilities>(path, { params }),
    csv: () => api.get<Blob>(`${path}.csv`, { params, responseType: 'blob' }),
  };
}
