import Sensitive, { SensitiveText, SensitiveTextField } from '../shared/Sensitive';
import React, { useState, useEffect, useCallback } from 'react';
import {
  Box,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TableSortLabel,
  TextField,
  InputAdornment,
  IconButton,
  CircularProgress,
  Chip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  FormHelperText,
  Tooltip,
  Fab,
  Alert,
  TablePagination,
  Link,
} from '@mui/material';
import AdminFilterBar from './AdminFilterBar';
import UserProfileDialog from '../UserProfileDialog';
import CallsignClaimsSection from './CallsignClaimsSection';
import BackupEmailsAdminSection from './BackupEmailsAdminSection';
import BlockedEmailsAdminSection from './BlockedEmailsAdminSection';
import MergeAccountDialog from './MergeAccountDialog';
import CallMergeIcon from '@mui/icons-material/CallMerge';
import PersonAddIcon from '@mui/icons-material/PersonAdd';
import EditIcon from '@mui/icons-material/Edit';
import DeleteIcon from '@mui/icons-material/Delete';
import BlockIcon from '@mui/icons-material/Block';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import EmailIcon from '@mui/icons-material/Email';
import TimerIcon from '@mui/icons-material/Timer';
import RefreshIcon from '@mui/icons-material/Refresh';
import WorkspacePremiumIcon from '@mui/icons-material/WorkspacePremium';
import NewReleasesIcon from '@mui/icons-material/NewReleases';
import VpnKeyIcon from '@mui/icons-material/VpnKey';
import LockResetIcon from '@mui/icons-material/LockReset';
import LockIcon from '@mui/icons-material/Lock';
import LockOpenIcon from '@mui/icons-material/LockOpen';
import HistoryIcon from '@mui/icons-material/History';
import useSortableTable from '../../hooks/useSortableTable';
import api, { BACKGROUND_REQUEST_CONFIG, type NetToolbarCounts, userApi } from '../../services/api';
import useVisibilityAwareInterval from '../../hooks/useVisibilityAwareInterval';
import { formatDateTime, formatDate, parseUtc } from '../../utils/dateUtils';
import { displayCallsign } from '../../utils/userDisplay';
import { getErrorMessage } from '../../utils/apiErrors';
import { isValidSpotterNumber, SPOTTER_NUMBER_RULE } from '../../utils/spotterNumber';
import { useAuth } from '../../contexts/AuthContext';

interface DuplicatePair {
  user_ids: number[];
  reasons: string[];
  keep_id: number;
}

interface AdminUser {
  id: number;
  email: string;
  name?: string;
  callsign?: string;
  role: string;
  is_active: boolean;
  last_active?: string;
  created_at: string;
  schedule_age_bypass: boolean;
  // Power-user indicators (Admin Tooling roadmap item) - see docs/admins/users-and-roles.md
  is_ncs: boolean;
  notify_whats_new: boolean;
  has_password: boolean;
  mfa_enabled: boolean;
  email_blocked?: boolean;
  gmrs_callsign?: string;
  callsigns?: string[];
  banned_callsign?: string | null;
  location?: string;
  skywarn_number?: string;
  website_url?: string;
  // Profile fields the user can't change themselves (see LockToggle below).
  locked_fields?: string[];
}

// ========== EDIT USER: FIELD LOCK TOGGLE ==========
// The padlock on each Edit User field. A locked field can't be changed from
// the user's own Profile page (the server refuses it), so a corrected value
// stays corrected. The admin can always edit it here either way.
const LockToggle: React.FC<{ field: string; label: string; locked: string[]; onToggle: (field: string) => void; note?: string }> = ({ field, label, locked, onToggle, note }) => {
  const isLocked = locked.includes(field);
  return (
    <InputAdornment position="end">
      <Tooltip title={`${isLocked ? 'Locked — the user can\'t change this themselves. Click to unlock.' : 'Lock so the user can\'t change this themselves'}${note ? ` ${note}` : ''}`}>
        <IconButton size="small" onClick={() => onToggle(field)} aria-label={`${isLocked ? 'Unlock' : 'Lock'} ${label}`}>
          {isLocked ? <LockIcon fontSize="small" color="warning" /> : <LockOpenIcon fontSize="small" />}
        </IconButton>
      </Tooltip>
    </InputAdornment>
  );
};

const EMPTY_EDIT_USER_FORM = {
  name: '', callsign: '', email: '', role: '',
  gmrs_callsign: '', callsigns: '', location: '', skywarn_number: '', website_url: '',
  locked_fields: [] as string[],
};

type UserSortField = 'online' | 'email' | 'name' | 'callsign' | 'role' | 'status' | 'last_active' | 'created_at' | 'is_ncs' | 'notify_whats_new';
type OnlineStatus = 'online' | 'away' | 'offline';

interface Props {
  showSnackbar: (message: string, severity: 'success' | 'error') => void;
  refreshTrigger?: number;
  /** Opens the Activity tab narrowed to this account. */
  onShowActivity?: (person: { id: number; label: string }) => void;
  /** Pre-fills the filter; from an admin email's link (early access request,
   *  callsign-taken alert). */
  initialSearch?: string;
}

const AdminUsersTab: React.FC<Props> = ({ showSnackbar, refreshTrigger, onShowActivity, initialSearch = '' }) => {
  const { user: currentUser } = useAuth();

  const [users, setUsers] = useState<AdminUser[]>([]);
  // The account a merge would fold away, while its dialog is open.
  const [mergeSource, setMergeSource] = useState<AdminUser | null>(null);
  // The account the merge dialog starts on as the one to keep (a duplicate pair's suggestion).
  const [mergeTargetId, setMergeTargetId] = useState<number | undefined>(undefined);
  // ---------- Possible duplicates ----------
  // Pairs of accounts that are probably one operator signed up twice (backend
  // services/account_duplicates.py). The chip narrows the list to them, each
  // pair together, with the reasons under each email.
  const [duplicatePairs, setDuplicatePairs] = useState<DuplicatePair[]>([]);
  const [showDuplicates, setShowDuplicates] = useState(false);
  const [toolbarCounts, setToolbarCounts] = useState<NetToolbarCounts | null>(null);
  // Drives the "updated Xs ago" caption so the admin can see the list is live.
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null);
  const [editUserDialogOpen, setEditUserDialogOpen] = useState(false);
  const [editUserForm, setEditUserForm] = useState(EMPTY_EDIT_USER_FORM);
  const [editUserSaving, setEditUserSaving] = useState(false);
  const [addUserDialogOpen, setAddUserDialogOpen] = useState(false);
  const [addUserForm, setAddUserForm] = useState({ email: '', name: '', callsign: '', role: 'user' });
  const [addUserSaving, setAddUserSaving] = useState(false);
  const [emailDialogOpen, setEmailDialogOpen] = useState(false);
  const [emailForm, setEmailForm] = useState({ subject: '', message: '' });
  const [emailSending, setEmailSending] = useState(false);
  const [userFilter, setUserFilter] = useState(initialSearch);
  const [usersPage, setUsersPage] = useState(0);
  const [usersPerPage, setUsersPerPage] = useState(25);
  const [scheduleMinAccountAgeDays, setScheduleMinAccountAgeDays] = useState(0);
  const [scheduleMinNetParticipations, setScheduleMinNetParticipations] = useState(0);
  // Profile popup (nets attended, recent nets) opened by clicking a callsign
  const [profileUserId, setProfileUserId] = useState<number | null>(null);

  // Columns where "most interesting first" means descending on the first click
  // (has the badge / is active / most recent), unlike the text columns which
  // default to ascending (alphabetical).
  const DESC_DEFAULT_SORT_FIELDS: UserSortField[] = ['online', 'is_ncs', 'notify_whats_new', 'status', 'last_active', 'created_at'];

  const { sortField: userSortField, sortDirection: userSortDirection, handleSort: _handleUserSortBase } =
    useSortableTable<UserSortField>('online', (f) => DESC_DEFAULT_SORT_FIELDS.includes(f) ? 'desc' : 'asc');

  // `background` marks the auto-refresh below so it is not counted as operator
  // activity. Without it this poll would stamp last_active on the admin every
  // 30 s, re-breaking the very signal this table exists to report -- see
  // docs/DEVELOPMENT.md "Background polling and `last_active`".
  const fetchUsers = useCallback(async (background = false) => {
    try {
      const response = await api.get('/users', background ? BACKGROUND_REQUEST_CONFIG : undefined);
      setUsers(response.data);
      setLastRefreshed(new Date());
      if (!background) {
        // The counts describe all recent accounts, regardless of the table filter.
        void userApi.getNetToolbarCounts().then(({ data }) => setToolbarCounts(data)).catch(() => setToolbarCounts(null));
      }
      // Not on the 30 s poll: duplicates only change when accounts do.
      if (!background) {
        const duplicates = await userApi.listDuplicates();
        setDuplicatePairs(duplicates.data);
        // The chip that turns the filter off hides once no pairs are left, so
        // the filter goes with it; otherwise merging the last pair leaves an
        // empty list with no way out (2026-11-13).
        if (duplicates.data.length === 0) setShowDuplicates(false);
      }
    } catch (error) {
      console.error('Failed to fetch users:', error);
    }
  }, []);

  useEffect(() => {
    fetchUsers();
    api.get('/settings').then((r) => {
      setScheduleMinAccountAgeDays(r.data.schedule_min_account_age_days ?? 7);
      setScheduleMinNetParticipations(r.data.schedule_min_net_participations ?? 1);
    }).catch(() => {});
  }, []);

  // Re-fetch when the parent signals that a new user was created (via invite from Contacts tab)
  useEffect(() => {
    if (refreshTrigger) fetchUsers();
  }, [refreshTrigger]);

  // Keep the online/away/offline column honest without the admin hitting F5.
  // Paused while the tab is hidden (useVisibilityAwareInterval), and refetches
  // immediately on becoming visible again, so returning to the tab shows
  // current data rather than whatever was true when it was last looked at.
  // 30 s is well inside the 5-minute "online" threshold this table renders.
  useVisibilityAwareInterval(
    useCallback(() => { fetchUsers(true); }, [fetchUsers]),
    30000,
    true,
  );

  // ========== ONLINE STATUS HELPERS ==========
  const getOnlineStatusScore = (user: AdminUser): number => {
    if (!user.last_active) return 0;
    const lastActive = parseUtc(user.last_active);
    const now = Date.now();
    const minutesAgo = (now - lastActive.getTime()) / (60 * 1000);

    if (minutesAgo < 5) return 3;
    if (minutesAgo < 15) return 2;
    return 1;
  };

  const getUserOnlineStatus = (user: AdminUser): OnlineStatus => {
    if (!user.last_active) return 'offline';
    const lastActive = parseUtc(user.last_active);
    const now = Date.now();
    const minutesAgo = (now - lastActive.getTime()) / (60 * 1000);

    if (minutesAgo < 5) return 'online';
    if (minutesAgo < 15) return 'away';
    return 'offline';
  };

  const isUserOnline = (user: AdminUser): boolean => getUserOnlineStatus(user) === 'online';

  const getStatusColor = (status: OnlineStatus): string => {
    switch (status) {
      case 'online': return 'success.main';
      case 'away': return 'warning.main';
      case 'offline': return 'error.main';
    }
  };

  const getStatusTooltip = (status: OnlineStatus): string => {
    switch (status) {
      case 'online': return 'Online now';
      case 'away': return 'Away (5-15 min)';
      case 'offline': return 'Offline (15+ min)';
    }
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case 'admin': return 'error';
      case 'ncs': return 'primary';
      case 'user': return 'default';
      case 'guest': return 'secondary';
      default: return 'default';
    }
  };

  // ========== USER FILTERING & SORTING ==========
  // Each flagged account's position in the duplicates list, so a pair sorts together.
  const duplicateOrder = new Map<number, number>();
  duplicatePairs.forEach((pair) => pair.user_ids.forEach((id) => {
    if (!duplicateOrder.has(id)) duplicateOrder.set(id, duplicateOrder.size);
  }));
  const duplicatesOf = (id: number) => duplicatePairs.filter((pair) => pair.user_ids.includes(id));
  const describeUser = (id: number) => {
    const other = users.find((u) => u.id === id);
    return other ? (other.callsign || other.email) : `account ${id}`;
  };

  const filteredUsers = users.filter((user) => {
    if (showDuplicates && !duplicateOrder.has(user.id)) return false;
    if (!userFilter) return true;
    const searchTerm = userFilter.toLowerCase();
    return (
      user.email.toLowerCase().includes(searchTerm) ||
      (user.name?.toLowerCase().includes(searchTerm)) ||
      (user.callsign?.toLowerCase().includes(searchTerm)) ||
      user.role.toLowerCase().includes(searchTerm)
    );
  });

  const sortedUsers = [...filteredUsers].sort((a, b) => {
    if (showDuplicates) return (duplicateOrder.get(a.id) ?? 0) - (duplicateOrder.get(b.id) ?? 0);
    let aVal: string | number | boolean = '';
    let bVal: string | number | boolean = '';

    switch (userSortField) {
      case 'online': {
        const aScore = getOnlineStatusScore(a);
        const bScore = getOnlineStatusScore(b);
        if (aScore !== bScore) {
          return userSortDirection === 'desc'
            ? bScore - aScore
            : aScore - bScore;
        }
        return (a.name || '').localeCompare(b.name || '', undefined, { sensitivity: 'base' });
      }
      case 'email':
        aVal = a.email;
        bVal = b.email;
        break;
      case 'name':
        aVal = a.name || '';
        bVal = b.name || '';
        break;
      case 'callsign':
        aVal = a.callsign || '';
        bVal = b.callsign || '';
        break;
      case 'role':
        aVal = a.role;
        bVal = b.role;
        break;
      case 'status':
        aVal = a.is_active ? 1 : 0;
        bVal = b.is_active ? 1 : 0;
        break;
      case 'is_ncs':
        aVal = a.is_ncs ? 1 : 0;
        bVal = b.is_ncs ? 1 : 0;
        break;
      case 'notify_whats_new':
        aVal = a.notify_whats_new ? 1 : 0;
        bVal = b.notify_whats_new ? 1 : 0;
        break;
      case 'last_active': {
        const aTime = a.last_active ? parseUtc(a.last_active).getTime() : 0;
        const bTime = b.last_active ? parseUtc(b.last_active).getTime() : 0;
        aVal = aTime;
        bVal = bTime;
        break;
      }
      case 'created_at':
        aVal = parseUtc(a.created_at).getTime();
        bVal = parseUtc(b.created_at).getTime();
        break;
    }

    if (userSortField === 'status' || userSortField === 'last_active' || userSortField === 'created_at' || userSortField === 'is_ncs' || userSortField === 'notify_whats_new') {
      return userSortDirection === 'asc'
        ? (aVal as number) - (bVal as number)
        : (bVal as number) - (aVal as number);
    }

    const comparison = (aVal as string).localeCompare(bVal as string, undefined, { numeric: true, sensitivity: 'base' });
    return userSortDirection === 'asc' ? comparison : -comparison;
  });

  const handleUserSort = (field: UserSortField) => {
    _handleUserSortBase(field);
    setUsersPage(0);
  };

  const onlineUserCount = users.filter(isUserOnline).length;

  // ========== USER ACTION HANDLERS ==========
  const handleBanUser = async (userId: number) => {
    if (!confirm('Are you sure you want to ban this user?')) return;
    try {
      await api.put(`/users/${userId}/ban`);
      fetchUsers();
    } catch (error) {
      console.error('Failed to ban user:', error);
      alert('Failed to ban user');
    }
  };

  const handleUnbanUser = async (userId: number) => {
    try {
      await api.put(`/users/${userId}/unban`);
      fetchUsers();
    } catch (error) {
      console.error('Failed to unban user:', error);
      alert('Failed to unban user');
    }
  };

  // Recovery path for a user who can't retrieve a magic link (email down)
  // or lost their authenticator device. The temp password is shown once
  // here -- the backend never logs or stores it in the clear.
  const handleResetPassword = async (userId: number) => {
    if (!confirm("Generate a new temporary password for this user? Their current password (if any) stops working immediately.")) return;
    try {
      const response = await api.post(`/users/${userId}/password/reset`);
      alert(`Temporary password: ${response.data.temporary_password}\n\nShare this with the user through a trusted channel (not email, if that's why they're locked out). They should change it after signing in.`);
      fetchUsers();
    } catch (error) {
      console.error('Failed to reset password:', error);
      showSnackbar(getErrorMessage(error, 'Failed to reset password'), 'error');
    }
  };

  const handleResetMfa = async (userId: number) => {
    if (!confirm("Reset this user's two-factor authentication? They will need to re-enroll from scratch.")) return;
    try {
      await api.post(`/users/${userId}/mfa/reset`);
      showSnackbar('Two-factor authentication reset.', 'success');
      fetchUsers();
    } catch (error) {
      console.error('Failed to reset MFA:', error);
      showSnackbar(getErrorMessage(error, 'Failed to reset MFA'), 'error');
    }
  };

  const handleScheduleBypass = async (userId: number, grant: boolean) => {
    try {
      await api.put(`/users/${userId}/schedule-bypass?grant=${grant}`);
      showSnackbar(grant ? 'Early access granted. The user has been emailed.' : 'Early access revoked.', 'success');
      fetchUsers();
    } catch (error) {
      console.error('Failed to update schedule bypass:', error);
      showSnackbar(getErrorMessage(error, 'Failed to update early access'), 'error');
    }
  };

  const handleDeleteUser = async (userId: number) => {
    if (!confirm('Are you sure you want to delete this user? This cannot be undone.')) return;
    try {
      await api.delete(`/users/${userId}`);
      fetchUsers();
    } catch (error) {
      console.error('Failed to delete user:', error);
      alert('Failed to delete user');
    }
  };

  const handleOpenEditUserDialog = (user: AdminUser) => {
    setSelectedUser(user);
    setEditUserForm({
      name: user.name || '',
      callsign: user.callsign || '',
      email: user.email,
      role: user.role,
      gmrs_callsign: user.gmrs_callsign || '',
      // Edited as one comma-separated line; split back into a list on save.
      callsigns: (user.callsigns || []).join(', '),
      location: user.location || '',
      skywarn_number: user.skywarn_number || '',
      website_url: user.website_url || '',
      locked_fields: user.locked_fields || [],
    });
    setEditUserDialogOpen(true);
  };

  const toggleEditUserLock = (field: string) => {
    setEditUserForm((prev) => ({
      ...prev,
      locked_fields: prev.locked_fields.includes(field)
        ? prev.locked_fields.filter((f) => f !== field)
        : [...prev.locked_fields, field],
    }));
  };

  // Combined identity + role edit (recovery path for a user who lost access
  // to their sign-up email, or a callsign/name that needs correcting).
  const handleSaveEditUser = async () => {
    if (!selectedUser) return;
    setEditUserSaving(true);
    try {
      await api.put(`/users/${selectedUser.id}`, {
        name: editUserForm.name || null,
        callsign: editUserForm.callsign || null,
        email: editUserForm.email,
        role: editUserForm.role,
        gmrs_callsign: editUserForm.gmrs_callsign || null,
        callsigns: editUserForm.callsigns.split(',').map((cs) => cs.trim()).filter(Boolean),
        location: editUserForm.location || null,
        skywarn_number: editUserForm.skywarn_number || null,
        website_url: editUserForm.website_url || null,
        locked_fields: editUserForm.locked_fields,
      });
      setEditUserDialogOpen(false);
      showSnackbar('User updated.', 'success');
      fetchUsers();
    } catch (error) {
      console.error('Failed to update user:', error);
      showSnackbar(getErrorMessage(error, 'Failed to update user'), 'error');
    } finally {
      setEditUserSaving(false);
    }
  };

  const handleOpenAddUserDialog = () => {
    setAddUserForm({ email: '', name: '', callsign: '', role: 'user' });
    setAddUserDialogOpen(true);
  };

  const handleAddUser = async () => {
    if (!addUserForm.email) return;
    setAddUserSaving(true);
    try {
      await api.post('/users', {
        email: addUserForm.email,
        name: addUserForm.name || null,
        callsign: addUserForm.callsign || null,
        role: addUserForm.role,
      });
      setAddUserDialogOpen(false);
      showSnackbar('User created successfully. They can log in via magic link.', 'success');
      fetchUsers();
    } catch (error: any) {
      console.error('Failed to create user:', error);
      const message = getErrorMessage(error, 'Failed to create user');
      showSnackbar(message, 'error');
    } finally {
      setAddUserSaving(false);
    }
  };

  const handleSendPlatformEmail = async () => {
    if (!emailForm.subject.trim() || !emailForm.message.trim()) {
      showSnackbar('Subject and message are required', 'error');
      return;
    }
    setEmailSending(true);
    try {
      const response = await api.post('/users/email-all', {
        subject: emailForm.subject,
        message: emailForm.message,
      });
      setEmailDialogOpen(false);
      setEmailForm({ subject: '', message: '' });
      showSnackbar(`Email sent to ${response.data.sent} users`, 'success');
    } catch (error: any) {
      console.error('Failed to send email:', error);
      const message = getErrorMessage(error, 'Failed to send email');
      showSnackbar(message, 'error');
    } finally {
      setEmailSending(false);
    }
  };

  const toolbarSummary = toolbarCounts
    ? `Net toolbar, people active in the last 90 days: ${toolbarCounts.earlier} earlier, ${toolbarCounts.grouped} switched back, ${toolbarCounts.never_switched} never switched.`
    : '';

  return (
    <>
      {/* ========== USERS TAB ========== */}
      <Alert severity="info" sx={{ mb: 3 }}>
        Manage user accounts, change roles, and ban/unban users.
      </Alert>

      {/* ========== USER FILTER INPUT ========== */}
      <AdminFilterBar
        value={userFilter}
        onChange={(value) => { setUserFilter(value); setUsersPage(0); }}
        placeholder="Filter by email, name, callsign, or role..."
      >
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          {filteredUsers.length} of {users.length} users
          {onlineUserCount > 0 && (
            <Chip
              size="small"
              label={`${onlineUserCount} online`}
              color="success"
              variant="outlined"
              sx={{ ml: 2 }}
            />
          )}
        </Typography>
        {/* Shows when any accounts look like one operator signed up twice */}
        {duplicatePairs.length > 0 && (
          <Chip
            size="small"
            label={`Possible duplicates (${duplicatePairs.length})`}
            color="warning"
            variant={showDuplicates ? 'filled' : 'outlined'}
            onClick={() => { setShowDuplicates(!showDuplicates); setUsersPage(0); }}
            onDelete={showDuplicates ? () => { setShowDuplicates(false); setUsersPage(0); } : undefined}
          />
        )}
        {/* Refresh state: the list updates itself every 30 s, so this exists to
            show that it is current rather than to invite clicking. The button
            is for when an admin wants an answer right now. */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, ml: 'auto' }}>
          {lastRefreshed && (
            <Typography
              variant="caption"
              sx={{
                color: "text.secondary",
                whiteSpace: 'nowrap'
              }}>
              Updated {lastRefreshed.toLocaleTimeString()}
            </Typography>
          )}
          <Tooltip title="Refresh now">
            <IconButton size="small" onClick={() => fetchUsers()} aria-label="Refresh user list">
              <RefreshIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        </Box>
      </AdminFilterBar>

      {toolbarCounts && (
        <Typography
          variant="body2"
          noWrap
          title={toolbarSummary}
          sx={{
            color: "text.secondary",
            fontSize: { xs: '0.75rem', sm: '0.875rem' }
          }}>
          <Box component="span" sx={{ display: { xs: 'none', sm: 'inline' } }}>{toolbarSummary}</Box>
          <Box component="span" sx={{ display: { xs: 'inline', sm: 'none' } }}>
            Net toolbar, 90 days: {toolbarCounts.earlier} earlier, {toolbarCounts.grouped} back, {toolbarCounts.never_switched} never switched.
          </Box>
        </Typography>
      )}

      <TableContainer>
        {/* Tighter horizontal padding on non-checkbox cells so this wide table (Name
            through Actions) fits more comfortably in view without shrinking the already-
            compact checkbox-padding columns (online dot, NCS, subscriber) by much. */}
        <Table size="small" sx={{ '& .MuiTableCell-root:not(.MuiTableCell-paddingCheckbox)': { px: 0.75 }, '& .MuiTableCell-root.MuiTableCell-paddingCheckbox': { px: 0.5 } }}>
          <TableHead>
            <TableRow>
              {/* Online status indicator column - sortable */}
              <TableCell padding="checkbox" sx={{ width: 24 }} sortDirection={userSortField === 'online' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'online'}
                  direction={userSortField === 'online' ? userSortDirection : 'desc'}
                  onClick={() => handleUserSort('online')}
                  title="Sort by online status"
                >
                  {/* Empty label - just the sort arrow */}
                </TableSortLabel>
              </TableCell>
              <TableCell sortDirection={userSortField === 'name' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'name'}
                  direction={userSortField === 'name' ? userSortDirection : 'asc'}
                  onClick={() => handleUserSort('name')}
                >
                  Name
                </TableSortLabel>
              </TableCell>
              <TableCell sortDirection={userSortField === 'callsign' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'callsign'}
                  direction={userSortField === 'callsign' ? userSortDirection : 'asc'}
                  onClick={() => handleUserSort('callsign')}
                >
                  Callsign
                </TableSortLabel>
              </TableCell>
              <TableCell sortDirection={userSortField === 'email' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'email'}
                  direction={userSortField === 'email' ? userSortDirection : 'asc'}
                  onClick={() => handleUserSort('email')}
                >
                  Email
                </TableSortLabel>
              </TableCell>
              <TableCell sortDirection={userSortField === 'role' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'role'}
                  direction={userSortField === 'role' ? userSortDirection : 'asc'}
                  onClick={() => handleUserSort('role')}
                >
                  Role
                </TableSortLabel>
              </TableCell>
              {/* Power-user indicator columns - icon-only headers, sortable, matching the
                  compact "online" status column pattern above so the already-wide table
                  (see commit d552c2b) doesn't grow further than necessary. */}
              <TableCell padding="checkbox" sx={{ width: 32 }} sortDirection={userSortField === 'is_ncs' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'is_ncs'}
                  direction={userSortField === 'is_ncs' ? userSortDirection : 'desc'}
                  onClick={() => handleUserSort('is_ncs')}
                  title="Sort by NCS history"
                >
                  <WorkspacePremiumIcon fontSize="small" sx={{ color: 'text.secondary' }} />
                </TableSortLabel>
              </TableCell>
              <TableCell padding="checkbox" sx={{ width: 32 }} sortDirection={userSortField === 'notify_whats_new' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'notify_whats_new'}
                  direction={userSortField === 'notify_whats_new' ? userSortDirection : 'desc'}
                  onClick={() => handleUserSort('notify_whats_new')}
                  title="Sort by What's New subscription"
                >
                  <NewReleasesIcon fontSize="small" sx={{ color: 'text.secondary' }} />
                </TableSortLabel>
              </TableCell>
              <TableCell sortDirection={userSortField === 'status' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'status'}
                  direction={userSortField === 'status' ? userSortDirection : 'desc'}
                  onClick={() => handleUserSort('status')}
                >
                  Status
                </TableSortLabel>
              </TableCell>
              <TableCell sortDirection={userSortField === 'last_active' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'last_active'}
                  direction={userSortField === 'last_active' ? userSortDirection : 'desc'}
                  onClick={() => handleUserSort('last_active')}
                >
                  Last Active
                </TableSortLabel>
              </TableCell>
              <TableCell sortDirection={userSortField === 'created_at' ? userSortDirection : false}>
                <TableSortLabel
                  active={userSortField === 'created_at'}
                  direction={userSortField === 'created_at' ? userSortDirection : 'desc'}
                  onClick={() => handleUserSort('created_at')}
                >
                  Created
                </TableSortLabel>
              </TableCell>
              <TableCell>Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {(usersPerPage === -1 ? sortedUsers : sortedUsers.slice(usersPage * usersPerPage, (usersPage + 1) * usersPerPage)).map((user) => {
              const onlineStatus = getUserOnlineStatus(user);
              return (
                <TableRow key={user.id}>
                  {/* Online status indicator - three-tier: green/yellow/red */}
                  <TableCell padding="checkbox">
                    {user.last_active && (
                      <Tooltip title={getStatusTooltip(onlineStatus)}>
                        <Box
                          sx={{
                            width: 8,
                            height: 8,
                            borderRadius: '50%',
                            bgcolor: getStatusColor(onlineStatus),
                            mx: 'auto',
                          }}
                        />
                      </Tooltip>
                    )}
                  </TableCell>
                  {/* Reordered columns: Name, Callsign, Email */}
                  <TableCell>{user.name || '-'}</TableCell>
                  {/* Callsign opens the profile popup, to check nets attended before granting early access */}
                  <TableCell>
                    {user.callsign ? (
                      <Link component="button" underline="hover" onClick={() => setProfileUserId(user.id)} sx={{ fontWeight: 500 }}>
                        {user.callsign}
                      </Link>
                    ) : user.banned_callsign ? (
                      // Shows when a ban freed this account's callsign
                      <Tooltip title="Freed by the ban so the real operator can use it. Unbanning puts it back if nobody has taken it.">
                        <Typography variant="body2" component="span" sx={{
                          color: "text.secondary"
                        }}>
                          was {user.banned_callsign}
                        </Typography>
                      </Tooltip>
                    ) : '-'}
                  </TableCell>
                  {/* A long address wraps, or it pushes Delete past the edge */}
                  <TableCell sx={{ minWidth: 170, overflowWrap: 'anywhere' }}>
                    <Sensitive kind="email" value={user.email} />
                    {/* Shows with the Possible duplicates filter on: which account this one matches, and why */}
                    {showDuplicates && duplicatesOf(user.id).map((pair) => {
                      const otherId = pair.user_ids.find((id) => id !== user.id)!;
                      return (
                        <Typography
                          key={otherId}
                          variant="caption"
                          sx={{
                            color: "text.secondary",
                            display: "block"
                          }}>Matches <SensitiveText text={describeUser(otherId)} />: <SensitiveText text={pair.reasons.join(', ')} />
                        </Typography>
                      );
                    })}
                  </TableCell>
                  <TableCell>
                    <Chip
                      label={user.role.toUpperCase()}
                      color={getRoleColor(user.role) as any}
                      size="small"
                    />
                  </TableCell>
                  {/* Power-user indicator cells - icon-only, blank when not applicable so
                      the column stays quiet for the common case (see the age-bypass
                      TimerIcon column below for the same "blank unless relevant" idiom) */}
                  <TableCell padding="checkbox">
                    {user.is_ncs && (
                      <Tooltip title="Has held NCS on a net">
                        <WorkspacePremiumIcon fontSize="small" sx={{ color: '#ed6c02', display: 'block', mx: 'auto' }} />
                      </Tooltip>
                    )}
                  </TableCell>
                  <TableCell padding="checkbox">
                    {user.notify_whats_new && (
                      <Tooltip title="Subscribed to What's New emails">
                        <NewReleasesIcon fontSize="small" color="primary" sx={{ display: 'block', mx: 'auto' }} />
                      </Tooltip>
                    )}
                  </TableCell>
                  <TableCell>
                    <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                      <Chip
                        label={user.is_active ? 'Active' : 'Banned'}
                        color={user.is_active ? 'success' : 'error'}
                        size="small"
                      />
                      {/* The admin users list flags blocks on the primary email. */}
                      {user.email_blocked && <Chip label="Email blocked" color="warning" size="small" />}
                    </Box>
                  </TableCell>
                  {/* Last Active - show date only, full datetime on hover */}
                  <TableCell>
                    {user.last_active ? (
                      <Tooltip title={formatDateTime(user.last_active, currentUser?.prefer_utc || false)}>
                        <span>{formatDate(user.last_active, currentUser?.prefer_utc || false)}</span>
                      </Tooltip>
                    ) : (
                      '-'
                    )}
                  </TableCell>
                  {/* Created - show date only, full datetime on hover */}
                  <TableCell>
                    <Tooltip title={formatDateTime(user.created_at, currentUser?.prefer_utc || false)}>
                      <span>{formatDate(user.created_at, currentUser?.prefer_utc || false)}</span>
                    </Tooltip>
                  </TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>
                    <IconButton
                      size="small"
                      onClick={() => handleOpenEditUserDialog(user)}
                      title="Edit User"
                      disabled={user.id === currentUser?.id}
                    >
                      <EditIcon fontSize="small" />
                    </IconButton>
                    {onShowActivity && (
                      <IconButton
                        size="small"
                        onClick={() => onShowActivity({ id: user.id, label: user.callsign || user.banned_callsign || user.email })}
                        title="Show Activity"
                        aria-label="Show activity"
                      >
                        <HistoryIcon fontSize="small" />
                      </IconButton>
                    )}
                    {/* Fold this account into another of the same operator's (MergeAccountDialog) */}
                    <IconButton
                      size="small"
                      onClick={() => {
                        // In a duplicate pair, start on the account it suggests keeping.
                        const pair = duplicatesOf(user.id)[0];
                        const suggested = pair && (pair.keep_id !== user.id ? pair.keep_id : pair.user_ids.find((id) => id !== user.id));
                        setMergeTargetId(suggested);
                        setMergeSource(user);
                      }}
                      title="Merge into another account"
                      aria-label="Merge into another account"
                      disabled={user.id === currentUser?.id || !user.is_active}
                    >
                      <CallMergeIcon fontSize="small" />
                    </IconButton>
                    {user.is_active ? (
                      <IconButton
                        size="small"
                        onClick={() => handleBanUser(user.id)}
                        color="warning"
                        title="Ban User"
                        disabled={user.id === currentUser?.id}
                      >
                        <BlockIcon fontSize="small" />
                      </IconButton>
                    ) : (
                      <IconButton
                        size="small"
                        onClick={() => handleUnbanUser(user.id)}
                        color="success"
                        title="Unban User"
                      >
                        <CheckCircleIcon fontSize="small" />
                      </IconButton>
                    )}
                    {/* Early access toggle: offered whenever a schedule requirement is on,
                        whatever the account's age. The server can't be asked per row whether
                        the nets-attended requirement is met, so it never hides itself the way
                        it did when it keyed off account age alone (GitHub #6). */}
                    {(scheduleMinAccountAgeDays > 0 || scheduleMinNetParticipations > 0) && (() => {
                      const accountAgeDays = Math.floor(
                        (Date.now() - parseUtc(user.created_at).getTime())
                        / (1000 * 60 * 60 * 24)
                      );
                      const underAge = accountAgeDays < scheduleMinAccountAgeDays;
                      const ageText = `Account is ${accountAgeDays} day${accountAgeDays !== 1 ? 's' : ''} old`;
                      if (user.schedule_age_bypass) {
                        return (
                          <Tooltip title={`Early access granted: account age and nets-attended requirements waived. ${ageText}. Click to revoke.`}>
                            <IconButton
                              size="small"
                              color="success"
                              onClick={() => handleScheduleBypass(user.id, false)}
                              aria-label="Revoke early access"
                            >
                              <TimerIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        );
                      }
                      return (
                        <Tooltip title={`${ageText}. Click to grant early access, which waives the account age and nets-attended requirements. Click the callsign to see nets attended.`}>
                          <IconButton
                            size="small"
                            onClick={() => handleScheduleBypass(user.id, true)}
                            sx={{ color: underAge ? 'warning.main' : 'text.secondary' }}
                            aria-label="Grant early access"
                          >
                            <TimerIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      );
                    })()}
                    <IconButton
                      size="small"
                      onClick={() => handleResetPassword(user.id)}
                      title="Reset Password"
                    >
                      <VpnKeyIcon fontSize="small" />
                    </IconButton>
                    {user.mfa_enabled && (
                      <IconButton
                        size="small"
                        onClick={() => handleResetMfa(user.id)}
                        title="Reset Two-Factor Authentication"
                        disabled={user.id === currentUser?.id}
                      >
                        <LockResetIcon fontSize="small" />
                      </IconButton>
                    )}
                    <IconButton
                      size="small"
                      onClick={() => handleDeleteUser(user.id)}
                      color="error"
                      title="Delete User"
                      disabled={user.id === currentUser?.id}
                    >
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </TableContainer>
      <TablePagination
        component="div"
        count={filteredUsers.length}
        page={usersPage}
        onPageChange={(_, newPage) => setUsersPage(newPage)}
        rowsPerPage={usersPerPage}
        onRowsPerPageChange={(e) => { setUsersPerPage(parseInt(e.target.value, 10)); setUsersPage(0); }}
        rowsPerPageOptions={[25, 50, { label: 'All', value: -1 }]}
        labelRowsPerPage="Per page:"
      />

      {/* ========== BLOCKED EMAIL ADDRESSES ========== */}
      <BlockedEmailsAdminSection
        preferUtc={currentUser?.prefer_utc ?? false}
        onOpenProfile={setProfileUserId}
        onUnblocked={fetchUsers}
      />

      {/* FABs */}
      <Tooltip title="Email all users">
        <Fab
          color="secondary"
          aria-label="email users"
          sx={{ position: 'fixed', bottom: 16, right: 80 }}
          onClick={() => setEmailDialogOpen(true)}
        >
          <EmailIcon />
        </Fab>
      </Tooltip>
      <Tooltip title="Add user">
        <Fab
          color="primary"
          aria-label="add user"
          sx={{ position: 'fixed', bottom: 16, right: 16 }}
          onClick={handleOpenAddUserDialog}
        >
          <PersonAddIcon />
        </Fab>
      </Tooltip>

      <MergeAccountDialog
        source={mergeSource}
        initialTargetId={mergeTargetId}
        users={users}
        currentUserId={currentUser?.id}
        preferUtc={currentUser?.prefer_utc || false}
        onClose={() => setMergeSource(null)}
        onMerged={(message) => {
          setMergeSource(null);
          fetchUsers();
          showSnackbar(message, 'success');
        }}
      />

      {/* Edit User Dialog — every profile field, role, and per-field locks in one place.
          Editing email is the recovery path for a user who lost access to
          the address they signed up with; both the old and new address get
          a notification email once saved. */}
      <Dialog open={editUserDialogOpen} onClose={() => setEditUserDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Edit User</DialogTitle>
        <DialogContent>
          <Box sx={{ pt: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              Editing: {displayCallsign(selectedUser, false) || <Sensitive kind="email" value={selectedUser?.email} />}
            </Typography>
            <TextField
              label="Name"
              value={editUserForm.name}
              onChange={(e) => setEditUserForm({ ...editUserForm, name: e.target.value })}
              fullWidth
              slotProps={{
                input: { endAdornment: <LockToggle field="name" label="name" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} /> }
              }}
            />
            <TextField
              label="Callsign"
              value={editUserForm.callsign}
              onChange={(e) => setEditUserForm({ ...editUserForm, callsign: e.target.value.toUpperCase() })}
              fullWidth
              slotProps={{
                input: { endAdornment: <LockToggle field="callsign" label="callsign" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} /> },
                htmlInput: { style: { textTransform: 'uppercase' } }
              }} />
            <SensitiveTextField kind="email"
              label="Email"
              type="email"
              value={editUserForm.email}
              onChange={(e) => setEditUserForm({ ...editUserForm, email: e.target.value })}
              required
              fullWidth
              helperText="Changing this changes where the user's magic-link sign-in goes. Both the old and new address are notified."
              slotProps={{ input: { endAdornment: <LockToggle field="email" label="email" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} note="(Also stops them adding or changing backup emails.)" /> } }}
            />
            {/* Shows only when the account has backup sign-in addresses */}
            {selectedUser && <BackupEmailsAdminSection userId={selectedUser.id} />}
            <TextField
              label="GMRS Callsign"
              value={editUserForm.gmrs_callsign}
              onChange={(e) => setEditUserForm({ ...editUserForm, gmrs_callsign: e.target.value.toUpperCase() })}
              fullWidth
              slotProps={{
                input: { endAdornment: <LockToggle field="gmrs_callsign" label="GMRS callsign" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} /> },
                htmlInput: { style: { textTransform: 'uppercase' } }
              }} />
            <TextField
              label="Additional Callsigns"
              value={editUserForm.callsigns}
              onChange={(e) => setEditUserForm({ ...editUserForm, callsigns: e.target.value.toUpperCase() })}
              fullWidth
              helperText="Separate with commas"
              slotProps={{
                input: { endAdornment: <LockToggle field="callsigns" label="additional callsigns" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} /> },
                htmlInput: { style: { textTransform: 'uppercase' } }
              }} />
            <TextField
              label="Default Location"
              value={editUserForm.location}
              onChange={(e) => setEditUserForm({ ...editUserForm, location: e.target.value })}
              fullWidth
              slotProps={{
                input: { endAdornment: <LockToggle field="location" label="default location" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} /> }
              }}
            />
            <TextField
              label="SKYWARN Spotter Number"
              value={editUserForm.skywarn_number}
              onChange={(e) => setEditUserForm({ ...editUserForm, skywarn_number: e.target.value.toUpperCase() })}
              fullWidth
              error={!isValidSpotterNumber(editUserForm.skywarn_number)}
              helperText={!isValidSpotterNumber(editUserForm.skywarn_number) ? SPOTTER_NUMBER_RULE : undefined}
              slotProps={{
                input: { endAdornment: <LockToggle field="skywarn_number" label="spotter number" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} /> },
                htmlInput: { style: { textTransform: 'uppercase' } }
              }} />
            <TextField
              label="Website / YouTube Channel"
              value={editUserForm.website_url}
              onChange={(e) => setEditUserForm({ ...editUserForm, website_url: e.target.value })}
              fullWidth
              slotProps={{
                input: { endAdornment: <LockToggle field="website_url" label="website" locked={editUserForm.locked_fields} onToggle={toggleEditUserLock} /> }
              }}
            />
            <FormControl fullWidth>
              <InputLabel>Role</InputLabel>
              <Select
                value={editUserForm.role}
                label="Role"
                onChange={(e) => setEditUserForm({ ...editUserForm, role: e.target.value })}
              >
                <MenuItem value="guest">Guest</MenuItem>
                <MenuItem value="user">User</MenuItem>
                <MenuItem value="ncs">NCS</MenuItem>
                <MenuItem value="admin">Admin</MenuItem>
              </Select>
            </FormControl>
            {/* Shows only when this account took over a callsign-only team spot */}
            {selectedUser && <CallsignClaimsSection userId={selectedUser.id} />}
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditUserDialogOpen(false)} disabled={editUserSaving}>Cancel</Button>
          <Button
            onClick={handleSaveEditUser}
            variant="contained"
            disabled={!editUserForm.email || editUserSaving || !isValidSpotterNumber(editUserForm.skywarn_number)}
          >
            {editUserSaving ? <CircularProgress size={24} /> : 'Save'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Add User Dialog */}
      <Dialog open={addUserDialogOpen} onClose={() => setAddUserDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Add New User</DialogTitle>
        <DialogContent>
          <Box sx={{ pt: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <SensitiveTextField kind="email"
              label="Email"
              type="email"
              value={addUserForm.email}
              onChange={(e) => setAddUserForm({ ...addUserForm, email: e.target.value })}
              required
              fullWidth
              helperText="User will log in via magic link sent to this email"
            />
            <TextField
              label="Name"
              value={addUserForm.name}
              onChange={(e) => setAddUserForm({ ...addUserForm, name: e.target.value })}
              fullWidth
              helperText="Optional - user can set this in their profile"
            />
            <TextField
              label="Callsign"
              value={addUserForm.callsign}
              onChange={(e) => setAddUserForm({ ...addUserForm, callsign: e.target.value.toUpperCase() })}
              fullWidth
              helperText="Optional - user can set this in their profile"
              slotProps={{
                htmlInput: { style: { textTransform: 'uppercase' } }
              }}
            />
            <FormControl fullWidth>
              <InputLabel>Role</InputLabel>
              <Select
                value={addUserForm.role}
                label="Role"
                onChange={(e) => setAddUserForm({ ...addUserForm, role: e.target.value })}
              >
                <MenuItem value="user">User</MenuItem>
                <MenuItem value="admin">Admin</MenuItem>
              </Select>
              <FormHelperText>User's permission level</FormHelperText>
            </FormControl>
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setAddUserDialogOpen(false)} disabled={addUserSaving}>Cancel</Button>
          <Button
            onClick={handleAddUser}
            variant="contained"
            disabled={!addUserForm.email || addUserSaving}
          >
            {addUserSaving ? <CircularProgress size={24} /> : 'Add User'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* ========== EMAIL USERS DIALOG ========== */}
      <Dialog open={emailDialogOpen} onClose={() => setEmailDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Send Platform Notice</DialogTitle>
        <DialogContent>
          <Box sx={{ pt: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <TextField
              label="Subject"
              value={emailForm.subject}
              onChange={(e) => setEmailForm({ ...emailForm, subject: e.target.value })}
              required
              fullWidth
            />
            <TextField
              label="Message"
              value={emailForm.message}
              onChange={(e) => setEmailForm({ ...emailForm, message: e.target.value })}
              onKeyDown={(e: React.KeyboardEvent) => {
                if (e.key === 'Enter' && e.ctrlKey && emailForm.subject && emailForm.message && !emailSending) {
                  e.preventDefault();
                  handleSendPlatformEmail();
                }
              }}
              required
              multiline
              rows={6}
              fullWidth
              helperText="Ctrl+Enter to send. This message will be sent to all users who have email notifications enabled."
            />
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEmailDialogOpen(false)}>Cancel</Button>
          <Button
            onClick={handleSendPlatformEmail}
            variant="contained"
            disabled={!emailForm.subject || !emailForm.message || emailSending}
          >
            {emailSending ? <CircularProgress size={24} /> : 'Send to All Users'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* ========== USER PROFILE POPUP ========== */}
      <UserProfileDialog userId={profileUserId} onClose={() => setProfileUserId(null)} />
    </>
  );
};

export default AdminUsersTab;
