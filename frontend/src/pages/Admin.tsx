import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Container,
  Paper,
  Typography,
  Tab,
  Snackbar,
} from '@mui/material';
import ScrollableTabs from '../components/shared/ScrollableTabs';
import PersonAddIcon from '@mui/icons-material/PersonAdd';
import ContactsIcon from '@mui/icons-material/ContactPhone';
import EditIcon from '@mui/icons-material/Edit';
import RadioIcon from '@mui/icons-material/Radio';
import SecurityIcon from '@mui/icons-material/Security';
import BuildIcon from '@mui/icons-material/Build';
import BrandingWatermarkIcon from '@mui/icons-material/BrandingWatermark';
import MailIcon from '@mui/icons-material/Mail';
import BackupIcon from '@mui/icons-material/Backup';
import HistoryIcon from '@mui/icons-material/History';
import SmsIcon from '@mui/icons-material/Sms';
import VolunteerActivismIcon from '@mui/icons-material/VolunteerActivism';
import { useAuth } from '../contexts/AuthContext';
import AdminUsersTab from '../components/admin/AdminUsersTab';
import AdminContactsTab from '../components/admin/AdminContactsTab';
import AdminFieldsTab from '../components/admin/AdminFieldsTab';
import AdminFrequenciesTab from '../components/admin/AdminFrequenciesTab';
import AdminSecurityTab from '../components/admin/AdminSecurityTab';
import AdminMaintenanceTab from '../components/admin/AdminMaintenanceTab';
import AdminBrandingTab from '../components/admin/AdminBrandingTab';
import AdminTrafficTab from '../components/admin/AdminTrafficTab';
import AdminBackupsTab from '../components/admin/AdminBackupsTab';
import AdminTextingTab from '../components/admin/AdminTextingTab';
import AdminSupportTab from '../components/admin/AdminSupportTab';
import AdminActivityTab, { ActivityPerson } from '../components/admin/AdminActivityTab';

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

function TabPanel(props: TabPanelProps) {
  const { children, value, index, ...other } = props;
  return (
    <div
      role="tabpanel"
      hidden={value !== index}
      id={`admin-tabpanel-${index}`}
      aria-labelledby={`admin-tab-${index}`}
      {...other}
    >
      {value === index && children}
    </div>
  );
}

// Tab order. `?tab=<key>` opens a tab directly (the backup alert emails link
// to /admin/users?tab=backups); the index is the position in this list.
const TAB_KEYS = ['users', 'contacts', 'fields', 'frequencies', 'security', 'maintenance', 'branding', 'traffic', 'backups', 'activity', 'texting', 'support'];

const Admin: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [tabValue, setTabValue] = useState(() => Math.max(0, TAB_KEYS.indexOf(searchParams.get('tab') ?? '')));
  // ?search=<text> in an admin email's link filters the tab the link names
  // (early access request and callsign-taken alert: users; frequency change
  // request: frequencies). Only that tab gets it, or switching tabs would
  // filter another list by text that can't match it (2026-11-13).
  const linkSearch = (tab: string) => (searchParams.get('tab') === tab ? searchParams.get('search') ?? '' : '');
  const [snackbar, setSnackbar] = useState<{ open: boolean; message: string; severity: 'success' | 'error' }>({
    open: false,
    message: '',
    severity: 'success',
  });
  // Incremented when a user is created from the Contacts tab (invite), so UsersTab re-fetches
  const [usersRefreshTrigger, setUsersRefreshTrigger] = useState(0);
  // The account the Activity tab is narrowed to ("Show activity" on a user row).
  // Also set from the link in a security alert email: ?tab=activity&user=<id>&label=<callsign>.
  const [activityPerson, setActivityPerson] = useState<ActivityPerson | null>(() => {
    const id = Number(searchParams.get('user'));
    return id ? { id, label: searchParams.get('label') || `Account ${id}` } : null;
  });

  const { user: currentUser, isActualAdmin, adminModeOpen, requestAdminMode } = useAuth();
  const navigate = useNavigate();
  const wasAdminModeOpen = useRef(adminModeOpen);
  const touchStartX = useRef<number | null>(null);
  const touchStartY = useRef<number | null>(null);
  const touchOnScrollable = useRef(false);

  const showSnackbar = (message: string, severity: 'success' | 'error') =>
    setSnackbar({ open: true, message, severity });

  // ========== ADMIN MODE ACCESS ==========
  // Ask on entry, but leave the page if admin mode closes while it is open.
  useEffect(() => {
    if (!isActualAdmin) {
      navigate('/dashboard');
    } else if (!adminModeOpen && wasAdminModeOpen.current) {
      navigate('/dashboard');
    } else if (!adminModeOpen) {
      requestAdminMode().then((opened) => {
        if (!opened) navigate('/dashboard');
      });
    }
    wasAdminModeOpen.current = adminModeOpen;
  }, [isActualAdmin, adminModeOpen, requestAdminMode, navigate]);

  // Swipe left/right to switch tabs on touch devices
  const handleTouchStart = (e: React.TouchEvent) => {
    touchStartX.current = e.touches[0].clientX;
    touchStartY.current = e.touches[0].clientY;
    // If the gesture starts inside a horizontally-scrollable element (e.g. the wide
    // Users table), let it scroll natively instead of hijacking the drag as a tab swipe.
    touchOnScrollable.current = false;
    let el = e.target as HTMLElement | null;
    while (el && el !== e.currentTarget) {
      if (el.scrollWidth > el.clientWidth) {
        touchOnScrollable.current = true;
        break;
      }
      el = el.parentElement;
    }
  };

  const handleTouchEnd = (e: React.TouchEvent) => {
    if (touchStartX.current === null || touchStartY.current === null) return;
    const deltaX = e.changedTouches[0].clientX - touchStartX.current;
    const deltaY = e.changedTouches[0].clientY - touchStartY.current;
    touchStartX.current = null;
    touchStartY.current = null;
    if (touchOnScrollable.current) return;
    // Only trigger if horizontal swipe is dominant (more X than Y) and long enough
    if (Math.abs(deltaX) < 50 || Math.abs(deltaX) < Math.abs(deltaY)) return;
    setTabValue((prev) => {
      if (deltaX < 0) return Math.min(prev + 1, TAB_KEYS.length - 1);
      return Math.max(prev - 1, 0);
    });
  };

  if (currentUser?.role !== 'admin') {
    return null;
  }

  return (
    <Container maxWidth="lg" sx={{ mt: 4, mb: 4 }}>
      <Paper sx={{ p: 3 }} onTouchStart={handleTouchStart} onTouchEnd={handleTouchEnd}>
        <Typography variant="h4" component="h1" sx={{ mb: 2 }}>
          Admin
        </Typography>

        <ScrollableTabs
          value={tabValue}
          onChange={(_, newValue) => setTabValue(newValue)}
          sx={{
            borderBottom: 1,
            borderColor: 'divider',
            '& .MuiTab-root': { minWidth: { xs: 72, sm: 100 }, px: { xs: 1, sm: 2 } },
          }}
        >
          <Tab label="Users" id="admin-tab-0" aria-controls="admin-tabpanel-0" icon={<PersonAddIcon />} iconPosition="start" />
          <Tab label="Contacts" id="admin-tab-1" aria-controls="admin-tabpanel-1" icon={<ContactsIcon />} iconPosition="start" />
          <Tab label="Check-in Fields" id="admin-tab-2" aria-controls="admin-tabpanel-2" icon={<EditIcon />} iconPosition="start" />
          <Tab label="Frequencies" id="admin-tab-3" aria-controls="admin-tabpanel-3" icon={<RadioIcon />} iconPosition="start" />
          <Tab label="Security" id="admin-tab-4" aria-controls="admin-tabpanel-4" icon={<SecurityIcon />} iconPosition="start" />
          <Tab label="Maintenance" id="admin-tab-5" aria-controls="admin-tabpanel-5" icon={<BuildIcon />} iconPosition="start" />
          <Tab label="Branding" id="admin-tab-6" aria-controls="admin-tabpanel-6" icon={<BrandingWatermarkIcon />} iconPosition="start" />
          <Tab label="Traffic" id="admin-tab-7" aria-controls="admin-tabpanel-7" icon={<MailIcon />} iconPosition="start" />
          <Tab label="Backups" id="admin-tab-8" aria-controls="admin-tabpanel-8" icon={<BackupIcon />} iconPosition="start" />
          <Tab label="Activity" id="admin-tab-9" aria-controls="admin-tabpanel-9" icon={<HistoryIcon />} iconPosition="start" />
          <Tab label="Texting" id="admin-tab-10" aria-controls="admin-tabpanel-10" icon={<SmsIcon />} iconPosition="start" />
          <Tab label="Support" id="admin-tab-11" aria-controls="admin-tabpanel-11" icon={<VolunteerActivismIcon />} iconPosition="start" />
        </ScrollableTabs>

        {/* ========== TAB 0: USERS ========== */}
        <TabPanel value={tabValue} index={0}>
          <AdminUsersTab
            showSnackbar={showSnackbar}
            refreshTrigger={usersRefreshTrigger}
            initialSearch={linkSearch('users')}
            onShowActivity={(person) => {
              setActivityPerson(person);
              setTabValue(TAB_KEYS.indexOf('activity'));
            }}
          />
        </TabPanel>

        {/* ========== TAB 1: CONTACTS ========== */}
        <TabPanel value={tabValue} index={1}>
          <AdminContactsTab
            showSnackbar={showSnackbar}
            onUserCreated={() => setUsersRefreshTrigger((t) => t + 1)}
          />
        </TabPanel>

        {/* ========== TAB 2: CHECK-IN FIELDS ========== */}
        <TabPanel value={tabValue} index={2}>
          <AdminFieldsTab showSnackbar={showSnackbar} />
        </TabPanel>

        {/* ========== TAB 3: FREQUENCIES ========== */}
        <TabPanel value={tabValue} index={3}>
          <AdminFrequenciesTab showSnackbar={showSnackbar} initialSearch={linkSearch('frequencies')} />
        </TabPanel>

        {/* ========== TAB 4: SECURITY ========== */}
        <TabPanel value={tabValue} index={4}>
          <AdminSecurityTab showSnackbar={showSnackbar} />
        </TabPanel>

        {/* ========== TAB 5: MAINTENANCE ========== */}
        <TabPanel value={tabValue} index={5}>
          <AdminMaintenanceTab showSnackbar={showSnackbar} />
        </TabPanel>

        {/* ========== TAB 6: BRANDING ========== */}
        <TabPanel value={tabValue} index={6}>
          <AdminBrandingTab showSnackbar={showSnackbar} />
        </TabPanel>

        {/* ========== TAB 7: TRAFFIC (Assisted Traffic Handling & Forms) ========== */}
        <TabPanel value={tabValue} index={7}>
          <AdminTrafficTab showSnackbar={showSnackbar} />
        </TabPanel>

        {/* ========== TAB 8: BACKUPS ========== */}
        <TabPanel value={tabValue} index={8}>
          <AdminBackupsTab showSnackbar={showSnackbar} />
        </TabPanel>

        {/* ========== TAB 9: ACTIVITY ========== */}
        <TabPanel value={tabValue} index={9}>
          <AdminActivityTab showSnackbar={showSnackbar} person={activityPerson} onPersonChange={setActivityPerson} />
        </TabPanel>

        {/* ========== TAB 10: TEXTING ========== */}
        <TabPanel value={tabValue} index={10}>
          <AdminTextingTab showSnackbar={showSnackbar} />
        </TabPanel>

        {/* ========== TAB 11: SUPPORT ========== */}
        <TabPanel value={tabValue} index={11}>
          <AdminSupportTab showSnackbar={showSnackbar} />
        </TabPanel>
      </Paper>

      <Snackbar
        open={snackbar.open}
        autoHideDuration={4000}
        onClose={() => setSnackbar({ ...snackbar, open: false })}
        message={snackbar.message}
      />
    </Container>
  );
};

export default Admin;
