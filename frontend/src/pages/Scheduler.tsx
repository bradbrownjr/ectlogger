import React, { useEffect, useState, useCallback, useMemo } from 'react';
import type { CalendarEvent } from '../utils/calendarExport';
import useLocalStorage from '../hooks/useLocalStorage';
import { STORAGE_KEYS } from '../utils/localStorageKeys';
import { useNavigate } from 'react-router-dom';
import {
  Container,
  Button,
  Typography,
  Box,
  Chip,
  Fab,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Switch as _Switch,
  FormControlLabel as _FormControlLabel,
  useMediaQuery,
  useTheme,
  Tooltip,
  ToggleButton,
  ToggleButtonGroup,
  Collapse,
  InputAdornment,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Checkbox,
  Snackbar,
  Alert,
  Radio,
  RadioGroup,
  FormControl,
  FormControlLabel as MuiFormControlLabel,
  CircularProgress,
  Pagination,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import EditIcon from '@mui/icons-material/Edit';
import DeleteIcon from '@mui/icons-material/Delete';
import NotificationsActiveIcon from '@mui/icons-material/NotificationsActive';
import NotificationsOffIcon from '@mui/icons-material/NotificationsOff';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import GroupsIcon from '@mui/icons-material/Groups';
import CalendarMonthIcon from '@mui/icons-material/CalendarMonth';
import BarChartIcon from '@mui/icons-material/BarChart';
import ViewModuleIcon from '@mui/icons-material/ViewModule';
import ViewListIcon from '@mui/icons-material/ViewList';
// Not CalendarMonthIcon: that one is already the date-sort toggle beside it.
import CalendarViewMonthIcon from '@mui/icons-material/CalendarViewMonth';
import CallMergeIcon from '@mui/icons-material/CallMerge';
import WarningAmberIcon from '@mui/icons-material/WarningAmber';
import FilterListIcon from '@mui/icons-material/FilterList';
import SortByAlphaIcon from '@mui/icons-material/SortByAlpha';
import SearchIcon from '@mui/icons-material/Search';
import ClearIcon from '@mui/icons-material/Clear';
import StarIcon from '@mui/icons-material/Star';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import RssFeedIcon from '@mui/icons-material/RssFeed';
import CampaignIcon from '@mui/icons-material/Campaign';
import { templateApi, netApi as _netApi, ncsRotationApi, BACKEND_ORIGIN } from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import { setScheduleSubscription } from '../utils/scheduleSubscription';
import { useAuth } from '../contexts/AuthContext';
import NCSStaffModal from '../components/NCSStaffModal';
import DemoChip from '../components/DemoChip';
import { isDemoScheduleType } from '../utils/demoNet';
import ScheduleCard, { Schedule, computeNextOccurrence, formatSchedule, isAdHocSchedule } from '../components/scheduler/ScheduleCard';
import ScheduleAnnouncementsDialog from '../components/scheduler/ScheduleAnnouncementsDialog';
import ScheduleCalendar from '../components/scheduler/ScheduleCalendar';
import { useFavorites } from '../hooks/useFavorites';
import useAccountSortOrder from '../hooks/useAccountSortOrder';
import { formatFrequencyList } from '../utils/frequencyList';
import { describeMergeConflicts } from '../utils/mergeConflicts';

const Scheduler: React.FC = () => {
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [loading, setLoading] = useState(true);
  const [rotationModalOpen, setRotationModalOpen] = useState(false);
  const [selectedSchedule, setSelectedSchedule] = useState<Schedule | null>(null);
  // View mode persists across sessions
  const [viewMode, setViewMode] = useLocalStorage<'card' | 'list' | 'calendar'>(STORAGE_KEYS.SCHEDULER_VIEW_MODE, 'card');
  const [showFilter, setShowFilter] = useState(false);
  const [scheduleFilter, setScheduleFilter] = useState('');
  const [schedulePage, setSchedulePage] = useState(1);
  // ========== MERGE MODE STATE ==========
  const [mergeMode, setMergeMode] = useState(false);
  const [mergeSelected, setMergeSelected] = useState<Set<number>>(new Set());
  const [mergeDialogOpen, setMergeDialogOpen] = useState(false);
  // List view's announcements dialog (card view keeps its own per card).
  const [announcementsSchedule, setAnnouncementsSchedule] = useState<Schedule | null>(null);
  const [mergeTargetId, setMergeTargetId] = useState<number | null>(null);
  const [mergePreview, setMergePreview] = useState<any>(null);
  const [mergeLoading, setMergeLoading] = useState(false);
  const [mergeError, setMergeError] = useState<string | null>(null);
  const [mergeSuccess, setMergeSuccess] = useState<string | null>(null);
  // ========== SCHEDULE DELETE DIALOG STATE ==========
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const [scheduleToDelete, setScheduleToDelete] = useState<Schedule | null>(null);
  const navigate = useNavigate();
  const { user, isAuthenticated } = useAuth();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('sm'));
  // Sort order persists on the account so it follows the user across devices
  const [sortOrder, setSortOrder] = useAccountSortOrder<'alpha' | 'date'>(
    user?.schedule_sort_order, 'schedule_sort_order', 'date', STORAGE_KEYS.SCHEDULER_SORT_ORDER
  );

  // Favorites — stored in localStorage per user so each person's pins survive a page reload
  const [favoriteError, setFavoriteError] = useState<string | null>(null);
  const [favorites, toggleFavorite] = useFavorites(user?.id, setFavoriteError);

  useEffect(() => {
    fetchSchedules();
  }, []);

  const handleOpenRotationModal = (schedule: Schedule) => {
    setSelectedSchedule(schedule);
    setRotationModalOpen(true);
  };

  const handleCloseRotationModal = () => {
    setRotationModalOpen(false);
    setSelectedSchedule(null);
  };

  const fetchSchedules = async () => {
    try {
      const response = await templateApi.list();
      const schedulesData = response.data;
      
      // Fetch next NCS for each schedule (in parallel)
      const schedulesWithNCS = await Promise.all(
        schedulesData.map(async (schedule: Schedule) => {
          try {
            const ncsResponse = await ncsRotationApi.getNextNCS(schedule.id);
            return { ...schedule, nextNCS: ncsResponse.data };
          } catch {
            // No NCS rotation configured for this schedule
            return { ...schedule, nextNCS: null };
          }
        })
      );
      
      setSchedules(schedulesWithNCS);
    } catch (error) {
      console.error('Failed to fetch schedules:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleSubscribe = async (scheduleId: number) => {
    // Refresh to update subscription status and subscriber count
    if (await setScheduleSubscription(scheduleId, true)) fetchSchedules();
  };

  const handleUnsubscribe = async (scheduleId: number) => {
    if (await setScheduleSubscription(scheduleId, false)) fetchSchedules();
  };

  const handleCreateNetFromSchedule = async (scheduleId: number) => {
    try {
      const response = await templateApi.createNetFromTemplate(scheduleId);
      navigate(`/nets/${response.data.id}`);
    } catch (error: any) {
      console.error('Failed to create net from schedule:', error);
      alert(getErrorMessage(error, 'Failed to create net'));
    }
  };

  const handleDelete = (scheduleId: number) => {
    const schedule = schedules.find(s => s.id === scheduleId);
    if (!schedule) return; // guard: schedule not in local state, nothing to show
    setScheduleToDelete(schedule);
    setDeleteConfirmOpen(true);
  };

  const handleDeleteConfirm = async () => {
    if (!scheduleToDelete) return;
    try {
      await templateApi.delete(scheduleToDelete.id);
      fetchSchedules();
    } catch (error: any) {
      console.error('Failed to delete schedule:', error);
      setMergeError(getErrorMessage(error, 'Failed to delete schedule'));
    } finally {
      setDeleteConfirmOpen(false);
      setScheduleToDelete(null);
    }
  };

  const isAdmin = user?.role === 'admin';
  // can_manage and can_create_net are the same permission (templates_core.py
  // sets one equal to the other), so one helper covers both. The server
  // answers for an admin as a regular user unless admin mode is open.
  const canManageSchedule = (schedule: Schedule) => schedule.can_manage ?? false;

  // ========== MERGE MODE HELPERS ==========
  /** Can the current user merge or delete this schedule? Its manager, an
   *  active co-manager, or an admin: templates_core.may_administer_schedule,
   *  which the server checks for both. */
  const canMerge = useCallback((schedule: Schedule) => {
    return isAdmin || !!schedule.is_owner_or_co_manager;
  }, [isAdmin]);

  /** Number of templates the user could merge */
  const mergeableCount = schedules.filter(canMerge).length;

  const handleToggleMergeSelect = (id: number) => {
    setMergeSelected(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleExitMergeMode = () => {
    setMergeMode(false);
    setMergeSelected(new Set());
    setMergePreview(null);
    setMergeTargetId(null);
  };

  const handleOpenMergeDialog = async () => {
    if (mergeSelected.size < 2) return;
    // Default target = first selected
    const selectedIds = Array.from(mergeSelected);
    setMergeTargetId(selectedIds[0]);
    setMergeDialogOpen(true);
    // Fetch preview with first selected as target
    await fetchMergePreview(selectedIds[0], selectedIds.filter(id => id !== selectedIds[0]));
  };

  const fetchMergePreview = async (targetId: number, sourceIds: number[]) => {
    setMergeLoading(true);
    setMergeError(null);
    try {
      const response = await templateApi.mergePreview({
        target_template_id: targetId,
        source_template_ids: sourceIds,
      });
      setMergePreview(response.data);
    } catch (error: any) {
      setMergeError(getErrorMessage(error, 'Failed to load merge preview'));
      setMergePreview(null);
    } finally {
      setMergeLoading(false);
    }
  };

  const handleMergeTargetChange = async (newTargetId: number) => {
    setMergeTargetId(newTargetId);
    const sourceIds = Array.from(mergeSelected).filter(id => id !== newTargetId);
    await fetchMergePreview(newTargetId, sourceIds);
  };

  // The preview's differences in words (utils/mergeConflicts.ts)
  const mergeConflictRows = useMemo(() => describeMergeConflicts(
    mergePreview?.conflicts ?? [],
    mergeTargetId,
    (id) => {
      const schedule = schedules.find((s) => s.id === id);
      return schedule ? formatSchedule(schedule) : undefined;
    },
  ), [mergePreview, mergeTargetId, schedules]);

  const handleConfirmMerge = async () => {
    if (!mergeTargetId) return;
    const sourceIds = Array.from(mergeSelected).filter(id => id !== mergeTargetId);
    setMergeLoading(true);
    setMergeError(null);
    try {
      const response = await templateApi.merge({
        target_template_id: mergeTargetId,
        source_template_ids: sourceIds,
      });
      const r = response.data;
      setMergeSuccess(
        `Merged ${r.templates_deleted} schedule${r.templates_deleted !== 1 ? 's' : ''} into target. ` +
        `Moved ${r.nets_moved} net${r.nets_moved !== 1 ? 's' : ''}, ` +
        `${r.subscribers_moved} subscriber${r.subscribers_moved !== 1 ? 's' : ''}, ` +
        `${r.staff_moved} staff, ${r.rotation_members_moved} rotation member${r.rotation_members_moved !== 1 ? 's' : ''}.`
      );
      setMergeDialogOpen(false);
      handleExitMergeMode();
      fetchSchedules();
    } catch (error: any) {
      setMergeError(getErrorMessage(error, 'Merge failed'));
    } finally {
      setMergeLoading(false);
    }
  };

  // ========== SCHEDULE GROUPS ==========
  // The card and list views split the schedules into groups, each with its
  // own heading and its own grid of cards or table: the viewer's favorites,
  // then scheduled nets, then ad-hoc (on demand) ones, as the calendar view
  // lists ad-hoc nets apart. Favorites lead regardless of type, or a starred
  // ad-hoc net sits below every scheduled one (Brad, 2026-10-30).
  const SCHEDULE_GROUPS = [
    { key: 'favorites', label: 'Favorites' },
    { key: 'scheduled', label: 'Scheduled nets' },
    { key: 'adhoc', label: 'Ad-hoc nets' },
  ] as const;
  const scheduleGroupKey = (schedule: Schedule) =>
    favorites.has(schedule.id) ? 'favorites' : isAdHocSchedule(schedule) ? 'adhoc' : 'scheduled';
  const scheduleGroupOrder = (schedule: Schedule) =>
    SCHEDULE_GROUPS.findIndex((group) => group.key === scheduleGroupKey(schedule));

  // ========== SCHEDULE FILTERING ==========
  const filteredSchedules = schedules
    .filter((schedule) => {
      if (!scheduleFilter) return true;
      const searchTerm = scheduleFilter.toLowerCase();
      return (
        schedule.name.toLowerCase().includes(searchTerm) ||
        (schedule.description?.toLowerCase() || '').includes(searchTerm) ||
        (schedule.owner_callsign?.toLowerCase() || '').includes(searchTerm) ||
        (schedule.owner_name?.toLowerCase() || '').includes(searchTerm) ||
        (schedule.nextNCS?.user_callsign?.toLowerCase() || '').includes(searchTerm) ||
        schedule.frequencies.some((f: any) =>
          (f.frequency?.toLowerCase() || '').includes(searchTerm) ||
          (f.network?.toLowerCase() || '').includes(searchTerm) ||
          (f.talkgroup?.toLowerCase() || '').includes(searchTerm)
        )
      );
    })
    .sort((a, b) => {
      // Favorites, scheduled nets, then ad-hoc ones, each under its own
      // heading (see SCHEDULE GROUPS above).
      const groupDiff = scheduleGroupOrder(a) - scheduleGroupOrder(b);
      if (groupDiff !== 0) return groupDiff;

      if (sortOrder === 'date') {
        // one_time nets always sort after recurring nets
        const aOneTime = a.schedule_type === 'one_time' ? 1 : 0;
        const bOneTime = b.schedule_type === 'one_time' ? 1 : 0;
        if (aOneTime !== bOneTime) return aOneTime - bOneTime;

        const aDate = computeNextOccurrence(a);
        const bDate = computeNextOccurrence(b);
        if (aDate !== bDate) return aDate - bDate;
      }
      // Alphabetical (primary for alpha mode, tiebreaker for date mode)
      return a.name.localeCompare(b.name);
    });

  const SCHEDULE_PAGE_SIZE = 25;
  const schedulePageCount = Math.max(1, Math.ceil(filteredSchedules.length / SCHEDULE_PAGE_SIZE));
  const pagedSchedules = filteredSchedules.slice(
    (schedulePage - 1) * SCHEDULE_PAGE_SIZE,
    schedulePage * SCHEDULE_PAGE_SIZE
  );

  // ========== SCHEDULE GROUPS ON THIS PAGE ==========
  // The filter and paging work on the whole list first, so a group is
  // whatever of it lands on this page. With only one group in the filtered
  // list there is one unheaded group: a heading over everything says nothing.
  const showGroupHeadings = new Set(filteredSchedules.map(scheduleGroupKey)).size > 1;
  const pageGroups: { label: string | null; schedules: Schedule[] }[] = showGroupHeadings
    ? SCHEDULE_GROUPS
        .map((group) => ({ label: group.label, schedules: pagedSchedules.filter((schedule) => scheduleGroupKey(schedule) === group.key) }))
        .filter((group) => group.schedules.length > 0)
    : [{ label: null, schedules: pagedSchedules }];
  const renderGroups = (renderGroup: (schedules: Schedule[]) => React.ReactNode) => (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      {pageGroups.map((group) => (
        <Box key={group.label ?? 'all'}>
          {group.label && (
            <Typography variant="subtitle1" component="h3" sx={{ mb: 1 }}>
              {group.label}
            </Typography>
          )}
          {renderGroup(group.schedules)}
        </Box>
      ))}
    </Box>
  );

  // ========== SCHEDULE CARD ==========
  // One schedule's card with this page's handlers and permissions. Used by the
  // card view and by the calendar's details popover, so both show the same card.
  const renderScheduleCard = (schedule: Schedule, calendarDate?: CalendarEvent | null) => (
    <ScheduleCard
      // can_create_net overridden here rather than left raw: this is
      // the ONE field ScheduleCard reads directly off `schedule`
      // rather than via an explicit prop (see its own "Create Net"
      // button gate), so it needs the same masking canManage below
      // gets, or a simulating admin's "Create net now" button would
      // stay visible/enabled off the server's real (unmasked) value.
      schedule={{ ...schedule, can_create_net: canManageSchedule(schedule) }}
      favorites={favorites}
      onToggleFavorite={toggleFavorite}
      isAuthenticated={isAuthenticated}
      canManage={!!(canManageSchedule(schedule) || isAdmin)}
      canAdminister={canMerge(schedule)}
      onCreateNet={() => handleCreateNetFromSchedule(schedule.id)}
      onOpenRotationModal={() => handleOpenRotationModal(schedule)}
      onSubscribe={() => handleSubscribe(schedule.id)}
      onUnsubscribe={() => handleUnsubscribe(schedule.id)}
      onDelete={() => handleDelete(schedule.id)}
      calendarDate={calendarDate}
    />
  );

  // ========== CARD VIEW RENDERER ==========
  // auto-fill, not auto-fit: auto-fit stretches a short group's cards across
  // the row, so a group of one card spanned the page and the two groups'
  // cards were different widths.
  const renderCardView = () => renderGroups((schedules) => (
    <Box
      sx={{
        display: 'grid',
        gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fill, minmax(max(300px, calc(100% / 6 - 20px)), 1fr))' },
        gap: { xs: 2, sm: 3 },
      }}
    >
      {schedules.map((schedule: Schedule) => (
        <Box
          key={schedule.id}
          sx={{
            position: 'relative',
            opacity: mergeMode && !canMerge(schedule) ? 0.4 : 1,
            pointerEvents: mergeMode && !canMerge(schedule) ? 'none' : 'auto',
          }}
        >
          {/* Merge mode checkbox overlay on top-right of card */}
          {mergeMode && canMerge(schedule) && (
            <Checkbox
              checked={mergeSelected.has(schedule.id)}
              onChange={() => handleToggleMergeSelect(schedule.id)}
              sx={{
                position: 'absolute', top: 4, right: 4, zIndex: 2,
                bgcolor: 'background.paper', borderRadius: 1,
                boxShadow: 1,
              }}
            />
          )}
          {renderScheduleCard(schedule)}
        </Box>
      ))}
    </Box>
  ));

  // ========== LIST VIEW RENDERER ==========
  // One table per group (SCHEDULE GROUPS). Fixed widths keep the columns of
  // the two tables lined up: each would otherwise size its columns to its own
  // contents. Below minWidth the table scrolls sideways, as it always has.
  const renderListView = () => renderGroups((schedules) => (
    <TableContainer component={Paper} sx={{ overflowX: 'auto' }}>
      <Table size="small" sx={{ tableLayout: 'fixed', minWidth: 900 }}>
        <TableHead>
          <TableRow>
            {/* Merge mode checkbox column */}
            {mergeMode && <TableCell padding="checkbox" sx={{ width: 48 }} />}
            <TableCell sx={{ width: '26%' }}>Name</TableCell>
            <TableCell sx={{ width: '15%' }}>Schedule</TableCell>
            <TableCell sx={{ width: '13%' }}>NCS/Manager</TableCell>
            <TableCell>Frequencies</TableCell>
            <TableCell align="center" sx={{ width: 104 }}>Subscribers</TableCell>
            <TableCell align="right" sx={{ width: '20%' }}>Actions</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {schedules.map((schedule: Schedule) => (
            <TableRow
              key={schedule.id}
              hover
              sx={{ opacity: mergeMode && !canMerge(schedule) ? 0.4 : 1 }}
            >
              {/* Merge mode checkbox */}
              {mergeMode && (
                <TableCell padding="checkbox">
                  {canMerge(schedule) && (
                    <Checkbox
                      checked={mergeSelected.has(schedule.id)}
                      onChange={() => handleToggleMergeSelect(schedule.id)}
                      size="small"
                    />
                  )}
                </TableCell>
              )}
              <TableCell>
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                  <Tooltip title={favorites.has(schedule.id) ? 'Remove from favorites' : 'Add to favorites'}>
                    <IconButton
                      size="small"
                      onClick={() => toggleFavorite(schedule.id)}
                      sx={{ color: favorites.has(schedule.id) ? 'warning.main' : 'action.disabled', p: 0.25 }}
                    >
                      {favorites.has(schedule.id) ? <StarIcon sx={{ fontSize: 16 }} /> : <StarBorderIcon sx={{ fontSize: 16 }} />}
                    </IconButton>
                  </Tooltip>
                  <Typography variant="body2" sx={{
                    fontWeight: "medium"
                  }}>{schedule.name}</Typography>
                  {isDemoScheduleType(schedule.schedule_type) && <DemoChip />}
                  {!schedule.is_active && <Chip label="Inactive" size="small" />}
                </Box>
                {schedule.description && (
                  <Typography
                    variant="caption"
                    sx={{
                      color: "text.secondary",
                      display: 'block'
                    }}>
                    {schedule.description.length > 40 ? `${schedule.description.substring(0, 40)}...` : schedule.description}
                  </Typography>
                )}
              </TableCell>
              <TableCell>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  {formatSchedule(schedule)}
                </Typography>
              </TableCell>
              <TableCell>
                <Typography variant="body2">
                  {schedule.nextNCS ? (
                    <>
                      {schedule.nextNCS.user_callsign}
                      <Typography component="span" variant="caption" sx={{
                        color: "text.secondary"
                      }}> (next)</Typography>
                    </>
                  ) : (
                    schedule.owner_callsign || 'Unknown'
                  )}
                </Typography>
              </TableCell>
              <TableCell>
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  {formatFrequencyList(schedule.frequencies)}
                </Typography>
              </TableCell>
              <TableCell align="center">
                <Chip label={schedule.subscriber_count} size="small" variant="outlined" />
              </TableCell>
              {/* Icons wrap inside the fixed column width: a manager can have seven */}
              <TableCell align="right">
                {canManageSchedule(schedule) && (
                  <Tooltip title="Create net now (skip auto-schedule)">
                    <IconButton size="small" color="success" onClick={() => handleCreateNetFromSchedule(schedule.id)}>
                      <PlayArrowIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
                <Tooltip title="Statistics">
                  <IconButton size="small" sx={{ color: '#ff9800' }} onClick={() => navigate(`/statistics/schedules/${schedule.id}`)}>
                    <BarChartIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
                <Tooltip title="Net Staff">
                  <IconButton size="small" sx={{ color: '#9c27b0' }} onClick={() => handleOpenRotationModal(schedule)}>
                    <GroupsIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
                {/* Only when the schedule has announcements, same as the card view */}
                {!!schedule.announcements?.trim() && (
                  <Tooltip title="Announcements">
                    <IconButton size="small" onClick={() => setAnnouncementsSchedule(schedule)}>
                      <CampaignIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
                {isAuthenticated && (
                  schedule.is_subscribed ? (
                    <Tooltip title="Unsubscribe">
                      <IconButton size="small" color="primary" onClick={() => handleUnsubscribe(schedule.id)}>
                        <NotificationsActiveIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  ) : (
                    <Tooltip title="Subscribe">
                      <IconButton size="small" onClick={() => handleSubscribe(schedule.id)}>
                        <NotificationsOffIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  )
                )}
                {(canManageSchedule(schedule) || isAdmin) && (
                  <>
                    <Tooltip title="Edit">
                      <IconButton size="small" onClick={() => navigate(`/scheduler/${schedule.id}/edit`)}>
                        <EditIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  </>
                )}
                {/* Delete is for the manager, co-managers and admins only — */}
                {/* staff/NCS rotation members can run a schedule but not destroy it. */}
                {canMerge(schedule) && (
                  <Tooltip title="Delete">
                    <IconButton size="small" color="error" onClick={() => handleDelete(schedule.id)}>
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  ));

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
      {/* ========== HEADER WITH SORT, FILTER, AND VIEW TOGGLE ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2, flexWrap: 'wrap', gap: 1 }}>
        <Typography variant={isMobile ? "h5" : "h4"} component="h1">
          📅 {isMobile ? 'Schedule' : 'Net Schedule'}
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          {!isMobile && (
            <Typography variant="caption" sx={{
              color: "text.secondary"
            }}>
              Times in {Intl.DateTimeFormat().resolvedOptions().timeZone}
            </Typography>
          )}
          {/* RSS feed link - subscribe to upcoming nets in the next 14 days */}
          <Tooltip title="Subscribe to upcoming nets (RSS)">
            <IconButton
              size="small"
              component="a"
              href={`${BACKEND_ORIGIN}/feed/schedule.xml`}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Subscribe to schedule RSS feed"
            >
              <RssFeedIcon fontSize="small" />
            </IconButton>
          </Tooltip>
          {/* Filter button */}
          <Tooltip title={showFilter ? 'Hide filter' : 'Filter schedules'}>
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
            value={sortOrder}
            exclusive
            onChange={(_, newSort) => {
              if (newSort) setSortOrder(newSort);
            }}
            size="small"
          >
            <ToggleButton value="alpha" aria-label="alphabetical sort">
              <Tooltip title="Sort alphabetically">
                <SortByAlphaIcon fontSize="small" />
              </Tooltip>
            </ToggleButton>
            <ToggleButton value="date" aria-label="date sort">
              <Tooltip title="Sort by next scheduled date">
                <CalendarMonthIcon fontSize="small" />
              </Tooltip>
            </ToggleButton>
          </ToggleButtonGroup>
          {/* View mode toggle */}
          <ToggleButtonGroup
            value={viewMode}
            exclusive
            onChange={(_, newMode) => {
              if (!newMode) return;
              // Merging selects schedule cards or rows, which the calendar has none of.
              if (newMode === 'calendar') handleExitMergeMode();
              setViewMode(newMode);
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
            <ToggleButton value="calendar" aria-label="calendar view">
              <Tooltip title="Calendar view">
                <CalendarViewMonthIcon fontSize="small" />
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
            value={scheduleFilter}
            onChange={(e) => { setScheduleFilter(e.target.value); setSchedulePage(1); }}
            sx={{ flexGrow: 1, maxWidth: 500 }}
            slotProps={{
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchIcon color="action" fontSize="small" />
                  </InputAdornment>
                ),
                endAdornment: scheduleFilter && (
                  <InputAdornment position="end">
                    <IconButton size="small" onClick={() => setScheduleFilter('')}>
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
            {filteredSchedules.length} of {schedules.length}
          </Typography>
        </Box>
      </Collapse>

      {/* ========== SCHEDULES DISPLAY ========== */}
      {loading ? (
        <Typography>Loading Nets...</Typography>
      ) : viewMode === 'calendar' ? (
        // Shown even with no schedules or no filter matches: the ad-hoc list
        // below the grid can still have nets in it.
        <ScheduleCalendar
          visibleSchedules={filteredSchedules}
          allSchedules={schedules}
          favorites={favorites}
          filterText={scheduleFilter}
          renderScheduleCard={renderScheduleCard}
        />
      ) : schedules.length === 0 ? (
        <Box sx={{ textAlign: 'center', mt: 8 }}>
          <Typography variant="h6" gutterBottom sx={{
            color: "text.secondary"
          }}>
            None scheduled yet
          </Typography>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Create your first schedule to get started
          </Typography>
        </Box>
      ) : filteredSchedules.length === 0 ? (
        <Box sx={{ textAlign: 'center', mt: 8 }}>
          <Typography variant="h6" gutterBottom sx={{
            color: "text.secondary"
          }}>
            No schedules match your filter
          </Typography>
          <Button variant="text" onClick={() => setScheduleFilter('')}>
            Clear filter
          </Button>
        </Box>
      ) : (
        <>
          {viewMode === 'card' ? renderCardView() : renderListView()}
          {schedulePageCount > 1 && (
            <Box sx={{ display: 'flex', justifyContent: 'center', mt: 3 }}>
              <Pagination
                count={schedulePageCount}
                page={schedulePage}
                onChange={(_e, value) => setSchedulePage(value)}
                size="small"
                color="primary"
              />
            </Box>
          )}
        </>
      )}

      {/* ========== FLOATING ACTION BUTTONS ========== */}
      {isAuthenticated && (
        <>
          {/* Merge FAB — visible when user can merge 2+ templates and NOT in merge mode */}
          {!mergeMode && mergeableCount >= 2 && viewMode !== 'calendar' && (
            <Tooltip title="Merge schedules">
              <Fab
                color="default"
                aria-label="merge schedules"
                sx={{ position: 'fixed', bottom: 16, right: 80 }}
                onClick={() => setMergeMode(true)}
              >
                <CallMergeIcon />
              </Fab>
            </Tooltip>
          )}
          {/* Cancel merge FAB — visible in merge mode */}
          {mergeMode && (
            <Tooltip title="Cancel merge">
              <Fab
                color="default"
                aria-label="cancel merge"
                sx={{ position: 'fixed', bottom: 16, right: 80 }}
                onClick={handleExitMergeMode}
              >
                <ClearIcon />
              </Fab>
            </Tooltip>
          )}
          <Tooltip title="Create new schedule">
            <Fab
              color="primary"
              aria-label="create schedule"
              sx={{ position: 'fixed', bottom: 16, right: 16 }}
              onClick={() => navigate('/scheduler/create')}
            >
              <AddIcon />
            </Fab>
          </Tooltip>
        </>
      )}

      {/* NCS Staff Modal */}
      <NCSStaffModal
        open={rotationModalOpen}
        onClose={handleCloseRotationModal}
        schedule={selectedSchedule ? {
          id: selectedSchedule.id,
          name: selectedSchedule.name,
          owner_id: selectedSchedule.owner_id,
          owner_callsign: selectedSchedule.owner_callsign || undefined,
          owner_name: selectedSchedule.owner_name || undefined,
        } : null}
        onUpdate={fetchSchedules}
      />

      {/* ========== MERGE SELECTION BAR (bottom of screen in merge mode) ========== */}
      {mergeMode && (
        <Box
          sx={{
            position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 1200,
            bgcolor: 'background.paper', borderTop: 1, borderColor: 'divider',
            py: 1.5, px: 3,
            display: 'flex', alignItems: 'center', justifyContent: 'space-between',
            boxShadow: 3,
          }}
        >
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            <CallMergeIcon fontSize="small" sx={{ verticalAlign: 'middle', mr: 0.5 }} />
            {mergeSelected.size} schedule{mergeSelected.size !== 1 ? 's' : ''} selected
            {mergeSelected.size < 2 && ' (select at least 2)'}
          </Typography>
          <Box sx={{ display: 'flex', gap: 1 }}>
            <Button
              variant="outlined"
              color="inherit"
              startIcon={<ClearIcon />}
              onClick={handleExitMergeMode}
            >
              Cancel
            </Button>
            <Button
              variant="contained"
              color="warning"
              startIcon={<CallMergeIcon />}
              disabled={mergeSelected.size < 2}
              onClick={handleOpenMergeDialog}
            >
              Merge Selected
            </Button>
          </Box>
        </Box>
      )}

      {/* ========== MERGE CONFIRMATION DIALOG ========== */}
      <Dialog
        open={mergeDialogOpen}
        onClose={() => !mergeLoading && setMergeDialogOpen(false)}
        maxWidth="sm"
        fullWidth
        slotProps={{
          paper: { sx: { m: { xs: 1, sm: 4 } } }
        }}
      >
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <CallMergeIcon color="warning" /> Merge Schedules
        </DialogTitle>
        <DialogContent dividers>
          {mergeError && (
            <Alert severity="error" sx={{ mb: 2 }} onClose={() => setMergeError(null)}>
              {mergeError}
            </Alert>
          )}

          {/* Master template selection */}
          <Typography variant="subtitle2" gutterBottom>
            Select the master schedule (the one that will survive):
          </Typography>
          <FormControl component="fieldset" sx={{ mb: 2, width: '100%' }}>
            <RadioGroup
              value={mergeTargetId?.toString() || ''}
              onChange={(e) => handleMergeTargetChange(Number(e.target.value))}
            >
              {Array.from(mergeSelected).map(id => {
                const schedule = schedules.find(s => s.id === id);
                if (!schedule) return null;
                return (
                  <MuiFormControlLabel
                    key={id}
                    value={id.toString()}
                    control={<Radio size="small" />}
                    label={
                      <Box>
                        <Typography variant="body2" sx={{
                          fontWeight: "medium"
                        }}>
                          {schedule.name}
                        </Typography>
                        <Typography variant="caption" sx={{
                          color: "text.secondary"
                        }}>
                          {formatSchedule(schedule)} · {schedule.owner_callsign || 'Unknown owner'}
                          {schedule.subscriber_count > 0 && ` · ${schedule.subscriber_count} subscriber${schedule.subscriber_count !== 1 ? 's' : ''}`}
                        </Typography>
                      </Box>
                    }
                    sx={{ alignItems: 'flex-start', mb: 0.5 }}
                  />
                );
              })}
            </RadioGroup>
          </FormControl>

          {/* Loading spinner */}
          {mergeLoading && (
            <Box sx={{ display: 'flex', justifyContent: 'center', py: 2 }}>
              <CircularProgress size={28} />
            </Box>
          )}

          {/* Preview summary */}
          {mergePreview && !mergeLoading && (
            <>
              <Typography variant="subtitle2" gutterBottom>
                Merge summary:
              </Typography>
              <Box sx={{ bgcolor: 'action.hover', borderRadius: 1, p: 1.5, mb: 2 }}>
                {mergePreview.source_templates.map((src: any) => (
                  <Typography key={src.id} variant="body2">
                    <strong>{src.name}</strong>: {src.net_count} net{src.net_count !== 1 ? 's' : ''}
                    {src.subscriber_count > 0 && `, ${src.subscriber_count} subscriber${src.subscriber_count !== 1 ? 's' : ''}`}
                  </Typography>
                ))}
                <Typography
                  variant="body2"
                  sx={{
                    fontWeight: "medium",
                    mt: 1
                  }}>
                  Total moving to <em>{mergePreview.target_template_name}</em>:
                  {' '}{mergePreview.total_nets_moved} net{mergePreview.total_nets_moved !== 1 ? 's' : ''},
                  {' '}{mergePreview.total_subscribers_moved} new subscriber{mergePreview.total_subscribers_moved !== 1 ? 's' : ''},
                  {' '}{mergePreview.total_staff_moved} staff,
                  {' '}{mergePreview.total_rotation_members_moved} rotation member{mergePreview.total_rotation_members_moved !== 1 ? 's' : ''}
                </Typography>
              </Box>

              {/* Conflict warnings */}
              {mergePreview.conflicts.length > 0 && (
                <>
                  <Typography
                    variant="subtitle2"
                    sx={{
                      color: "warning.main",
                      display: 'flex',
                      alignItems: 'center',
                      gap: 0.5
                    }}>
                    <WarningAmberIcon fontSize="small" /> Settings that differ (source values will be lost):
                  </Typography>
                  <Box sx={{ border: 1, borderColor: 'warning.main', borderRadius: 1, p: 1.5, mb: 2 }}>
                    {mergeConflictRows.map((c, i) => (
                      <Box key={i} sx={{ mb: i < mergeConflictRows.length - 1 ? 1 : 0 }}>
                        <Typography variant="body2" sx={{
                          fontWeight: "medium"
                        }}>
                          {c.field} — from "{c.sourceName}"
                        </Typography>
                        {/* Shows when the values fit on a line (not the check-in fields) */}
                        {c.masterValue !== null && (
                          <Typography variant="caption" component="div" sx={{
                            color: "text.secondary"
                          }}>
                            Master: {c.masterValue} · Source: {c.sourceValue}
                          </Typography>
                        )}
                      </Box>
                    ))}
                  </Box>
                </>
              )}
            </>
          )}

          <Alert severity="warning" variant="outlined" sx={{ mt: 1 }}>
            This will combine all nets, subscribers, and staff into the master schedule. 
            Source schedules will be <strong>permanently deleted</strong>. This cannot be undone.
          </Alert>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setMergeDialogOpen(false)} disabled={mergeLoading}>
            Cancel
          </Button>
          <Button
            variant="contained"
            color="warning"
            onClick={handleConfirmMerge}
            disabled={mergeLoading || !mergePreview || !mergeTargetId}
            startIcon={mergeLoading ? <CircularProgress size={16} /> : <CallMergeIcon />}
          >
            Merge
          </Button>
        </DialogActions>
      </Dialog>

      {/* ========== MERGE SUCCESS SNACKBAR ========== */}
      <Snackbar
        open={!!mergeSuccess}
        autoHideDuration={8000}
        onClose={() => setMergeSuccess(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert severity="success" onClose={() => setMergeSuccess(null)}>
          {mergeSuccess}
        </Alert>
      </Snackbar>

      {/* ========== STAR NOT SAVED SNACKBAR ========== */}
      {/* Shows when starring or unstarring a schedule didn't reach the account */}
      <Snackbar
        open={!!favoriteError}
        autoHideDuration={6000}
        onClose={() => setFavoriteError(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert severity="error" onClose={() => setFavoriteError(null)}>
          {favoriteError}
        </Alert>
      </Snackbar>

      {/* ========== ANNOUNCEMENTS DIALOG (list view) ========== */}
      {/* Card view mounts its own inside each ScheduleCard. */}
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

      {/* ========== SCHEDULE DELETE CONFIRMATION DIALOG ========== */}
      {/* Deletion removes the schedule, NCS rotation, staff list, and       */}
      {/* subscriber list — but does NOT delete nets opened from it.        */}
      {/* Those nets simply lose their schedule association and are kept.   */}
      {/* Restricted to owner and admin only (tightened from can_manage).  */}
      <Dialog
        open={deleteConfirmOpen}
        onClose={() => setDeleteConfirmOpen(false)}
        maxWidth="sm"
        fullWidth
        slotProps={{
          paper: { sx: { m: { xs: 1, sm: 4 } } }
        }}
      >
        <DialogTitle>Delete "{scheduleToDelete?.name}"?</DialogTitle>
        <DialogContent>
          <Typography sx={{ mb: 2 }}>
            Deleting this schedule will <strong>permanently remove</strong>:
          </Typography>
          <Box component="ul" sx={{ mt: 0, mb: 2, pl: 3 }}>
            <li><Typography variant="body2">The schedule and its recurrence settings</Typography></li>
            <li><Typography variant="body2">The NCS rotation and all assigned operators</Typography></li>
            <li><Typography variant="body2">NCS schedule overrides (swaps, skips, date-specific assignments)</Typography></li>
            <li><Typography variant="body2">The authorized staff list</Typography></li>
            <li><Typography variant="body2">All subscriber associations</Typography></li>
            <li><Typography variant="body2">Topic of the Week history for this schedule</Typography></li>
          </Box>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Nets that were previously opened from this schedule are{' '}
            <strong>not affected</strong> — their check-ins, chat, and logs
            are preserved. They will no longer be linked to a schedule.
          </Typography>
          <Typography color="error" sx={{ mt: 2, fontWeight: 'bold' }}>
            This cannot be undone.
          </Typography>
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, px: 3, pb: 2 }} disableSpacing>
          <Button
            onClick={() => setDeleteConfirmOpen(false)}
            variant="outlined"
            color="inherit"
          >
            Cancel
          </Button>
          <Button
            onClick={handleDeleteConfirm}
            variant="contained"
            color="error"
            startIcon={<DeleteIcon />}
          >
            Delete Permanently
          </Button>
        </DialogActions>
      </Dialog>
    </Container>
  );
};

export default Scheduler;
