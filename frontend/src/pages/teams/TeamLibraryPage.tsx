import { useCallback, useEffect, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Button, Chip, CircularProgress, Container, Dialog, DialogActions, DialogContent, DialogTitle, Link, List, ListItem,
  ListItemButton, ListItemText, Paper, Stack, Typography,
} from '@mui/material';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import BackArrow from '../../components/teams/BackArrow';
import GuideKits from '../../components/teams/library/GuideKits';
import LibraryItemDialog from '../../components/teams/library/LibraryItemDialog';
import { taskListSx } from '../../components/teams/library/pageStyles';
import MarkdownRender from '../../components/shared/MarkdownRender';
import { useAuth } from '../../contexts/AuthContext';
import {
  teamApi, teamLibraryApi, type TeamDetail, type TeamLibraryItem, type TeamLibraryItemDetail, type TeamLibraryPageVersion,
  type TeamLibraryPageVersionSummary,
} from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDateTime } from '../../utils/dateUtils';
import { itemStatusLabel, ownerLine, printedDetails, reviewDue, visibilityLabel } from '../../utils/teamLibrary';
import { exportLibraryPagePdf } from '../../utils/teamLibraryPdf';

// ========== AN EARLIER VERSION, READ ONLY ==========
function VersionDialog({ teamId, itemId, version, onClose }: {
  teamId: number;
  itemId: number;
  version: TeamLibraryPageVersionSummary;
  onClose: () => void;
}) {
  const { user } = useAuth();
  const [loaded, setLoaded] = useState<TeamLibraryPageVersion>();
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    teamLibraryApi.pageVersion(teamId, itemId, version.id).then(({ data }) => { if (active) setLoaded(data); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load that version.')); });
    return () => { active = false; };
  }, [teamId, itemId, version.id]);

  return <Dialog open fullWidth maxWidth="md" onClose={onClose} aria-labelledby="library-version-title">
    <DialogTitle id="library-version-title">
      Saved {formatDateTime(version.saved_at, user?.prefer_utc)}{version.saved_by ? ` by ${version.saved_by}` : ''}
    </DialogTitle>
    <DialogContent>
      {error && <Alert severity="error">{error}</Alert>}
      {!loaded && !error && <CircularProgress aria-label="Loading the version" />}
      {loaded && <MarkdownRender content={loaded.body} emptyText="This version is empty." variant="colored" sx={{ overflowWrap: 'anywhere', ...taskListSx }} />}
    </DialogContent>
    <DialogActions><Button variant="outlined" color="inherit" onClick={onClose} sx={{ minHeight: 44 }}>Close</Button></DialogActions>
  </Dialog>;
}

// ========== LIBRARY PAGE ==========
// One Markdown page from a team's library: the page as a reader sees it, a PDF of it, and for library
// editors the Edit button and the list of earlier versions. A checklist is a page of task items.
function PageView({ teamId, itemId }: { teamId: number; itemId: number }) {
  const { user } = useAuth();
  const [team, setTeam] = useState<TeamDetail>();
  const [item, setItem] = useState<TeamLibraryItemDetail>();
  const [others, setOthers] = useState<TeamLibraryItem[]>([]);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const [editing, setEditing] = useState(false);
  const [viewing, setViewing] = useState<TeamLibraryPageVersionSummary>();

  const load = useCallback(() => {
    teamLibraryApi.item(teamId, itemId).then(({ data }) => { setItem(data); setError(''); }).catch((err) => {
      setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'This page is not available.' : getErrorMessage(err, 'Could not load the page.'));
    });
    // The rest of the library names a replacement and fills "Replaced by" in the edit form.
    teamLibraryApi.list(teamId).then(({ data }) => setOthers(data.items)).catch(() => setOthers([]));
  }, [teamId, itemId]);

  useEffect(() => {
    let active = true;
    teamApi.get(teamId).then(({ data }) => { if (active) setTeam(data); }).catch(() => undefined);
    load();
    return () => { active = false; };
  }, [teamId, load]);

  const titleOf = (id: number) => others.find((other) => other.id === id)?.title;
  const status = item ? itemStatusLabel(item, titleOf) : null;
  const replacement = item?.superseded_by_id != null ? others.find((other) => other.id === item.superseded_by_id) : undefined;

  const downloadPdf = async () => {
    if (!item || !team || exporting) return;
    setExporting(true);
    setExportError('');
    try {
      await exportLibraryPagePdf({ team, item, preferUtc: Boolean(user?.prefer_utc) });
    } catch (err) {
      console.error('Failed to export the library page PDF:', err);
      setExportError('Could not make the PDF.');
    } finally {
      setExporting(false);
    }
  };

  // The same facts the PDF prints under the title, then who owns the page.
  const details = item ? [...printedDetails(item), ownerLine(item)].filter(Boolean) : [];

  return <Stack spacing={2}>
    {/* ========== TITLE ROW: back to the library ========== */}
    <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
      <BackArrow to={`/teams/${teamId}/library`} label="Back to the library" />
      {item?.title ?? 'Library page'}
    </Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {!item && !error && <CircularProgress aria-label="Loading the page" />}
    <GuideKits team={teamId} kits={item?.guide_kits} />
    {item && item.kind !== 'page' && <Alert severity="info">This item is not a page. <Link component={RouterLink} to={`/teams/${teamId}/library`}>Back to the library</Link></Alert>}
    {item && item.kind === 'page' && <>
      <Paper component="article" sx={{ p: { xs: 2, sm: 3 } }}>
        <Stack spacing={1.5}>
          {/* ---------- Status and facts ---------- */}
          <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5} alignItems="center">
            {status && (replacement
              ? <Chip size="small" color="warning" label={status} component={RouterLink} to={`/teams/${teamId}/library/${replacement.id}`} clickable />
              : <Chip size="small" color={item.status === 'draft' ? 'default' : 'warning'} variant={item.status === 'draft' ? 'outlined' : 'filled'} label={status} />)}
            {item.actions.edit && <Chip size="small" variant="outlined" label={visibilityLabel(item.visibility)} />}
            {reviewDue(item.review_on) && <Chip size="small" color="warning" variant="outlined" label="Review due" />}
          </Stack>
          {details.length > 0 && <Typography variant="body2" color="text.secondary">{details.join(' · ')}</Typography>}
          {item.description && <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{item.description}</Typography>}
          {/* ---------- Buttons ---------- */}
          <Stack direction="row" useFlexGap flexWrap="wrap" spacing={1}>
            <Button variant="outlined" color="inherit" startIcon={exporting ? <CircularProgress size={20} /> : <PictureAsPdfIcon />} disabled={exporting || !item.body?.trim()}
              onClick={() => void downloadPdf()} sx={{ minHeight: 44 }}>Download PDF</Button>
            {item.actions.edit && <Button variant="contained" color="primary" startIcon={<EditOutlinedIcon />} onClick={() => setEditing(true)} sx={{ minHeight: 44 }}>Edit</Button>}
          </Stack>
          {exportError && <Alert severity="error">{exportError}</Alert>}
        </Stack>
      </Paper>
      {/* ========== THE PAGE ========== */}
      <Paper component="section" aria-label={item.title} sx={{ p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere' }}>
        <MarkdownRender content={item.body ?? ''} emptyText="This page is empty." variant="colored" sx={taskListSx} />
      </Paper>
      {/* ========== EARLIER VERSIONS: library editors only ========== */}
      {item.actions.see_history && item.page_versions && item.page_versions.length > 0 && <Paper component="section" aria-labelledby="earlier-versions" sx={{ p: { xs: 2, sm: 3 } }}>
        <Typography id="earlier-versions" variant="h6" component="h2" sx={{ mb: 1 }}>Earlier versions</Typography>
        <List disablePadding>
          {item.page_versions.map((version, index) => <ListItem key={version.id} disablePadding divider={index < item.page_versions!.length - 1}>
            <ListItemButton onClick={() => setViewing(version)} sx={{ minHeight: 48 }}>
              <ListItemText primary={formatDateTime(version.saved_at, user?.prefer_utc)} secondary={version.saved_by ?? undefined} />
              {version.is_current && <Box component="span"><Chip size="small" variant="outlined" label="Current" /></Box>}
            </ListItemButton>
          </ListItem>)}
        </List>
      </Paper>}
      {viewing && <VersionDialog teamId={teamId} itemId={itemId} version={viewing} onClose={() => setViewing(undefined)} />}
      {editing && <LibraryItemDialog teamId={teamId} kind="page" item={item} items={others} references={[]} canPickPeople={Boolean(team?.actions.see_directory)}
        onClose={() => setEditing(false)} onSaved={load} />}
    </>}
  </Stack>;
}

export default function TeamLibraryPage() {
  const { teamId, itemId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const team = Number(teamId);
  const item = Number(itemId);
  const valid = Number.isSafeInteger(team) && team > 0 && Number.isSafeInteger(item) && item > 0;
  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {valid
      ? <PageView key={`${team}-${item}-${user?.id}-${adminModeOpen}`} teamId={team} itemId={item} />
      : <Alert severity="info">This page is not available.</Alert>}
  </Container>;
}
