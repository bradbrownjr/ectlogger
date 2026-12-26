import { useEffect, useState, type ReactNode } from 'react';
import { Box, Chip, Pagination, Stack, Typography } from '@mui/material';
import CompactRow from './CompactRow';
import TitleLink from '../../shared/TitleLink';
import type { LibraryReference } from '../../../services/api';
import { appliesToLabel, libraryDate, pageCountFor, pageOf, referenceFacts, referenceStatusChip } from '../../../utils/teamLibrary';

// ========== SHARED REFERENCE ENTRY AND LIST ==========
// One shared reference: its title (a link to the document, opened in a new tab), who published it, its
// edition, status and programs on two lines, the rest when expanded (CompactRow). The shared page
// (pages/teams/LibraryReferences.tsx) and a team's pinned references (pages/teams/TeamLibrary.tsx)
// both draw it, so an entry reads the same in both.

export interface ReferenceEntryProps {
  reference: LibraryReference;
  /** Another shared reference by id, for "Replaced by {title}". */
  byId: (id: number) => LibraryReference | undefined;
  /** A team's own note about a pinned reference. */
  note?: string | null;
  /** Extra chips after the status (a pin's visibility, say). */
  chips?: ReactNode;
  /** Buttons for someone who may change the entry. */
  actions?: ReactNode;
}

export function ReferenceEntry({ reference, byId, note, chips, actions }: ReferenceEntryProps) {
  const status = referenceStatusChip(reference, (id) => byId(id)?.title);
  const newer = reference.status === 'superseded' && !reference.retired && reference.superseded_by_id != null
    ? byId(reference.superseded_by_id) : undefined;
  const facts = referenceFacts(reference);
  const dates = [reference.published_on && `Published ${libraryDate(reference.published_on)}`,
    reference.last_reviewed_on && `Checked ${libraryDate(reference.last_reviewed_on)}`].filter(Boolean).join(' \u00b7 ');
  const hasDetails = Boolean(dates || reference.description || note);
  return (
    <CompactRow label={reference.title}
      title={<TitleLink href={reference.url} variant="subtitle1" fontWeight="medium">{reference.title}</TitleLink>}
      chips={<>
        {status && (newer
          // "Replaced by {title}" opens the newer entry's document.
          ? <Chip size="small" color={status.color} label={status.label} component="a" clickable href={newer.url}
            target="_blank" rel="noopener noreferrer" />
          : <Chip size="small" color={status.color} label={status.label} variant={status.color === 'default' ? 'outlined' : 'filled'} />)}
        {chips}
      </>}
      facts={(facts || reference.applies_to.length > 0) ? <>
        {facts && <span>{facts}</span>}
        {reference.applies_to.map((tag) => <Chip key={tag} size="small" variant="outlined" label={appliesToLabel(tag)} />)}
      </> : undefined}
      details={hasDetails ? <>
        {dates && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{dates}</Typography>}
        {reference.description && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{reference.description}</Typography>}
        {note && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}><Box component="span" sx={{
          fontWeight: "medium"
        }}>Our note: </Box>{note}</Typography>}
      </> : undefined}
      actions={actions} />
  );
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
  const pageCount = pageCountFor(references.length, PAGE_SIZE);
  // A narrower search can leave the page beyond the end.
  useEffect(() => { if (page > pageCount) setPage(pageCount); }, [page, pageCount]);
  if (!references.length) return (
    <Typography
      sx={{
        color: "text.secondary",
        textAlign: "center",
        py: 2
      }}>{empty}</Typography>
  );
  const shown = pageOf(references, page, PAGE_SIZE);
  return (
    <Stack spacing={1}>
      <Box component="ul" aria-label={label} sx={{ p: 0, m: 0 }}>{shown.map(entry)}</Box>
      {pageCount > 1
        ? <Pagination size="small" color="primary" count={pageCount} page={page} onChange={(_, next) => setPage(next)} aria-label={`${label} pages`} />
        : <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{references.length} {references.length === 1 ? 'reference' : 'references'}</Typography>}
    </Stack>
  );
}
