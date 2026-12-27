import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link as RouterLink, useSearchParams } from 'react-router-dom';
import { Alert, Box, Chip, CircularProgress, Container, Fab, Link, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import BookmarkBorderIcon from '@mui/icons-material/BookmarkBorder';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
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
import { teamApi, teamLibraryApi, type LibraryReference } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { emptyItemDraft, itemFields, pinnedCategory, filterReferences, pinnedReferenceIds, programCounts, type ReferenceFilter } from '../../utils/teamLibrary';

// ========== PROGRAM CHIPS ==========
// One row of small quick-filter chips for the programs in the data (ARES, CERT, ICS ...): outlined when
// off, filled when on, each with the count choosing it would give. The row scrolls sideways rather
// than wrapping (docs/DESIGN.md "Filter Rows").
function ProgramChips({ programs, total, value, onChange }: {
  programs: { id: string; label: string; count: number }[];
  total: number;
  value: string;
  onChange: (next: string) => void;
}) {
  return <Box role="group" aria-label="Program" sx={{ display: 'flex', alignItems: 'center', gap: 0.75, flexWrap: 'nowrap', overflowX: 'auto', pb: 0.5 }}>
    <Chip size="small" clickable label={`All (${total})`} color={value === '' ? 'primary' : 'default'} variant={value === '' ? 'filled' : 'outlined'}
      onClick={() => onChange('')} sx={{ flexShrink: 0 }} />
    {programs.map((program) => <Chip key={program.id} size="small" clickable label={`${program.label} (${program.count})`}
      color={value === program.id ? 'primary' : 'default'} variant={value === program.id ? 'filled' : 'outlined'}
      onClick={() => onChange(value === program.id ? '' : program.id)} sx={{ flexShrink: 0 }} />)}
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
  const [searchParams] = useSearchParams();

  const load = useCallback(() => {
    setError('');
    teamLibraryApi.references().then(({ data }) => setReferences(data)).catch((err) => setError(getErrorMessage(err, 'Could not load the library.')));
  }, []);
  useEffect(load, [load]);

  const byId = useMemo(() => new Map((references ?? []).map((ref) => [ref.id, ref])), [references]);
  const lookup = (id: number) => byId.get(id);
  const matching = filterReferences(references ?? [], filter);

  const programs = programCounts(references ?? [], filter);

  // ---------- Pinning for a team: /teams/library?team=ID from a team's library page ----------
  // Offered only when that team's library says the viewer may edit it.
  const teamId = Number(searchParams.get('team'));
  const [pinTeam, setPinTeam] = useState<{ id: number; name: string; pinned: Set<number> }>();
  const pinning = useManagementMutation();
  const loadPins = useCallback(() => {
    if (!Number.isSafeInteger(teamId) || teamId < 1) return;
    Promise.all([teamApi.get(teamId), teamLibraryApi.list(teamId)]).then(([{ data: team }, { data: library }]) => {
      setPinTeam(library.may_edit && !team.archived ? { id: teamId, name: team.name, pinned: pinnedReferenceIds(library.items) } : undefined);
    }).catch(() => setPinTeam(undefined));
  }, [teamId]);
  useEffect(loadPins, [loadPins]);

  const pin = (ref: LibraryReference) => pinTeam && void pinning.run('pin', 'Could not pin the reference.', async () => {
    const fields = { ...itemFields({ ...emptyItemDraft('reference'), title: ref.title, category: pinnedCategory(ref.category) }) };
    await teamLibraryApi.addItem(pinTeam.id, { ...fields, kind: 'reference', reference_id: ref.id });
    loadPins();
  });

  const retire = (ref: LibraryReference) => void retiring.run('retire', 'Could not retire the reference.', async () => {
    await teamLibraryApi.retireReference(ref.id, ref.version);
    setDialog(undefined);
    load();
  });

  return (
    <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}><Stack spacing={2}>
      {/* ========== LIST PAGE HEADER ========== */}
      {/* Title on the left; a page under the Teams list has the back arrow before it. */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1 }}>
          <BackArrow to="/teams" label="Back to Teams" />
          <LibraryBooksIcon sx={{ fontSize: { xs: 24, sm: 32 }, color: 'text.primary' }} />Shared library
        </Typography>
      </Box>
      <Typography sx={{
        color: "text.secondary"
      }}>Public manuals, task books, plans and forms from other organizations. Each team can pin the ones it uses.</Typography>
      {pinTeam && <Alert severity="info">Pinning for {pinTeam.name}. <Link component={RouterLink} to={`/teams/${pinTeam.id}/library`}>Back to its library</Link></Alert>}
      {pinning.error && <Alert severity="error" onClose={pinning.clearError}>{pinning.error}</Alert>}
      {error && <Alert severity="error">{error}</Alert>}
      {!references && !error && <CircularProgress aria-label="Loading the library" />}
      {references && <>
        {/* ========== SEARCH AND FILTER CHIPS ========== */}
        <Box>
          <AdminFilterBar value={filter.query} onChange={(query) => setFilter((current) => ({ ...current, query }))} placeholder="Search the shared library…" />
          <ProgramChips programs={programs} total={filterReferences(references, filter, 'tag').length} value={filter.tag}
            onChange={(tag) => setFilter((current) => ({ ...current, tag }))} />
        </Box>
        {/* ========== THE ENTRIES ========== */}
        <ReferenceList references={matching} label="Shared references"
          empty={references.length ? 'No references match.' : 'The library has no references yet.'}
          entry={(ref) => <ReferenceEntry key={ref.id} reference={ref} byId={lookup}
            actions={(adminModeOpen || pinTeam) && <>
              {pinTeam && !pinTeam.pinned.has(ref.id) && !ref.retired && <CardActionButton icon={<BookmarkBorderIcon />} label="Pin" tooltip={`Pin ${ref.title} for ${pinTeam.name}`}
                disabled={Boolean(pinning.busy)} onClick={() => pin(ref)} />}
              {pinTeam?.pinned.has(ref.id) && <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  alignSelf: 'center',
                  px: 0.5
                }}>Pinned for {pinTeam.name}</Typography>}
              {adminModeOpen && <>
              <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${ref.title}`} onClick={() => { retiring.clearError(); setDialog({ edit: ref }); }} />
              <CardActionButton icon={<DeleteOutlineIcon />} label="Retire" color="error" tooltip={`Retire ${ref.title}`} onClick={() => { retiring.clearError(); setDialog({ retire: ref }); }} />
              </>}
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
    </Stack></Container>
  );
}
