import { useEffect, useState, type ReactNode } from 'react';
import { Box, Chip, Link, Pagination, Stack, Typography } from '@mui/material';
import type { LibraryReference } from '../../../services/api';
import { appliesToLabel, libraryDate, referenceCategoryLabel, referenceStatusChip } from '../../../utils/teamLibrary';

// ========== SHARED REFERENCE ENTRY AND LIST ==========
// One shared reference: its title (a link to the document, opened in a new tab), who published it, its
// edition and dates, status, tags and description. The shared page (pages/teams/LibraryReferences.tsx)
// and each team's Shared references section (pages/teams/TeamLibrary.tsx) both draw it, so an entry
// reads the same in both; `compact` is the team page's shorter form. Rows are outlined cards on a
// phone and a divided list from md up, as TeamNets.tsx draws its rows.

export interface ReferenceEntryProps {
  reference: LibraryReference;
  /** Another shared reference by id, for "Replaced by {title}". */
  byId: (id: number) => LibraryReference | undefined;
  /** Compact form: a two-line description and no category chip. */
  compact?: boolean;
  /** A team's own note about a pinned reference. */
  note?: string | null;
  /** Extra chips after the status and tags (a pin's visibility, say). */
  chips?: ReactNode;
  /** Buttons for someone who may change the entry. */
  actions?: ReactNode;
}

export function ReferenceEntry({ reference, byId, compact, note, chips, actions }: ReferenceEntryProps) {
  const status = referenceStatusChip(reference, (id) => byId(id)?.title);
  const newer = reference.status === 'superseded' && !reference.retired && reference.superseded_by_id != null
    ? byId(reference.superseded_by_id) : undefined;
  const facts = [reference.organization, reference.edition, reference.published_on && `Published ${libraryDate(reference.published_on)}`].filter(Boolean).join(' · ');
  return <Box component="li" sx={{
    listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 0.75, minWidth: 0, overflowWrap: 'anywhere',
    border: { xs: 1, md: 0 }, borderBottom: 1, borderColor: 'divider', borderRadius: { xs: 1, md: 0 },
    mb: { xs: 1, md: 0 }, px: { xs: 1.5, md: 0 }, py: 1.5,
  }}>
    {/* ---------- Title, then who published it ---------- */}
    <Box>
      <Link href={reference.url} target="_blank" rel="noopener noreferrer" variant="subtitle1" fontWeight="medium">{reference.title}</Link>
      {facts && <Typography variant="body2" color="text.secondary">{facts}</Typography>}
    </Box>
    {/* ---------- Status, category and tags ---------- */}
    <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5} alignItems="center">
      {status && (newer
        // "Replaced by {title}" opens the newer entry's document.
        ? <Chip size="small" color={status.color} label={status.label} component="a" clickable href={newer.url}
          target="_blank" rel="noopener noreferrer" />
        : <Chip size="small" color={status.color} label={status.label} variant={status.color === 'default' ? 'outlined' : 'filled'} />)}
      {!compact && <Chip size="small" variant="outlined" label={referenceCategoryLabel(reference.category)} />}
      {reference.applies_to.map((tag) => <Chip key={tag} size="small" variant="outlined" label={appliesToLabel(tag)} />)}
      {chips}
    </Stack>
    {reference.last_reviewed_on && <Typography variant="body2" color="text.secondary">Checked {libraryDate(reference.last_reviewed_on)}</Typography>}
    {reference.description && <Typography variant="body2" sx={{
      whiteSpace: 'pre-wrap',
      ...(compact ? { display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' } : {}),
    }}>{reference.description}</Typography>}
    {note && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}><Box component="span" fontWeight="medium">Our note: </Box>{note}</Typography>}
    {actions && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mx: -0.5 }}>{actions}</Box>}
  </Box>;
}

// ---------- A list of entries, with page buttons once it is long ----------
const PAGE_SIZE = 25;

export function ReferenceList({ references, entry, empty, label }: {
  references: readonly LibraryReference[];
  entry: (reference: LibraryReference) => ReactNode;
  empty: string;
  label: string;
}) {
  const [page, setPage] = useState(1);
  const pageCount = Math.max(1, Math.ceil(references.length / PAGE_SIZE));
  // A narrower search can leave the page beyond the end.
  useEffect(() => { if (page > pageCount) setPage(pageCount); }, [page, pageCount]);
  if (!references.length) return <Typography color="text.secondary" textAlign="center" sx={{ py: 2 }}>{empty}</Typography>;
  const shown = references.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  return <Stack spacing={1}>
    <Box component="ul" aria-label={label} sx={{ p: 0, m: 0 }}>{shown.map(entry)}</Box>
    {pageCount > 1
      ? <Pagination size="small" color="primary" count={pageCount} page={page} onChange={(_, next) => setPage(next)} aria-label={`${label} pages`} />
      : <Typography variant="body2" color="text.secondary">{references.length} {references.length === 1 ? 'reference' : 'references'}</Typography>}
  </Stack>;
}
