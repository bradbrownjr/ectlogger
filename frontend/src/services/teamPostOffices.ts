import api from './api';

// ========== TEAM POST OFFICES (backend app/teams/post_offices.py) ==========
export type PostOfficeKind = 'winlink' | 'pickup' | 'bbs';

export interface PostOffice {
  callsign: string;
  kind: PostOfficeKind;
  reach: string;
  place: string;
  check: string;
  /** The day it was confirmed to work without internet, or null while unconfirmed. */
  no_internet_on: string | null;
  no_internet_by: string;
  tested_on: string | null;
}

export interface TeamPostOfficeList {
  version: number;
  nodes: PostOffice[];
  updated_at: string | null;
  may_edit: boolean;
}

const path = (teamId: number) => `/teams/${teamId}/post-offices`;

export const teamPostOfficeApi = {
  get: (teamId: number) => api.get<TeamPostOfficeList>(path(teamId)),
  /** Replace the ordered list at the version the editor read. */
  save: (teamId: number, version: number, nodes: PostOffice[]) =>
    api.put<TeamPostOfficeList>(path(teamId), { version, nodes }),
};
