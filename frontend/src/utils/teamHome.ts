import type { TeamAgency, TeamAsset, TeamLibraryItem } from '../services/api';
import { reviewDue } from './teamLibrary';

// ========== TEAM HOME TILES ==========
// The one-line status under each tile's title on the team home (pages/teams/TeamHome.tsx).
// What the viewer may see is the server's call; these only word the counts they were sent.

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function rosterTileText(count: number | null | undefined): string {
  return count == null ? 'Who is on the team' : plural(count, 'member', 'members');
}

/** "4 items, 1 review due". Nothing in the library reads as an invitation, not an error. */
export function libraryTileText(items: readonly Pick<TeamLibraryItem, 'review_on'>[] | undefined, today?: string): string {
  if (!items) return 'Manuals, procedures and checklists';
  if (!items.length) return 'No items yet';
  const due = items.filter((item) => reviewDue(item.review_on, today)).length;
  return [plural(items.length, 'item', 'items'), due > 0 && `${due} review due`].filter(Boolean).join(', ');
}

/** "9 items, 1 missing, 2 need repair": current items only, and a flag only when something has one. */
export function equipmentTileText(items: readonly Pick<TeamAsset, 'status' | 'condition' | 'retired'>[] | undefined): string {
  if (!items) return 'Radios, kits and other gear';
  const current = items.filter((item) => !item.retired);
  if (!current.length) return 'No equipment yet';
  const missing = current.filter((item) => item.status === 'missing').length;
  const repair = current.filter((item) => item.status !== 'missing'
    && (item.status === 'out_for_repair' || item.condition === 'needs_repair' || item.condition === 'out_of_service')).length;
  return [plural(current.length, 'item', 'items'), missing > 0 && `${missing} missing`, repair > 0 && `${repair} need repair`]
    .filter(Boolean).join(', ');
}

/** "2 agencies, 5 contacts": agencies not archived, and the contacts at them only when there are any. */
export function agenciesTileText(agencies: readonly Pick<TeamAgency, 'archived' | 'contacts'>[] | undefined): string {
  if (!agencies) return 'Who the team works for';
  const open = agencies.filter((agency) => !agency.archived);
  if (!open.length) return 'None yet';
  const contacts = open.reduce((total, agency) => total + agency.contacts.length, 0);
  return [plural(open.length, 'agency', 'agencies'), contacts > 0 && plural(contacts, 'contact', 'contacts')].filter(Boolean).join(', ');
}

/** "3 open, 1 overdue". */
export function openActionsTileText(open: readonly { overdue: boolean }[] | undefined): string {
  if (!open) return 'What needs doing and who has it';
  if (!open.length) return 'None open';
  const late = open.filter((action) => action.overdue).length;
  return [`${open.length} open`, late > 0 && `${late} overdue`].filter(Boolean).join(', ');
}

/** "2 open now", or the plain description when nothing is. */
export function activitiesTileText(boards: readonly { closed_at: string | null }[] | undefined): string {
  const open = boards?.filter((board) => !board.closed_at).length;
  return open ? `${open} open now` : 'Meetings, drills and activations';
}

export { locationsTileText } from './teamLocations';
