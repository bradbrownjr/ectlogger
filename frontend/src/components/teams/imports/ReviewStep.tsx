import { useCallback, useEffect, useState } from 'react';
import { Alert, Box, Button, Chip, CircularProgress, Pagination, Stack, Typography } from '@mui/material';
import FileDownloadOutlinedIcon from '@mui/icons-material/FileDownloadOutlined';
import { teamImportApi, type TeamImportCounts, type TeamImportDetail, type TeamImportRow } from '../../../services/api';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../../utils/teamExport';
import {
  IMPORT_PAGE_SIZE, importCountParts, importError, outcomeFilters, importRowName,
} from '../../../utils/teamImports';
import TeamError from '../TeamError';
import ImportRowCard from './ImportRowCard';

// ========== STEP 3: REVIEW (AND THE ROWS OF A FINISHED IMPORT) ==========
// Counts by outcome as filter chips, then the rows, 50 to a page. A draft lets the importer settle each
// row; a finished import shows what happened. Every decision is a call that returns the batch's new
// version, which goes up to the page (onDecided), and the page of rows is read again because one decision
// can change others (two rows naming the same record). Rows are held in this component's state only.
export default function ReviewStep({ teamId, detail, canDecide, initialFilter, onDecided, onReload }: {
  teamId: number;
  detail: TeamImportDetail;
  /** The viewer may change decisions: a draft, and the viewer may import. */
  canDecide: boolean;
  /** The outcome to show first, such as the rows an undone import kept. */
  initialFilter?: string;
  onDecided: (version: number, counts: TeamImportCounts) => void;
  /** Read the batch again after a stale-version refusal. */
  onReload: () => void;
}) {
  const draft = detail.status === 'draft';
  const [filter, setFilter] = useState(initialFilter ?? '');
  const [page, setPage] = useState(1);
  const [rows, setRows] = useState<TeamImportRow[] | null>(null);
  const [total, setTotal] = useState(0);
  const [expanded, setExpanded] = useState<ReadonlySet<number>>(new Set());
  const [busyRow, setBusyRow] = useState<number | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [suggestedCount, setSuggestedCount] = useState(0);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [problemsBusy, setProblemsBusy] = useState(false);
  const columns = detail.mapping?.columns ?? {};
  const filters = outcomeFilters(detail.counts, detail.status);
  const parts = importCountParts(detail.counts);
  const problemRows = parts.errors + parts.conflicts;
  const pageCount = Math.max(1, Math.ceil(total / IMPORT_PAGE_SIZE));

  // ---------- Read the page of rows again whenever the batch, filter or page changes ----------
  useEffect(() => {
    let active = true;
    teamImportApi.rows(teamId, detail.id, { outcome: filter || undefined, offset: (page - 1) * IMPORT_PAGE_SIZE, limit: IMPORT_PAGE_SIZE })
      .then(({ data }) => { if (active) { setRows(data.rows); setTotal(data.total); } })
      .catch((err) => { if (active) setError(importError(err, 'Could not load the rows.').message); });
    return () => { active = false; };
  }, [teamId, detail.id, detail.version, detail.status, filter, page]);

  // ---------- Whether "Accept all suggested matches" has anything to accept ----------
  // The server preselects a match only for a review row with one suggestion that matched on callsign or email.
  useEffect(() => {
    if (!draft || !canDecide || parts.review === 0) { setSuggestedCount(0); return undefined; }
    let active = true;
    teamImportApi.rows(teamId, detail.id, { outcome: 'review', limit: 200 })
      .then(({ data }) => {
        if (active) setSuggestedCount(data.rows.filter((row) => row.decision === null && row.match_membership_id !== null).length);
      })
      .catch(() => { if (active) setSuggestedCount(0); });
    return () => { active = false; };
  }, [teamId, detail.id, detail.version, draft, canDecide, parts.review]);

  const choose = (next: string) => { setFilter(next); setPage(1); setExpanded(new Set()); };
  const toggle = (id: number) => setExpanded((current) => {
    const next = new Set(current);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  const decide = useCallback(async (row: TeamImportRow, decision: 'accept' | 'skip', match: number | null) => {
    if (busyRow !== null) return;
    setBusyRow(row.id); setError(''); setNotice('');
    try {
      const { data } = await teamImportApi.decideRow(teamId, detail.id, row.id, { version: detail.version, decision, match_membership_id: match });
      onDecided(data.version, data.counts);
    } catch (err) {
      const failure = importError(err, 'Could not save that choice.');
      setError(failure.message);
    } finally {
      setBusyRow(null);
    }
  }, [busyRow, teamId, detail.id, detail.version, onDecided]);

  const acceptSuggested = async () => {
    if (bulkBusy) return;
    setBulkBusy(true); setError(''); setNotice('');
    try {
      const { data } = await teamImportApi.acceptSuggested(teamId, detail.id, detail.version);
      onDecided(data.version, data.counts);
      setNotice(`${data.accepted} ${data.accepted === 1 ? 'match' : 'matches'} accepted.`);
    } catch (err) {
      setError(importError(err, 'Could not accept the matches.').message);
    } finally {
      setBulkBusy(false);
    }
  };

  const downloadProblems = async () => {
    if (problemsBusy) return;
    setProblemsBusy(true); setError('');
    try {
      const response = await teamImportApi.corrections(teamId, detail.id);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], `import-${detail.id}-corrections.csv`));
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the rows with problems.'));
    } finally {
      setProblemsBusy(false);
    }
  };

  return (
    <Stack spacing={2}>
      {error && <TeamError message={error} onReload={onReload} />}
      {notice && <Alert severity="success" onClose={() => setNotice('')}>{notice}</Alert>}

      {/* ========== COUNTS AS FILTER CHIPS ========== */}
      {/* Small chips in one row that scrolls sideways when narrow (DESIGN.md "Filter Rows"). */}
      <Stack direction="row" spacing={1} aria-label="Filter the rows by outcome" role="group" sx={{ flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5, scrollbarWidth: 'thin' }}>
        <Chip clickable size="small" color={filter === '' ? 'primary' : 'default'} variant={filter === '' ? 'filled' : 'outlined'}
          label={`All (${detail.counts.rows ?? 0})`} onClick={() => choose('')} sx={{ flexShrink: 0 }} />
        {filters.map((item) => <Chip key={item.outcome} clickable size="small" color={filter === item.outcome ? 'primary' : 'default'}
          variant={filter === item.outcome ? 'filled' : 'outlined'} label={`${item.label} (${item.count})`}
          onClick={() => choose(filter === item.outcome ? '' : item.outcome)} sx={{ flexShrink: 0 }} />)}
      </Stack>

      {/* ========== BATCH ACTIONS ========== */}
      {((draft && canDecide && suggestedCount > 0) || problemRows > 0) && <Stack direction="row" spacing={1} useFlexGap sx={{
        flexWrap: "wrap"
      }}>
        {draft && canDecide && suggestedCount > 0 && <Button variant="outlined" disabled={bulkBusy || busyRow !== null} onClick={() => void acceptSuggested()}
          startIcon={bulkBusy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Accept all suggested matches</Button>}
        {problemRows > 0 && !detail.purged && <Button variant="outlined" color="inherit" disabled={problemsBusy} onClick={() => void downloadProblems()}
          startIcon={problemsBusy ? <CircularProgress size={20} /> : <FileDownloadOutlinedIcon />} sx={{ minHeight: 44 }}>Download rows with problems</Button>}
      </Stack>}

      {/* ========== ROWS ========== */}
      {rows === null && !error && <CircularProgress aria-label="Loading rows" />}
      {rows !== null && rows.length === 0 && <Typography sx={{
        color: "text.secondary"
      }}>No rows to show.</Typography>}
      {rows !== null && rows.length > 0 && <Stack component="ul" spacing={1} aria-label="Rows of the file" sx={{ listStyle: 'none', p: 0, m: 0 }}>
        {rows.map((row) => <ImportRowCard key={row.id} row={row} name={importRowName(detail.kind, row, detail.headers, columns)} kind={detail.kind} targets={detail.targets} headers={detail.headers} columns={columns}
          draft={draft} canDecide={canDecide} busy={busyRow !== null || bulkBusy} expanded={expanded.has(row.id)}
          onToggle={() => toggle(row.id)} onDecide={(decision, match) => void decide(row, decision, match)} />)}
      </Stack>}
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
        {pageCount > 1
          ? <Pagination size="small" color="primary" count={pageCount} page={page} onChange={(_, next) => { setPage(next); setExpanded(new Set()); }} />
          : <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{total} {total === 1 ? 'row' : 'rows'}</Typography>}
      </Box>
    </Stack>
  );
}
