import { useState, type ReactNode } from 'react';
import { Alert, Box, Button, CircularProgress, Pagination, Stack, Typography, type ButtonProps } from '@mui/material';
import type { Theme } from '@mui/material/styles';
import AdminFilterBar from '../../admin/AdminFilterBar';
import FormWizardFooter from '../../forms/FormWizardFooter';

export function ManagementButton({ busy, disabled, children, ...props }: ButtonProps & { busy?: boolean }) {
  return <Button {...props} disabled={busy || disabled} sx={{ minHeight: 44, minWidth: 44 }}
    startIcon={busy ? <CircularProgress size={20} color="inherit" /> : props.startIcon}>{children}</Button>;
}

export function ManagementFooter({ busy, dirty, onDiscard }: { busy: boolean; dirty: boolean; onDiscard: () => void }) {
  return <Box component="fieldset" disabled={busy} sx={{ m: 0, p: 0, border: 0, minInlineSize: 0, '& .MuiButton-root': { minHeight: 44, minWidth: 44 } }}>
    <FormWizardFooter cancelLabel="Discard" onCancel={onDiscard}>
      <ManagementButton variant="contained" type="submit" busy={busy} disabled={!dirty}>Save</ManagementButton>
    </FormWizardFooter>
  </Box>;
}

export function ManagementFeedback({ error, label }: { error: string; label: string }) {
  return error ? <Alert severity="error">{error}</Alert> : <CircularProgress aria-label={label} />;
}

// ========== SEARCHABLE MANAGEMENT LISTS ==========
const SEARCH_FROM = 10;

export function ManagementList<T>({ items, label, empty, matches, render }: {
  items: readonly T[];
  label: string;
  empty: string;
  matches: (item: T, query: string) => boolean;
  render: (item: T) => ReactNode;
}) {
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 50;
  const filtered = items.filter((item) => matches(item, query.trim().toLocaleLowerCase()));
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, pageCount);

  if (!items.length) return (
    <Typography sx={{
      color: "text.secondary"
    }}>{empty}</Typography>
  );
  // A short list is read at a glance: search and the count appear past SEARCH_FROM.
  const searchable = items.length > SEARCH_FROM;
  return (
    <Stack spacing={1}>
      {searchable && <AdminFilterBar value={query} onChange={(next) => { setQuery(next); setPage(1); }} placeholder={`Search ${label}…`} />}
      {filtered.length ? <>
        <Stack component="ul" spacing={0.5} sx={stripedRows}>
          {filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize).map(render)}
        </Stack>
        {pageCount > 1 ? <Pagination size="small" color="primary" count={pageCount} page={currentPage}
          onChange={(_, next) => setPage(next)} aria-label={`${label} pages`} />
          : searchable && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{filtered.length} {query.trim() ? `matching “${query.trim()}”` : label}</Typography>}
      </> : <Typography
        sx={{
          color: "text.secondary",
          textAlign: "center"
        }}>No matches for “{query.trim()}”.</Typography>}
    </Stack>
  );
}

export const managementRow = {
  display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 1,
  minWidth: 0, overflowWrap: 'anywhere',
} as const;

// ========== STRIPED ROWS ==========
// A list whose rows wrap or carry their own buttons tints every other row (DESIGN.md "Striped Rows").
// Put it on the list's container (sx={stripedRows}); the rows need no index check, so a filtered or
// reordered list stays striped. The tint is the theme's action.hover, so it works in light and dark.
// A row with its own highlight sets data-highlighted="true" and keeps its background.
export const stripedRows = (theme: Theme) => ({
  listStyle: 'none', p: 0, m: 0,
  '& > *': { px: 1, py: 0.5, borderRadius: 1 },
  '& > :nth-of-type(odd):not([data-highlighted="true"])': { backgroundColor: theme.palette.action.hover },
  // The brand blue is 4.2 to 1 on the tint; one shade darker passes 4.5.
  ...(theme.palette.mode === 'light' && { '& a.MuiLink-root, & .MuiButton-text.MuiButton-colorPrimary, & .MuiButton-outlined.MuiButton-colorPrimary, & .MuiChip-outlined.MuiChip-colorPrimary': { color: theme.palette.primary.dark } }),
});
