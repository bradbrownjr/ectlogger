import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Chip, CircularProgress, Container, Fab, Link, ListItemIcon, ListItemText, Menu, MenuItem, Paper, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArticleOutlinedIcon from '@mui/icons-material/ArticleOutlined';
import BookmarkBorderIcon from '@mui/icons-material/BookmarkBorder';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import LinkIcon from '@mui/icons-material/Link';
import PostAddIcon from '@mui/icons-material/PostAdd';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import CardActionButton from '../../components/CardActionButton';
import BackArrow from '../../components/teams/BackArrow';
import LibraryItemDialog from '../../components/teams/library/LibraryItemDialog';
import QuickStartDialog from '../../components/teams/library/QuickStartDialog';
import LibraryItemRow from '../../components/teams/library/LibraryItemRow';
import ReplaceFileDialog from '../../components/teams/library/ReplaceFileDialog';
import { ReferenceEntry } from '../../components/teams/library/ReferenceList';
import useLibraryDownload from '../../components/teams/library/useLibraryDownload';
import MemberDialog from '../../components/teams/MemberDialog';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { teamLibraryApi, type LibraryReference, type TeamDetail, type TeamLibraryItem, type TeamLibraryItemKind, type TeamLibraryList } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { groupByCategory } from '../../utils/teamLibrary';
import VisibilityChip from '../../components/teams/library/VisibilityChip';

const panelPadding = { p: { xs: 2, sm: 3 } };

type Dialog =
  | { type: 'add'; kind: TeamLibraryItemKind }
  | { type: 'quick-start' }
  | { type: 'edit'; item: TeamLibraryItem }
  | { type: 'replace'; item: TeamLibraryItem }
  | { type: 'remove'; item: TeamLibraryItem };

// ========== TEAM LIBRARY ==========
// A team's own materials, grouped by category, and the shared references the team pinned. The whole
// shared catalogue lives on /teams/library. What a viewer sees is the server's call: each item comes back only when the viewer may
// read it, and its `actions` say which buttons to draw. Editors (`may_edit`) also get the Add button.
function LibraryPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [library, setLibrary] = useState<TeamLibraryList>();
  const [references, setReferences] = useState<LibraryReference[]>();
  const [error, setError] = useState('');
  const [referenceError, setReferenceError] = useState('');
  const [dialog, setDialog] = useState<Dialog>();
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const removal = useManagementMutation();
  const files = useLibraryDownload(teamId);

  // ---------- Reading the library again after a change ----------
  const loadLibrary = useCallback(() => {
    teamLibraryApi.list(teamId).then(({ data }) => setLibrary(data)).catch((err) => setError(getErrorMessage(err, 'Could not load the library.')));
  }, [teamId]);

  useEffect(() => {
    let active = true;
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (!active) return;
      setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    loadLibrary();
    // The shared list is a second request: a failure there leaves the team's own materials readable.
    teamLibraryApi.references().then(({ data }) => { if (active) setReferences(data); })
      .catch((err) => { if (active) setReferenceError(getErrorMessage(err, 'Could not load the shared references.')); });
    return () => { active = false; };
  }, [readTeam, teamId, loadLibrary]);

  const items = library?.items ?? [];
  const titles = useMemo(() => new Map(items.map((item) => [item.id, item.title])), [items]);
  const referencesById = useMemo(() => new Map((references ?? []).map((ref) => [ref.id, ref])), [references]);
  const materials = items.filter((item) => item.kind !== 'reference');
  const pinned = items.filter((item) => item.kind === 'reference' && item.reference);
  const mayEdit = Boolean(library?.may_edit);

  const remove = (item: TeamLibraryItem) => void removal.run('remove', 'Could not remove the item.', async () => {
    await teamLibraryApi.removeItem(teamId, item.id, item.version!);
    setDialog(undefined);
    loadLibrary();
  });

  const pick = (kind: TeamLibraryItemKind) => { setMenu(null); setDialog({ type: 'add', kind }); };
  const closeDialog = () => setDialog(undefined);

  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the team ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        Library
        {!hasBar && team && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {files.error && <Alert severity="error" onClose={files.clearError}>{files.error}</Alert>}
      {!library && !error && <CircularProgress aria-label="Loading the library" />}
      {team?.archived && <Alert severity="info">This team is archived. Its library can be read but not changed.</Alert>}

      {library && <>
        {/* ========== OUR MATERIALS ========== */}
        <Paper component="section" aria-labelledby="our-materials" sx={panelPadding}>
          <Typography id="our-materials" variant="h6" component="h2" sx={{ mb: 1 }}>Our materials</Typography>
          {materials.length === 0 && <Typography sx={{
            color: "text.secondary"
          }}>
            {mayEdit ? 'Nothing here yet. Use the Add button to upload a file, add a link or write a page.' : 'Nothing here yet.'}
          </Typography>}
          {/* One heading per category, in the library's order. */}
          <Stack spacing={2}>
            {groupByCategory(materials).map((group) => <Box key={group.category} component="section" aria-label={group.heading}>
              <Typography
                variant="subtitle1"
                component="h3"
                sx={{
                  color: "text.secondary",
                  mb: 0.5
                }}>{group.heading}</Typography>
              <Box component="ul" sx={{ p: 0, m: 0 }}>
                {group.items.map((item) => <LibraryItemRow key={item.id} teamId={teamId} item={item} titleOf={(id) => titles.get(id)}
                  busyFileId={files.busyId} onDownload={(row) => { if (row.file) void files.download(row.id, row.file); }}
                  onEdit={(row) => { removal.clearError(); setDialog({ type: 'edit', item: row }); }}
                  onReplace={(row) => setDialog({ type: 'replace', item: row })}
                  onRemove={(row) => { removal.clearError(); setDialog({ type: 'remove', item: row }); }} />)}
              </Box>
            </Box>)}
          </Stack>
        </Paper>

        {/* ========== PINNED SHARED REFERENCES ========== */}
        {/* Only what this team pinned; the whole catalogue is on its own page. Hidden when nothing is pinned. */}
        {pinned.length > 0 && <Paper component="section" aria-labelledby="shared-references" sx={panelPadding}>
          <Typography id="shared-references" variant="h6" component="h2" sx={{ mb: 1 }}>Shared references</Typography>
          <Box component="ul" aria-label="Pinned for this team" sx={{ p: 0, m: 0 }}>
            {pinned.map((item) => item.reference && <ReferenceEntry key={item.id} reference={item.reference} byId={(id) => referencesById.get(id)}
              note={item.description}
              chips={<>
                {item.status === 'draft' && <Chip size="small" variant="outlined" label="Draft" />}
                {item.actions.edit && <VisibilityChip visibility={item.visibility} />}
              </>}
              actions={(item.actions.edit || item.actions.delete) && <>
                {item.actions.edit && <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${item.title}`} onClick={() => { removal.clearError(); setDialog({ type: 'edit', item }); }} />}
                {item.actions.delete && <CardActionButton icon={<DeleteOutlineIcon />} label="Remove" color="error" tooltip={`Remove ${item.title}`} onClick={() => { removal.clearError(); setDialog({ type: 'remove', item }); }} />}
              </>} />)}
          </Box>
        </Paper>}
        {referenceError && <Alert severity="error">{referenceError}</Alert>}
        {/* ---------- One line to the rest; an editor pins from there ---------- */}
        <Typography>
          <Link component={RouterLink} to={mayEdit ? `/teams/library?team=${teamId}` : '/teams/library'}
            sx={{ color: (theme) => theme.palette.mode === 'light' ? 'primary.dark' : undefined }}>More in the shared library</Link>
        </Typography>

        {/* ========== FLOATING ACTION BUTTON: editors add something ========== */}
        {mayEdit && <>
          <Tooltip title="Add to the library"><Fab color="primary" aria-label="Add to the library" aria-haspopup="menu" sx={{ position: 'fixed', bottom: 16, right: 16 }}
            onClick={(event) => setMenu(event.currentTarget)}><AddIcon /></Fab></Tooltip>
          <Menu anchorEl={menu} open={Boolean(menu)} onClose={() => setMenu(null)} anchorOrigin={{ vertical: 'top', horizontal: 'right' }} transformOrigin={{ vertical: 'bottom', horizontal: 'right' }}>
            <MenuItem onClick={() => pick('file')} sx={{ minHeight: 44 }}><ListItemIcon><UploadFileIcon /></ListItemIcon><ListItemText>Upload a file</ListItemText></MenuItem>
            <MenuItem onClick={() => pick('link')} sx={{ minHeight: 44 }}><ListItemIcon><LinkIcon /></ListItemIcon><ListItemText>Add a link</ListItemText></MenuItem>
            <MenuItem onClick={() => pick('page')} sx={{ minHeight: 44 }}><ListItemIcon><ArticleOutlinedIcon /></ListItemIcon><ListItemText>Write a page</ListItemText></MenuItem>
            <MenuItem onClick={() => { setMenu(null); setDialog({ type: 'quick-start' }); }} sx={{ minHeight: 44 }}><ListItemIcon><PostAddIcon /></ListItemIcon><ListItemText>Start a quick-start plan</ListItemText></MenuItem>
            <MenuItem onClick={() => pick('reference')} sx={{ minHeight: 44 }}><ListItemIcon><BookmarkBorderIcon /></ListItemIcon><ListItemText>Pin a shared reference</ListItemText></MenuItem>
          </Menu>
        </>}

        {/* ========== DIALOGS ========== */}
        {dialog?.type === 'add' && <LibraryItemDialog teamId={teamId} kind={dialog.kind} items={items} references={references ?? []}
          canPickPeople={Boolean(team?.actions.see_directory)} onClose={closeDialog} onSaved={loadLibrary} />}
        {dialog?.type === 'quick-start' && <QuickStartDialog teamId={teamId} onClose={closeDialog} />}
        {dialog?.type === 'edit' && <LibraryItemDialog teamId={teamId} kind={dialog.item.kind} item={dialog.item} items={items} references={references ?? []}
          canPickPeople={Boolean(team?.actions.see_directory)} onClose={closeDialog} onSaved={loadLibrary} />}
        {dialog?.type === 'replace' && <ReplaceFileDialog teamId={teamId} item={dialog.item} onClose={closeDialog} onSaved={loadLibrary} />}
        {dialog?.type === 'remove' && <MemberDialog title={`Remove ${dialog.item.title}?`} action="Remove" color="error" busy={Boolean(removal.busy)} error={removal.error}
          onClose={closeDialog} onSubmit={() => remove(dialog.item)} onReload={() => { closeDialog(); loadLibrary(); }}>
          <Typography>It is deleted for everyone on the team, with its earlier versions.</Typography>
        </MemberDialog>}
      </>}
    </Stack>
  );
}

export default function TeamLibrary() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <LibraryPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
