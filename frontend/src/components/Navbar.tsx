import React, { useState, useEffect, startTransition } from 'react';
import AppLogo from './AppLogo';
import AppWordmark from './AppWordmark';
import { displayCallsign } from '../utils/userDisplay';
import {
  AppBar,
  Toolbar,
  Typography,
  Button,
  Box,
  Badge,
  Chip,
  IconButton,
  Drawer,
  List,
  ListItem,
  ListItemButton,
  ListItemText,
  ListItemIcon,
  Divider,
  useMediaQuery,
  useTheme,
  Tooltip,
  Menu,
  MenuItem,
} from '@mui/material';
import { useNavigate } from 'react-router-dom';
import { adminMinutesLeft } from '../utils/adminMode';
import { useAuth } from '../contexts/AuthContext';
import { useThemeMode } from '../contexts/ThemeContext';
import Sensitive from './shared/Sensitive';
import { usePublicMode } from '../contexts/PublicModeContext';
import { useLocation } from '../contexts/LocationContext';
import { signInPathFromHere } from '../utils/redirectPath';
import useTrafficInbox from '../hooks/useTrafficInbox';
import UserAvatar from './UserAvatar';
import FeedbackModal from './FeedbackModal';
import DiagnosticsModal from './DiagnosticsModal';
import AboutModal from './AboutModal';
import TrainingDialog from './TrainingDialog';
import WalkthroughModal from './WalkthroughModal';
import { userApi } from '../services/api';
import LoginIcon from '@mui/icons-material/Login';
import Brightness4Icon from '@mui/icons-material/Brightness4';
import Brightness7Icon from '@mui/icons-material/Brightness7';
import VisibilityIcon from '@mui/icons-material/Visibility';
import VisibilityOffIcon from '@mui/icons-material/VisibilityOff';
import MenuIcon from '@mui/icons-material/Menu';
import RadioIcon from '@mui/icons-material/Radio';
import EventIcon from '@mui/icons-material/Event';
import GroupsIcon from '@mui/icons-material/Groups';
import MailIcon from '@mui/icons-material/Mail';
import BarChartIcon from '@mui/icons-material/BarChart';
import AdminPanelSettingsIcon from '@mui/icons-material/AdminPanelSettings';
import PersonIcon from '@mui/icons-material/Person';
import SettingsIcon from '@mui/icons-material/Settings';
import NotificationsIcon from '@mui/icons-material/Notifications';
import LogoutIcon from '@mui/icons-material/Logout';
import AccessTimeIcon from '@mui/icons-material/AccessTime';
import GridOnIcon from '@mui/icons-material/GridOn';
import LockIcon from '@mui/icons-material/Lock';
import LockOpenIcon from '@mui/icons-material/LockOpen';
import MenuBookIcon from '@mui/icons-material/MenuBook';
import MapIcon from '@mui/icons-material/Map';
import TourIcon from '@mui/icons-material/Tour';
import SchoolOutlinedIcon from '@mui/icons-material/SchoolOutlined';
import PrivacyTipIcon from '@mui/icons-material/PrivacyTip';
import FeedbackIcon from '@mui/icons-material/Feedback';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';
import BugReportIcon from '@mui/icons-material/BugReport';
import ReportProblemOutlinedIcon from '@mui/icons-material/ReportProblemOutlined';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import { docsLink } from '../utils/docsLinks';

interface NavbarClockProps {
  compact?: boolean;
}

const NavbarClock: React.FC<NavbarClockProps> = ({ compact = false }) => {
  const [time, setTime] = useState(new Date());
  const { gridSquare, town, loading: locationLoading } = useLocation();

  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const localTime = time.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
  const utcTime = time.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'UTC' });
  const localTz = time.toLocaleTimeString('en-US', { timeZoneName: 'short' }).split(' ').pop() || 'Local';

  const placeText = gridSquare ? ` | Grid: ${gridSquare}${town ? ` (${town})` : ''}` : '';
  const tooltipContent = `${localTz}: ${localTime} | UTC: ${utcTime}${placeText}`;

  if (compact) {
    return (
      <Tooltip title={tooltipContent}>
        <Box
          sx={{
            display: 'flex',
            alignItems: 'center',
            gap: 0.5,
            bgcolor: 'rgba(0,0,0,0.15)',
            px: 1,
            py: 0.25,
            borderRadius: 1,
            fontFamily: 'monospace',
            fontSize: '0.75rem',
          }}
        >
          <Typography variant="caption" sx={{ fontFamily: 'monospace', fontSize: '0.7rem' }}>
            {utcTime}z
          </Typography>
          {gridSquare && (
            <>
              <Box sx={{ width: '1px', height: 12, bgcolor: 'rgba(255,255,255,0.3)' }} />
              <Typography variant="caption" sx={{ fontFamily: 'monospace', fontSize: '0.7rem' }}>
                {gridSquare}
              </Typography>
            </>
          )}
        </Box>
      </Tooltip>
    );
  }

  return (
    <Tooltip title={tooltipContent}>
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          gap: 0.5,
          bgcolor: 'rgba(0,0,0,0.15)',
          px: 1.5,
          py: 0.5,
          borderRadius: 1,
          fontFamily: 'monospace',
          fontSize: '0.85rem',
        }}
      >
        <AccessTimeIcon sx={{ fontSize: 18 }} />
        <Box sx={{ display: 'flex', flexDirection: 'column', lineHeight: 1.2 }}>
          <Typography variant="caption" sx={{ fontFamily: 'monospace', fontSize: '0.75rem', opacity: 0.9 }}>
            {localTime} {localTz}
          </Typography>
          <Typography variant="caption" sx={{ fontFamily: 'monospace', fontSize: '0.75rem', fontWeight: 'bold' }}>
            {utcTime} UTC
          </Typography>
        </Box>
        {gridSquare && (
          <>
            <Divider orientation="vertical" flexItem sx={{ mx: 0.5, borderColor: 'rgba(255,255,255,0.3)' }} />
            <GridOnIcon sx={{ fontSize: 16 }} />
            <Typography variant="caption" sx={{ fontFamily: 'monospace', fontSize: '0.75rem', fontWeight: 'bold' }}>
              {gridSquare}
            </Typography>
            {/* Town the grid is in - wide layout only; the compact bar shows it in the tooltip */}
            {town && (
              <Typography variant="caption" noWrap sx={{ fontSize: '0.75rem', opacity: 0.9, maxWidth: 180 }}>
                {town}
              </Typography>
            )}
          </>
        )}
        {locationLoading && (
          <>
            <Divider orientation="vertical" flexItem sx={{ mx: 0.5, borderColor: 'rgba(255,255,255,0.3)' }} />
            <Typography variant="caption" sx={{ fontFamily: 'monospace', fontSize: '0.7rem', opacity: 0.7 }}>
              ...
            </Typography>
          </>
        )}
      </Box>
    </Tooltip>
  );
};

// Minutes left in admin mode, refreshed every 15 s so the chip counts down.
const useAdminMinutesLeft = (closesAt: Date | null): number => {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    if (!closesAt) return;
    setNow(new Date());
    const timer = window.setInterval(() => setNow(new Date()), 15000);
    return () => window.clearInterval(timer);
  }, [closesAt]);
  return adminMinutesLeft(closesAt, now);
};

const Navbar: React.FC = () => {
  const navigate = useNavigate();
  const { user, logout, isAuthenticated, isActualAdmin, adminModeOpen, adminModeClosesAt, requestAdminMode, lockAdmin } = useAuth();
  const adminMinutes = useAdminMinutesLeft(adminModeClosesAt);

  // ========== ADMIN MODE: SWITCH AND LOCK ==========
  // Pages hold permissions the server worked out for the mode they loaded in,
  // so reload after either change. Locking on an Admin page goes home rather
  // than straight back to the code prompt.
  const handleSwitchToAdmin = async () => {
    if (await requestAdminMode()) window.location.reload();
  };
  const handleLockAdmin = async () => {
    try {
      await lockAdmin();
    } finally {
      if (window.location.pathname.startsWith('/admin')) window.location.href = '/dashboard';
      else window.location.reload();
    }
  };
  // The drawer item and the account menu item both switch to whichever the
  // current mode is not.
  const handleToggleAdminMode = () => {
    if (adminModeOpen) handleLockAdmin();
    else handleSwitchToAdmin();
  };
  const { count: trafficInboxCount } = useTrafficInbox();
  const { mode, toggleColorMode } = useThemeMode();
  // Public mode hides contact details on screen; saved per browser.
  const { enabled: publicMode, setEnabled: setPublicMode } = usePublicMode();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [userMenuAnchor, setUserMenuAnchor] = useState<HTMLElement | null>(null);
  const [helpMenuAnchor, setHelpMenuAnchor] = useState<HTMLElement | null>(null);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [diagnosticsOpen, setDiagnosticsOpen] = useState(false);
  const [trainingOpen, setTrainingOpen] = useState(false);
  const [walkthroughOpen, setWalkthroughOpen] = useState(false);
  // Which path the walkthrough opens on. undefined shows the chooser (Help >
  // Start Walkthrough); the first-sign-in launch goes straight to the operator path.
  const [walkthroughStartPath, setWalkthroughStartPath] = useState<'operator' | 'net-control' | undefined>(undefined);

  // Auto-launch walkthrough for first-time users (per-user DB flag, not localStorage)
  useEffect(() => {
    if (isAuthenticated && user && user.walkthrough_seen === false) {
      setWalkthroughStartPath('operator');
      setWalkthroughOpen(true);
    }
  }, [isAuthenticated, user?.walkthrough_seen]);

  const handleLogout = () => {
    // One update: the router changes pages in a transition, so on its own the
    // logout shows first and a private page would send itself along to sign-in.
    startTransition(() => {
      logout();
      navigate('/login');
    });
    setDrawerOpen(false);
    setUserMenuAnchor(null);
  };

  const handleNavigate = (path: string) => {
    navigate(path);
    setDrawerOpen(false);
    setUserMenuAnchor(null);
  };

  const closeHelpMenu = () => setHelpMenuAnchor(null);

  const handleOpenFeedback = () => {
    closeHelpMenu();
    setDrawerOpen(false);
    setFeedbackOpen(true);
  };

  const handleOpenAbout = () => {
    closeHelpMenu();
    setDrawerOpen(false);
    setAboutOpen(true);
  };

  const handleOpenWalkthrough = () => {
    closeHelpMenu();
    setDrawerOpen(false);
    setWalkthroughStartPath(undefined);  // ask which path
    setWalkthroughOpen(true);
  };

  const handleOpenTraining = () => {
    closeHelpMenu();
    setDrawerOpen(false);
    setTrainingOpen(true);
  };

  const handleOpenDiagnostics = () => {
    closeHelpMenu();
    setDrawerOpen(false);
    setDiagnosticsOpen(true);
  };

  const navItems = [
    { label: 'Nets', path: '/dashboard', icon: <RadioIcon /> },
    { label: 'Schedule', path: '/scheduler', icon: <EventIcon /> },
    { label: 'Teams', path: '/teams', icon: <GroupsIcon /> },
    { label: 'Traffic', path: '/traffic', icon: <MailIcon /> },
    { label: 'Stats', path: '/statistics', icon: <BarChartIcon /> },
  ];

  const helpMenuItems = [
    {
      // The documentation home, not the site root. The root is the marketing
      // landing page, and a menu item labeled "User Guide" that lands on a
      // sales pitch is the wrong destination for someone who is stuck.
      label: 'User Guide',
      icon: <MenuBookIcon fontSize="small" />,
      action: () => { closeHelpMenu(); setDrawerOpen(false); window.open(docsLink('https://ectlogger.us/docs/'), '_blank', 'noopener,noreferrer'); },
      external: true,
    },
    {
      label: 'Training',
      icon: <SchoolOutlinedIcon fontSize="small" />,
      action: handleOpenTraining,
    },
    {
      label: 'Known Issues',
      icon: <ReportProblemOutlinedIcon fontSize="small" />,
      action: () => { closeHelpMenu(); setDrawerOpen(false); window.open(docsLink('https://ectlogger.us/docs/about/known-issues/'), '_blank', 'noopener,noreferrer'); },
      external: true,
    },
    {
      label: 'Roadmap',
      icon: <MapIcon fontSize="small" />,
      action: () => { closeHelpMenu(); setDrawerOpen(false); window.open(docsLink('https://ectlogger.us/docs/ROADMAP/'), '_blank', 'noopener,noreferrer'); },
      external: true,
    },
    {
      label: 'Privacy Policy',
      icon: <PrivacyTipIcon fontSize="small" />,
      action: () => { closeHelpMenu(); setDrawerOpen(false); window.open(docsLink('https://ectlogger.us/docs/PRIVACY/'), '_blank', 'noopener,noreferrer'); },
      external: true,
    },
    {
      label: 'Start Walkthrough',
      icon: <TourIcon fontSize="small" />,
      action: handleOpenWalkthrough,
    },
    {
      label: 'Submit Feedback',
      icon: <FeedbackIcon fontSize="small" />,
      action: handleOpenFeedback,
      authRequired: true,
    },
    {
      label: 'Diagnostics',
      icon: <BugReportIcon fontSize="small" />,
      action: handleOpenDiagnostics,
    },
    {
      label: 'About ECTLogger',
      icon: <InfoOutlinedIcon fontSize="small" />,
      action: handleOpenAbout,
    },
  ];

  return (
    <>
      <AppBar position="static">
        <Toolbar>
          <Typography
            variant="h6"
            component="div"
            // minWidth: 0 lets the logo give way on a narrow phone, so the menu
            // button is never pushed off the right edge (GitHub #21)
            sx={{ cursor: 'pointer', mr: 2, display: 'flex', alignItems: 'center', gap: 1, minWidth: 0 }}
            onClick={() => handleNavigate('/dashboard')}
          >
            <AppLogo size={30} variant="nav" />
            {/* Under 390 px with admin mode open, the logo mark stands alone:
                the wordmark would run into the clock (GitHub #21) */}
            <Box component="span" sx={(adminModeOpen || publicMode) ? { display: 'flex', '@media (max-width: 389.95px)': { display: 'none' } } : { display: 'flex' }}>
              <AppWordmark height={22} variant="nav" />
            </Box>
          </Typography>

          <NavbarClock compact={isMobile} />

          <Box sx={{ flexGrow: 1 }} />

          {/* Shows while admin mode is open: minutes left; click to lock.
              On a phone it is the lock icon and a short countdown ("12m"), so
              the logo, clock, chip and menu button fit a 360 px screen
              (GitHub #21). The ::after pad makes the touch target 44 px tall
              without making the toolbar taller. */}
          {adminModeOpen && (
            <Tooltip title="Lock admin">
              <Chip
                aria-label="Lock admin"
                label={(
                  <>
                    <Box component="span" sx={{ display: { xs: 'none', sm: 'inline' } }}>{`Admin ${adminMinutes} min`}</Box>
                    <Box component="span" sx={{ display: { xs: 'inline', sm: 'none' } }}>{`${adminMinutes}m`}</Box>
                  </>
                )}
                size="small"
                icon={<LockOpenIcon />}
                onClick={handleLockAdmin}
                sx={{
                  position: 'relative',
                  mr: { xs: 0.5, sm: 1 },
                  flexShrink: 0,
                  color: 'warning.contrastText',
                  bgcolor: 'warning.main',
                  '& .MuiChip-icon': { color: 'warning.contrastText' },
                  '& .MuiChip-label': { px: { xs: 0.75, sm: 1 } },
                  cursor: 'pointer',
                  // 24 px chip + 10 px above and below = 44 px target
                  '&::after': { content: '""', position: 'absolute', top: -10, bottom: -10, left: 0, right: 0 },
                }}
              />
            </Tooltip>
          )}

          {/* Shows while Public mode is on; click to turn it off. Same size and
              44 px touch pad as the Admin chip; icon only on a phone. */}
          {publicMode && (
            <Tooltip title="Public mode is on. Click to turn off.">
              <Chip
                aria-label="Public mode is on. Click to turn off."
                label={<Box component="span" sx={{ display: { xs: 'none', sm: 'inline' } }}>Public</Box>}
                size="small"
                icon={<VisibilityOffIcon />}
                onClick={() => setPublicMode(false)}
                sx={{
                  position: 'relative',
                  mr: { xs: 0.5, sm: 1 },
                  flexShrink: 0,
                  color: 'info.contrastText',
                  bgcolor: 'info.main',
                  '& .MuiChip-icon': { color: 'info.contrastText', mr: { xs: -0.5, sm: 0 } },
                  '& .MuiChip-label': { px: { xs: 0.75, sm: 1 } },
                  cursor: 'pointer',
                  '&::after': { content: '""', position: 'absolute', top: -10, bottom: -10, left: 0, right: 0 },
                }}
              />
            </Tooltip>
          )}

          {isMobile ? (
            <>
              <IconButton
                color="inherit"
                edge="end"
                onClick={() => setDrawerOpen(true)}
                sx={{ flexShrink: 0 }}
              >
                <MenuIcon />
              </IconButton>
              <Drawer
                anchor="right"
                open={drawerOpen}
                onClose={() => setDrawerOpen(false)}
              >
                <Box sx={{ width: { xs: 200, sm: 250 } }} role="presentation">
                  <List>
                    {navItems.map((item) => (
                      <ListItem key={item.path} disablePadding>
                        <ListItemButton onClick={() => handleNavigate(item.path)}>
                          <ListItemIcon>
                            {item.path === '/traffic' ? (
                              <Badge color="error" badgeContent={trafficInboxCount} max={99}>
                                {item.icon}
                              </Badge>
                            ) : item.icon}
                          </ListItemIcon>
                          <ListItemText primary={item.label} />
                        </ListItemButton>
                      </ListItem>
                    ))}
                    <Divider />
                    {helpMenuItems
                      .filter((item) => !item.authRequired || isAuthenticated)
                      .map((item) => (
                        <ListItem key={item.label} disablePadding>
                          <ListItemButton onClick={item.action}>
                            <ListItemIcon>{item.icon}</ListItemIcon>
                            <ListItemText primary={item.label} />
                            {item.external && <OpenInNewIcon sx={{ fontSize: 14, opacity: 0.5, ml: 0.5 }} />}
                          </ListItemButton>
                        </ListItem>
                      ))}
                  </List>
                  <Divider />
                  {isAuthenticated ? (
                    <List>
                      <ListItem disablePadding>
                        <ListItemButton onClick={() => handleNavigate('/profile')}>
                          <ListItemIcon><PersonIcon /></ListItemIcon>
                          <ListItemText primary="Profile" secondary={displayCallsign(user, false) || <Sensitive kind="email" value={user?.email} />} />
                        </ListItemButton>
                      </ListItem>
                      <ListItem disablePadding>
                        <ListItemButton onClick={() => handleNavigate('/profile?tab=settings')}>
                          <ListItemIcon><SettingsIcon /></ListItemIcon>
                          <ListItemText primary="Settings" />
                        </ListItemButton>
                      </ListItem>
                      <ListItem disablePadding>
                        <ListItemButton onClick={() => handleNavigate('/profile?tab=notifications')}>
                          <ListItemIcon><NotificationsIcon /></ListItemIcon>
                          <ListItemText primary="Notifications" />
                        </ListItemButton>
                      </ListItem>
                      <ListItem disablePadding>
                        <ListItemButton onClick={() => handleNavigate('/profile?tab=activity')}>
                          <ListItemIcon><BarChartIcon /></ListItemIcon>
                          <ListItemText primary="Personal Stats" />
                        </ListItemButton>
                      </ListItem>
                      {user?.role === 'admin' && (
                        <ListItem disablePadding>
                          <ListItemButton onClick={() => handleNavigate('/admin/users')}>
                            <ListItemIcon><AdminPanelSettingsIcon /></ListItemIcon>
                            <ListItemText primary="Admin" />
                          </ListItemButton>
                        </ListItem>
                      )}
                      <ListItem disablePadding>
                        <ListItemButton onClick={() => { toggleColorMode(); setDrawerOpen(false); }}>
                          <ListItemIcon>{mode === 'light' ? <Brightness4Icon /> : <Brightness7Icon />}</ListItemIcon>
                          <ListItemText primary={mode === 'light' ? 'Switch to Dark' : 'Switch to Light'} />
                        </ListItemButton>
                      </ListItem>
                      <ListItem disablePadding>
                        <ListItemButton onClick={() => { setPublicMode(!publicMode); setDrawerOpen(false); }}>
                          <ListItemIcon>{publicMode ? <VisibilityIcon /> : <VisibilityOffIcon />}</ListItemIcon>
                          <ListItemText primary={publicMode ? 'Leave public mode' : 'Switch to public'} />
                        </ListItemButton>
                      </ListItem>
                      {isActualAdmin && (
                        <ListItem disablePadding>
                          <ListItemButton onClick={() => { setDrawerOpen(false); handleToggleAdminMode(); }}>
                            <ListItemIcon>
                              {adminModeOpen ? <LockIcon /> : <AdminPanelSettingsIcon />}
                            </ListItemIcon>
                            <ListItemText primary={adminModeOpen ? 'Lock admin' : 'Switch to admin'} />
                          </ListItemButton>
                        </ListItem>
                      )}
                      <ListItem disablePadding>
                        <ListItemButton onClick={handleLogout}>
                          <ListItemIcon><LogoutIcon /></ListItemIcon>
                          <ListItemText primary="Logout" />
                        </ListItemButton>
                      </ListItem>
                    </List>
                  ) : (
                    <List>
                      <ListItem disablePadding>
                        <ListItemButton onClick={() => handleNavigate(signInPathFromHere())}>
                          <ListItemIcon><LoginIcon /></ListItemIcon>
                          <ListItemText primary="Login" />
                        </ListItemButton>
                      </ListItem>
                    </List>
                  )}
                </Box>
              </Drawer>
            </>
          ) : (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
              {navItems.map((item) => (
                <Button key={item.path} color="inherit" onClick={() => navigate(item.path)}>
                  {item.path === '/traffic' ? (
                    <Badge color="error" badgeContent={trafficInboxCount} max={99}>
                      {item.label}
                    </Badge>
                  ) : item.label}
                </Button>
              ))}

              {/* Help dropdown menu */}
              <Button
                color="inherit"
                onClick={(e) => setHelpMenuAnchor(e.currentTarget)}
              >
                Help
              </Button>
              <Menu
                anchorEl={helpMenuAnchor}
                open={Boolean(helpMenuAnchor)}
                onClose={closeHelpMenu}
                anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
                transformOrigin={{ vertical: 'top', horizontal: 'right' }}
                slotProps={{ paper: { sx: { minWidth: 200, mt: 0.5 } } }}
              >
                {helpMenuItems
                  .filter((item) => !item.authRequired || isAuthenticated)
                  .map((item) => (
                    <MenuItem key={item.label} onClick={item.action}>
                      <ListItemIcon>{item.icon}</ListItemIcon>
                      {item.label}
                      {item.external && <OpenInNewIcon sx={{ fontSize: 14, opacity: 0.5, ml: 0.5 }} />}
                    </MenuItem>
                  ))}
              </Menu>

              {isAuthenticated ? (
                <>
                  {/* ===== USER AVATAR MENU ===== */}
                  <Tooltip title={displayCallsign(user, false) || 'Account'}>
                    <IconButton
                      onClick={(e) => setUserMenuAnchor(e.currentTarget)}
                      sx={{ p: 0.5 }}
                    >
                      <UserAvatar
                        avatarUrl={(user as any)?.avatar_url}
                        callsign={user?.callsign}
                        name={user?.name}
                        size={32}
                      />
                    </IconButton>
                  </Tooltip>
                  <Menu
                    anchorEl={userMenuAnchor}
                    open={Boolean(userMenuAnchor)}
                    onClose={() => setUserMenuAnchor(null)}
                    anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
                    transformOrigin={{ vertical: 'top', horizontal: 'right' }}
                    slotProps={{ paper: { sx: { minWidth: 200, mt: 0.5 } } }}
                  >
                    {/* Identity header */}
                    <Box sx={{ px: 2, py: 1, pointerEvents: 'none' }}>
                      <Typography variant="subtitle2">{displayCallsign(user, false)}</Typography>
                      {/* Auto pointer events so a hidden address can be revealed */}
                      <Typography
                        variant="caption"
                        component="div"
                        sx={{
                          color: "text.secondary",
                          pointerEvents: 'auto'
                        }}>
                        <Sensitive kind="email" value={user?.email} />
                      </Typography>
                    </Box>
                    <Divider />

                    <MenuItem onClick={() => handleNavigate('/profile')}>
                      <ListItemIcon><PersonIcon fontSize="small" /></ListItemIcon>
                      Profile
                    </MenuItem>
                    <MenuItem onClick={() => handleNavigate('/profile?tab=settings')}>
                      <ListItemIcon><SettingsIcon fontSize="small" /></ListItemIcon>
                      Settings
                    </MenuItem>
                    <MenuItem onClick={() => handleNavigate('/profile?tab=notifications')}>
                      <ListItemIcon><NotificationsIcon fontSize="small" /></ListItemIcon>
                      Notifications
                    </MenuItem>
                    <MenuItem onClick={() => handleNavigate('/profile?tab=activity')}>
                      <ListItemIcon><BarChartIcon fontSize="small" /></ListItemIcon>
                      Personal Stats
                    </MenuItem>
                    {user?.role === 'admin' && (
                      <MenuItem onClick={() => handleNavigate('/admin/users')}>
                        <ListItemIcon><AdminPanelSettingsIcon fontSize="small" /></ListItemIcon>
                        Admin
                      </MenuItem>
                    )}

                    <Divider />

                    <MenuItem onClick={() => { toggleColorMode(); setUserMenuAnchor(null); }}>
                      <ListItemIcon>
                        {mode === 'light' ? <Brightness4Icon fontSize="small" /> : <Brightness7Icon fontSize="small" />}
                      </ListItemIcon>
                      {mode === 'light' ? 'Switch to Dark' : 'Switch to Light'}
                    </MenuItem>
                    <MenuItem onClick={() => { setPublicMode(!publicMode); setUserMenuAnchor(null); }}>
                      <ListItemIcon>{publicMode ? <VisibilityIcon fontSize="small" /> : <VisibilityOffIcon fontSize="small" />}</ListItemIcon>
                      {publicMode ? 'Leave public mode' : 'Switch to public'}
                    </MenuItem>
                    {isActualAdmin && (
                      <MenuItem onClick={() => { setUserMenuAnchor(null); handleToggleAdminMode(); }}>
                        <ListItemIcon>
                          {adminModeOpen
                            ? <LockIcon fontSize="small" />
                            : <AdminPanelSettingsIcon fontSize="small" />}
                        </ListItemIcon>
                        {adminModeOpen ? 'Lock admin' : 'Switch to admin'}
                      </MenuItem>
                    )}

                    <Divider />

                    <MenuItem onClick={handleLogout} sx={{ color: 'error.main' }}>
                      <ListItemIcon><LogoutIcon fontSize="small" sx={{ color: 'error.main' }} /></ListItemIcon>
                      Logout
                    </MenuItem>
                  </Menu>
                </>
              ) : (
                <Button color="inherit" startIcon={<LoginIcon />} onClick={() => navigate(signInPathFromHere())}>
                  Login
                </Button>
              )}
            </Box>
          )}
        </Toolbar>
      </AppBar>

      <FeedbackModal open={feedbackOpen} onClose={() => setFeedbackOpen(false)} />
      <AboutModal open={aboutOpen} onClose={() => setAboutOpen(false)} />
      <DiagnosticsModal open={diagnosticsOpen} onClose={() => setDiagnosticsOpen(false)} />
      <TrainingDialog open={trainingOpen} onClose={() => setTrainingOpen(false)} />
      <WalkthroughModal
        open={walkthroughOpen}
        startPath={walkthroughStartPath}
        onClose={() => {
          setWalkthroughOpen(false);
          if (user && !user.walkthrough_seen) {
            userApi.updateProfile({ walkthrough_seen: true }).catch(() => {});
          }
        }}
      />
    </>
  );
};

export default Navbar;
