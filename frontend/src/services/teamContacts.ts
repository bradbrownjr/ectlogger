import api from './api';

// ========== TEAM CONTACTS (backend app/teams/contacts.py) ==========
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

/** An extension on a phone system run by hams, as dialed inside that service. */
export interface HamExtension {
  service: string;
  extension: string;
}

/** One position at a station, such as the HF desk. A blank is the station's own. */
export interface TeamStationDesk {
  name: string;
  callsign: string;
  phone: string;
  winlink_address: string;
  packet_address: string;
  extensions: HamExtension[];
}

/** A station of the team's own, such as the EOC's radio room. */
export interface TeamOwnStation extends TeamStationDesk {
  use: string;
  email: string;
  desks: TeamStationDesk[];
}

/** The details are null unless the member shares them with the team. */
export interface TeamMemberContact {
  id: number;
  name: string | null;
  callsign: string | null;
  titles: string[];
  shared: boolean;
  email: string | null;
  phone_cell: string | null;
  phone_home: string | null;
  ok_to_text: boolean | null;
  ok_to_call: boolean | null;
  winlink_address: string | null;
  packet_address: string | null;
  ham_extensions: HamExtension[] | null;
}

export interface TeamContactLists {
  version: number;
  stations: TeamOwnStation[];
  nodes: PostOffice[];
  updated_at: string | null;
  may_edit: boolean;
}

const path = (teamId: number) => `/teams/${teamId}/contacts`;

export const teamContactsApi = {
  get: (teamId: number) => api.get<TeamContactLists>(path(teamId)),
  members: (teamId: number) => api.get<TeamMemberContact[]>(`${path(teamId)}/members`),
  /** Replace both lists at the version the editor read. */
  save: (teamId: number, version: number, nodes: PostOffice[], stations: TeamOwnStation[]) =>
    api.put<TeamContactLists>(path(teamId), { version, nodes, stations }),
};
