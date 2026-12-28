import type { Announcement } from '../services/teamAnnouncements';

// ========== TEAM ANNOUNCEMENTS ==========
// The server's limits (backend schemas.py AnnouncementSend).
export const MESSAGE_MAX = 5000;
export const SHOW_DAYS = [1, 2, 3, 7, 14, 30] as const;

type Audience = NonNullable<Announcement['audience']>;
const people = (n: number) => n === 1 ? '1 person' : `${n} people`;

export const announcedTo = ({ kind, groups, people: n }: Pick<Audience, 'kind' | 'groups' | 'people'>) =>
  `${kind === 'team' ? 'The whole team' : kind === 'units' ? groups.join(', ') : 'Picked by name'}, ${people(n)}`;
/** Emailed is sent, not read. */
export const emailedText = ({ people: n, emailed, sending }: Pick<Audience, 'people' | 'emailed' | 'sending'>) =>
  `Emailed ${emailed} of ${n}.${sending ? ` ${sending} still sending.` : ''}`;
