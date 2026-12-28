import type {
  LibraryReference, LibraryReferenceInput, TeamLibraryAdoption, TeamLibraryItem, TeamLibraryItemDetail, TeamLibraryItemFields,
  TeamLibraryItemKind, TeamLibraryStatus, TeamLibraryVisibility,
} from '../services/api';
import { formatDate } from './dateUtils';
import { localDate } from './teams';

// ========== TEAM LIBRARY HELPERS ==========
// Pure helpers for the Library pages (pages/teams/LibraryReferences.tsx,
// TeamLibrary.tsx, TeamLibraryPage.tsx and components/teams/library/*).
// Keep the codes below in sync with backend/app/teams/constants.py (LIBRARY_*,
// REFERENCE_*) and backend/app/teams/library.py (ALLOWED_TYPES, MAX_FILE_BYTES).

// ========== A TEAM'S OWN ITEMS ==========
// The array order is the order the library is shown in (constants.LIBRARY_CATEGORIES).
export const LIBRARY_CATEGORIES = [
  { id: 'manual', heading: 'Manuals', label: 'Manual' },
  { id: 'procedure', heading: 'Procedures', label: 'Procedure' },
  { id: 'checklist', heading: 'Checklists', label: 'Checklist' },
  { id: 'agreement', heading: 'Agreements', label: 'Agreement' },
  { id: 'form', heading: 'Forms', label: 'Form' },
  { id: 'training', heading: 'Training', label: 'Training' },
  { id: 'site_guide', heading: 'Site guides', label: 'Site guide' },
  { id: 'reference', heading: 'References', label: 'Reference' },
  { id: 'other', heading: 'Other', label: 'Other' },
] as const;

export interface CategoryGroup<T> {
  category: string;
  heading: string;
  items: T[];
}

/** Items under their category heading, in the library's order, skipping empty categories.
 *  Order inside a group is kept as given (the server sorts by sort order, then title). A
 *  category the app does not know goes under Other. */
export function groupByCategory<T extends { category: string }>(items: readonly T[]): CategoryGroup<T>[] {
  const known = new Set<string>(LIBRARY_CATEGORIES.map(({ id }) => id));
  return LIBRARY_CATEGORIES
    .map(({ id, heading }) => ({
      category: id,
      heading,
      items: items.filter((item) => item.category === id || (id === 'other' && !known.has(item.category))),
    }))
    .filter((group) => group.items.length > 0);
}

export const VISIBILITY_LABELS: Record<TeamLibraryVisibility, string> = {
  public: 'Public',
  members: 'Members',
  staff: 'Staff',
};

export const VISIBILITY_CHOICES: readonly { value: TeamLibraryVisibility; label: string; help: string }[] = [
  { value: 'public', label: 'Public', help: "Anyone who can see the team's page" },
  { value: 'members', label: 'Members', help: 'Trainees, active members and reserves' },
  { value: 'staff', label: 'Staff', help: 'Team administrators, roster managers and library editors' },
];

export function visibilityLabel(value: string): string {
  return VISIBILITY_LABELS[value as TeamLibraryVisibility] ?? value;
}

export const KIND_LABELS: Record<TeamLibraryItemKind, string> = {
  file: 'File',
  link: 'Link',
  page: 'Page',
  reference: 'Pinned reference',
};

/** "Draft" for a draft, "Replaced by {title}" for a replaced item, else nothing. A replacement the
 *  viewer cannot read (or that is gone) leaves just "Replaced". */
export function itemStatusLabel(
  item: Pick<TeamLibraryItem, 'status' | 'superseded_by_id'>,
  titleOf: (id: number) => string | undefined,
): string | null {
  if (item.status === 'draft') return 'Draft';
  if (item.status !== 'superseded') return null;
  const newer = item.superseded_by_id != null ? titleOf(item.superseded_by_id) : undefined;
  return newer ? `Replaced by ${newer}` : 'Replaced';
}

// ========== ADOPTED VERSIONS ==========
// Said on the page and in its PDF, so a printed draft can't pass for the version in force.
export const DRAFT_WORDS = 'Draft, not adopted';

/** "Version 2 · Adopted Dec 23, 2026 · Approved by County EMA". Nothing for a first version with no approval
 *  recorded, so an item that was never revised reads as it always has. */
export function adoptionFacts(adoption: TeamLibraryAdoption | null | undefined, preferUtc?: boolean): string[] {
  if (!adoption || (adoption.number === 1 && !adoption.approved_by)) return [];
  return [`Version ${adoption.number}`, adoption.adopted_at && `Adopted ${formatDate(adoption.adopted_at, preferUtc)}`,
    adoption.approved_by && `Approved by ${adoption.approved_by}`].filter((part): part is string => Boolean(part));
}

/** An earlier version's line under its number. */
export function earlierFacts(row: TeamLibraryAdoption, preferUtc?: boolean): string {
  return [row.adopted_at && `Adopted ${formatDate(row.adopted_at, preferUtc)}`, row.adopted_by && `by ${row.adopted_by}`,
    row.effective_on && `Effective ${libraryDate(row.effective_on)}`,
    row.approved_by ? `Approved by ${row.approved_by}` : 'Approval not recorded'].filter(Boolean).join(' \u00b7 ');
}

/** Whether a file item's own page says more than its row: a draft, an approval, or who has read it. */
export function fileHasPage(item: Pick<TeamLibraryItem, 'kind' | 'has_draft' | 'adoption' | 'confirmation' | 'actions'>): boolean {
  return item.kind === 'file' && Boolean(item.has_draft || item.actions.adopt || item.confirmation || item.actions.see_confirmations
    || adoptionFacts(item.adoption).length);
}

/** True once the review date has passed. A review date of today is not yet due ("Review by"). */
export function reviewDue(reviewOn: string | null | undefined, today: string = localDate()): boolean {
  return Boolean(reviewOn) && (reviewOn as string) < today;
}

/** A calendar day as "Dec 9, 2026", the same in every time zone. */
export function libraryDate(value: string | null | undefined): string {
  if (!value) return '';
  const date = new Date(`${value.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
}

/** A file size the way a person reads it: "812 B", "1.4 KB", "20 MB". */
export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '';
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  const units = ['KB', 'MB', 'GB'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  const shown = value >= 10 ? Math.round(value) : Math.round(value * 10) / 10;
  return `${shown} ${units[unit]}`;
}

/** The name a download is saved under. The API sends the name as uploaded; this only makes sure
 *  it is a bare file name (no folder part, no control characters). */
export function libraryDownloadName(name: string | null | undefined): string {
  const bare = (name ?? '').replace(/\\/g, '/').split('/').pop() ?? '';
  // eslint-disable-next-line no-control-regex
  const cleaned = bare.replace(/[\u0000-\u001f\u007f]/g, '').trim();
  return cleaned && cleaned !== '.' && cleaned !== '..' ? cleaned : 'download';
}

// ========== UPLOAD LIMITS ==========
// Mirrors backend/app/teams/library.py. The server decides: its message is shown as sent. These
// only spare a person a long upload that is certain to be refused.
export const MAX_FILE_BYTES = 20 * 1024 * 1024;
export const MAX_REPORT_FILES = 10;
export const FILE_EXTENSIONS = ['pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'txt', 'csv', 'md', 'png', 'jpg', 'jpeg'] as const;
export const FILE_ACCEPT = FILE_EXTENSIONS.map((ext) => `.${ext}`).join(',');
// With the image types named, a phone offers its camera and photos too. HEIC is left out on purpose: Safari then
// hands over a JPEG (https://bugs.webkit.org/show_bug.cgi?id=267277, https://bugs.webkit.org/show_bug.cgi?id=303803).
export const PHOTO_OR_FILE_ACCEPT = `image/jpeg,image/png,${FILE_ACCEPT}`;
export const HEIC_REFUSED = "This photo is in Apple's HEIC format. Save it as a JPEG, then attach that.";
/** An iPhone can keep the .heic name on a photo it has already turned into a JPEG. */
export const namedForItsType = (file: File) => file.type === 'image/jpeg' && !/\.jpe?g$/i.test(file.name)
  ? new File([file], `${file.name.replace(/\.[^.]*$/, '')}.jpg`, { type: file.type }) : file;
export const FILE_TYPE_REFUSED = 'Upload a PDF, office document, text file or image.';
export const FILE_TOO_LARGE = 'The file is larger than 20 MB.';
export const FILE_EMPTY = 'The file is empty.';

/** Why this file would be refused, or null when it may be sent. extensions and refused narrow the
 *  list for an upload that takes fewer types (a training certificate: teamTraining.ts). */
export function fileProblem(name: string, size: number, extensions: readonly string[] = FILE_EXTENSIONS,
  refused: string = FILE_TYPE_REFUSED): string | null {
  const ext = name.includes('.') ? name.slice(name.lastIndexOf('.') + 1).toLowerCase() : '';
  if (ext === 'heic' || ext === 'heif') return HEIC_REFUSED;
  if (!extensions.includes(ext)) return refused;
  if (size > MAX_FILE_BYTES) return FILE_TOO_LARGE;
  if (size === 0) return FILE_EMPTY;
  return null;
}

// ========== SHARED REFERENCES ==========
// constants.REFERENCE_CATEGORIES, in the order the list is shown.
export const REFERENCE_CATEGORIES = [
  { id: 'plan_and_doctrine', label: 'Plans and doctrine' },
  { id: 'task_book', label: 'Task books' },
  { id: 'manual_and_guide', label: 'Manuals and guides' },
  { id: 'form', label: 'Forms' },
  { id: 'training', label: 'Training' },
  { id: 'checklist', label: 'Checklists' },
  { id: 'law_and_regulation', label: 'Laws and regulations' },
  { id: 'example_from_a_team', label: 'Examples from teams' },
  { id: 'other', label: 'Other' },
] as const;

// constants.REFERENCE_APPLIES_TO
export const REFERENCE_APPLIES_TO = [
  { id: 'ares', label: 'ARES' },
  { id: 'races', label: 'RACES' },
  { id: 'auxcomm', label: 'AUXCOMM' },
  { id: 'cert', label: 'CERT' },
  { id: 'skywarn', label: 'SKYWARN' },
  { id: 'ics', label: 'ICS' },
  { id: 'us', label: 'US' },
  { id: 'canada', label: 'Canada' },
  { id: 'maine', label: 'Maine' },
  { id: 'new_hampshire', label: 'New Hampshire' },
] as const;

export const REFERENCE_STATUS_CHOICES = [
  { value: 'current', label: 'Current' },
  { value: 'superseded', label: 'Replaced by a newer one' },
  { value: 'link_broken', label: 'Link not working' },
] as const;

const labelOf = (list: readonly { id: string; label: string }[], id: string) => list.find((entry) => entry.id === id)?.label ?? id;
export const referenceCategoryLabel = (id: string) => labelOf(REFERENCE_CATEGORIES, id);
export const appliesToLabel = (id: string) => labelOf(REFERENCE_APPLIES_TO, id);

export interface ReferenceFilter {
  query: string;
  /** One category id, or '' for all. */
  category: string;
  /** One applies-to tag, or '' for all. */
  tag: string;
}

/** The references that match every word of the search (title, organization, description, edition)
 *  and the chosen category and tag. `skip` leaves one filter out, so a chip's count shows what
 *  choosing it would give. */
export function filterReferences(
  references: readonly LibraryReference[], filter: ReferenceFilter, skip?: 'category' | 'tag',
): LibraryReference[] {
  const words = filter.query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return references.filter((ref) => {
    if (skip !== 'category' && filter.category && ref.category !== filter.category) return false;
    if (skip !== 'tag' && filter.tag && !ref.applies_to.includes(filter.tag)) return false;
    const text = [ref.title, ref.organization, ref.edition, ref.description].filter(Boolean).join(' ').toLocaleLowerCase();
    return words.every((word) => text.includes(word));
  });
}

/** The programs (ARES, CERT, ICS ...) that at least one reference carries, in the list's order, each
 *  with the count choosing it would give under the other filters. A chip for the chosen program stays
 *  even at zero so it can be switched off. */
export function programCounts(
  references: readonly LibraryReference[], filter: ReferenceFilter,
): { id: string; label: string; count: number }[] {
  const pool = filterReferences(references, filter, 'tag');
  return REFERENCE_APPLIES_TO
    .map(({ id, label }) => ({ id, label, count: pool.filter((ref) => ref.applies_to.includes(id)).length }))
    .filter((program) => program.count > 0 || program.id === filter.tag);
}

/** Line 2 of a shared reference's row: who published it and which edition. */
export const referenceFacts = (ref: Pick<LibraryReference, 'organization' | 'edition'>): string =>
  [ref.organization, ref.edition].filter(Boolean).join(' \u00b7 ');

/** One page of a list (1-based), and how many pages the list has (never fewer than one). */
export const pageCountFor = (total: number, size: number): number => Math.max(1, Math.ceil(total / size));
export const pageOf = <T,>(list: readonly T[], page: number, size: number): T[] => list.slice((page - 1) * size, page * size);

/** The shared references a team has pinned, by id. */
export const pinnedReferenceIds = (items: readonly Pick<TeamLibraryItem, 'reference'>[]): Set<number> =>
  new Set(items.flatMap((item) => (item.reference ? [item.reference.id] : [])));

/** What a shared reference's status chip says, or null for a current one. */
export function referenceStatusChip(
  ref: Pick<LibraryReference, 'status' | 'superseded_by_id' | 'retired'>,
  titleOf: (id: number) => string | undefined,
): { label: string; color: 'default' | 'warning' | 'error' } | null {
  if (ref.retired) return { label: 'No longer in the shared library', color: 'default' };
  if (ref.status === 'link_broken') return { label: 'Link not working', color: 'error' };
  if (ref.status === 'superseded') {
    const newer = ref.superseded_by_id != null ? titleOf(ref.superseded_by_id) : undefined;
    return { label: newer ? `Replaced by ${newer}` : 'Replaced', color: 'warning' };
  }
  return null;
}

// The library category a pinned reference is filed under. A pin is shown with the shared
// references, so this only has to be a valid, sensible value.
const PIN_CATEGORY: Record<string, string> = {
  plan_and_doctrine: 'reference',
  task_book: 'training',
  manual_and_guide: 'manual',
  form: 'form',
  training: 'training',
  checklist: 'checklist',
  law_and_regulation: 'reference',
  example_from_a_team: 'reference',
  other: 'other',
};
export const pinnedCategory = (referenceCategory: string): string => PIN_CATEGORY[referenceCategory] ?? 'other';

// ========== REFERENCE FORM ==========
export interface ReferenceDraft {
  title: string;
  organization: string;
  url: string;
  category: string;
  edition: string;
  published_on: string;
  last_reviewed_on: string;
  applies_to: string[];
  description: string;
  status: string;
  superseded_by_id: number | null;
}

export const emptyReferenceDraft = (): ReferenceDraft => ({
  title: '', organization: '', url: '', category: 'manual_and_guide', edition: '', published_on: '',
  last_reviewed_on: '', applies_to: [], description: '', status: 'current', superseded_by_id: null,
});

export const referenceDraftFrom = (ref: LibraryReference): ReferenceDraft => ({
  title: ref.title, organization: ref.organization, url: ref.url, category: ref.category,
  edition: ref.edition ?? '', published_on: ref.published_on ?? '', last_reviewed_on: ref.last_reviewed_on ?? '',
  applies_to: [...ref.applies_to], description: ref.description ?? '', status: ref.status,
  superseded_by_id: ref.superseded_by_id,
});

const blankToNull = (value: string): string | null => (value.trim() === '' ? null : value);

/** The request body for a reference. A newer entry only means something for a replaced one. */
export function referenceInput(draft: ReferenceDraft): LibraryReferenceInput {
  return {
    title: draft.title.trim(),
    organization: draft.organization.trim(),
    url: draft.url.trim(),
    category: draft.category,
    edition: blankToNull(draft.edition)?.trim() ?? null,
    published_on: draft.published_on || null,
    last_reviewed_on: draft.last_reviewed_on || null,
    applies_to: draft.applies_to,
    description: blankToNull(draft.description),
    status: draft.status,
    superseded_by_id: draft.status === 'superseded' ? draft.superseded_by_id : null,
  };
}

// ========== ITEM FORM ==========
export interface ItemDraft {
  title: string;
  category: string;
  description: string;
  edition: string;
  effective_on: string;
  review_on: string;
  owner_membership_id: number | null;
  deputy_membership_id: number | null;
  status: TeamLibraryStatus;
  superseded_by_id: number | null;
  visibility: TeamLibraryVisibility;
  url: string;
  body: string;
  confirm_requested: boolean;
}

/** A new item. A pin is deliberate, so it starts adopted; anything else starts as a draft that only
 *  library editors see until someone adopts it. */
export function emptyItemDraft(kind: TeamLibraryItemKind): ItemDraft {
  return {
    title: '', category: kind === 'page' ? 'checklist' : 'manual', description: '', edition: '', effective_on: '',
    review_on: '', owner_membership_id: null, deputy_membership_id: null,
    status: kind === 'reference' ? 'adopted' : 'draft', superseded_by_id: null, visibility: 'members', url: '', body: '', confirm_requested: false,
  };
}

export const itemDraftFrom = (item: TeamLibraryItemDetail): ItemDraft => ({
  title: item.title, category: item.category, description: item.description ?? '', edition: item.edition ?? '',
  effective_on: item.effective_on ?? '', review_on: item.review_on ?? '',
  owner_membership_id: item.owner?.membership_id ?? null, deputy_membership_id: item.deputy?.membership_id ?? null,
  status: item.status, superseded_by_id: item.superseded_by_id, visibility: item.visibility,
  // A draft waiting beside the page in force is what an editor goes on writing.
  url: item.url ?? '', body: item.draft?.body ?? item.body ?? '', confirm_requested: Boolean(item.confirm_requested),
});

/** The fields every kind of item sends. */
export function itemFields(draft: ItemDraft): TeamLibraryItemFields {
  return {
    title: draft.title.trim(),
    category: draft.category,
    description: blankToNull(draft.description),
    edition: blankToNull(draft.edition)?.trim() ?? null,
    effective_on: draft.effective_on || null,
    review_on: draft.review_on || null,
    owner_membership_id: draft.owner_membership_id,
    deputy_membership_id: draft.deputy_membership_id,
    status: draft.status,
    superseded_by_id: draft.status === 'superseded' ? draft.superseded_by_id : null,
    visibility: draft.visibility,
  };
}

/** Only what changed, for a PATCH. A link's address and a page's text are sent for their own kind. A
 *  pinned reference keeps its category and dates: the form does not show them. */
export function itemPatch(initial: ItemDraft, draft: ItemDraft, kind: TeamLibraryItemKind): Record<string, unknown> {
  const before = itemFields(initial) as unknown as Record<string, unknown>;
  const after = itemFields(draft) as unknown as Record<string, unknown>;
  const shown = kind === 'reference'
    ? ['title', 'description', 'status', 'visibility', 'superseded_by_id']
    : Object.keys(after);
  const patch: Record<string, unknown> = {};
  for (const key of shown) if (before[key] !== after[key]) patch[key] = after[key];
  if (kind === 'link' && initial.url.trim() !== draft.url.trim()) patch.url = draft.url.trim();
  if (kind === 'page' && initial.body !== draft.body) patch.body = draft.body;
  if (initial.confirm_requested !== draft.confirm_requested) patch.confirm_requested = draft.confirm_requested;
  return patch;
}

/** The first thing missing from a form, in the words the server uses, or null. */
export function itemDraftProblem(draft: ItemDraft, kind: TeamLibraryItemKind): string | null {
  if (!draft.title.trim()) return 'Enter a title';
  if (kind === 'link' && !draft.url.trim()) return 'Enter the web address';
  if (kind === 'page' && !draft.body.trim()) return 'Enter the page text';
  return null;
}

// ========== PEOPLE ==========
export function libraryPersonLabel(person: { name?: string | null; callsign?: string | null } | null | undefined): string {
  return person ? [person.name, person.callsign].filter(Boolean).join(' · ') : '';
}

/** "Owner: Name · CALL" with the deputy after it, for whoever may see the directory. */
export function ownerLine(item: Pick<TeamLibraryItem, 'owner' | 'deputy'>): string {
  const parts: string[] = [];
  const owner = libraryPersonLabel(item.owner);
  const deputy = libraryPersonLabel(item.deputy);
  if (owner) parts.push(`Owner: ${owner}`);
  if (deputy) parts.push(`Deputy: ${deputy}`);
  return parts.join(' · ');
}

// ========== PAGES ==========
/** The page's address as a reader types it, without the scheme. */
export function pageAddress(origin: string, teamId: number, itemId: number): string {
  return `${origin.replace(/^https?:\/\//, '')}/teams/${teamId}/library/${itemId}`;
}

/** The facts printed under a page's title, in order: "Edition 3", "Effective Jan 5, 2026", "Review by Jan 5, 2027". */
export function printedDetails(item: Pick<TeamLibraryItem, 'edition' | 'effective_on' | 'review_on'>): string[] {
  const parts: string[] = [];
  if (item.edition) parts.push(`Edition ${item.edition}`);
  if (item.effective_on) parts.push(`Effective ${libraryDate(item.effective_on)}`);
  if (item.review_on) parts.push(`Review by ${libraryDate(item.review_on)}`);
  return parts;
}

/** The page's PDF is built from its saved text; nothing to print for an empty page. */
export const hasPrintableBody = (body: string | null | undefined): boolean => Boolean(body && body.trim());
