import api from './api';

// Manage > Sign-in tablets (backend/app/routers/teams_tag_devices.py).
export interface TagDevice {
  id: number;
  name: string;
  paired_by: string | null;
  paired_at: string;
  last_used_at: string | null;
  /** Not used for 90 days, so it no longer works. */
  unused: boolean;
}
export interface TagDeviceMeeting {
  id: number;
  name: string;
  keeper: string | null;
  opened_at: string;
  /** The one the tablets show now. */
  shown: boolean;
}
export interface TagDevices {
  devices: TagDevice[];
  /** Open meetings and work sessions. */
  meetings: TagDeviceMeeting[];
  /** False while the team's directory is off for members. */
  search: boolean;
}
export interface PairingCode {
  code: string;
  url: string;
  image: string;
  expires_at: string;
}

const root = (teamId: number) => `/teams/${teamId}/tag-devices`;
export const teamTablets = {
  list: (teamId: number) => api.get<TagDevices>(root(teamId)).then(({ data }) => data),
  makeCode: (teamId: number, name: string) => api.post<PairingCode>(`${root(teamId)}/code`, { name }).then(({ data }) => data),
  rename: (teamId: number, id: number, name: string) => api.patch<TagDevice>(`${root(teamId)}/${id}`, { name }),
  revoke: (teamId: number, id: number) => api.post<void>(`${root(teamId)}/${id}/revoke`),
};
