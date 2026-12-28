import api, { BACKGROUND_REQUEST_CONFIG, type TeamIdentity } from './api';
import type { AudienceInput, AudienceKind, CalloutPerson } from './teamCallouts';

// ========== TEAM ANNOUNCEMENTS (backend app/teams/announcements.py) ==========
// Something a team tells people, with no answer asked. It can't be changed once sent.

export interface AnnouncementNow {
  id: number; team: TeamIdentity; subject: string; message: string; exercise: boolean; sent_at: string; sent_by: string | null; show_until: string;
}
export interface Announcement extends AnnouncementNow {
  /** Staff only. sending: not tried yet. */
  audience: { kind: AudienceKind; groups: string[]; people: number; emailed: number; sending: number; not_emailed: CalloutPerson[] } | null;
  may_delete: boolean;
}
export interface AnnouncementPage { announcements: Announcement[]; before: number | null; may_send: boolean; timezone: string }
export interface AnnouncementInput { subject: string; message: string; exercise: boolean; show_days: number; audience: AudienceInput }

export const announcementApi = (teamId: number) => {
  const base = `/teams/${teamId}/announcements`;
  return {
    list: (before?: number) => api.get<AnnouncementPage>(base, { params: before ? { before } : undefined }),
    send: (data: AnnouncementInput) => api.post<AnnouncementPage>(base, data),
    remove: (id: number) => api.delete<void>(`${base}/${id}`),
    hide: (id: number) => api.post<void>(`${base}/${id}/hide`),
  };
};
export const announcementsNow = () => api.get<AnnouncementNow[]>('/teams/announcements-now', BACKGROUND_REQUEST_CONFIG);
