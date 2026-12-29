import { useEffect } from 'react';
import { matchPath, useLocation } from 'react-router-dom';

// ========== BROWSER TAB TITLES ==========
// Each page says what it is in the browser's tab, history and bookmarks (WCAG 2.2 SC 2.4.2, Page Titled).
// The table gives every route its words. A page about one thing adds that thing's name with usePageName:
// "Roster - Example County ARES - ECTLogger". pageTitle.test.ts fails when a route in App.tsx has no row.
//
// `named` pages are the thing itself, so its name replaces the words: "Example County ARES - ECTLogger".
interface PageTitle { path: string; title: string; named?: boolean }

export const PAGE_TITLES: readonly PageTitle[] = [
  { path: '/', title: 'Nets' },
  { path: '/dashboard', title: 'Nets' },
  { path: '/login', title: 'Sign in' },
  { path: '/auth/verify', title: 'Sign in' },
  { path: '/auth/provider', title: 'Sign in' },
  { path: '/auth/confirm-email', title: 'Confirm your email' },
  { path: '/unsubscribe', title: 'Unsubscribe' },
  { path: '/texting', title: 'Text messages' },
  { path: '/texting/terms', title: 'Text message terms' },
  { path: '/texting/privacy', title: 'Text message privacy' },
  { path: '/support', title: 'Support ECTLogger' },
  { path: '/subscribe/:scheduleId', title: 'Subscribe' },
  { path: '/nets/create', title: 'Create a net' },
  { path: '/nets/:netId', title: 'Net', named: true },
  { path: '/nets/:netId/edit', title: 'Edit net' },
  { path: '/nets/:netId/info', title: 'Net details' },
  { path: '/nets/:netId/report', title: 'Net report' },
  { path: '/nets/:netId/ics309', title: 'ICS-309' },
  { path: '/nets/:netId/drill-plan', title: 'Drill plan' },
  { path: '/nets/:netId/ics214', title: 'ICS-214' },
  { path: '/nets/:netId/ics205', title: 'ICS-205' },
  { path: '/admin/users', title: 'Admin' },
  { path: '/profile', title: 'Profile' },
  { path: '/traffic', title: 'Traffic' },
  { path: '/scheduler', title: 'Schedule' },
  { path: '/scheduler/create', title: 'Create a schedule' },
  { path: '/scheduler/:scheduleId', title: 'Schedule', named: true },
  { path: '/scheduler/:scheduleId/live', title: 'Schedule' },
  { path: '/scheduler/:scheduleId/edit', title: 'Edit schedule' },
  { path: '/statistics', title: 'Statistics' },
  { path: '/statistics/nets/:netId', title: 'Net statistics' },
  { path: '/statistics/schedules/:templateId', title: 'Schedule statistics' },
  { path: '/teams', title: 'Teams' },
  { path: '/teams/library', title: 'Shared library' },
  { path: '/teams/invite/:token', title: 'Team invite' },
  { path: '/teams/:teamId', title: 'Team', named: true },
  { path: '/teams/:teamId/training', title: 'Training', named: true },
  { path: '/teams/:teamId/activities', title: 'Activities' },
  { path: '/teams/:teamId/activities/:activityId', title: 'Activity', named: true },
  { path: '/teams/:teamId/activities/planned/:plannedId', title: 'Planned activity', named: true },
  { path: '/teams/:teamId/manage', title: 'Manage team' },
  { path: '/teams/:teamId/setup', title: 'Setup' },
  { path: '/teams/:teamId/roster', title: 'Roster' },
  { path: '/teams/:teamId/hours', title: 'Hours' },
  { path: '/teams/:teamId/report', title: 'Monthly report' },
  { path: '/teams/:teamId/cert-report', title: 'Annual CERT report' },
  { path: '/teams/:teamId/roster/import', title: 'Imports' },
  { path: '/teams/:teamId/roster/import/:batchId', title: 'Import' },
  { path: '/teams/:teamId/members/:memberId', title: 'Member' },
  { path: '/teams/:teamId/apply', title: 'Apply' },
  { path: '/teams/:teamId/library', title: 'Library' },
  { path: '/teams/:teamId/library/:itemId', title: 'Library page', named: true },
  { path: '/teams/:teamId/equipment', title: 'Equipment' },
  { path: '/teams/:teamId/equipment/owners', title: 'Equipment owners' },
  { path: '/teams/:teamId/equipment/maintenance', title: 'Maintenance' },
  { path: '/teams/:teamId/equipment/antenna-systems/:systemId', title: 'Antenna system' },
  { path: '/teams/:teamId/equipment/:assetId', title: 'Equipment item', named: true },
  { path: '/teams/:teamId/equipment/:assetId/ownership/:eventId/letter', title: 'Donation letter' },
  { path: '/teams/:teamId/agencies', title: 'Agencies' },
  { path: '/teams/:teamId/radio-plans', title: 'Radio plans' },
  { path: '/teams/:teamId/post-offices', title: 'Post offices' },
  { path: '/teams/:teamId/radio-plans/new', title: 'New radio plan' },
  { path: '/teams/:teamId/radio-plans/:planId', title: 'Radio plan', named: true },
  { path: '/teams/:teamId/radio-plans/:planId/edit', title: 'Edit radio plan' },
  { path: '/teams/:teamId/open-actions', title: 'Open actions' },
  { path: '/teams/:teamId/announcements', title: 'Announcements' },
  { path: '/teams/:teamId/deployments', title: 'Deployments' },
  { path: '/teams/:teamId/deployments/new', title: 'New deployment' },
  { path: '/teams/:teamId/deployments/:calloutId', title: 'Deployment', named: true },
  { path: '/teams/:teamId/deployments/:calloutId/edit', title: 'Change deployment' },
  { path: '/teams/:teamId/calendar', title: 'Section calendar' },
  { path: '/teams/:teamId/counties', title: 'Counties' },
  { path: '/teams/:teamId/meeting-attendance', title: 'Meeting attendance' },
  { path: '/teams/:teamId/net-check-ins', title: 'Net check-ins' },
  { path: '/teams/:teamId/incidents', title: 'Incidents' },
  { path: '/teams/:teamId/incidents/:incidentId', title: 'Incident', named: true },
  { path: '/teams/:teamId/incidents/:incidentId/after-action', title: 'After-action report' },
  { path: '/teams/:teamId/capabilities', title: 'Radio capabilities' },
  { path: '/teams/:teamId/exercises', title: 'Exercises' },
  { path: '/teams/:teamId/section-report', title: 'Section report' },
  { path: '/teams/:teamId/binder', title: 'Binder' },
  { path: '/teams/:teamId/coverage', title: 'Coverage' },
  { path: '/teams/:teamId/locations', title: 'Locations' },
];

const SITE = 'ECTLogger';
/** An address with words of its own beats one with a parameter in the same place: /teams/library is not a team. */
const wildcards = (path: string) => path.split(':').length;

export function pageTitle(pathname: string, name?: string): string {
  const page = PAGE_TITLES.filter(({ path }) => matchPath(path, pathname)).sort((a, b) => wildcards(a.path) - wildcards(b.path))[0];
  if (!page) return SITE;
  return [...(name ? (page.named ? [name] : [page.title, name]) : [page.title]), SITE].join(' - ');
}

// One page shows at a time, so its address and name are kept here and either may arrive first.
let shownPath = '';
let shownName: string | undefined;
// A popped-out net pane has no row: it writes its own title (pages/NetPaneWindow.tsx).
const write = () => { if (!shownPath.includes('/pane/')) document.title = pageTitle(shownPath, shownName); };

/** Mounted once, inside the router. */
export function PageTitles() {
  const { pathname } = useLocation();
  useEffect(() => { shownPath = pathname; write(); }, [pathname]);
  return null;
}

/** Puts the name of the net, team or item in the tab's title while the page is open. */
export function usePageName(name: string | null | undefined) {
  useEffect(() => {
    if (!name) return undefined;
    shownName = name;
    write();
    return () => { shownName = undefined; write(); };
  }, [name]);
}
