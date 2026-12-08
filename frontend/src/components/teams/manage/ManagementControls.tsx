import { useState, type ReactNode } from 'react';
import { Alert, Box, Button, CircularProgress, Divider, Pagination, Stack, Typography, type ButtonProps } from '@mui/material';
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

  if (!items.length) return <Typography color="text.secondary">{empty}</Typography>;
  // A short list is read at a glance: search and the count appear past SEARCH_FROM.
  const searchable = items.length > SEARCH_FROM;
  return <Stack spacing={1}>
    {searchable && <AdminFilterBar value={query} onChange={(next) => { setQuery(next); setPage(1); }} placeholder={`Search ${label}…`} />}
    {filtered.length ? <>
      <Stack component="ul" divider={<Divider component="li" />} spacing={1} sx={{ listStyle: 'none', p: 0, m: 0 }}>
        {filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize).map(render)}
      </Stack>
      {pageCount > 1 ? <Pagination size="small" color="primary" count={pageCount} page={currentPage}
        onChange={(_, next) => setPage(next)} aria-label={`${label} pages`} />
        : searchable && <Typography variant="body2" color="text.secondary">{filtered.length} {query.trim() ? `matching “${query.trim()}”` : label}</Typography>}
    </> : <Typography color="text.secondary" textAlign="center">No matches for “{query.trim()}”.</Typography>}
  </Stack>;
}

export const managementRow = {
  display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 1,
  minWidth: 0, overflowWrap: 'anywhere',
} as const;
