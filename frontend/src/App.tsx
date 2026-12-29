import React, { lazy, Suspense, useState, useMemo, useEffect, useRef } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation, useParams } from 'react-router-dom';
import { ThemeProvider, createTheme, enhanceHighContrast } from '@mui/material/styles';
type PaletteMode = 'light' | 'dark';
import { CssBaseline, Box, CircularProgress } from '@mui/material';
import { SnackbarProvider } from 'notistack';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { PublicModeProvider } from './contexts/PublicModeContext';
import AdminModeDialog from './components/AdminModeDialog';
import { ThemeContext } from './contexts/ThemeContext';
import { LocationProvider } from './contexts/LocationContext';
import { THEMES, DEFAULT_THEME_KEY, ThemeDefinition } from './theme/themes';
import api from './services/api';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import NetView from './pages/NetView';
import NetPaneWindow from './pages/NetPaneWindow';
import CreateNet from './pages/CreateNet';
import Scheduler from './pages/Scheduler';
import CreateSchedule from './pages/CreateSchedule';
import VerifyMagicLink from './pages/VerifyMagicLink';
import ConfirmEmailChange from './pages/ConfirmEmailChange';
import ProviderSignIn from './pages/ProviderSignIn';
import Profile from './pages/Profile';
import DrillPlanPage from './pages/DrillPlan';
import Unsubscribe from './pages/Unsubscribe';
import { TextingPrivacy, TextingSignUp, TextingTerms } from './pages/Texting';
import Support from './pages/Support';
import ScheduleHome from './pages/ScheduleHome';
import Tablet from './pages/Tablet';
import { LIGHT_INFO, LIGHT_WARNING } from './theme/themes';
import { PageTitles } from './utils/pageTitle';
import TeamsTextSize from './components/teams/TeamsTextSize';
import ScheduleLiveRedirect from './pages/ScheduleLiveRedirect';
import { signInPath } from './utils/redirectPath';
import { scheduleSubscribeTarget } from './utils/scheduleLinks';
import Traffic from './pages/Traffic';
import Navbar from './components/Navbar';
import ProfileSetupDialog from './components/ProfileSetupDialog';
import ChangelogNotification from './components/ChangelogNotification';
import CheckInQueueSender from './components/CheckInQueueSender';
import MaintenanceBanner from './components/MaintenanceBanner';
import UpdateAvailableBanner from './components/UpdateAvailableBanner';
import TrainingBanner from './components/TrainingBanner';
import NetsDueBanner from './components/NetsDueBanner';
import AnnouncementsBanner from './components/AnnouncementsBanner';
import FlashNotice from './components/FlashNotice';
import ErrorBoundary from './components/ErrorBoundary';
import { isTabletPath } from './utils/tablet';

// ========== ADMIN, STATISTICS AND REPORT PAGES ==========
// Few visitors open these, so each one downloads when it is first opened. The
// charts and the PDF libraries (utils/loadPdfTools.ts) come only with them.
const Admin = lazy(() => import('./pages/Admin'));
const Statistics = lazy(() => import('./pages/Statistics'));
const NetStatistics = lazy(() => import('./pages/NetStatistics'));
const ScheduleStatistics = lazy(() => import('./pages/ScheduleStatistics'));
const NetReport = lazy(() => import('./pages/NetReport'));
const Ics205Page = lazy(() => import('./pages/Ics205'));
const Ics214Page = lazy(() => import('./pages/Ics214'));
const Ics309Page = lazy(() => import('./pages/Ics309'));

// ========== TEAMS PAGES ==========
// About a quarter of the app, so they load when somebody first opens one, not
// for everyone who opens a net. One download for all of them: moving between
// Teams pages never waits again. utils/reloadOnMissingFile.ts covers a tab
// still open from before a release.
const teamsPage = (name: keyof typeof import('./pages/teams')) =>
  lazy(() => import('./pages/teams').then((pages) => ({ default: pages[name] })));
const TeamsList = teamsPage('TeamsList');
const TeamWorkspace = teamsPage('TeamWorkspace');
const TeamHome = teamsPage('TeamHome');
const TeamActivities = teamsPage('TeamActivities');
const TeamTraining = teamsPage('TeamTraining');
const TeamManage = teamsPage('TeamManage');
const TeamSetup = teamsPage('TeamSetup');
const TeamRoster = teamsPage('TeamRoster');
const TeamHours = teamsPage('TeamHours');
const TeamMonthlyReport = teamsPage('TeamMonthlyReport');
const TeamCertReport = teamsPage('TeamCertReport');
const TeamImports = teamsPage('TeamImports');
const TeamImportBatch = teamsPage('TeamImportBatch');
const MemberProfile = teamsPage('MemberProfile');
const TeamApply = teamsPage('TeamApply');
const TeamInvite = teamsPage('TeamInvite');
const LibraryReferences = teamsPage('LibraryReferences');
const TeamLibrary = teamsPage('TeamLibrary');
const TeamLibraryPage = teamsPage('TeamLibraryPage');
const TeamEquipment = teamsPage('TeamEquipment');
const TeamMaintenance = teamsPage('TeamMaintenance');
const AntennaPage = teamsPage('AntennaPage');
const TeamAssetPage = teamsPage('TeamAssetPage');
const TeamDonationLetter = teamsPage('TeamDonationLetter');
const TeamOwners = teamsPage('TeamOwners');
const TeamAgencies = teamsPage('TeamAgencies');
const TeamCallout = teamsPage('TeamCallout');
const TeamCalloutEdit = teamsPage('TeamCalloutEdit');
const TeamCallouts = teamsPage('TeamCallouts');
const TeamOpenActions = teamsPage('TeamOpenActions');
const TeamRadioPlan = teamsPage('TeamRadioPlan');
const TeamRadioPlanEdit = teamsPage('TeamRadioPlanEdit');
const TeamRadioPlans = teamsPage('TeamRadioPlans');
const TeamPostOffices = teamsPage('TeamPostOffices');
const TeamCounties = teamsPage('TeamCounties');
const SectionCalendar = teamsPage('SectionCalendar');
const SectionReport = teamsPage('SectionReport');
const SectionNets = teamsPage('SectionNets');
const TeamIncidents = teamsPage('TeamIncidents');
const TeamIncident = teamsPage('TeamIncident');
const TeamAnnouncements = teamsPage('TeamAnnouncements');
const IncidentAfterAction = teamsPage('IncidentAfterAction');
const MeetingAttendance = teamsPage('MeetingAttendance');
const SectionCapabilities = teamsPage('SectionCapabilities');
const TeamExercises = teamsPage('TeamExercises');
const TeamBinder = teamsPage('TeamBinder');
const TeamCoverage = teamsPage('TeamCoverage');
const TeamLocations = teamsPage('TeamLocations');

const getDesignTokens = (mode: PaletteMode, themeKey: string, customTheme: ThemeDefinition | null) => {
  const source = (themeKey === 'custom' && customTheme) ? customTheme : (THEMES[themeKey] ?? THEMES[DEFAULT_THEME_KEY]);
  const variant = source[mode];
  return {
  // A 2 px outline on the button reached with the keyboard. MUI recolors it on the top bar and alerts.
  focusVisible: true,
  // Nothing slides or fades for someone whose device asks for less motion.
  motion: { reducedMotion: 'system' as const },
  palette: {
    mode,
    primary: {
      main: variant.primary,
    },
    secondary: {
      main: variant.secondary,
    },
    background: {
      default: variant.background,
      paper: variant.paper,
    },
    // MUI's light orange (#ed6c02) and light blue (#0288d1) are 3.1 and 3.9 to 1 with white, under the
    // 4.5 to 1 that WCAG 2.2 SC 1.4.3 asks of text. These are 5.4 and 5.8 (theme/contrast.test.ts).
    // Dark mode's own shades already pass.
    ...(mode === 'light' && { warning: { main: LIGHT_WARNING }, info: { main: LIGHT_INFO } }),
  },
  components: {
    // Drawn inside the heading, since the folded section under it would cut the outline off
    MuiAccordionSummary: { styleOverrides: { root: { '&.Mui-focusVisible': { outlineOffset: -2 } } } },
    MuiCssBaseline: {
      styleOverrides: {
        // Browsers leave an icon's own color alone in Windows High Contrast, so a grey one can vanish into the page
        '@media (forced-colors: active)': { '.MuiSvgIcon-root': { forcedColorAdjust: 'auto' } },
        // The browser draws the calendar and clock icons in these boxes, in black unless told the page is dark.
        'input[type="date"], input[type="time"], input[type="datetime-local"]': { colorScheme: mode },
        body: {
          '&::-webkit-scrollbar, & *::-webkit-scrollbar': {
            width: 8,
            height: 8,
          },
          '&::-webkit-scrollbar-track, & *::-webkit-scrollbar-track': {
            backgroundColor: mode === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.05)',
          },
          '&::-webkit-scrollbar-thumb, & *::-webkit-scrollbar-thumb': {
            backgroundColor: mode === 'dark' ? 'rgba(255,255,255,0.2)' : 'rgba(0,0,0,0.2)',
            borderRadius: 4,
          },
          '&::-webkit-scrollbar-thumb:hover, & *::-webkit-scrollbar-thumb:hover': {
            backgroundColor: mode === 'dark' ? 'rgba(255,255,255,0.3)' : 'rgba(0,0,0,0.3)',
          },
        },
      },
    },
    // Applies everywhere (toolbars included) rather than per-instance, since
    // every tooltip in this app is a short instructional label with nothing
    // worth hovering into -- so there is no cost to the two changes below,
    // app-wide:
    //
    // 1. disableInteractive sets pointer-events:none on the tooltip popper
    //    (MUI's own mechanism -- see Tooltip.js's popperInteractive style).
    //    Without it, pointer-events default to 'auto', so a tooltip sitting
    //    over a neighboring element (dense toolbars pack icon buttons only
    //    26px tall, see DESIGN.md) intercepts the click: the cursor becomes
    //    a text I-beam over the tooltip's own text, and the button
    //    underneath never receives the click. With it, the popper is
    //    click-through no matter what it happens to be sitting on top of.
    // 2. `flip` disabled and `preventOverflow`'s altAxis enabled pins every
    //    tooltip below its anchor (never flipped above it, which would cover
    //    the toolbar row itself) and slides it left/right to stay inside the
    //    viewport instead of running off the left or right edge of the
    //    screen -- Popper's preventOverflow only guards the placement's own
    //    axis (vertical, for "bottom") unless altAxis is turned on.
    MuiTooltip: {
      defaultProps: {
        placement: 'bottom' as const,
        disableInteractive: true,
        slotProps: {
          popper: {
            popperOptions: {
              modifiers: [
                { name: 'flip', enabled: false },
                // boundary must be the viewport, not Popper's own default of
                // "clippingParents": the toolbars this targets clip their own
                // overflow (NetViewHeader's collapse ladder, TrafficPanel's
                // icon row) to a container barely taller than the button row,
                // and a MUI Tooltip portals to document.body -- it already
                // renders outside that clipping visually, so constraining its
                // *position* to fit inside that sliver of a container instead
                // of the actual screen squeezed it back up over the anchor.
                { name: 'preventOverflow', options: { altAxis: true, padding: 8, boundary: 'viewport' } },
                // NetView.tsx applies a CSS `zoom` to <body> on short
                // viewports to fit the logging panel without scrolling.
                // getBoundingClientRect() on the anchor already reflects that
                // zoom (it reports real rendered/visual pixels), so Popper's
                // math -- entirely built on getBoundingClientRect -- computes
                // an offset in visual pixels. But the popper element is ALSO
                // a descendant of the zoomed <body> (Tooltip portals there),
                // so writing that visual-pixel offset straight into its
                // `top`/`left` gets scaled DOWN by zoom a second time when the
                // browser paints it -- Popper has no notion of `zoom` (only of
                // CSS `transform` scales, which it does compensate for) and
                // divides for exactly one context, not two. `top: 118px`
                // painted inside a zoom:0.8 body renders at 94.4px, landing
                // the tooltip almost on top of its own anchor. The
                // compensateZoom modifier below undoes that second scaling by
                // dividing the popper's own top/left back up before it's
                // written, so it lands where the (already-zoomed) anchor
                // measurement says it should.
                { name: 'computeStyles', options: { gpuAcceleration: false } },
                {
                  name: 'compensateZoom',
                  enabled: true,
                  phase: 'beforeWrite',
                  requires: ['computeStyles'],
                  fn: ({ state }: any) => {
                    const zoom = parseFloat(document.body.style.zoom) || 1;
                    if (zoom === 1) return;
                    const styles = state.styles.popper;
                    (['top', 'left', 'right', 'bottom'] as const).forEach((prop) => {
                      if (typeof styles[prop] === 'string' && styles[prop].endsWith('px')) {
                        styles[prop] = `${parseFloat(styles[prop]) / zoom}px`;
                      }
                    });
                  },
                },
              ],
            },
          }
        },
      },
    },
  },
  };
};

// The read-only Net info page was retired for the Net info card (2026-10-23);
// an old link or bookmark opens the net with the card showing.
const NetInfoRedirect: React.FC = () => {
  const { netId } = useParams();
  return <Navigate to={`/nets/${netId}?info=1`} replace />;
};

// The subscribe link staff share. The separate subscribe page became the
// schedule home page (2026-11-07); the link opens it with Subscribe highlighted.
const SubscribeRedirect: React.FC = () => {
  const { scheduleId } = useParams();
  return <Navigate to={scheduleSubscribeTarget(scheduleId || '')} replace />;
};

const PrivateRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated } = useAuth();
  const { pathname, search } = useLocation();
  return isAuthenticated ? <>{children}</> : <Navigate to={signInPath(pathname + search)} replace />;
};

const AppRoutes: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const location = useLocation();

  // Hide changelog notification on net view pages
  const showChangelog = !location.pathname.startsWith('/nets/') || location.pathname === '/nets/create';

  // Popped-out pane windows (Chat / Activity Log opened in their own real
  // browser window via "Open in new window") render with no app chrome —
  // just the pane filling the window.
  const isPaneWindow = /^\/nets\/[^/]+\/pane\//.test(location.pathname);

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: 'var(--ect-app-h, 100vh)', overflow: 'hidden' }}>
      {!isPaneWindow && <Navbar />}
      {!isPaneWindow && <MaintenanceBanner />}
      {!isPaneWindow && <UpdateAvailableBanner />}
      {/* Announces the next training session; shows on the main pages only */}
      {!isPaneWindow && <TrainingBanner />}
      {/* A net of one of the reader's incidents starts in a few minutes */}
      {!isPaneWindow && <NetsDueBanner />}
      {/* What the reader's team or section told them, until they close it */}
      {!isPaneWindow && <AnnouncementsBanner />}
      {isAuthenticated && !isPaneWindow && <ProfileSetupDialog />}
      {/* A short message that outlives a page change (utils/flashNotice.ts) */}
      <FlashNotice />
      {/* Sends check-ins that waited for a connection, from any page */}
      <CheckInQueueSender />
      {showChangelog && !isPaneWindow && <ChangelogNotification />}
      <Box component="main" sx={{ flexGrow: 1, bgcolor: 'background.default', display: 'flex', flexDirection: 'column', overflow: 'auto', minHeight: 0 }}>
        {/* A page that can't be downloaded keeps the top bar, and leaving it clears the message */}
        <ErrorBoundary resetKey={location.pathname} message="This page couldn't be opened. Check your connection, then reload.">
        {/* Shows while a page downloads */}
        <Suspense fallback={<Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}><CircularProgress aria-label="Loading" /></Box>}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/auth/verify" element={<VerifyMagicLink />} />
          <Route path="/auth/provider" element={<ProviderSignIn />} />
          <Route path="/auth/confirm-email" element={<ConfirmEmailChange />} />
          <Route path="/unsubscribe" element={<Unsubscribe />} />
          {/* Public: what the texts are, their terms and their privacy policy (Twilio and phone companies read these) */}
          <Route path="/texting" element={<TextingSignUp />} />
          <Route path="/texting/terms" element={<TextingTerms />} />
          <Route path="/texting/privacy" element={<TextingPrivacy />} />
          {/* Public: what the site costs to run, and a link to donate */}
          <Route path="/support" element={<Support />} />
          {/* A schedule's shared subscribe link. Public: opens the schedule home page. */}
          <Route path="/subscribe/:scheduleId" element={<SubscribeRedirect />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route
            path="/nets/create"
            element={
              <PrivateRoute>
                <CreateNet />
              </PrivateRoute>
            }
          />
          <Route
            path="/nets/:netId/edit"
            element={
              <PrivateRoute>
                <CreateNet />
              </PrivateRoute>
            }
          />
          <Route path="/nets/:netId/info" element={<NetInfoRedirect />} />
          <Route path="/nets/:netId/report" element={<NetReport />} />
          <Route path="/nets/:netId/ics309" element={<Ics309Page />} />
          <Route
            path="/nets/:netId/drill-plan"
            element={
              <PrivateRoute>
                <DrillPlanPage />
              </PrivateRoute>
            }
          />
          <Route
            path="/nets/:netId/ics214"
            element={
              <PrivateRoute>
                <Ics214Page />
              </PrivateRoute>
            }
          />
          <Route
            path="/nets/:netId/ics205"
            element={
              <PrivateRoute>
                <Ics205Page />
              </PrivateRoute>
            }
          />
          <Route path="/nets/:netId/pane/:paneType" element={<NetPaneWindow />} />
          <Route
            path="/nets/:netId"
            element={
              <ErrorBoundary message="Net View encountered a display error. Your session data is safe — reload to reconnect.">
                <NetView />
              </ErrorBoundary>
            }
          />
          <Route
            path="/admin/users"
            element={
              <PrivateRoute>
                <Admin />
              </PrivateRoute>
            }
          />
          <Route
            path="/profile"
            element={
              <PrivateRoute>
                <Profile />
              </PrivateRoute>
            }
          />
          <Route
            path="/traffic"
            element={
              <PrivateRoute>
                <Traffic />
              </PrivateRoute>
            }
          />
          <Route path="/scheduler" element={<Scheduler />} />
          <Route
            path="/scheduler/create"
            element={
              <PrivateRoute>
                <CreateSchedule />
              </PrivateRoute>
            }
          />
          {/* Schedule home page and its live-net link. Public, for a club's own website. */}
          <Route path="/scheduler/:scheduleId" element={<ScheduleHome />} />
          <Route path="/scheduler/:scheduleId/live" element={<ScheduleLiveRedirect />} />
          {/* ========== TEAMS ROUTES ========== */}
          <Route path="/teams" element={<TeamsList />} />
          <Route path="/teams/library" element={<LibraryReferences />} />
          <Route path="/teams/:teamId" element={<TeamWorkspace />}>
            <Route path="/teams/:teamId" element={<TeamHome />} />
            <Route path="/teams/:teamId/training" element={<PrivateRoute><TeamTraining /></PrivateRoute>} />
            <Route path="/teams/:teamId/activities" element={<PrivateRoute><TeamActivities /></PrivateRoute>} />
            <Route path="/teams/:teamId/activities/:activityId" element={<PrivateRoute><TeamActivities /></PrivateRoute>} />
            <Route path="/teams/:teamId/activities/planned/:plannedId" element={<PrivateRoute><TeamActivities /></PrivateRoute>} />
            <Route path="/teams/:teamId/manage" element={<TeamManage />} />
            <Route path="/teams/:teamId/setup" element={<TeamSetup />} />
            <Route path="/teams/:teamId/roster" element={<TeamRoster />} />
            <Route path="/teams/:teamId/hours" element={<TeamHours />} />
            <Route path="/teams/:teamId/report" element={<TeamMonthlyReport />} />
            <Route path="/teams/:teamId/cert-report" element={<TeamCertReport />} />
            <Route path="/teams/:teamId/roster/import" element={<TeamImports />} />
            <Route path="/teams/:teamId/roster/import/:batchId" element={<TeamImportBatch />} />
            <Route path="/teams/:teamId/members/:memberId" element={<MemberProfile />} />
            <Route path="/teams/:teamId/apply" element={<TeamApply />} />
            {/* Library: the shared references (public), a team's library, and one of its pages. */}
            <Route path="/teams/:teamId/library" element={<TeamLibrary />} />
            <Route path="/teams/:teamId/library/:itemId" element={<TeamLibraryPage />} />
            {/* A team's equipment register: teammates read it, editors change it. */}
            <Route path="/teams/:teamId/equipment" element={<TeamEquipment />} />
            <Route path="/teams/:teamId/equipment/owners" element={<TeamOwners />} />
            <Route path="/teams/:teamId/equipment/maintenance" element={<TeamMaintenance />} />
            <Route path="/teams/:teamId/equipment/antenna-systems/:systemId" element={<AntennaPage />} />
            <Route path="/teams/:teamId/equipment/:assetId" element={<TeamAssetPage />} />
            <Route path="/teams/:teamId/equipment/:assetId/ownership/:eventId/letter" element={<TeamDonationLetter />} />
            {/* The agencies a team works for and the people there: teammates read it, agency staff change it. */}
            <Route path="/teams/:teamId/agencies" element={<TeamAgencies />} />
            {/* A team's radio plans: teammates read the adopted ones, team administrators and library editors change them. */}
            <Route path="/teams/:teamId/radio-plans" element={<TeamRadioPlans />} />
            <Route path="/teams/:teamId/post-offices" element={<TeamPostOffices />} />
            <Route path="/teams/:teamId/radio-plans/new" element={<TeamRadioPlanEdit />} />
            <Route path="/teams/:teamId/radio-plans/:planId" element={<TeamRadioPlan />} />
            <Route path="/teams/:teamId/radio-plans/:planId/edit" element={<TeamRadioPlanEdit />} />
            {/* Open actions: teammates read the list; staff who keep it add and change. */}
            <Route path="/teams/:teamId/open-actions" element={<TeamOpenActions />} />
            {/* A team's callouts: staff run them, and a member reads and answers the ones that name them. */}
            <Route path="/teams/:teamId/deployments" element={<TeamCallouts />} />
            <Route path="/teams/:teamId/deployments/new" element={<TeamCalloutEdit />} />
            <Route path="/teams/:teamId/deployments/:calloutId" element={<TeamCallout />} />
            <Route path="/teams/:teamId/deployments/:calloutId/edit" element={<TeamCalloutEdit />} />
            {/* The places a team supports: teammates read the supported ones by name, staff read all, administrators change them. */}
            <Route path="/teams/:teamId/counties" element={<TeamCounties />} />
            <Route path="/teams/:teamId/calendar" element={<SectionCalendar />} />
            <Route path="/teams/:teamId/meeting-attendance" element={<MeetingAttendance />} />
            <Route path="/teams/:teamId/net-check-ins" element={<SectionNets />} />
            <Route path="/teams/:teamId/incidents" element={<TeamIncidents />} />
            <Route path="/teams/:teamId/incidents/:incidentId" element={<TeamIncident />} />
            <Route path="/teams/:teamId/announcements" element={<TeamAnnouncements />} />
            <Route path="/teams/:teamId/incidents/:incidentId/after-action" element={<IncidentAfterAction />} />
            <Route path="/teams/:teamId/capabilities" element={<SectionCapabilities />} />
            <Route path="/teams/:teamId/exercises" element={<TeamExercises />} />
            <Route path="/teams/:teamId/section-report" element={<SectionReport />} />
            <Route path="/teams/:teamId/binder" element={<TeamBinder />} />
            <Route path="/teams/:teamId/coverage" element={<TeamCoverage />} />
            <Route path="/teams/:teamId/locations" element={<TeamLocations />} />
          </Route>
          <Route path="/teams/invite/:token" element={<TeamInvite />} />
          <Route path="/statistics" element={<Statistics />} />
          <Route path="/statistics/nets/:netId" element={<NetStatistics />} />
          <Route path="/statistics/schedules/:templateId" element={<ScheduleStatistics />} />
          <Route
            path="/scheduler/:scheduleId/edit"
            element={
              <PrivateRoute>
                <CreateSchedule />
              </PrivateRoute>
            }
          />
          <Route path="/" element={<Navigate to="/dashboard" />} />
        </Routes>
        </Suspense>
        </ErrorBoundary>
      </Box>
    </Box>
  );
};

// Resolves and applies the effective theme (mode + named color palette).
// Lives inside AuthProvider so it can read the current user's personal
// theme preference; falls back to the system default (fetched once from
// the public /settings/theme endpoint) for guests and users who haven't
// picked one.
/** The app's theme. High contrast goes last: it adds to the finished theme for Windows' forced colors. */
const buildTheme = (mode: PaletteMode, themeKey: string, customTheme: ThemeDefinition | null) =>
  enhanceHighContrast(createTheme(getDesignTokens(mode, themeKey, customTheme)));

const ThemedApp: React.FC = () => {
  const { user } = useAuth();
  // Captured once at construction time (before the persist-effect below ever
  // runs), so it reflects whether THIS BROWSER has ever set a preference -
  // unaffected by that same effect writing a value moments later. Used only
  // to gate the site's default light/dark (see isFirstEverVisit below).
  const isFirstEverVisitRef = useRef(localStorage.getItem('themeMode') === null);
  const [mode, setMode] = useState<PaletteMode>(() => {
    const savedMode = localStorage.getItem('themeMode');
    return (savedMode as PaletteMode) || 'light';
  });
  const [systemDefaultTheme, setSystemDefaultTheme] = useState<string>(
    () => localStorage.getItem('systemDefaultTheme') || DEFAULT_THEME_KEY
  );
  const [customTheme, setCustomTheme] = useState<ThemeDefinition | null>(null);
  const [customLogoUrl, setCustomLogoUrl] = useState<string | null>(null);
  const [previewThemeKey, setPreviewThemeKey] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    localStorage.setItem('themeMode', mode);
  }, [mode]);

  useEffect(() => {
    api.get('/settings/theme')
      .then((res) => {
        const data = res.data ?? {};
        if (data.default_theme) {
          setSystemDefaultTheme(data.default_theme);
          localStorage.setItem('systemDefaultTheme', data.default_theme);
        }
        // Site-wide light/dark default only applies to a browser that has
        // never toggled before - once toggled, localStorage always wins.
        if (isFirstEverVisitRef.current && (data.default_color_mode === 'light' || data.default_color_mode === 'dark')) {
          setMode(data.default_color_mode);
        }
        if (data.custom_theme) {
          setCustomTheme(data.custom_theme);
        }
        setCustomLogoUrl(data.custom_logo_url ?? null);
      })
      .catch(() => {
        // Non-critical: keep whatever was cached in localStorage / the hardcoded fallback.
      });
  }, []);

  const toggleColorMode = () => {
    setMode((prevMode: PaletteMode) => (prevMode === 'light' ? 'dark' : 'light'));
  };

  const themeKey = previewThemeKey !== undefined ? (previewThemeKey || systemDefaultTheme) : (user?.theme || systemDefaultTheme);

  const theme = useMemo(() => buildTheme(mode, themeKey, customTheme), [mode, themeKey, customTheme]);

  return (
    <ThemeContext.Provider value={{ mode, toggleColorMode, systemDefaultTheme, setSystemDefaultTheme, customTheme, setCustomTheme, customLogoUrl, setCustomLogoUrl, previewThemeKey, setPreviewThemeKey }}>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        <SnackbarProvider maxSnack={3} autoHideDuration={6000}>
          <LocationProvider>
            <PageTitles />
            <TeamsTextSize />
            <ErrorBoundary>
              <AppRoutes />
            </ErrorBoundary>
            {/* Two-factor prompt for Switch to admin (AuthContext requestAdminMode) */}
            <AdminModeDialog />
          </LocationProvider>
        </SnackbarProvider>
      </ThemeProvider>
    </ThemeContext.Provider>
  );
};

const App: React.FC = () => {
  // The sign-in tablet is outside the app: no account, no top bar, no routes
  // to leave by, and none of the requests those make.
  if (isTabletPath(window.location.pathname)) {
    return <Tablet makeTheme={buildTheme} />;
  }
  return (
    <Router>
      <AuthProvider>
        <PublicModeProvider>
          <ThemedApp />
        </PublicModeProvider>
      </AuthProvider>
    </Router>
  );
};

export default App;
