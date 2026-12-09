import { useCallback, useEffect, useMemo, useState } from 'react';
import { Alert, Box, Chip, CircularProgress, Container, Fab, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LibraryBooksIcon from '@mui/icons-material/LibraryBooks';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import CardActionButton from '../../components/CardActionButton';
import BackArrow from '../../components/teams/BackArrow';
import MemberDialog from '../../components/teams/MemberDialog';
import ReferenceDialog from '../../components/teams/library/ReferenceDialog';
import { ReferenceEntry, ReferenceList } from '../../components/teams/library/ReferenceList';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useAuth } from '../../contexts/AuthContext';
import { teamLibraryApi, type LibraryReference } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { filterReferences, REFERENCE_APPLIES_TO, REFERENCE_CATEGORIES, type ReferenceFilter } from '../../utils/teamLibrary';

// ========== CHIP ROW ==========
// One row of small quick-filter chips: outlined when off, filled when on, with the count that choosing
// it would give. The row scrolls sideways rather than wrapping (docs/DESIGN.md "Filter Rows").
function ChipRow({ label, all, options, value, counts, total, onChange }: {
  label: string;
  all: string;
  options: readonly { id: string; label: string }[];
  value: string;
  counts: Record<string, number>;
  total: number;
  onChange: (next: string) => void;
}) {
  return <Box role="group" aria-label={label} sx={{ display: 'flex', alignItems: 'center', gap: 0.75, flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5 }}>
    <Chip size="small" clickable label={`${all} (${total})`} color={value === '' ? 'primary' : 'default'} variant={value === '' ? 'filled' : 'outlined'}
      onClick={() => onChange('')} sx={{ flexShrink: 0 }} />
    {options.filter((option) => counts[option.id] || option.id === value).map((option) => <Chip key={option.id} size="small" clickable
      label={`${option.label} (${counts[option.id] ?? 0})`} color={value === option.id ? 'primary' : 'default'}
      variant={value === option.id ? 'filled' : 'outlined'} onClick={() => onChange(value === option.id ? '' : option.id)} sx={{ flexShrink: 0 }} />)}
  </Box>;
}

// ========== SHARED LIBRARY ==========
// The shared references: public documents from outside ECTLogger that every team can read and pin. Anyone
// may read the list, signed out included. A site admin in admin mode adds, changes and retires entries.
export default function LibraryReferences() {
  const { adminModeOpen } = useAuth();
  const [references, setReferences] = useState<LibraryReference[] | null>(null);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState<ReferenceFilter>({ query: '', category: '', tag: '' });
  const [dialog, setDialog] = useState<'add' | { edit: LibraryReference } | { retire: LibraryReference }>();
  const retiring = useManagementMutation();

  const load = useCallback(() => {
    setError('');
    teamLibraryApi.references().then(({ data }) => setReferences(data)).catch((err) => setError(getErrorMessage(err, 'Could not load the library.')));
  }, []);
  useEffect(load, [load]);

  const byId = useMemo(() => new Map((references ?? []).map((ref) => [ref.id, ref])), [references]);
  const lookup = (id: number) => byId.get(id);
  const matching = filterReferences(references ?? [], filter);

  // Each chip's count is what choosing it would show with the other filters kept.
  const countBy = (skip: 'category' | 'tag', pick: (ref: LibraryReference) => string[]) => {
    const counts: Record<string, number> = {};
    for (const ref of filterReferences(references ?? [], filter, skip)) for (const key of pick(ref)) counts[key] = (counts[key] ?? 0) + 1;
    return counts;
  };

  const retire = (ref: LibraryReference) => void retiring.run('retire', 'Could not retire the reference.', async () => {
    await teamLibraryApi.retireReference(ref.id, ref.version);
    setDialog(undefined);
    load();
  });

  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
    {/* ========== LIST PAGE HEADER ========== */}
    {/* Title on the left; a page under the Teams list has the back arrow before it. */}
    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
        <BackArrow to="/teams" label="Back to Teams" />
        <LibraryBooksIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary' }} />Library
      </Typography>
    </Box>
    <Typography color="text.secondary">Public manuals, task books, plans and forms from other organizations. Each team can pin the ones it uses.</Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {!references && !error && <CircularProgress aria-label="Loading the library" />}
    {references && <>
      {/* ========== SEARCH AND FILTER CHIPS ========== */}
      <Box>
        <AdminFilterBar value={filter.query} onChange={(query) => setFilter((current) => ({ ...current, query }))} placeholder="Search the library…" />
        <Stack spacing={0.5}>
          <ChipRow label="Category" all="All" options={REFERENCE_CATEGORIES} value={filter.category} total={filterReferences(references, filter, 'category').length}
            counts={countBy('category', (ref) => [ref.category])} onChange={(category) => setFilter((current) => ({ ...current, category }))} />
          <ChipRow label="Applies to" all="Anyone" options={REFERENCE_APPLIES_TO} value={filter.tag} total={filterReferences(references, filter, 'tag').length}
            counts={countBy('tag', (ref) => ref.applies_to)} onChange={(tag) => setFilter((current) => ({ ...current, tag }))} />
        </Stack>
      </Box>
      {/* ========== THE ENTRIES ========== */}
      <ReferenceList references={matching} label="Shared references"
        empty={references.length ? 'No references match.' : 'The library has no references yet.'}
        entry={(ref) => <ReferenceEntry key={ref.id} reference={ref} byId={lookup}
          actions={adminModeOpen && <>
            <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${ref.title}`} onClick={() => { retiring.clearError(); setDialog({ edit: ref }); }} />
            <CardActionButton icon={<DeleteOutlineIcon />} label="Retire" color="error" tooltip={`Retire ${ref.title}`} onClick={() => { retiring.clearError(); setDialog({ retire: ref }); }} />
          </>} />} />
    </>}

    {/* ========== FLOATING ACTION BUTTON: a site admin in admin mode adds an entry ========== */}
    {adminModeOpen && <Tooltip title="Add a reference"><Fab color="primary" aria-label="Add a reference" sx={{ position: 'fixed', bottom: 16, right: 16 }}
      onClick={() => setDialog('add')}><AddIcon /></Fab></Tooltip>}

    {/* ========== DIALOGS ========== */}
    {dialog === 'add' && references && <ReferenceDialog others={references} onClose={() => setDialog(undefined)} onSaved={load} />}
    {dialog && typeof dialog === 'object' && 'edit' in dialog && references && <ReferenceDialog reference={dialog.edit} others={references}
      onClose={() => setDialog(undefined)} onSaved={load} />}
    {dialog && typeof dialog === 'object' && 'retire' in dialog && <MemberDialog title={`Retire ${dialog.retire.title}?`} action="Retire" color="error"
      busy={Boolean(retiring.busy)} error={retiring.error} onClose={() => setDialog(undefined)} onSubmit={() => retire(dialog.retire)}
      onReload={() => { setDialog(undefined); load(); }}>
      <Typography>It leaves the shared library. A team that pinned it still shows it, marked as no longer in the shared library.</Typography>
    </MemberDialog>}
  </Stack></Container>;
}
