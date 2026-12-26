import Sensitive from '../components/shared/Sensitive';
import React, { useEffect, useState } from 'react';
import useLocalStorage from '../hooks/useLocalStorage';
import { STORAGE_KEYS } from '../utils/localStorageKeys';
import CellTowerIcon from '@mui/icons-material/CellTower';
import { displayCallsign } from '../utils/userDisplay';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  Container,
  Typography,
  Box,
  Chip,
  Fab,
  IconButton,
  Tooltip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TableSortLabel,
  Paper,
  TextField,
  InputAdornment,
  useMediaQuery,
  useTheme,
  ToggleButton,
  ToggleButtonGroup,
  Collapse,
  Snackbar,
  Alert,
  TablePagination,
  Checkbox,
  FormControlLabel,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import SearchIcon from '@mui/icons-material/Search';
import EditIcon from '@mui/icons-material/Edit';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import MeetingRoomIcon from '@mui/icons-material/MeetingRoom';
import ArchiveIcon from '@mui/icons-material/Archive';
import UnarchiveIcon from '@mui/icons-material/Unarchive';
import DownloadIcon from '@mui/icons-material/Download';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import DeleteIcon from '@mui/icons-material/Delete';
import ReportIcon from '@mui/icons-material/Report';
import CloseIcon from '@mui/icons-material/Close';
import BarChartIcon from '@mui/icons-material/BarChart';
import GroupsIcon from '@mui/icons-material/Groups';
import ViewModuleIcon from '@mui/icons-material/ViewModule';
import ViewListIcon from '@mui/icons-material/ViewList';
import FilterListIcon from '@mui/icons-material/FilterList';
import SortByAlphaIcon from '@mui/icons-material/SortByAlpha';
import BoltIcon from '@mui/icons-material/Bolt';
import ClearIcon from '@mui/icons-material/Clear';
import StarIcon from '@mui/icons-material/Star';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import EmailIcon from '@mui/icons-material/Email';
import CampaignIcon from '@mui/icons-material/Campaign';
import NotificationsActiveIcon from '@mui/icons-material/NotificationsActive';
import NotificationsOffIcon from '@mui/icons-material/NotificationsOff';
import CircularProgress from '@mui/material/CircularProgress';
import { netApi, templateApi } from '../services/api';
import NCSStaffModal from '../components/NCSStaffModal';
import api from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import { useAuth } from '../contexts/AuthContext';
import { formatDateTime } from '../utils/dateUtils';
import NetCard, { Net, getStatusColor } from '../components/dashboard/NetCard';
import DemoChip from '../components/DemoChip';
import { demoDeleteLine, isDemoNet } from '../utils/demoNet';
import type { Schedule } from '../components/scheduler/ScheduleCard';
import ScheduleAnnouncementsDialog from '../components/scheduler/ScheduleAnnouncementsDialog';
import { setScheduleSubscription } from '../utils/scheduleSubscription';
import { useFavorites } from '../hooks/useFavorites';
import useAccountSortOrder from '../hooks/useAccountSortOrder';
import { getNetActions } from '../utils/netActions';
import { canOpenLobby, isBeforeScheduledStart } from '../utils/netStart';
import EarlyStartDialog from '../components/EarlyStartDialog';
import DeleteNetWarning from '../components/DeleteNetWarning';
import { formatFrequencyList } from '../utils/frequencyList';
import { canArchiveNet, isLogDue, NCS_NEEDED_DETAIL, ncsCreditLine } from '../utils/netLog';

const Dashboard: React.FC = () => {
  const [nets, setNets] = useState<Net[]>([]);
  const [archivedNets, setArchivedNets] = useState<Net[]>([]);
  const [loading, setLoading] = useState(true);
  const [showArchived, setShowArchived] = useState(false);
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const [netToDelete, setNetToDelete] = useState<Net | null>(null);
  // Net whose Start was clicked before its scheduled time (EarlyStartDialog)
  const [earlyStartNet, setEarlyStartNet] = useState<Net | null>(null);
  const [cancelReason, setCancelReason] = useState('');
  const [staffModalOpen, setStaffModalOpen] = useState(false);
  const [selectedNet, setSelectedNet] = useState<Net | null>(null);
  const [archiveFilter, setArchiveFilter] = useState('');
  const [archiveDateFrom, setArchiveDateFrom] = useState('');
  const [archiveDateTo, setArchiveDateTo] = useState('');
  const [archivedPage, setArchivedPage] = useState(0);
  const [archivedPerPage, setArchivedPerPage] = useState(25);
  const [archiveSortField, setArchiveSortField] = useState<'name' | 'owner' | 'check_ins' | 'closed'>('closed');
  const [archiveSortDirection, setArchiveSortDirection] = useState<'asc' | 'desc'>('desc');
  const [archiveShowAttended, setArchiveShowAttended] = useState(false);
  const [archiveShowRan, setArchiveShowRan] = useState(false);
  // View mode and filter state - persist view preference
  const [viewMode, setViewMode] = useLocalStorage<'card' | 'list'>(STORAGE_KEYS.DASHBOARD_VIEW_MODE, 'card');
  const [showFilter, setShowFilter] = useState(false);
  const [netFilter, setNetFilter] = useState('');
  // Each net's schedule, by schedule id: the net list carries neither the
  // viewer's subscription nor the schedule's announcements, and the public
  // schedule list already has both.
  const [schedulesById, setSchedulesById] = useState<Map<number, Schedule>>(new Map());
  // List view's announcements dialog (card view keeps its own per card).
  const [announcementsSchedule, setAnnouncementsSchedule] = useState<Schedule | null>(null);
  // Email subscribers dialog state
  const [emailDialogOpen, setEmailDialogOpen] = useState(false);
  const [emailNet, setEmailNet] = useState<Net | null>(null);
  const [emailForm, setEmailForm] = useState({ subject: '', message: '' });
  const [emailSending, setEmailSending] = useState(false);
  // Snackbar state for toast notifications
  const [snackbar, setSnackbar] = useState<{ open: boolean; message: string; severity: 'success' | 'error' | 'info' }>({ open: false, message: '', severity: 'info' });
  const navigate = useNavigate();
  const location = useLocation();
  const { user, isAuthenticated } = useAuth();
  // Sort order persists on the account so it follows the user across devices
  const [netSortOrder, setNetSortOrder] = useAccountSortOrder<'status' | 'alpha'>(
    user?.dashboard_sort_order, 'dashboard_sort_order', 'status', STORAGE_KEYS.DASHBOARD_SORT_ORDER
  );
  const canManage = (net: Net) => net.can_manage ?? false;
  // Per-action permissions (utils/netActions.ts): each management button is
  // gated on the flag for its own action, which the server computes with the
  // same rule it enforces.
  const actionsFor = (net: Net) => getNetActions(net);
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('sm'));

  // Share the same favorites store as the Scheduler page — keyed by schedule/template ID
  const [favorites, toggleFavorite] = useFavorites(user?.id, (message) => setSnackbar({ open: true, message, severity: 'error' }));

  useEffect(() => {
    fetchNets();
    fetchSchedules();
  }, [location.key]);

  const fetchSchedules = async () => {
    try {
      // include_inactive: a net can outlive its schedule being switched off.
      const response = await templateApi.list({ include_inactive: true });
      setSchedulesById(new Map(response.data.map((s: Schedule) => [s.id, s])));
    } catch (error) {
      console.error('Failed to fetch schedules:', error);
    }
  };

  const scheduleFor = (net: Net): Schedule | undefined =>
    net.template_id != null ? schedulesById.get(net.template_id) : undefined;

  const handleSetSubscription = async (scheduleId: number, subscribe: boolean) => {
    if (await setScheduleSubscription(scheduleId, subscribe)) fetchSchedules();
  };

  const fetchNets = async () => {
    try {
      const response = await netApi.list();
      setNets(response.data);
    } catch (error) {
      console.error('Failed to fetch nets:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchArchivedNets = async () => {
    try {
      const response = await netApi.listArchived();
      // Sort by closed_at date, newest first
      const sorted = response.data.sort((a: Net, b: Net) => {
        const dateA = a.closed_at ? new Date(a.closed_at).getTime() : 0;
        const dateB = b.closed_at ? new Date(b.closed_at).getTime() : 0;
        return dateB - dateA;
      });
      setArchivedNets(sorted);
    } catch (error) {
      console.error('Failed to fetch archived nets:', error);
    }
  };

  const handleOpenArchived = () => {
    fetchArchivedNets();
    setArchivedPage(0);
    setShowArchived(true);
  };

  const handleArchiveNet = async (netId: number) => {
    try {
      await netApi.archive(netId);
      fetchNets(); // Refresh active nets
    } catch (error) {
      console.error('Failed to archive net:', error);
    }
  };

  const handleExportCSV = async (net: Net) => {
    try {
      const response = await api.get(`/nets/${net.id}/export/csv`, {
        responseType: 'blob',
      });
      
      // Create download link
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${net.name.replace(/ /g, '_')}_${new Date().toISOString().split('T')[0]}.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Failed to export CSV:', error);
    }
  };

  // Start net before the scheduled time asks first (utils/netStart.ts).
  const handleStartNetClick = (net: Net) => {
    if (isBeforeScheduledStart(net)) {
      setEarlyStartNet(net);
    } else {
      handleStartNet(net, 'live');
    }
  };

  // Open lobby ('lobby') and Start net ('live').
  const handleStartNet = async (net: Net, to: 'lobby' | 'live') => {
    // A net with an unset topic/poll needs that dialog before starting, and
    // this list view has nowhere to show it -- hand off to NetView, which
    // already prompts for it via the same badge/dialog flow used there.
    // ?open_lobby=1 carries an Open lobby click through that dialog.
    const needsTopicOrPoll = (net.topic_of_week_enabled && !net.topic_of_week_prompt)
      || (net.poll_enabled && !net.poll_question);
    if (needsTopicOrPoll) {
      navigate(to === 'lobby' ? `/nets/${net.id}?open_lobby=1` : `/nets/${net.id}`);
      return;
    }
    try {
      await (to === 'lobby' ? netApi.openLobby(net.id) : netApi.start(net.id));
      // Navigate to the net view so owner is automatically "joined"
      navigate(`/nets/${net.id}`);
    } catch (error) {
      console.error('Failed to start net:', error);
    }
  };

  const handleDeleteClick = (net: Net) => {
    setNetToDelete(net);
    setCancelReason('');
    setDeleteConfirmOpen(true);
  };

  // True for the two statuses whose card button reads "Cancel" — draft and
  // scheduled nets haven't happened yet, so removing one is a cancellation
  // (soft, reversible, logged) rather than the permanent delete that active/
  // lobby/closed nets still use through this same dialog.
  const isCancelFlow = netToDelete?.status === 'draft' || netToDelete?.status === 'scheduled';

  const handleDeleteConfirm = async () => {
    if (!netToDelete) return;
    try {
      await netApi.delete(netToDelete.id, netToDelete.status);
      fetchNets();
      // Also refresh archived nets if the dialog is open
      if (showArchived) {
        fetchArchivedNets();
      }
    } catch (error) {
      console.error('Failed to delete net:', error);
      alert(getErrorMessage(error, 'Failed to delete net. Make sure you have permission.'));
      fetchNets();
    } finally {
      setDeleteConfirmOpen(false);
      setNetToDelete(null);
    }
  };

  const handleCancelConfirm = async () => {
    if (!netToDelete) return;
    const name = netToDelete.name;
    try {
      await netApi.cancel(netToDelete.id, cancelReason.trim());
      fetchNets();
      if (showArchived) {
        fetchArchivedNets();
      }
      setSnackbar({ open: true, message: `"${name}" has been cancelled`, severity: 'success' });
    } catch (error: any) {
      console.error('Failed to cancel net:', error);
      const message = getErrorMessage(error, 'Failed to cancel net');
      setSnackbar({ open: true, message, severity: 'error' });
    } finally {
      setDeleteConfirmOpen(false);
      setNetToDelete(null);
      setCancelReason('');
    }
  };

  // ========== EMAIL SUBSCRIBERS HANDLERS ==========
  const handleEmailClick = (net: Net) => {
    setEmailNet(net);
    setEmailForm({ subject: '', message: '' });
    setEmailDialogOpen(true);
  };

  // ========== UNARCHIVE / RESTORE HANDLERS ==========
  const handleUnarchive = async (net: Net) => {
    try {
      await netApi.unarchive(net.id);
      // Refresh both lists
      fetchNets();
      fetchArchivedNets();
      setSnackbar({ open: true, message: `"${net.name}" has been unarchived`, severity: 'success' });
    } catch (error: any) {
      console.error('Failed to unarchive net:', error);
      const message = getErrorMessage(error, 'Failed to unarchive net');
      setSnackbar({ open: true, message, severity: 'error' });
    }
  };

  const handleRestore = async (net: Net) => {
    try {
      await netApi.restore(net.id);
      fetchNets();
      fetchArchivedNets();
      setSnackbar({ open: true, message: `"${net.name}" has been restored`, severity: 'success' });
    } catch (error: any) {
      console.error('Failed to restore net:', error);
      const message = getErrorMessage(error, 'Failed to restore net');
      setSnackbar({ open: true, message, severity: 'error' });
    }
  };

  const handleSendEmail = async () => {
    if (!emailNet || !emailForm.subject.trim() || !emailForm.message.trim()) return;
    
    setEmailSending(true);
    try {
      const response = await api.post(`/nets/${emailNet.id}/email-subscribers`, {
        subject: emailForm.subject,
        message: emailForm.message,
      });
      setSnackbar({ open: true, message: `Email sent to ${response.data.sent} subscriber(s)`, severity: 'success' });
      setEmailDialogOpen(false);
      setEmailNet(null);
      setEmailForm({ subject: '', message: '' });
    } catch (error: any) {
      console.error('Failed to send email:', error);
      const message = getErrorMessage(error, 'Failed to send email');
      setSnackbar({ open: true, message, severity: 'error' });
    } finally {
      setEmailSending(false);
    }
  };

  // Handle archive sort
  const handleArchiveSort = (field: 'name' | 'owner' | 'check_ins' | 'closed') => {
    if (archiveSortField === field) {
      setArchiveSortDirection(archiveSortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setArchiveSortField(field);
      setArchiveSortDirection(field === 'closed' ? 'desc' : 'asc');
    }
    setArchivedPage(0);
  };

  // Filter and sort archived nets
  const filteredArchivedNets = archivedNets
    .filter((net) => {
      // Text filter
      if (archiveFilter) {
        const search = archiveFilter.toLowerCase();
        const matchesText = (
          net.name.toLowerCase().includes(search) ||
          (net.owner_callsign?.toLowerCase() || '').includes(search) ||
          (net.owner_name?.toLowerCase() || '').includes(search)
        );
        if (!matchesText) return false;
      }
      
      // Date filter — a cancelled net has no closed_at, so fall back to cancelled_at
      if (archiveDateFrom || archiveDateTo) {
        const closedOrCancelled = net.closed_at || net.cancelled_at;
        const closedDate = closedOrCancelled ? new Date(closedOrCancelled) : null;
        if (!closedDate) return false;

        if (archiveDateFrom) {
          const fromDate = new Date(archiveDateFrom);
          fromDate.setHours(0, 0, 0, 0);
          if (closedDate < fromDate) return false;
        }

        if (archiveDateTo) {
          const toDate = new Date(archiveDateTo);
          toDate.setHours(23, 59, 59, 999);
          if (closedDate > toDate) return false;
        }
      }

      // Personal filters (only meaningful when backend has populated the flags)
      if (archiveShowAttended || archiveShowRan) {
        const matchesAttended = archiveShowAttended && net.user_attended === true;
        const matchesRan = archiveShowRan && net.user_ran === true;
        if (!matchesAttended && !matchesRan) return false;
      }

      return true;
    })
    .sort((a, b) => {
      let comparison = 0;
      switch (archiveSortField) {
        case 'name':
          comparison = a.name.localeCompare(b.name);
          break;
        case 'owner':
          comparison = (a.owner_callsign || '').localeCompare(b.owner_callsign || '');
          break;
        case 'check_ins':
          comparison = (a.check_in_count ?? 0) - (b.check_in_count ?? 0);
          break;
        case 'closed':
          const dateA = (a.closed_at || a.cancelled_at) ? new Date(a.closed_at || a.cancelled_at!).getTime() : 0;
          const dateB = (b.closed_at || b.cancelled_at) ? new Date(b.closed_at || b.cancelled_at!).getTime() : 0;
          comparison = dateA - dateB;
          break;
      }
      return archiveSortDirection === 'asc' ? comparison : -comparison;
    });

  // ========== ACTIVE NETS FILTERING ==========
  const filteredNets = nets
    .filter((net) => {
      if (!netFilter) return true;
      const searchTerm = netFilter.toLowerCase();
      return (
        net.name.toLowerCase().includes(searchTerm) ||
        (net.description?.toLowerCase() || '').includes(searchTerm) ||
        (net.owner_callsign?.toLowerCase() || '').includes(searchTerm) ||
        (net.owner_name?.toLowerCase() || '').includes(searchTerm) ||
        net.frequencies.some((f: any) =>
          (f.frequency?.toLowerCase() || '').includes(searchTerm) ||
          (f.network?.toLowerCase() || '').includes(searchTerm) ||
          (f.talkgroup?.toLowerCase() || '').includes(searchTerm)
        )
      );
    })
    .sort((a, b) => {
      // Favorites always first
      const aFav = a.template_id != null && favorites.has(a.template_id) ? 0 : 1;
      const bFav = b.template_id != null && favorites.has(b.template_id) ? 0 : 1;
      if (aFav !== bFav) return aFav - bFav;

      if (netSortOrder === 'status') {
        const statusPriority: Record<string, number> = { active: 0, lobby: 1, scheduled: 2, draft: 3 };
        const aPri = statusPriority[a.status] ?? 4;
        const bPri = statusPriority[b.status] ?? 4;
        if (aPri !== bPri) return aPri - bPri;
        // Within active/lobby: most recently started first
        if (a.status === 'active' || a.status === 'lobby') {
          const aTime = a.started_at ? new Date(a.started_at).getTime() : 0;
          const bTime = b.started_at ? new Date(b.started_at).getTime() : 0;
          if (aTime !== bTime) return bTime - aTime;
        }
        // Within scheduled/draft: soonest first
        if (a.status === 'scheduled' || a.status === 'draft') {
          const aTime = a.scheduled_start_time ? new Date(a.scheduled_start_time).getTime() : Infinity;
          const bTime = b.scheduled_start_time ? new Date(b.scheduled_start_time).getTime() : Infinity;
          if (aTime !== bTime) return aTime - bTime;
        }
      }
      // Alphabetical (primary for alpha mode, tiebreaker for status mode)
      return a.name.localeCompare(b.name);
    });

  // ========== CARD VIEW RENDERER ==========
  // auto-fit collapses empty column tracks, so 2 cards fill 2 columns instead of
  // leaving a gap where a 3rd card would go. max(300px, calc(100%/6 - 20px)) caps
  // at 6 columns on ultrawide by raising the min once 100%/6 exceeds 300px.
  const renderCardView = () => (
    <Box
      sx={{
        display: 'grid',
        gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(max(300px, calc(100% / 6 - 20px)), 1fr))' },
        gap: { xs: 2, sm: 3 },
      }}
    >
      {filteredNets.map((net: Net) => (
        <Box key={net.id} sx={{ display: 'flex' }}>
          <NetCard
            net={net}
            favorites={favorites}
            onToggleFavorite={toggleFavorite}
            canManage={canManage(net)}
            actions={actionsFor(net)}
            preferUtc={user?.prefer_utc ?? false}
            onStaffClick={() => { setSelectedNet(net); setStaffModalOpen(true); }}
            onDeleteClick={() => handleDeleteClick(net)}
            onStartNet={() => handleStartNetClick(net)}
            onOpenLobby={() => handleStartNet(net, 'lobby')}
            onEmailClick={() => handleEmailClick(net)}
            onExportCSV={() => handleExportCSV(net)}
            onArchiveNet={() => handleArchiveNet(net.id)}
            schedule={scheduleFor(net)}
            isAuthenticated={isAuthenticated}
            onSetSubscription={handleSetSubscription}
          />
        </Box>
      ))}
    </Box>
  );

  // ========== LIST VIEW RENDERER ==========
  const renderListView = () => (
    <TableContainer component={Paper} sx={{ overflowX: 'auto' }}>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Name</TableCell>
            <TableCell>Status</TableCell>
            <TableCell>NCS</TableCell>
            <TableCell>Frequencies</TableCell>
            <TableCell align="right">Actions</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {filteredNets.map((net: Net) => (
            <TableRow key={net.id} hover sx={{ cursor: 'pointer' }} onClick={() => navigate(`/nets/${net.id}`)}>
              <TableCell>
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                  {net.template_id != null && (
                    <Tooltip title={favorites.has(net.template_id) ? 'Remove from favorites' : 'Add to favorites'}>
                      <IconButton
                        size="small"
                        onClick={(e) => { e.stopPropagation(); toggleFavorite(net.template_id!); }}
                        sx={{ color: favorites.has(net.template_id) ? 'warning.main' : 'action.disabled', p: 0.25 }}
                      >
                        {favorites.has(net.template_id) ? <StarIcon sx={{ fontSize: 16 }} /> : <StarBorderIcon sx={{ fontSize: 16 }} />}
                      </IconButton>
                    </Tooltip>
                  )}
                  <Typography variant="body2" sx={{
                    fontWeight: "medium"
                  }}>{net.name}</Typography>
                  {isDemoNet(net) && <DemoChip net={net} preferUtc={user?.prefer_utc} />}
                </Box>
                {/* Demo net that has closed: when it will be deleted */}
                {demoDeleteLine(net, { preferUtc: user?.prefer_utc }) && (
                  <Typography
                    variant="caption"
                    sx={{
                      color: "text.secondary",
                      display: 'block'
                    }}>
                    {demoDeleteLine(net, { preferUtc: user?.prefer_utc })}
                  </Typography>
                )}
                {net.description && (
                  <Typography
                    variant="caption"
                    sx={{
                      color: "text.secondary",
                      display: 'block'
                    }}>
                    {net.description.length > 50 ? `${net.description.substring(0, 50)}...` : net.description}
                  </Typography>
                )}
              </TableCell>
              <TableCell>
                <Chip label={net.status} color={getStatusColor(net.status)} size="small" />
              </TableCell>
              <TableCell>
                {/* Who ran it, as the server credits it, or "Not recorded".
                    Fell back to the net manager until 2026-10-28, crediting
                    someone who may not have run the net. */}
                {ncsCreditLine(net) && (
                  <Typography variant="body2">
                    {ncsCreditLine(net)}
                    {net.ncs_callsign && net.ncs_name && (
                      <Typography component="span" variant="caption" sx={{
                        color: "text.secondary"
                      }}>
                        {' '}({net.ncs_name})
                      </Typography>
                    )}
                  </Typography>
                )}
              </TableCell>
              <TableCell>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  {formatFrequencyList(net.frequencies)}
                </Typography>
              </TableCell>
              <TableCell align="right" sx={{ whiteSpace: 'nowrap' }} onClick={(e) => e.stopPropagation()}>
                <Tooltip title="View net">
                  <IconButton size="small" color="primary" onClick={() => navigate(`/nets/${net.id}`)}>
                    <SearchIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
                {/* Net staff - always visible */}
                <Tooltip title="Net staff">
                  <IconButton size="small" sx={{ color: '#9c27b0' }} onClick={() => { setSelectedNet(net); setStaffModalOpen(true); }}>
                    <GroupsIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
                {/* Schedule announcements - only when the net's schedule has some */}
                {!!scheduleFor(net)?.announcements?.trim() && (
                  <Tooltip title="Announcements">
                    <IconButton size="small" onClick={() => setAnnouncementsSchedule(scheduleFor(net)!)}>
                      <CampaignIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
                {/* Subscribe to the net's schedule - signed-in users, scheduled nets only */}
                {isAuthenticated && scheduleFor(net) && (
                  scheduleFor(net)!.is_subscribed ? (
                    <Tooltip title="Unsubscribe">
                      <IconButton size="small" color="primary" onClick={() => handleSetSubscription(net.template_id!, false)}>
                        <NotificationsActiveIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  ) : (
                    <Tooltip title="Subscribe">
                      <IconButton size="small" onClick={() => handleSetSubscription(net.template_id!, true)}>
                        <NotificationsOffIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  )
                )}
                {/* Active net actions */}
                {(net.status === 'active' || net.status === 'lobby') && (
                  <Tooltip title="Statistics">
                    <IconButton size="small" sx={{ color: '#ff9800' }} onClick={() => navigate(`/statistics/nets/${net.id}`)}>
                      <BarChartIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
                {/* Active net delete: owner/admin/NCS can discard a net */}
                {/* mid-flight (e.g. an aborted training run). Confirmation */}
                {/* dialog warns about losing all check-ins and chat. */}
                {(net.status === 'active' || net.status === 'lobby') && actionsFor(net).lifecycle && (
                  <Tooltip title="Delete">
                    <IconButton size="small" color="error" onClick={() => handleDeleteClick(net)}>
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
                {/* Draft/Scheduled net actions */}
                {(net.status === 'draft' || net.status === 'scheduled') && (
                  <>
                    {/* Email subscribers - only if net has a template */}
                    {net.template_id && actionsFor(net).email_subscribers && (
                      <Tooltip title="Email subscribers">
                        <IconButton size="small" onClick={() => handleEmailClick(net)}>
                          <EmailIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    )}
                    {actionsFor(net).edit && (
                      <Tooltip title="Edit">
                        <IconButton size="small" onClick={() => navigate(`/nets/${net.id}/edit`)}>
                          <EditIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    )}
                    {actionsFor(net).start && canOpenLobby(net) && (
                      <Tooltip title="Open lobby">
                        <IconButton size="small" color="warning" onClick={() => handleStartNet(net, 'lobby')}>
                          <MeetingRoomIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    )}
                    {actionsFor(net).start && (
                      <Tooltip title="Start">
                        <IconButton size="small" color="success" onClick={() => handleStartNetClick(net)}>
                          <PlayArrowIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    )}
                    {/* Delete scheduled net (cancel this instance) */}
                    {actionsFor(net).lifecycle && (
                      <Tooltip title="Cancel this net">
                        <IconButton size="small" color="error" onClick={() => handleDeleteClick(net)}>
                          <ReportIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    )}
                  </>
                )}
                {/* Closed net actions */}
                {net.status === 'closed' && (
                  <>
                    <Tooltip title="Statistics">
                      <IconButton size="small" sx={{ color: '#ff9800' }} onClick={() => navigate(`/statistics/nets/${net.id}`)}>
                        <BarChartIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                    {/* The log's downloads are open to everyone */}
                    <Tooltip title="Export log">
                      <IconButton size="small" sx={{ color: '#4caf50' }} onClick={() => handleExportCSV(net)}>
                        <DownloadIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                    <Tooltip title="Net report (PDF)">
                      <IconButton size="small" sx={{ color: '#4caf50' }} onClick={() => navigate(`/nets/${net.id}/report`)}>
                        <PictureAsPdfIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                    {actionsFor(net).lifecycle && (
                      <>
                        {/* Held until a "Finish the log later" net's log is sent */}
                        {canArchiveNet(net) && (
                          <Tooltip title="Archive">
                            <IconButton size="small" onClick={() => handleArchiveNet(net.id)}>
                              <ArchiveIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        )}
                        {/* The confirmation spells out what's destroyed */}
                        {/* and offers Archive as the safer alternative. */}
                        <Tooltip title="Delete">
                          <IconButton size="small" color="error" onClick={() => handleDeleteClick(net)}>
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </>
                    )}
                  </>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
      {/* ========== HEADER WITH SORT, FILTER, AND VIEW TOGGLE ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2, flexWrap: 'wrap', gap: 1 }}>
        <Typography variant={isMobile ? "h5" : "h4"} component="h1" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <CellTowerIcon sx={{ fontSize: isMobile ? 24 : 32, color: 'text.primary' }} />
          {isMobile ? 'Active' : 'Active Nets'}
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          {!isMobile && (
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {isAuthenticated ? (
                <>Welcome, {displayCallsign(user, false) || <Sensitive kind="email" value={user?.email} />}</>
              ) : (
                "Welcome! Feel free to look around."
              )}
            </Typography>
          )}
          {/* Filter button */}
          <Tooltip title={showFilter ? 'Hide filter' : 'Filter nets'}>
            <IconButton
              size="small"
              color={showFilter ? 'primary' : 'default'}
              onClick={() => setShowFilter(!showFilter)}
              aria-label="filter"
            >
              <FilterListIcon fontSize="small" />
            </IconButton>
          </Tooltip>
          {/* Sort order toggle */}
          <ToggleButtonGroup
            value={netSortOrder}
            exclusive
            onChange={(_, newSort) => {
              if (newSort) setNetSortOrder(newSort);
            }}
            size="small"
          >
            <ToggleButton value="status" aria-label="sort by status">
              <Tooltip title="Sort by status (active first, then next up)">
                <BoltIcon fontSize="small" />
              </Tooltip>
            </ToggleButton>
            <ToggleButton value="alpha" aria-label="sort alphabetically">
              <Tooltip title="Sort alphabetically">
                <SortByAlphaIcon fontSize="small" />
              </Tooltip>
            </ToggleButton>
          </ToggleButtonGroup>
          {/* View mode toggle */}
          <ToggleButtonGroup
            value={viewMode}
            exclusive
            onChange={(_, newMode) => {
              if (newMode) setViewMode(newMode);
            }}
            size="small"
          >
            <ToggleButton value="card" aria-label="card view">
              <Tooltip title="Card view">
                <ViewModuleIcon fontSize="small" />
              </Tooltip>
            </ToggleButton>
            <ToggleButton value="list" aria-label="list view">
              <Tooltip title="List view">
                <ViewListIcon fontSize="small" />
              </Tooltip>
            </ToggleButton>
          </ToggleButtonGroup>
        </Box>
      </Box>

      {/* ========== FILTER BAR (COLLAPSIBLE) ========== */}
      <Collapse in={showFilter}>
        <Box sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 2 }}>
          <TextField
            size="small"
            placeholder="Filter by name, description, NCS, or frequency..."
            value={netFilter}
            onChange={(e) => setNetFilter(e.target.value)}
            sx={{ flexGrow: 1, maxWidth: 500 }}
            slotProps={{
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchIcon color="action" fontSize="small" />
                  </InputAdornment>
                ),
                endAdornment: netFilter && (
                  <InputAdornment position="end">
                    <IconButton size="small" onClick={() => setNetFilter('')}>
                      <ClearIcon fontSize="small" />
                    </IconButton>
                  </InputAdornment>
                ),
              }
            }}
          />
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {filteredNets.length} of {nets.length}
          </Typography>
        </Box>
      </Collapse>

      {/* ========== NETS DISPLAY ========== */}
      {loading ? (
        <Typography>Loading nets...</Typography>
      ) : nets.length === 0 ? (
        <Box sx={{ textAlign: 'center', mt: 8 }}>
          <Typography variant="h6" gutterBottom sx={{
            color: "text.secondary"
          }}>
            No nets yet
          </Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Create your first net to get started
          </Typography>
        </Box>
      ) : filteredNets.length === 0 ? (
        <Box sx={{ textAlign: 'center', mt: 8 }}>
          <Typography variant="h6" gutterBottom sx={{
            color: "text.secondary"
          }}>
            No nets match your filter
          </Typography>
          <Button variant="text" onClick={() => setNetFilter('')}>
            Clear filter
          </Button>
        </Box>
      ) : viewMode === 'card' ? (
        renderCardView()
      ) : (
        renderListView()
      )}

      {/* ========== START NET EARLY (card and list view) ========== */}
      <EarlyStartDialog
        open={!!earlyStartNet}
        scheduledStartTime={earlyStartNet?.scheduled_start_time}
        preferUtc={user?.prefer_utc ?? false}
        onClose={() => setEarlyStartNet(null)}
        onOpenLobby={() => { const n = earlyStartNet; setEarlyStartNet(null); if (n) handleStartNet(n, 'lobby'); }}
        onStartNow={() => { const n = earlyStartNet; setEarlyStartNet(null); if (n) handleStartNet(n, 'live'); }}
      />

      {/* ========== ANNOUNCEMENTS DIALOG (list view) ========== */}
      {/* Card view mounts its own inside each NetCard. */}
      {announcementsSchedule && (
        <ScheduleAnnouncementsDialog
          open
          onClose={() => setAnnouncementsSchedule(null)}
          scheduleName={announcementsSchedule.name}
          announcements={announcementsSchedule.announcements || ''}
          logoUrl={announcementsSchedule.logo_url}
          logoAccentColors={announcementsSchedule.logo_accent_colors}
        />
      )}

      {/* ========== FLOATING ACTION BUTTONS ========== */}
      {isAuthenticated && (
        <>
          <Tooltip title="View archived nets">
            <Fab
              color="default"
              aria-label="view archived"
              sx={{ position: 'fixed', bottom: 16, right: 80 }}
              onClick={handleOpenArchived}
            >
              <ArchiveIcon />
            </Fab>
          </Tooltip>
          <Tooltip title="Create new net">
            <Fab
              color="primary"
              aria-label="create net"
              sx={{ position: 'fixed', bottom: 16, right: 16 }}
              onClick={() => navigate('/scheduler/create?type=one_time')}
            >
              <AddIcon />
            </Fab>
          </Tooltip>
        </>
      )}

      {/* Archived Nets Dialog */}
      <Dialog
        open={showArchived}
        onClose={() => {
          setShowArchived(false);
          setArchiveFilter('');
          setArchiveDateFrom('');
          setArchiveDateTo('');
          setArchiveShowAttended(false);
          setArchiveShowRan(false);
          setArchivedPage(0);
        }}
        maxWidth="md"
        fullWidth
        slotProps={{
          paper: { sx: { m: { xs: 1, sm: 4 } } }
        }}
      >
        <DialogTitle sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          📦 Archived &amp; Cancelled Nets ({filteredArchivedNets.length}{(archiveFilter || archiveDateFrom || archiveDateTo || archiveShowAttended || archiveShowRan) ? ` of ${archivedNets.length}` : ''})
          <IconButton onClick={() => {
            setShowArchived(false);
            setArchiveFilter('');
            setArchiveDateFrom('');
            setArchiveDateTo('');
            setArchivedPage(0);
          }}>
            <CloseIcon />
          </IconButton>
        </DialogTitle>
        <DialogContent>
          {/* Search/Filter */}
          <Box sx={{ display: 'flex', gap: 2, mb: 2, mt: 1, flexWrap: 'wrap', alignItems: 'center' }}>
            <TextField
              size="small"
              placeholder="Search by net name or NCS callsign..."
              value={archiveFilter}
              onChange={(e) => { setArchiveFilter(e.target.value); setArchivedPage(0); }}
              sx={{ flexGrow: 1, minWidth: 200 }}
              slotProps={{
                input: {
                  startAdornment: (
                    <InputAdornment position="start">
                      <SearchIcon color="action" />
                    </InputAdornment>
                  ),
                }
              }}
            />
            <TextField
              size="small"
              type="date"
              label="From"
              value={archiveDateFrom}
              onChange={(e) => { setArchiveDateFrom(e.target.value); setArchivedPage(0); }}
              sx={{ minWidth: 200, '& .MuiInputBase-input': { pl: 1.5 } }}
              slotProps={{
                inputLabel: { shrink: true }
              }}
            />
            <TextField
              size="small"
              type="date"
              label="To"
              value={archiveDateTo}
              onChange={(e) => { setArchiveDateTo(e.target.value); setArchivedPage(0); }}
              sx={{ minWidth: 200, '& .MuiInputBase-input': { pl: 1.5 } }}
              slotProps={{
                inputLabel: { shrink: true }
              }}
            />
            {isAuthenticated && (
              <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
                <FormControlLabel
                  control={
                    <Checkbox
                      size="small"
                      checked={archiveShowAttended}
                      onChange={(e) => { setArchiveShowAttended(e.target.checked); setArchivedPage(0); }}
                    />
                  }
                  label="Attended"
                />
                <FormControlLabel
                  control={
                    <Checkbox
                      size="small"
                      checked={archiveShowRan}
                      onChange={(e) => { setArchiveShowRan(e.target.checked); setArchivedPage(0); }}
                    />
                  }
                  label="Ran as NCS"
                />
              </Box>
            )}
          </Box>
          
          {archivedNets.length === 0 ? (
            <Typography
              sx={{
                color: "text.secondary",
                py: 4,
                textAlign: 'center'
              }}>
              No archived or cancelled nets found
            </Typography>
          ) : filteredArchivedNets.length === 0 ? (
            <Typography
              sx={{
                color: "text.secondary",
                py: 4,
                textAlign: 'center'
              }}>
              No nets match your search
            </Typography>
          ) : (
            <>
            <TableContainer component={Paper} variant="outlined" sx={{ overflowX: 'auto' }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>
                      <TableSortLabel
                        active={archiveSortField === 'name'}
                        direction={archiveSortField === 'name' ? archiveSortDirection : 'asc'}
                        onClick={() => handleArchiveSort('name')}
                      >
                        Net Name
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={archiveSortField === 'owner'}
                        direction={archiveSortField === 'owner' ? archiveSortDirection : 'asc'}
                        onClick={() => handleArchiveSort('owner')}
                      >
                        NCS
                      </TableSortLabel>
                    </TableCell>
                    <TableCell align="center">
                      <TableSortLabel
                        active={archiveSortField === 'check_ins'}
                        direction={archiveSortField === 'check_ins' ? archiveSortDirection : 'asc'}
                        onClick={() => handleArchiveSort('check_ins')}
                      >
                        Check-ins
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={archiveSortField === 'closed'}
                        direction={archiveSortField === 'closed' ? archiveSortDirection : 'asc'}
                        onClick={() => handleArchiveSort('closed')}
                      >
                        Closed / Cancelled
                      </TableSortLabel>
                    </TableCell>
                    <TableCell align="right">Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {(archivedPerPage === -1 ? filteredArchivedNets : filteredArchivedNets.slice(archivedPage * archivedPerPage, (archivedPage + 1) * archivedPerPage)).map((net) => {
                    const isCancelled = net.status === 'cancelled';
                    return (
                      <TableRow key={net.id} hover>
                        <TableCell>
                          {net.name}
                          {isDemoNet(net) && <> <DemoChip net={net} preferUtc={user?.prefer_utc} /></>}
                          {isCancelled && net.cancel_reason && (
                            <Typography
                              variant="caption"
                              sx={{
                                color: "text.secondary",
                                display: "block"
                              }}>
                              {net.cancel_reason}
                            </Typography>
                          )}
                        </TableCell>
                        <TableCell>
                          <Chip
                            size="small"
                            label={isCancelled ? 'Cancelled' : 'Archived'}
                            color={isCancelled ? 'warning' : 'default'}
                            variant={isCancelled ? 'filled' : 'outlined'}
                          />
                        </TableCell>
                        <TableCell>
                          {net.owner_callsign || 'Unknown'}
                          {net.owner_name && ` (${net.owner_name})`}
                        </TableCell>
                        <TableCell align="center">{net.check_in_count ?? 0}</TableCell>
                        <TableCell>
                          {(net.closed_at || net.cancelled_at)
                            ? formatDateTime((net.closed_at || net.cancelled_at)!, user?.prefer_utc || false)
                            : 'N/A'}
                        </TableCell>
                        <TableCell align="right">
                          <Tooltip title="View net">
                            <IconButton
                              size="small"
                              color="primary"
                              onClick={() => {
                                setShowArchived(false);
                                navigate(`/nets/${net.id}`);
                              }}
                            >
                              <SearchIcon />
                            </IconButton>
                          </Tooltip>
                          {/* A cancelled net never ran, so there's no log to export or report on */}
                          {!isCancelled && (
                            <>
                              <Tooltip title="Export log">
                                <IconButton
                                  size="small"
                                  onClick={() => handleExportCSV(net)}
                                >
                                  <DownloadIcon />
                                </IconButton>
                              </Tooltip>
                              <Tooltip title="Net report (PDF)">
                                <IconButton
                                  size="small"
                                  onClick={() => navigate(`/nets/${net.id}/report`)}
                                >
                                  <PictureAsPdfIcon />
                                </IconButton>
                              </Tooltip>
                            </>
                          )}
                          {actionsFor(net).lifecycle && (
                            isCancelled ? (
                              <Tooltip title="Restore net">
                                <IconButton
                                  size="small"
                                  color="warning"
                                  onClick={() => handleRestore(net)}
                                >
                                  <UnarchiveIcon />
                                </IconButton>
                              </Tooltip>
                            ) : (
                              <Tooltip title="Unarchive net">
                                <IconButton
                                  size="small"
                                  color="warning"
                                  onClick={() => handleUnarchive(net)}
                                >
                                  <UnarchiveIcon />
                                </IconButton>
                              </Tooltip>
                            )
                          )}
                          {user?.role === 'admin' && (
                            <Tooltip title="Delete net">
                              <IconButton
                                size="small"
                                color="error"
                                onClick={() => handleDeleteClick(net)}
                              >
                                <DeleteIcon />
                              </IconButton>
                            </Tooltip>
                          )}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </TableContainer>
            <TablePagination
              component="div"
              count={filteredArchivedNets.length}
              page={archivedPage}
              onPageChange={(_, newPage) => setArchivedPage(newPage)}
              rowsPerPage={archivedPerPage}
              onRowsPerPageChange={(e) => { setArchivedPerPage(parseInt(e.target.value, 10)); setArchivedPage(0); }}
              rowsPerPageOptions={[25, 50, { label: 'All', value: -1 }]}
              labelRowsPerPage="Per page:"
            />
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* ========== CANCEL / DELETE CONFIRMATION DIALOG ========== */}
      {/* A draft/scheduled net (isCancelFlow) hasn't happened yet, so removing */}
      {/* it here is a soft, reversible CANCELLED status - not a delete. It stays */}
      {/* as a row (logged, findable in Archived Nets, restorable) instead of */}
      {/* vanishing, which also stops the recurring schedule from silently */}
      {/* recreating it. Active/lobby/closed nets still get the real, permanent */}
      {/* delete below - this only applies to a *scheduled* occurrence. */}
      {/* Hard-coded button colors per design: */}
      {/*   - Keep Net / dismiss: blue (primary) – default safe action */}
      {/*   - Cancel Net: yellow (warning)  – reversible, keeps the record */}
      {/*   - Archive: yellow (warning) – only for closed nets, hides from */}
      {/*     active list while preserving check-ins/chat for later review */}
      {/*   - Delete: red (error)      – permanent destruction of all data */}
      <Dialog
        open={deleteConfirmOpen}
        onClose={() => setDeleteConfirmOpen(false)}
        maxWidth="sm"
        fullWidth
        slotProps={{
          paper: { sx: { m: { xs: 1, sm: 4 } } }
        }}
      >
        {isCancelFlow ? (
          <>
            <DialogTitle>Cancel "{netToDelete?.name}"?</DialogTitle>
            <DialogContent>
              <Typography sx={{ mb: 2 }}>
                This net will be marked <strong>Cancelled</strong> and removed from the
                active dashboard. Unlike a delete, it stays on record in{' '}
                <strong>Archived Nets</strong> and won't be automatically recreated by
                the recurring schedule. You can restore it later if plans change.
              </Typography>
              <TextField
                label="Reason (optional)"
                value={cancelReason}
                onChange={(e) => setCancelReason(e.target.value)}
                fullWidth
                multiline
                minRows={2}
                placeholder="e.g. in-person meeting instead, work conflict, no volunteers this week"
                sx={{ mb: 1 }}
              />
            </DialogContent>
            <DialogActions sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, px: 3, pb: 2 }} disableSpacing>
              <Button
                onClick={() => setDeleteConfirmOpen(false)}
                variant="outlined"
                color="inherit"
              >
                Keep Net
              </Button>
              <Button
                onClick={handleCancelConfirm}
                variant="contained"
                color="error"
                startIcon={<ReportIcon />}
              >
                Cancel Net
              </Button>
            </DialogActions>
          </>
        ) : (
          <>
            <DialogTitle>Delete "{netToDelete?.name}"?</DialogTitle>
            <DialogContent>
              <DeleteNetWarning logDue={isLogDue(netToDelete)} />
              {netToDelete?.status === 'closed' ? (
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  If you only want to clear this net out of the active list while keeping
                  the log for later, choose <strong>Archive</strong> instead. Archived
                  nets stay searchable and can be restored at any time.
                </Typography>
              ) : netToDelete?.status === 'active' || netToDelete?.status === 'lobby' ? (
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  If you'd rather keep the log for the record, choose
                  {' '}<strong>Close &amp; Archive</strong>. The net is closed normally
                  (a complete log is emailed to you), then immediately archived so it
                  disappears from the active list but every check-in and chat message
                  is preserved and downloadable.
                </Typography>
              ) : (
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  If you'd rather keep the log for the record, close the net first and
                  then archive it &mdash; archiving hides the net from the active list
                  but preserves every check-in and message.
                </Typography>
              )}
            </DialogContent>
            {/* Wraps onto more lines on a phone (DESIGN.md "Dialog Button Colors") */}
            <DialogActions sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, px: 3, pb: 2 }} disableSpacing>
              {/* Outlined Cancel — keep on the left, the safe default */}
              <Button
                onClick={() => setDeleteConfirmOpen(false)}
                variant="outlined"
                color="inherit"
              >
                Cancel
              </Button>
              {/* Green Close & Archive — for active/lobby nets, runs close */}
              {/* (which emails the full log to the owner) then archive in one */}
              {/* shot. Saves the manager from a two-step "close, then archive" */}
              {/* dance when they realize mid-net they want to keep the record. */}
              {(netToDelete?.status === 'active' || netToDelete?.status === 'lobby') && (
                <Button
                  onClick={async () => {
                    if (!netToDelete) return;
                    const id = netToDelete.id;
                    const name = netToDelete.name;
                    setDeleteConfirmOpen(false);
                    setNetToDelete(null);
                    try {
                      await netApi.close(id);
                      await netApi.archive(id);
                      fetchNets();
                      if (showArchived) fetchArchivedNets();
                      setSnackbar({ open: true, message: `"${name}" closed and archived. The log was emailed to you.`, severity: 'success' });
                    } catch (error: any) {
                      console.error('Failed to close & archive net:', error);
                      // Nobody is credited as NCS: that's answered in the net's own Close window
                      const message = error?.response?.data?.detail === NCS_NEEDED_DETAIL
                        ? `Open "${name}" and close it there, to choose who ran it.`
                        : getErrorMessage(error, 'Failed to close and archive net');
                      setSnackbar({ open: true, message, severity: 'error' });
                    }
                  }}
                  variant="contained"
                  color="success"
                  startIcon={<ArchiveIcon />}
                >
                  Close &amp; Archive
                </Button>
              )}
              {/* Blue Archive — only valid for closed nets (the only state */}
              {/* the existing archive endpoint accepts) */}
              {canArchiveNet(netToDelete) && (
                <Button
                  onClick={async () => {
                    if (!netToDelete) return;
                    const id = netToDelete.id;
                    setDeleteConfirmOpen(false);
                    setNetToDelete(null);
                    await handleArchiveNet(id);
                  }}
                  variant="contained"
                  color="primary"
                  startIcon={<ArchiveIcon />}
                >
                  Archive Instead
                </Button>
              )}
              {/* Red Delete — destructive, requires explicit click */}
              <Button
                onClick={handleDeleteConfirm}
                variant="contained"
                color="error"
                startIcon={<DeleteIcon />}
              >
                Delete Permanently
              </Button>
            </DialogActions>
          </>
        )}
      </Dialog>

      {/* ========== EMAIL SUBSCRIBERS DIALOG ========== */}
      <Dialog open={emailDialogOpen} onClose={() => setEmailDialogOpen(false)} maxWidth="sm" fullWidth slotProps={{
        paper: { sx: { m: { xs: 1, sm: 4 } } }
      }}>
        <DialogTitle>Email Subscribers - {emailNet?.name}</DialogTitle>
        <DialogContent>
          <Box sx={{ pt: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <TextField
              label="Subject"
              value={emailForm.subject}
              onChange={(e) => setEmailForm({ ...emailForm, subject: e.target.value })}
              required
              fullWidth
              placeholder="e.g., Net Cancelled for Dec 25"
            />
            <TextField
              label="Message"
              value={emailForm.message}
              onChange={(e) => setEmailForm({ ...emailForm, message: e.target.value })}
              onKeyDown={(e: React.KeyboardEvent) => {
                if (e.key === 'Enter' && e.ctrlKey && emailForm.subject && emailForm.message && !emailSending) {
                  e.preventDefault();
                  handleSendEmail();
                }
              }}
              required
              multiline
              rows={6}
              fullWidth
              placeholder="Enter your message to subscribers..."
              helperText="Ctrl+Enter to send. This will be sent to all users subscribed to this net's template who have email notifications enabled."
            />
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEmailDialogOpen(false)}>Cancel</Button>
          <Button 
            onClick={handleSendEmail} 
            variant="contained" 
            disabled={!emailForm.subject || !emailForm.message || emailSending}
          >
            {emailSending ? <CircularProgress size={24} /> : 'Send Email'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* NCS Staff Modal */}
      <NCSStaffModal
        open={staffModalOpen}
        onClose={() => {
          setStaffModalOpen(false);
          setSelectedNet(null);
        }}
        net={selectedNet ? {
          id: selectedNet.id,
          name: selectedNet.name,
          owner_id: selectedNet.owner_id,
          owner_callsign: selectedNet.owner_callsign || undefined,
          owner_name: selectedNet.owner_name || undefined,
          status: selectedNet.status,
          template_id: selectedNet.template_id ?? null,
        } : null}
        onUpdate={fetchNets}
      />

      {/* Snackbar for toast notifications */}
      <Snackbar
        open={snackbar.open}
        autoHideDuration={6000}
        onClose={() => setSnackbar({ ...snackbar, open: false })}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert onClose={() => setSnackbar({ ...snackbar, open: false })} severity={snackbar.severity} sx={{ width: '100%' }}>
          {snackbar.message}
        </Alert>
      </Snackbar>
    </Container>
  );
};

export default Dashboard;
