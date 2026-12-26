import { useCallback, useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Button, Checkbox, Chip, CircularProgress, Container, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, Link,
  List, ListItem, ListItemButton, ListItemText, Paper, Stack, TextField, Typography,
} from '@mui/material';
import DownloadIcon from '@mui/icons-material/Download';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import GuideKits from '../../components/teams/library/GuideKits';
import LibraryItemDialog from '../../components/teams/library/LibraryItemDialog';
import { taskListSx } from '../../components/teams/library/pageStyles';
import ReadAndUnderstood from '../../components/teams/library/ReadAndUnderstood';
import ReplaceFileDialog from '../../components/teams/library/ReplaceFileDialog';
import useLibraryDownload from '../../components/teams/library/useLibraryDownload';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import MemberDialog from '../../components/teams/MemberDialog';
import { MemberDateField } from '../../components/teams/MemberFields';
import MarkdownRender from '../../components/shared/MarkdownRender';
import { useAuth } from '../../contexts/AuthContext';
import {
  teamApi, teamLibraryApi, type TeamDetail, type TeamLibraryAdoption, type TeamLibraryItem, type TeamLibraryItemDetail, type TeamLibraryPageVersion,
  type TeamLibraryPageVersionSummary,
} from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { formatShortDateTime } from '../../utils/dateUtils';
import {
  adoptionFacts, DRAFT_WORDS, earlierFacts, formatFileSize, itemStatusLabel, ownerLine, printedDetails, reviewDue, visibilityLabel,
} from '../../utils/teamLibrary';
import { exportLibraryPagePdf } from '../../utils/teamLibraryPdf';
import { localDate } from '../../utils/teams';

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
      Saved {formatShortDateTime(version.saved_at, user?.prefer_utc)}{version.saved_by ? ` by ${version.saved_by}` : ''}
    </DialogTitle>
    <DialogContent>
      {error && <Alert severity="error">{error}</Alert>}
      {!loaded && !error && <CircularProgress aria-label="Loading the version" />}
      {loaded && <MarkdownRender content={loaded.body} emptyText="This version is empty." variant="colored" sx={{ overflowWrap: 'anywhere', ...taskListSx }} imagesAsText />}
    </DialogContent>
    <DialogActions><Button variant="outlined" color="inherit" onClick={onClose} sx={{ minHeight: 44 }}>Close</Button></DialogActions>
  </Dialog>;
}

// ========== AN EARLIER ADOPTED VERSION OF A PAGE, READ ONLY ==========
function AdoptedDialog({ teamId, itemId, version, onClose }: {
  teamId: number;
  itemId: number;
  version: TeamLibraryAdoption;
  onClose: () => void;
}) {
  const { user } = useAuth();
  const [body, setBody] = useState<string>();
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    teamLibraryApi.adoptedText(teamId, itemId, version.version_id).then(({ data }) => { if (active) setBody(data.body); })
      .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not load that version.')); });
    return () => { active = false; };
  }, [teamId, itemId, version.version_id]);

  return (
    <Dialog open fullWidth maxWidth="md" onClose={onClose} aria-labelledby="library-adopted-title">
      <DialogTitle id="library-adopted-title">Version {version.number}</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5}>
          <Alert severity="warning">This is an earlier version. It is no longer in force.</Alert>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{earlierFacts(version, user?.prefer_utc)}</Typography>
          {error && <Alert severity="error">{error}</Alert>}
          {body === undefined && !error && <CircularProgress aria-label="Loading the version" />}
          {body !== undefined && <MarkdownRender content={body} emptyText="This version is empty." variant="colored" sx={{ overflowWrap: 'anywhere', ...taskListSx }} imagesAsText />}
        </Stack>
      </DialogContent>
      <DialogActions><Button variant="outlined" color="inherit" onClick={onClose} sx={{ minHeight: 44 }}>Close</Button></DialogActions>
    </Dialog>
  );
}

// ========== ADOPT ==========
function AdoptDialog({ teamId, item, onClose, onSaved, onReload }: {
  teamId: number;
  item: TeamLibraryItemDetail;
  onClose: () => void;
  onSaved: (item: TeamLibraryItemDetail) => void;
  onReload: () => void;
}) {
  const [approvedBy, setApprovedBy] = useState('');
  // The item's own date is what its first version is effective from; a later version gets its own.
  const [effective, setEffective] = useState(item.adoption ? localDate() : item.effective_on ?? '');
  const [askAgain, setAskAgain] = useState(false);
  const { busy, error, run } = useManagementMutation();
  const submit = () => void run('adopt', 'Could not adopt the draft.', async () => {
    const { data } = await teamLibraryApi.adopt(teamId, item.id, {
      version: item.version!, approved_by: approvedBy.trim() || null, effective_on: effective || null, ask_again: askAgain,
    });
    onSaved(data);
  });
  const readers = item.visibility === 'staff' ? 'Team staff' : item.visibility === 'public' ? 'Anyone who can see the team' : 'Members';
  return (
    <MemberDialog title={`Adopt ${item.title}?`} action="Adopt" color="success" busy={Boolean(busy)} error={error} onClose={onClose} onSubmit={submit} onReload={onReload}>
      <Typography>{readers} will read this version.{item.adoption ? ` Version ${item.adoption.number} moves to Earlier adopted versions.` : ''}</Typography>
      <TextField label="Approved by" value={approvedBy} fullWidth autoFocus disabled={Boolean(busy)} placeholder="Name and agency" helperText="Members see this. Optional."
        onChange={(event) => setApprovedBy(event.target.value)} slotProps={{
        htmlInput: { maxLength: 200 }
      }} />
      <MemberDateField label="Effective date" value={effective} disabled={Boolean(busy)} onChange={(event) => setEffective(event.target.value)} />
      {/* Only for an item that asks members to confirm: whether what they said of the last version still counts. */}
      {item.confirm_requested && <FormControlLabel label="Ask everyone to confirm again" sx={{ minHeight: 44 }}
        control={<Checkbox checked={askAgain} disabled={Boolean(busy)} onChange={(event) => setAskAgain(event.target.checked)} />} />}
    </MemberDialog>
  );
}

// ========== LIBRARY PAGE ==========
// One page or file from a team's library. A page reads here and as a PDF; a file downloads. What shows is
// the version in force. Library editors also read the draft beside it (?view=draft), adopt or discard it,
// and open earlier versions. A checklist is a page of task items.
function PageView({ teamId, itemId }: { teamId: number; itemId: number }) {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [team, setTeam] = useState<TeamDetail>();
  const [item, setItem] = useState<TeamLibraryItemDetail>();
  usePageName(item?.title);
  const [others, setOthers] = useState<TeamLibraryItem[]>([]);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const [dialog, setDialog] = useState<'edit' | 'replace' | 'adopt' | 'discard'>();
  const [viewing, setViewing] = useState<TeamLibraryPageVersionSummary>();
  const [adoptedView, setAdoptedView] = useState<TeamLibraryAdoption>();
  const files = useLibraryDownload(teamId);
  const removal = useManagementMutation();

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

  // ---------- Which text or file this is: the one in force, or the draft beside it ----------
  const versioned = item?.kind === 'page' || item?.kind === 'file';
  const beside = item?.draft && params.get('view') === 'draft' ? item.draft : null;
  const isDraft = Boolean(beside) || item?.status === 'draft';
  const body = beside ? beside.body : item?.body;
  const file = beside ? beside.file : item?.file;
  const show = (draft: boolean) => setParams(draft ? { view: 'draft' } : {}, { replace: true });

  const downloadPdf = async () => {
    if (!item || !team || exporting) return;
    setExporting(true);
    setExportError('');
    try {
      await exportLibraryPagePdf({
        // The effective date is the adopted version's, not the draft's.
        team, item: { ...item, body: body ?? '', effective_on: beside ? null : item.effective_on }, preferUtc: Boolean(user?.prefer_utc),
        draft: isDraft, version: isDraft ? [] : adoptionFacts(item.adoption, user?.prefer_utc),
      });
    } catch (err) {
      console.error('Failed to export the library page PDF:', err);
      setExportError('Could not make the PDF.');
    } finally {
      setExporting(false);
    }
  };

  // ---------- Changes ----------
  const saved = (data: TeamLibraryItemDetail) => { setItem(data); setDialog(undefined); show(false); };
  const reload = () => { setDialog(undefined); removal.clearError(); load(); };
  const discard = () => item && void removal.run('discard', 'Could not discard the draft.', async () =>
    saved((await teamLibraryApi.discardDraft(teamId, itemId, item.version!)).data));

  // The same facts the PDF prints under the title, then who owns the page.
  const details = item ? [...(isDraft ? [] : adoptionFacts(item.adoption, user?.prefer_utc)),
    ...printedDetails(beside ? { ...item, effective_on: null } : item), ownerLine(item)].filter(Boolean) : [];
  const button = { minHeight: 44 };

  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the library ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        <BackArrow to={`/teams/${teamId}/library`} label="Back to the library" />
        {item?.title ?? 'Library page'}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {files.error && <Alert severity="error" onClose={files.clearError}>{files.error}</Alert>}
      {!item && !error && <CircularProgress aria-label="Loading the page" />}
      <GuideKits team={teamId} kits={item?.guide_kits} />
      {item && !versioned && <Alert severity="info">This item is not a page. <Link component={RouterLink} to={`/teams/${teamId}/library`}>Back to the library</Link></Alert>}
      {item && versioned && <>
        {/* ========== DRAFT OR IN FORCE: library editors only, since nobody else is sent a draft ========== */}
        {/* The draft beside a version in force. */}
        {beside && <Alert severity="warning" action={<Button color="inherit" onClick={() => show(false)} sx={button}>View adopted</Button>}>
          {DRAFT_WORDS}. Version {item.adoption?.number} stays in force until this is adopted.
        </Alert>}
        {/* Never adopted, or taken back to draft. */}
        {item.status === 'draft' && <Alert severity="warning">{DRAFT_WORDS}. Members can&apos;t see it until it is adopted.</Alert>}
        {/* The version in force, while a draft waits. */}
        {item.draft && !beside && <Alert severity="info" action={<Button color="inherit" onClick={() => show(true)} sx={button}>View draft</Button>}>
          A newer draft has been started. This version stays in force until the draft is adopted.
        </Alert>}
        <Paper component="article" sx={{ p: { xs: 2, sm: 3 } }}>
          <Stack spacing={1.5}>
            {/* ---------- Status and facts ---------- */}
            <Stack
              direction="row"
              useFlexGap
              spacing={0.5}
              sx={{
                flexWrap: "wrap",
                alignItems: "center"
              }}>
              {/* A draft is named by the notice above. */}
              {status && item.status !== 'draft' && (replacement
                ? <Chip size="small" color="warning" label={status} component={RouterLink} to={`/teams/${teamId}/library/${replacement.id}`} clickable />
                : <Chip size="small" color="warning" label={status} />)}
              {item.actions.edit && <Chip size="small" variant="outlined" label={visibilityLabel(item.visibility)} />}
              {reviewDue(item.review_on) && <Chip size="small" color="warning" variant="outlined" label="Review due" />}
            </Stack>
            {details.length > 0 && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{details.join(' · ')}</Typography>}
            {beside && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              Draft saved {formatShortDateTime(beside.updated_at, user?.prefer_utc)}{beside.updated_by ? ` by ${beside.updated_by}` : ''}
            </Typography>}
            {item.description && <Typography sx={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{item.description}</Typography>}
            {file && <Typography sx={{ overflowWrap: 'anywhere' }}>{file.file_name} ({formatFileSize(file.size)})</Typography>}
            {/* ---------- Buttons ---------- */}
            <Stack direction="row" useFlexGap spacing={1} sx={{
              flexWrap: "wrap"
            }}>
              {item.kind === 'page' && <Button variant="outlined" color="inherit" startIcon={exporting ? <CircularProgress size={20} /> : <PictureAsPdfIcon />} disabled={exporting || !body?.trim()}
                onClick={() => void downloadPdf()} sx={button}>Download PDF</Button>}
              {file && <Button variant="outlined" color="inherit" startIcon={files.busyId === file.id ? <CircularProgress size={20} /> : <DownloadIcon />} disabled={files.busyId !== null}
                onClick={() => void files.download(itemId, file)} sx={button}>Download</Button>}
              {item.actions.replace_file && <Button variant="outlined" startIcon={<SwapHorizIcon />} onClick={() => setDialog('replace')} sx={button}>Replace file</Button>}
              {item.actions.edit && <Button variant={isDraft ? 'outlined' : 'contained'} color="primary" startIcon={<EditOutlinedIcon />} onClick={() => setDialog('edit')} sx={button}>Edit</Button>}
              {/* On the draft only, so whoever adopts it has it in front of them. */}
              {item.actions.adopt && beside && <Button variant="outlined" color="error" onClick={() => { removal.clearError(); setDialog('discard'); }} sx={button}>Discard draft</Button>}
              {item.actions.adopt && isDraft && <Button variant="contained" color="success" onClick={() => setDialog('adopt')} sx={button}>Adopt</Button>}
            </Stack>
            {exportError && <Alert severity="error">{exportError}</Alert>}
          </Stack>
        </Paper>
        {/* ========== THE PAGE ========== */}
        {item.kind === 'page' && <Paper component="section" aria-label={item.title} sx={{ p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere' }}>
          <MarkdownRender content={body ?? ''} emptyText="This page is empty." variant="colored" sx={taskListSx} imagesAsText />
        </Paper>}
        {/* ========== READ AND UNDERSTOOD: about the version in force, so not beside a draft ========== */}
        {!isDraft && <ReadAndUnderstood teamId={teamId} item={item} onChanged={setItem} onReload={load} />}
        {/* ========== EARLIER ADOPTED VERSIONS: library editors only ========== */}
        {item.earlier && item.earlier.length > 0 && <Paper component="section" aria-labelledby="earlier-adopted" sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography id="earlier-adopted" variant="h6" component="h2" sx={{ mb: 1 }}>Earlier adopted versions</Typography>
          <List disablePadding>
            {item.earlier.map((row, index) => <ListItem key={row.version_id} disablePadding divider={index < item.earlier!.length - 1}>
              <ListItemButton disabled={item.kind === 'file' && !row.file} sx={{ minHeight: 48 }}
                onClick={() => (item.kind === 'page' ? setAdoptedView(row) : row.file && void files.download(itemId, row.file))}>
                <ListItemText primary={`Version ${row.number}`} secondary={[earlierFacts(row, user?.prefer_utc), row.file?.file_name].filter(Boolean).join(' · ')}
                  sx={{ overflowWrap: 'anywhere' }} />
              </ListItemButton>
            </ListItem>)}
          </List>
        </Paper>}
        {/* ========== SAVED TEXTS: library editors only ========== */}
        {item.actions.see_history && item.page_versions && item.page_versions.length > 0 && <Paper component="section" aria-labelledby="earlier-versions" sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography id="earlier-versions" variant="h6" component="h2" sx={{ mb: 1 }}>{item.earlier?.length ? 'Saved texts' : 'Earlier versions'}</Typography>
          <List disablePadding>
            {item.page_versions.map((version, index) => <ListItem key={version.id} disablePadding divider={index < item.page_versions!.length - 1}>
              <ListItemButton onClick={() => setViewing(version)} sx={{ minHeight: 48 }}>
                <ListItemText primary={formatShortDateTime(version.saved_at, user?.prefer_utc)} secondary={version.saved_by ?? undefined} />
                {version.is_current && <Box component="span"><Chip size="small" variant="outlined" label="Current" /></Box>}
              </ListItemButton>
            </ListItem>)}
          </List>
        </Paper>}
        {/* ========== DIALOGS ========== */}
        {viewing && <VersionDialog teamId={teamId} itemId={itemId} version={viewing} onClose={() => setViewing(undefined)} />}
        {adoptedView && <AdoptedDialog teamId={teamId} itemId={itemId} version={adoptedView} onClose={() => setAdoptedView(undefined)} />}
        {dialog === 'edit' && <LibraryItemDialog teamId={teamId} kind={item.kind} item={item} items={others} references={[]} canPickPeople={Boolean(team?.actions.see_directory)}
          onClose={() => setDialog(undefined)} onSaved={load} />}
        {dialog === 'replace' && <ReplaceFileDialog teamId={teamId} item={item} onClose={() => setDialog(undefined)} onSaved={load} />}
        {dialog === 'adopt' && <AdoptDialog teamId={teamId} item={item} onClose={() => setDialog(undefined)} onSaved={saved} onReload={reload} />}
        {dialog === 'discard' && <MemberDialog title="Discard this draft?" action="Discard" color="error" busy={Boolean(removal.busy)} error={removal.error}
          onClose={() => setDialog(undefined)} onSubmit={discard} onReload={reload}>
          <Typography>The draft is deleted. Version {item.adoption?.number} stays in force.</Typography>
        </MemberDialog>}
      </>}
    </Stack>
  );
}

export default function TeamLibraryPage() {
  const { teamId, itemId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const team = Number(teamId);
  const item = Number(itemId);
  const valid = Number.isSafeInteger(team) && team > 0 && Number.isSafeInteger(item) && item > 0;
  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <TeamTrail />
    {valid
      ? <PageView key={`${team}-${item}-${user?.id}-${adminModeOpen}`} teamId={team} itemId={item} />
      : <Alert severity="info">This page is not available.</Alert>}
  </Container>;
}
