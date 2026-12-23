import { describe, expect, it } from 'vitest';
import {
  adoptionFacts, earlierFacts, fileHasPage, emptyItemDraft, emptyReferenceDraft, fileProblem, FILE_EMPTY, FILE_TOO_LARGE, FILE_TYPE_REFUSED, filterReferences, formatFileSize,
  groupByCategory, itemDraftFrom, itemDraftProblem, itemFields, itemPatch, itemStatusLabel, libraryDate, libraryDownloadName,
  LIBRARY_CATEGORIES, MAX_FILE_BYTES, ownerLine, pageAddress, pinnedCategory, printedDetails, referenceDraftFrom, referenceInput,
  referenceStatusChip, pageCountFor, pageOf, pinnedReferenceIds, programCounts, referenceFacts, reviewDue, visibilityLabel, VISIBILITY_CHOICES,
} from './teamLibrary';
import type { LibraryReference, TeamLibraryAdoption, TeamLibraryItemDetail } from '../services/api';

const reference = (extra: Partial<LibraryReference> = {}): LibraryReference => ({
  id: 1, title: 'ARES Task Book', organization: 'ARRL', url: 'https://example.org/task-book.pdf', category: 'task_book',
  edition: 'v3.0', published_on: null, last_reviewed_on: '2026-12-09', applies_to: ['ares', 'us'], description: 'Skills a volunteer is signed off on.',
  status: 'current', superseded_by_id: null, retired: false, updated_at: null, version: 1, ...extra,
});

const adoption = (extra: Partial<TeamLibraryAdoption> = {}): TeamLibraryAdoption => ({
  version_id: 9, number: 1, adopted_at: null, effective_on: null, approved_by: null, adopted_by: null, ...extra,
});

const detail = (extra: Partial<TeamLibraryItemDetail> = {}): TeamLibraryItemDetail => ({
  id: 5, kind: 'page', title: 'Go kit check', category: 'checklist', description: null, url: null, reference: null, edition: '2',
  effective_on: '2026-01-05', review_on: '2027-01-05', owner: { membership_id: 7, name: 'Pat Doe', callsign: 'W1AW' }, deputy: null,
  status: 'adopted', superseded_by_id: null, visibility: 'members', sort_order: 0, file: null, created_at: '2026-12-01T00:00:00+00:00',
  updated_at: null, version: 3, body: '- [ ] Radio', page_versions: null, files: null, draft: null, earlier: null,
  adoption: adoption(), has_draft: false, confirm_requested: false, confirmation: null,
  actions: { edit: true, delete: true, replace_file: false, see_history: true, adopt: false, confirm: false, see_confirmations: false }, ...extra,
});

describe('groupByCategory', () => {
  const items = [
    { id: 1, category: 'checklist' }, { id: 2, category: 'manual' }, { id: 3, category: 'checklist' }, { id: 4, category: 'mystery' },
    { id: 5, category: 'other' },
  ];
  it('puts groups in the library order and skips empty categories', () => {
    expect(groupByCategory(items).map((group) => group.category)).toEqual(['manual', 'checklist', 'other']);
  });
  it('keeps the order the items came in inside a group', () => {
    expect(groupByCategory(items)[1].items.map((item) => item.id)).toEqual([1, 3]);
  });
  it('files a category it does not know under Other', () => {
    expect(groupByCategory(items)[2].items.map((item) => item.id)).toEqual([4, 5]);
  });
  it('names the headings as the library shows them', () => {
    expect(LIBRARY_CATEGORIES.map(({ heading }) => heading)).toEqual([
      'Manuals', 'Procedures', 'Checklists', 'Agreements', 'Forms', 'Training', 'Site guides', 'References', 'Other',
    ]);
  });
  it('returns nothing for no items', () => {
    expect(groupByCategory([])).toEqual([]);
  });
});

describe('visibility', () => {
  it('labels each choice', () => {
    expect(visibilityLabel('public')).toBe('Public');
    expect(visibilityLabel('members')).toBe('Members');
    expect(visibilityLabel('staff')).toBe('Staff');
  });
  it('explains each choice in the words the form shows', () => {
    expect(VISIBILITY_CHOICES.map((choice) => choice.help)).toEqual([
      "Anyone who can see the team's page",
      'Trainees, active members and reserves',
      'Team administrators, roster managers and library editors',
    ]);
  });
});

describe('itemStatusLabel', () => {
  const titles = new Map([[9, 'Go kit check v2']]);
  const titleOf = (id: number) => titles.get(id);
  it('says Draft for a draft', () => {
    expect(itemStatusLabel({ status: 'draft', superseded_by_id: null }, titleOf)).toBe('Draft');
  });
  it('names the replacement', () => {
    expect(itemStatusLabel({ status: 'superseded', superseded_by_id: 9 }, titleOf)).toBe('Replaced by Go kit check v2');
  });
  it('says Replaced when the replacement is unknown or missing', () => {
    expect(itemStatusLabel({ status: 'superseded', superseded_by_id: 4 }, titleOf)).toBe('Replaced');
    expect(itemStatusLabel({ status: 'superseded', superseded_by_id: null }, titleOf)).toBe('Replaced');
  });
  it('says nothing for an adopted item', () => {
    expect(itemStatusLabel({ status: 'adopted', superseded_by_id: null }, titleOf)).toBeNull();
  });
});

describe('reviewDue', () => {
  it('is due once the review date has passed', () => {
    expect(reviewDue('2026-12-08', '2026-12-09')).toBe(true);
  });
  it('is not due on the review date itself or before it', () => {
    expect(reviewDue('2026-12-09', '2026-12-09')).toBe(false);
    expect(reviewDue('2027-01-01', '2026-12-09')).toBe(false);
  });
  it('is never due without a review date', () => {
    expect(reviewDue(null, '2026-12-09')).toBe(false);
    expect(reviewDue('', '2026-12-09')).toBe(false);
    expect(reviewDue(undefined, '2026-12-09')).toBe(false);
  });
});

describe('libraryDate', () => {
  it('shows a calendar day the same in every time zone', () => {
    expect(libraryDate('2026-12-09')).toBe('Dec 9, 2026');
    expect(libraryDate('2026-01-01')).toBe('Jan 1, 2026');
  });
  it('is empty when there is no date', () => {
    expect(libraryDate(null)).toBe('');
    expect(libraryDate('')).toBe('');
  });
  it('hands back text it cannot read', () => {
    expect(libraryDate('soon')).toBe('soon');
  });
});

describe('formatFileSize', () => {
  it('reads bytes, kilobytes and megabytes', () => {
    expect(formatFileSize(0)).toBe('0 B');
    expect(formatFileSize(812)).toBe('812 B');
    expect(formatFileSize(1024)).toBe('1 KB');
    expect(formatFileSize(1434)).toBe('1.4 KB');
    expect(formatFileSize(250 * 1024)).toBe('250 KB');
    expect(formatFileSize(5.5 * 1024 * 1024)).toBe('5.5 MB');
    expect(formatFileSize(MAX_FILE_BYTES)).toBe('20 MB');
  });
  it('is empty for a size that cannot be real', () => {
    expect(formatFileSize(-1)).toBe('');
    expect(formatFileSize(Number.NaN)).toBe('');
  });
});

describe('libraryDownloadName', () => {
  it('keeps the name as uploaded', () => {
    expect(libraryDownloadName('ARES Plan (July 2025).pdf')).toBe('ARES Plan (July 2025).pdf');
    expect(libraryDownloadName('Résumé de réseau.docx')).toBe('Résumé de réseau.docx');
  });
  it('drops any folder part', () => {
    expect(libraryDownloadName('../../etc/passwd')).toBe('passwd');
    expect(libraryDownloadName('C:\\Users\\me\\plan.pdf')).toBe('plan.pdf');
  });
  it('drops control characters', () => {
    expect(libraryDownloadName('plan\u0000\n.pdf')).toBe('plan.pdf');
  });
  it('falls back when nothing usable is left', () => {
    expect(libraryDownloadName('')).toBe('download');
    expect(libraryDownloadName(null)).toBe('download');
    expect(libraryDownloadName('..')).toBe('download');
    expect(libraryDownloadName('folder/')).toBe('download');
  });
});

describe('fileProblem', () => {
  it('accepts a listed type within the limit, whatever the case', () => {
    expect(fileProblem('plan.pdf', 1000)).toBeNull();
    expect(fileProblem('Plan.PDF', MAX_FILE_BYTES)).toBeNull();
    expect(fileProblem('photo.jpeg', 10)).toBeNull();
  });
  it('refuses a type that is not listed, or no extension', () => {
    expect(fileProblem('setup.exe', 10)).toBe(FILE_TYPE_REFUSED);
    expect(fileProblem('page.html', 10)).toBe(FILE_TYPE_REFUSED);
    expect(fileProblem('README', 10)).toBe(FILE_TYPE_REFUSED);
  });
  it('refuses a file over 20 MB and an empty one', () => {
    expect(fileProblem('plan.pdf', MAX_FILE_BYTES + 1)).toBe(FILE_TOO_LARGE);
    expect(fileProblem('plan.pdf', 0)).toBe(FILE_EMPTY);
  });
});

describe('filterReferences', () => {
  const refs = [
    reference(),
    reference({ id: 2, title: 'Maine ARES Plan', organization: 'Maine ARES', category: 'plan_and_doctrine', applies_to: ['ares', 'maine'], description: null, edition: null }),
    reference({ id: 3, title: 'ICS 213', organization: 'FEMA', category: 'form', applies_to: ['ics'], description: 'General message form', edition: null }),
  ];
  const none = { query: '', category: '', tag: '' };
  it('keeps everything with no filter', () => {
    expect(filterReferences(refs, none)).toHaveLength(3);
  });
  it('matches every word, ignoring case, across title, organization, description and edition', () => {
    expect(filterReferences(refs, { ...none, query: 'ares plan' }).map((r) => r.id)).toEqual([2]);
    expect(filterReferences(refs, { ...none, query: 'fema FORM' }).map((r) => r.id)).toEqual([3]);
    expect(filterReferences(refs, { ...none, query: 'v3.0' }).map((r) => r.id)).toEqual([1]);
  });
  it('narrows by category and by tag', () => {
    expect(filterReferences(refs, { ...none, category: 'form' }).map((r) => r.id)).toEqual([3]);
    expect(filterReferences(refs, { ...none, tag: 'ares' }).map((r) => r.id)).toEqual([1, 2]);
    expect(filterReferences(refs, { ...none, category: 'plan_and_doctrine', tag: 'ares' }).map((r) => r.id)).toEqual([2]);
  });
  it('can leave one filter out, to count what a chip would give', () => {
    const filter = { query: '', category: 'form', tag: 'ares' };
    expect(filterReferences(refs, filter)).toEqual([]);
    expect(filterReferences(refs, filter, 'category').map((r) => r.id)).toEqual([1, 2]);
    expect(filterReferences(refs, filter, 'tag').map((r) => r.id)).toEqual([3]);
  });
});

describe('referenceStatusChip', () => {
  const titleOf = (id: number) => (id === 2 ? 'ARES Task Book v4' : undefined);
  it('has no chip for a current reference', () => {
    expect(referenceStatusChip(reference(), titleOf)).toBeNull();
  });
  it('says the link is not working', () => {
    expect(referenceStatusChip(reference({ status: 'link_broken' }), titleOf)).toEqual({ label: 'Link not working', color: 'error' });
  });
  it('names the newer entry for a replaced one', () => {
    expect(referenceStatusChip(reference({ status: 'superseded', superseded_by_id: 2 }), titleOf))
      .toEqual({ label: 'Replaced by ARES Task Book v4', color: 'warning' });
    expect(referenceStatusChip(reference({ status: 'superseded', superseded_by_id: 99 }), titleOf)?.label).toBe('Replaced');
  });
  it('marks a pin whose reference was retired, ahead of any other status', () => {
    expect(referenceStatusChip(reference({ retired: true, status: 'link_broken' }), titleOf))
      .toEqual({ label: 'No longer in the shared library', color: 'default' });
  });
});

describe('pinnedCategory', () => {
  it('maps every shared category to a library category', () => {
    const library = new Set(LIBRARY_CATEGORIES.map(({ id }) => id as string));
    for (const id of ['plan_and_doctrine', 'task_book', 'manual_and_guide', 'form', 'training', 'checklist', 'law_and_regulation', 'example_from_a_team', 'other']) {
      expect(library.has(pinnedCategory(id))).toBe(true);
    }
    expect(pinnedCategory('task_book')).toBe('training');
    expect(pinnedCategory('unknown')).toBe('other');
  });
});

describe('referenceInput', () => {
  it('sends blanks as null and trims the text fields', () => {
    const draft = { ...emptyReferenceDraft(), title: ' Plan ', organization: 'ARRL', url: ' https://example.org ', edition: '  ', description: '' };
    expect(referenceInput(draft)).toMatchObject({ title: 'Plan', url: 'https://example.org', edition: null, description: null, published_on: null, last_reviewed_on: null });
  });
  it('sends the newer entry only for a replaced reference', () => {
    expect(referenceInput({ ...emptyReferenceDraft(), status: 'current', superseded_by_id: 4 }).superseded_by_id).toBeNull();
    expect(referenceInput({ ...emptyReferenceDraft(), status: 'superseded', superseded_by_id: 4 }).superseded_by_id).toBe(4);
  });
  it('round-trips a reference through the form', () => {
    expect(referenceInput(referenceDraftFrom(reference()))).toMatchObject({ title: 'ARES Task Book', applies_to: ['ares', 'us'], edition: 'v3.0' });
  });
});

describe('item form', () => {
  it('starts a new file, link or page as a draft, and a pin as adopted', () => {
    expect(emptyItemDraft('file').status).toBe('draft');
    expect(emptyItemDraft('page').status).toBe('draft');
    expect(emptyItemDraft('reference').status).toBe('adopted');
  });
  it('sends blanks as null and a replacement only for a replaced item', () => {
    const draft = { ...emptyItemDraft('link'), title: ' Net script ', superseded_by_id: 3, status: 'adopted' as const };
    expect(itemFields(draft)).toMatchObject({ title: 'Net script', description: null, edition: null, effective_on: null, superseded_by_id: null });
    expect(itemFields({ ...draft, status: 'superseded' }).superseded_by_id).toBe(3);
  });
  it('reads a saved item back into the form', () => {
    expect(itemDraftFrom(detail())).toMatchObject({ title: 'Go kit check', owner_membership_id: 7, deputy_membership_id: null, body: '- [ ] Radio', edition: '2' });
  });
  it('asks for what each kind needs', () => {
    expect(itemDraftProblem(emptyItemDraft('page'), 'page')).toBe('Enter a title');
    expect(itemDraftProblem({ ...emptyItemDraft('link'), title: 'X' }, 'link')).toBe('Enter the web address');
    expect(itemDraftProblem({ ...emptyItemDraft('page'), title: 'X' }, 'page')).toBe('Enter the page text');
    expect(itemDraftProblem({ ...emptyItemDraft('page'), title: 'X', body: 'text' }, 'page')).toBeNull();
    expect(itemDraftProblem({ ...emptyItemDraft('file'), title: 'X' }, 'file')).toBeNull();
  });

  describe('itemPatch', () => {
    const initial = itemDraftFrom(detail());
    it('is empty when nothing changed', () => {
      expect(itemPatch(initial, { ...initial }, 'page')).toEqual({});
    });
    it('sends only what changed', () => {
      expect(itemPatch(initial, { ...initial, title: 'Go kit check v2', visibility: 'staff' }, 'page')).toEqual({ title: 'Go kit check v2', visibility: 'staff' });
    });
    it('sends a page body only when it changed, and a link address only for a link', () => {
      expect(itemPatch(initial, { ...initial, body: '- [x] Radio' }, 'page')).toEqual({ body: '- [x] Radio' });
      expect(itemPatch(initial, { ...initial, url: 'https://example.org' }, 'page')).toEqual({});
      expect(itemPatch(itemDraftFrom(detail({ kind: 'link', url: 'https://a.example' })), { ...initial, url: ' https://b.example ' }, 'link').url).toBe('https://b.example');
    });
    it('clears the replacement when the status goes back to adopted', () => {
      const replaced = itemDraftFrom(detail({ status: 'superseded', superseded_by_id: 9 }));
      expect(itemPatch(replaced, { ...replaced, status: 'adopted' }, 'page')).toEqual({ status: 'adopted', superseded_by_id: null });
    });
    it('sends only the fields a pinned reference shows', () => {
      const pin = itemDraftFrom(detail({ kind: 'reference' }));
      expect(itemPatch(pin, { ...pin, description: 'Use the 2025 edition', edition: 'ignored', category: 'manual' }, 'reference')).toEqual({ description: 'Use the 2025 edition' });
    });
  });
});

describe('people', () => {
  it('names the owner and deputy', () => {
    expect(ownerLine(detail())).toBe('Owner: Pat Doe · W1AW');
    expect(ownerLine(detail({ deputy: { membership_id: 8, name: null, callsign: 'K1ABC' } }))).toBe('Owner: Pat Doe · W1AW · Deputy: K1ABC');
  });
  it('says nothing when the viewer may not see the roster', () => {
    expect(ownerLine(detail({ owner: null }))).toBe('');
  });
});

describe('page print details', () => {
  it('lists edition, effective and review dates in order', () => {
    expect(printedDetails(detail())).toEqual(['Edition 2', 'Effective Jan 5, 2026', 'Review by Jan 5, 2027']);
  });
  it('leaves out what is not known', () => {
    expect(printedDetails(detail({ edition: null, effective_on: null }))).toEqual(['Review by Jan 5, 2027']);
    expect(printedDetails(detail({ edition: null, effective_on: null, review_on: null }))).toEqual([]);
  });
  it('writes the page address without the scheme', () => {
    expect(pageAddress('https://app.ectlogger.us', 4, 12)).toBe('app.ectlogger.us/teams/4/library/12');
    expect(pageAddress('http://localhost:3000', 4, 12)).toBe('localhost:3000/teams/4/library/12');
  });
});

describe('shared library list helpers', () => {
  const refs = [
    reference({ id: 1, applies_to: ['ares', 'us'], organization: 'ARRL', edition: 'v3.0' }),
    reference({ id: 2, applies_to: ['cert'], organization: 'FEMA', edition: null }),
    reference({ id: 3, applies_to: ['ares', 'ics'], title: 'Net guide', organization: '', edition: '2' }),
  ];
  const none = { query: '', category: '', tag: '' };
  it('lists only programs that appear, in the list order, with counts', () => {
    expect(programCounts(refs, none)).toEqual([
      { id: 'ares', label: 'ARES', count: 2 }, { id: 'cert', label: 'CERT', count: 1 }, { id: 'ics', label: 'ICS', count: 1 }, { id: 'us', label: 'US', count: 1 },
    ]);
  });
  it('counts under the search but ignores the chosen program, and keeps the chosen chip', () => {
    expect(programCounts(refs, { query: 'net guide', category: '', tag: 'cert' })).toEqual([
      { id: 'ares', label: 'ARES', count: 1 }, { id: 'cert', label: 'CERT', count: 0 }, { id: 'ics', label: 'ICS', count: 1 },
    ]);
  });
  it('filters by program', () => {
    expect(filterReferences(refs, { ...none, tag: 'ares' }).map((ref) => ref.id)).toEqual([1, 3]);
  });
  it('builds line 2 from publisher and edition, skipping blanks', () => {
    expect(referenceFacts(refs[0])).toBe('ARRL · v3.0');
    expect(referenceFacts(refs[1])).toBe('FEMA');
    expect(referenceFacts(refs[2])).toBe('2');
  });
  it('pages a list, never fewer than one page', () => {
    const list = Array.from({ length: 60 }, (_, i) => i);
    expect(pageCountFor(60, 25)).toBe(3);
    expect(pageCountFor(0, 25)).toBe(1);
    expect(pageOf(list, 3, 25)).toHaveLength(10);
    expect(pageOf(list, 1, 25)[0]).toBe(0);
  });
  it('collects pinned reference ids', () => {
    const items = [{ reference: { id: 4 } }, { reference: null }, { reference: { id: 9 } }] as never;
    expect([...pinnedReferenceIds(items)]).toEqual([4, 9]);
  });
});

describe('adopted versions', () => {
  it('says nothing for an item that was never revised or approved', () => {
    expect(adoptionFacts(null)).toEqual([]);
    expect(adoptionFacts(adoption())).toEqual([]);
    expect(adoptionFacts(adoption({ adopted_at: '2026-12-23T15:00:00+00:00', adopted_by: 'W1AW' }))).toEqual([]);
  });
  it('names the version, the day and who approved it', () => {
    expect(adoptionFacts(adoption({ number: 2, adopted_at: '2026-12-23T15:00:00+00:00', approved_by: 'County EMA' }), true)[2]).toBe('Approved by County EMA');
    expect(adoptionFacts(adoption({ approved_by: 'County EMA' }))).toEqual(['Version 1', 'Approved by County EMA']);
    expect(adoptionFacts(adoption({ number: 2 }))).toEqual(['Version 2']);
    expect(earlierFacts(adoption({ effective_on: '2026-01-05' }))).toBe('Effective Jan 5, 2026 \u00b7 Approval not recorded');
  });
  it('edits the waiting draft, and sends only a changed text', () => {
    const waiting = detail({ draft: { number: 2, body: 'New', file: null, updated_at: '2026-12-23T15:00:00+00:00', updated_by: null } });
    const before = itemDraftFrom(waiting);
    expect(before.body).toBe('New');
    expect(itemPatch(before, { ...before, title: 'Renamed' }, 'page')).toEqual({ title: 'Renamed' });
    expect(itemPatch(before, { ...before, confirm_requested: true }, 'page')).toEqual({ confirm_requested: true });
  });
  it('gives a file its own page only once there is something to show on it', () => {
    const file = detail({ kind: 'file' });
    expect(fileHasPage(file)).toBe(false);
    expect(fileHasPage({ ...file, has_draft: true })).toBe(true);
    expect(fileHasPage({ ...file, confirmation: { confirmed_at: null, number: null, recorded_by: null } })).toBe(true);
    expect(fileHasPage({ ...file, adoption: adoption({ number: 2 }) })).toBe(true);
    expect(fileHasPage({ ...file, kind: 'page', has_draft: true })).toBe(false);
  });
});
