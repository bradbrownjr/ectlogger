import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import {
  Alert, Box, Button, Chip, CircularProgress, Container, Fab, IconButton, MenuItem, Paper, Stack, TextField, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import DownloadIcon from '@mui/icons-material/Download';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import UnarchiveOutlinedIcon from '@mui/icons-material/UnarchiveOutlined';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import TitleLink from '../../components/shared/TitleLink';
import MemberDialog from '../../components/teams/MemberDialog';
import OwnerDialog from '../../components/teams/equipment/OwnerDialog';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, teamOwnerApi, type TeamAssetOwner, type TeamAssetOwnerList, type TeamDetail } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../utils/teamExport';
import { OWNER_KIND_LABELS } from '../../utils/teamOwnership';

const panelPadding = { p: { xs: 2, sm: 3 } };

type Dialog =
  | { type: 'owner'; owner?: TeamAssetOwner }
  | { type: 'archive'; owner: TeamAssetOwner };

// ========== TEAM EQUIPMENT OWNERS ==========
// Who owns the team's equipment: the county EMA, the club, a member. Every teammate reads the names and
// types; team administrators and equipment managers (`may_manage`) add and change owners, see the nonprofit
// details, and download the two reports. An owner is archived, never deleted: the history keeps its name.
function OwnersPage({ teamId }: { teamId: number }) {
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [list, setList] = useState<TeamAssetOwnerList>();
  const [error, setError] = useState('');
  const [showArchived, setShowArchived] = useState(false);
  const [dialog, setDialog] = useState<Dialog>();
  const [year, setYear] = useState<string>('');
  const [downloading, setDownloading] = useState<string>();
  const [downloadError, setDownloadError] = useState('');
  const action = useManagementMutation();

  const load = useCallback(() => {
    teamOwnerApi.list(teamId, showArchived)
      .then(({ data }) => { setList(data); setError(''); })
      .catch((err) => setError(axios.isAxiosError(err) && err.response?.status === 403
        ? "Only this team's members can see its owners." : getErrorMessage(err, 'Could not load the owners.')));
  }, [teamId, showArchived]);
  useEffect(() => {
    let active = true;
    teamApi.get(teamId).then(({ data }) => { if (active) setTeam(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the team.'));
    });
    return () => { active = false; };
  }, [teamId]);
  useEffect(() => { load(); }, [load]);

  const manage = Boolean(list?.may_manage) && !team?.archived;
  const owners = list?.owners ?? [];
  const open = (next: Dialog) => { action.clearError(); setDialog(next); };
  const closeDialog = () => { setDialog(undefined); action.clearError(); };
  const archive = (owner: TeamAssetOwner) => void action.run('archive', 'Could not archive the owner.', async () => {
    await teamOwnerApi.archive(teamId, owner.id, owner.version ?? 1);
    setDialog(undefined);
    load();
  });
  const restore = (owner: TeamAssetOwner) => void action.run('restore', 'Could not restore the owner.', async () => {
    await teamOwnerApi.restore(teamId, owner.id, owner.version ?? 1);
    load();
  });

  // ---------- The two CSV reports ----------
  const download = async (key: string, fetch: () => Promise<{ data: Blob; headers: Record<string, unknown> }>, fallback: string) => {
    setDownloading(key); setDownloadError('');
    try {
      const response = await fetch();
      saveBlob(response.data, filenameFromDisposition(String(response.headers['content-disposition'] ?? ''), fallback));
    } catch (err) {
      setDownloadError(await blobErrorMessage(err, 'Could not download the report.'));
    } finally {
      setDownloading(undefined);
    }
  };
  const thisYear = new Date().getFullYear();
  const years = Array.from({ length: 6 }, (_, i) => thisYear - i);

  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the equipment; Show archived on the right ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
          <BackArrow to={`/teams/${teamId}/equipment`} label="Back to the equipment" />
          Owners
        </Typography>
        {/* Shows when the team has archived any owner. */}
        {Boolean(list?.archived_count) && <Chip size="small" clickable color={showArchived ? 'primary' : 'default'} variant={showArchived ? 'filled' : 'outlined'}
          label={`Show archived (${list?.archived_count})`} aria-pressed={showArchived} onClick={() => setShowArchived((v) => !v)} />}
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {action.error && !dialog && <Alert severity="error" onClose={action.clearError}>{action.error}</Alert>}
      {!list && !error && <CircularProgress aria-label="Loading the owners" />}
      {team?.archived && <Alert severity="info">This team is archived. Its owners can be read but not changed.</Alert>}

      {/* ========== THE OWNERS: striped rows ========== */}
      {list && <Paper component="section" aria-label="Owners" sx={panelPadding}>
        {!owners.length && <Typography sx={{
          color: "text.secondary"
        }}>
          {manage ? 'No owners yet. Use the Add button to record who owns the team\'s equipment, such as the county EMA.' : 'No owners recorded yet.'}
        </Typography>}
        {owners.length > 0 && <Box component="ul" sx={stripedRows}>
          {owners.map((owner) => <Box component="li" key={owner.id}>
            <Stack
              direction="row"
              spacing={1}
              sx={{
                justifyContent: "space-between",
                alignItems: "center"
              }}>
              <Box sx={{ minWidth: 0 }}>
                <Stack
                  direction="row"
                  useFlexGap
                  spacing={1}
                  sx={{
                    flexWrap: "wrap",
                    alignItems: "center"
                  }}>
                  <Typography
                    sx={{
                      fontWeight: "medium",
                      overflowWrap: 'anywhere'
                    }}>
                    <TitleLink onClick={manage && !owner.archived ? () => open({ type: 'owner', owner }) : undefined}>{owner.name}</TitleLink>
                  </Typography>
                  <Chip size="small" variant="outlined" label={OWNER_KIND_LABELS[owner.kind]} />
                  {owner.is_nonprofit && <Chip size="small" variant="outlined" color="primary" label="Nonprofit" />}
                  {owner.archived && <Chip size="small" variant="outlined" label="Archived" />}
                </Stack>
                {/* Shows to staff: how many items it owns, and the nonprofit's EIN and address. */}
                {list.may_see_details && <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  {[owner.asset_count != null ? `${owner.asset_count} ${owner.asset_count === 1 ? 'item' : 'items'}` : '',
                    owner.ein ? `EIN ${owner.ein}` : ''].filter(Boolean).join(' · ')}
                </Typography>}
                {list.may_see_details && owner.notes && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{owner.notes}</Typography>}
              </Box>
              {/* Shows to staff: edit, and archive or restore. */}
              {manage && <Stack direction="row" sx={{ flexShrink: 0 }}>
                {!owner.archived && <Tooltip title="Edit"><IconButton aria-label={`Edit ${owner.name}`} onClick={() => open({ type: 'owner', owner })}
                  sx={{ minWidth: 44, minHeight: 44 }}><EditOutlinedIcon /></IconButton></Tooltip>}
                {owner.archived
                  ? <Tooltip title="Restore"><IconButton aria-label={`Restore ${owner.name}`} disabled={Boolean(action.busy)} onClick={() => restore(owner)}
                    sx={{ minWidth: 44, minHeight: 44 }}><UnarchiveOutlinedIcon /></IconButton></Tooltip>
                  : <Tooltip title="Archive"><IconButton aria-label={`Archive ${owner.name}`} color="error" onClick={() => open({ type: 'archive', owner })}
                    sx={{ minWidth: 44, minHeight: 44 }}><ArchiveOutlinedIcon /></IconButton></Tooltip>}
              </Stack>}
            </Stack>
          </Box>)}
        </Box>}
      </Paper>}

      {/* ========== REPORTS: staff only ========== */}
      {list?.may_see_details && <Paper component="section" aria-label="Reports" sx={panelPadding}>
        <Typography variant="h6" component="h2">Reports</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 1.5
          }}>
          Spreadsheets (CSV) for the team's insurer and the club's own books. They hold costs and donor names, so keep them with the team's records.
        </Typography>
        {downloadError && <Alert severity="error" sx={{ mb: 1.5 }} onClose={() => setDownloadError('')}>{downloadError}</Alert>}
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} sx={{
          alignItems: { sm: 'center' }
        }}>
          <Button variant="outlined" startIcon={downloading === 'owner' ? <CircularProgress size={20} /> : <DownloadIcon />} disabled={Boolean(downloading)}
            sx={{ minHeight: 44 }} onClick={() => void download('owner', () => teamOwnerApi.reportByOwner(teamId), 'assets-by-owner.csv')}>
            Equipment by owner
          </Button>
          <Stack direction="row" spacing={1} sx={{
            alignItems: "center"
          }}>
            <TextField select size="small" label="Year" value={year} onChange={(e) => setYear(e.target.value)} sx={{ minWidth: 120 }}>
              <MenuItem value="">All years</MenuItem>
              {years.map((y) => <MenuItem key={y} value={String(y)}>{y}</MenuItem>)}
            </TextField>
            <Button variant="outlined" startIcon={downloading === 'donations' ? <CircularProgress size={20} /> : <DownloadIcon />} disabled={Boolean(downloading)}
              sx={{ minHeight: 44 }} onClick={() => void download('donations', () => teamOwnerApi.reportDonations(teamId, year ? Number(year) : undefined), 'donations-received.csv')}>
              Donations received
            </Button>
          </Stack>
        </Stack>
      </Paper>}

      {/* ========== FLOATING ACTION BUTTON: staff add an owner ========== */}
      {manage && <Tooltip title="Add an owner"><Fab color="primary" aria-label="Add an owner" sx={{ position: 'fixed', bottom: 16, right: 16 }}
        onClick={() => open({ type: 'owner' })}><AddIcon /></Fab></Tooltip>}

      {/* ========== DIALOGS ========== */}
      {list && dialog?.type === 'owner' && <OwnerDialog teamId={teamId} owner={dialog.owner} list={list} onClose={closeDialog} onSaved={load} />}
      {dialog?.type === 'archive' && <MemberDialog title={`Archive ${dialog.owner.name}?`} action="Archive" color="error" busy={Boolean(action.busy)}
        error={action.error} onClose={closeDialog} onSubmit={() => archive(dialog.owner)} onReload={() => { closeDialog(); load(); }}>
        <Typography>It can't be chosen for new items or transfers. Items it owns and the history keep its name. You can restore it from Show archived.</Typography>
      </MemberDialog>}
    </Stack>
  );
}

export default function TeamOwners() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    <TeamTrail />
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <OwnersPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
