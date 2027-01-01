import axios from 'axios';
import { shouldPromptForAdminMode } from '../utils/adminModeClose';
import { signInPathFromHere } from '../utils/redirectPath';
import type { CoverageSitePayload } from '../utils/siteDrafts';
import type { ReportSectionEntry } from '../utils/reportSections';
import type { SkipDateInput } from '../utils/skipDates';
import type { HamExtension, PostOffice, TeamOwnStation } from './teamContacts';
import type { SectionMeetingLine } from './sectionMeetings';
import type { ExerciseCounty, ExerciseProgress } from './teamExercises';
import type { CapabilityShare } from './sectionCapabilities';
import type { LongStayAnswer, LongStaysData } from '../utils/longStays';

// Default includes /api suffix for backend routes
// For LAN development: http://localhost:8000/api
// For production: https://yourdomain.com/api
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

// Backend origin with the /api suffix stripped, for routes mounted outside it
// (e.g. RSS feeds at /feed/*, which need to be reachable by plain HTTP GET
// without a JWT, so they live alongside /api and /ws rather than under /api).
export const BACKEND_ORIGIN = API_BASE_URL.replace(/\/api\/?$/, '');

// Filename extension only (the backend goes by the multipart part's actual
// Content-Type, not this), kept accurate so a saved/inspected upload isn't
// mislabeled -- net/schedule logo blobs are now PNG/WebP when the source had
// one, not always JPEG (see NetLogoSection.tsx).
const logoExtension = (mimeType: string) =>
  mimeType === 'image/png' ? 'png' : mimeType === 'image/webp' ? 'webp' : 'jpg';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// ========== BACKGROUND REQUEST MARKER ==========
// Spread into an axios config to mark a call as one the app made on a timer,
// rather than one the operator asked for:
//   api.get('/traffic/inbox', BACKGROUND_REQUEST_CONFIG)
//
// The backend skips its `last_active` bookkeeping for these, so a logged-in
// tab left open on the dashboard stops looking like somebody at the keyboard
// (see backend/app/dependencies.py's BACKGROUND_REQUEST_HEADER). Use it for
// every polled/interval-driven request; never for one triggered by a click,
// a navigation, or a form submit.
export const BACKGROUND_REQUEST_CONFIG = {
  headers: { 'X-Background-Request': '1' },
} as const;

// Add token to requests
api.interceptors.request.use((config) => {
  // When it was sent, so a stale admin-mode report can be ignored (below).
  (config as any)._sentAt = Date.now();
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Matches app.dependencies.MFA_SETUP_REQUIRED_DETAIL verbatim -- keep these
// two in sync. Lets the interceptor tell "you're not an admin" apart from
// "you're an admin but haven't enrolled MFA yet" and route to enrollment
// instead of just showing a generic access-denied error.
export const MFA_SETUP_REQUIRED_DETAIL = 'Set up two-factor authentication to use admin features.';

// ========== ADMIN MODE ==========
// An admin acts as a regular user until they enter a two-factor code (backend
// app/admin_mode.py). Matches app.admin_mode.ADMIN_MODE_REQUIRED_DETAIL
// verbatim -- keep the two in sync.
export const ADMIN_MODE_REQUIRED_DETAIL = 'Switch to admin to do this.';

// Every response to an admin carries when admin mode closes, or "closed";
// AuthContext listens for this event to keep its countdown and auto-lock right.
export const ADMIN_MODE_EVENT = 'ectlogger:admin-mode';
export interface AdminModeReport {
  closesAt: string | null;
  // When the request was sent. A request sent before a switch or lock
  // reports the state from before it, and must not undo it.
  sentAt: number;
}

const reportAdminMode = (headers: any, config: any) => {
  const value = headers?.['x-admin-mode-closes-at'];
  if (value) {
    const detail: AdminModeReport = { closesAt: value === 'closed' ? null : value, sentAt: config?._sentAt ?? 0 };
    window.dispatchEvent(new CustomEvent(ADMIN_MODE_EVENT, { detail }));
  }
};

// Set by AuthContext: asks for the code and resolves true once admin mode is
// open, false if the admin cancels.
// Axios hands the interceptor its headers as AxiosHeaders (with get) or, from
// some callers, a plain object; read X-Background-Request from either.
const isBackgroundRequest = (headers: any): boolean => {
  const value = typeof headers?.get === 'function'
    ? headers.get('X-Background-Request')
    : headers?.['X-Background-Request'];
  return String(value) === '1';
};

let adminModePrompt: (() => Promise<boolean>) | null = null;
export const setAdminModePrompt = (prompt: (() => Promise<boolean>) | null) => {
  adminModePrompt = prompt;
};

// Handle responses: persist refreshed token and handle 401 logout
api.interceptors.response.use(
  (response) => {
    const newToken = response.headers['x-new-token'];
    if (newToken) {
      localStorage.setItem('token', newToken);
    }
    reportAdminMode(response.headers, response.config);
    return response;
  },
  async (error) => {
    reportAdminMode(error.response?.headers, error.config);
    // Admin mode closed (or was never opened) under an admin action: ask for
    // the code, then send the same request again. Once only, so a refusal
    // that a code can't fix doesn't loop.
    const adminModeRefused = error.response?.status === 403 &&
      error.response?.data?.detail === ADMIN_MODE_REQUIRED_DETAIL;
    // The refusal itself means admin mode is closed; the server can't add the
    // header to an error, so say so here.
    if (adminModeRefused) {
      reportAdminMode({ 'x-admin-mode-closes-at': 'closed' }, error.config);
    }
    if (
      adminModeRefused &&
      adminModePrompt &&
      error.config &&
      shouldPromptForAdminMode(
        isBackgroundRequest(error.config.headers),
        !!error.config._adminModeRetried,
      )
    ) {
      if (await adminModePrompt()) {
        return api.request({ ...error.config, _adminModeRetried: true });
      }
    }
    if (error.response?.status === 401) {
      // A 401 with no stored token just means a guest hit a login-required
      // resource while browsing a public net/report page -- that's expected
      // and the calling code already handles the rejected promise. Only a
      // 401 on a request that WAS sending a token means the session itself
      // died (expired/revoked), which is the case that should log the user
      // out and bounce to /login, which brings them back here after.
      const hadToken = !!localStorage.getItem('token');
      const isVerifyingMagicLink = window.location.pathname === '/auth/verify';
      if (hadToken && !isVerifyingMagicLink) {
        console.error('[API] 401 Unauthorized - redirecting to login');
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        window.location.href = signInPathFromHere();
      }
    } else if (
      error.response?.status === 403 &&
      error.response?.data?.detail === MFA_SETUP_REQUIRED_DETAIL &&
      window.location.pathname !== '/profile'
    ) {
      // An admin without MFA enrolled hit an admin-only route. Send them to
      // enroll instead of showing a generic "access denied".
      window.location.href = '/profile?tab=security&mfaRequired=1';
    }
    return Promise.reject(error);
  }
);

export default api;

// Auth API
export const authApi = {
  // redirect: in-app path the emailed link lands on after sign-in
  requestMagicLink: (email: string, redirect?: string | null) =>
    api.post('/auth/magic-link/request', { email: email.trim().toLowerCase(), redirect: redirect || undefined }),
  verifyMagicLink: (token: string, totp_code?: string) =>
    api.post('/auth/magic-link/verify', { token, totp_code }),
  // Emails a fresh link to the address an expired one was issued for.
  resendMagicLink: (token: string, redirect?: string | null) =>
    api.post('/auth/magic-link/resend', { token, redirect: redirect || undefined }),
  passwordLogin: (identifier: string, password: string, totp_code?: string) =>
    api.post('/auth/login', { identifier, password, totp_code }),
  setPassword: (new_password: string, current_password?: string) =>
    api.post('/auth/password/set', { new_password, current_password }),
  mfaSetupStart: () => api.post('/auth/mfa/setup/start'),
  mfaSetupConfirm: (totp_code: string) => api.post('/auth/mfa/setup/confirm', { totp_code }),
  mfaReplaceStart: (password: string) => api.post('/auth/mfa/replace/start', { password }),
  mfaReplaceConfirm: (totp_code: string) => api.post('/auth/mfa/replace/confirm', { totp_code }),
  mfaDisable: (password: string) => api.post('/auth/mfa/disable', { password }),
  // Admin mode (backend routers/auth.py ADMIN MODE). openAdminMode may return
  // a replacement token, for a session from before admin mode existed.
  openAdminMode: (totp_code: string) =>
    api.post<{ admin_mode_open: boolean; admin_mode_closes_at: string | null; access_token: string | null }>(
      '/auth/admin-mode', { totp_code }),
  lockAdminMode: () => api.delete('/auth/admin-mode'),
  // Self-service email change: the link goes to the new address, and the
  // change happens only when it is confirmed from that link.
  requestEmailChange: (new_email: string, totp_code?: string) =>
    api.post('/auth/email-change/request', { new_email: new_email.trim().toLowerCase(), totp_code: totp_code || undefined }),
  confirmEmailChange: (token: string) => api.post('/auth/email-change/confirm', { token }),
  // Backup sign-in addresses (backend routers/auth.py BACKUP EMAILS). A new
  // one is added only when confirmed from the link sent to it.
  getBackupEmails: () => api.get('/auth/backup-emails'),
  requestBackupEmail: (email: string, totp_code?: string) =>
    api.post('/auth/backup-emails/request', { email: email.trim().toLowerCase(), totp_code: totp_code || undefined }),
  confirmBackupEmail: (token: string) => api.post('/auth/backup-emails/confirm', { token }),
  removeBackupEmail: (email: string, totp_code?: string) =>
    api.post('/auth/backup-emails/remove', { email, totp_code: totp_code || undefined }),
  makeBackupEmailPrimary: (email: string, totp_code?: string) =>
    api.post('/auth/backup-emails/make-primary', { email, totp_code: totp_code || undefined }),
  getCurrentUser: () =>
    api.get('/users/me'),
};

export interface CalendarFeed {
  enabled: boolean;
  // Active schedules the feed covers; the feed is empty at 0.
  subscribed_schedules: number;
  url: string | null;
  webcal_url: string | null;
  created_at: string | null;
  last_fetched_at: string | null;
}

export const calendarFeedApi = {
  get: () => api.get<CalendarFeed>('/calendar-feed'),
  create: () => api.post<CalendarFeed>('/calendar-feed'),
  turnOff: () => api.delete('/calendar-feed'),
};

// ========== EMAIL BLOCKS ==========

export interface EmailBlockAccount {
  id: number;
  callsign: string | null;
  name: string | null;
}

export interface EmailBlockResponse {
  id: number;
  email: string;
  smtp_code: number;
  smtp_reply: string;
  blocked_at: string;
  skipped_count: number;
  last_skipped_at: string | null;
  account: EmailBlockAccount | null;
}

export interface EmailBlockList {
  blocks: EmailBlockResponse[];
  paused_at: string | null;
}

export interface EmailTestResult {
  delivered: boolean;
  message: string;
}

export const emailBlockApi = {
  list: () => api.get<EmailBlockList>('/email-blocks'),
  unblock: (id: number) => api.delete<void>(`/email-blocks/${id}`),
  mine: () => api.get<EmailBlockResponse | null>('/email-blocks/me'),
  sendTest: () => api.post<EmailTestResult>('/email-blocks/me/test'),
};

export type NetToolbar = 'grouped' | 'earlier';

export interface NetToolbarCounts {
  earlier: number;
  grouped: number;
  never_switched: number;
}

// User API
export const userApi = {
  // The schedules the signed-in person starred (routers/schedule_favorites.py).
  listFavoriteSchedules: () => api.get<number[]>('/users/me/favorite-schedules'),
  addFavoriteSchedules: (templateIds: number[]) =>
    api.post<number[]>('/users/me/favorite-schedules', { template_ids: templateIds }),
  starSchedule: (templateId: number) => api.put(`/users/me/favorite-schedules/${templateId}`),
  unstarSchedule: (templateId: number) => api.delete(`/users/me/favorite-schedules/${templateId}`),
  // Admin: schedule entries an account took over by callsign, and undoing one.
  listCallsignClaims: (userId: number) => api.get(`/users/${userId}/callsign-claims`),
  // An account's backup sign-in addresses (admin).
  listBackupEmails: (userId: number) => api.get(`/users/${userId}/backup-emails`),
  removeBackupEmail: (userId: number, backupId: number) => api.delete(`/users/${userId}/backup-emails/${backupId}`),
  // Pairs of accounts that are probably one operator (admin).
  listDuplicates: () => api.get('/users/duplicates'),
  // Merge account sourceId into targetId (admin). The preview changes nothing.
  mergePreview: (targetId: number, sourceId: number) =>
    api.get(`/users/${targetId}/merge-preview`, { params: { source_id: sourceId } }),
  // choices: profile field -> 'source' | 'target' (which account's value is kept)
  mergeAccount: (targetId: number, sourceId: number, mfaCode: string, choices: Record<string, 'source' | 'target'> = {}) =>
    api.post(`/users/${targetId}/merge`, { source_id: sourceId, mfa_code: mfaCode, choices }),
  revertCallsignClaim: (userId: number, claimId: number) =>
    api.post(`/users/${userId}/callsign-claims/${claimId}/revert`),
  getProfile: () => api.get('/users/me'),
  updateProfile: (data: any) => api.put('/users/me', data),
  saveNetToolbar: (net_toolbar: NetToolbar) =>
    api.put('/users/me', { net_toolbar }, BACKGROUND_REQUEST_CONFIG),
  getNetToolbarCounts: () => api.get<NetToolbarCounts>('/users/net-toolbar-counts', BACKGROUND_REQUEST_CONFIG),
  // lat/lon are sent rounded to ~1 km (see LocationContext) so the server can
  // name the town; only the grid is required.
  updateLocation: (location: string, lat?: number, lon?: number) =>
    api.put('/users/me/location', { location, lat, lon }),
  // Phase 5 of "Can hear" propagation logging (see docs/ROADMAP.md) - the
  // current user's personal coverage rollup for the Profile "Coverage" tab.
  getCanHearCoverage: () => api.get('/users/me/can-hear-coverage'),
  listUsers: () => api.get('/users'),
  // Minimal directory of active users (id/callsign/name) — available to any
  // authenticated user, used to populate staff/rotation pickers without
  // requiring admin access.
  listDirectory: () => api.get('/users/directory'),
  lookupByCallsign: (callsign: string) => api.get(`/users/lookup/${encodeURIComponent(callsign)}`),
  // Admin recovery actions for a user locked out of magic-link email or a lost authenticator.
  adminResetPassword: (userId: number) => api.post(`/users/${userId}/password/reset`),
  adminResetMfa: (userId: number) => api.post(`/users/${userId}/mfa/reset`),
  getPopup: (userId: number, netId?: number) =>
    api.get(`/users/${userId}/popup${netId ? `?net_id=${netId}` : ''}`),
  // Guest/accountless callsign popup -- for a check-in with no linked user_id.
  getPopupByCallsign: (callsign: string) =>
    api.get(`/users/callsign/${encodeURIComponent(callsign)}/popup`),
};

// Net API
export const netApi = {
  create: (data: any) => api.post('/nets/', data),
  list: (status?: string) => api.get('/nets/', { params: { status } }),
  // Archived Nets shows both terminal "not on the active dashboard" states side by side.
  // Built with URLSearchParams (not a plain object) so axios emits repeated
  // ?status=archived&status=cancelled keys, matching FastAPI's List[NetStatus]
  // query parsing -- axios's default array serialization uses status[]=... instead.
  listArchived: () => {
    const params = new URLSearchParams();
    params.append('include_archived', 'true');
    params.append('status', 'archived');
    params.append('status', 'cancelled');
    params.append('limit', '1000');
    return api.get('/nets/', { params });
  },
  // One schedule's nets in the given statuses, newest first (schedule home page).
  // URLSearchParams for the same repeated ?status= reason as listArchived above.
  listForSchedule: (templateId: number, statuses: string[], limit = 100) => {
    const params = new URLSearchParams();
    params.append('template_id', String(templateId));
    statuses.forEach((s) => params.append('status', s));
    params.append('limit', String(limit));
    return api.get('/nets/', { params });
  },
  get: (id: number, background = false) =>
    api.get(`/nets/${id}`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  update: (id: number, data: any) => api.put(`/nets/${id}`, data),
  // Who is watching without checking in; active NCS only (actions.see_watchers).
  getWatchers: (id: number, background = false) =>
    api.get(`/nets/${id}/watchers`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  start: (id: number) => api.post(`/nets/${id}/start`),
  openLobby: (id: number) => api.post(`/nets/${id}/open-lobby`),
  // holdLog closes without emailing the log; sendLog sends it later.
  // ncsCheckInId answers "Who ran this net?" when ncsNeeded says one must.
  // deleteDemo (demo nets only) closes without email and deletes the net: 204, no body.
  // longStays: answers about stations nobody checked out, and when the net
  // ended if that was earlier (hooks/useLongStays.ts). Left out when there are none.
  close: (
    id: number, holdLog = false, ncsCheckInId?: number | null, deleteDemo = false,
    longStays?: { answers: LongStayAnswer[]; endedAt: string | null },
  ) =>
    api.post(`/nets/${id}/close`, {
      hold_log: holdLog,
      ncs_check_in_id: ncsCheckInId ?? null,
      ...(deleteDemo ? { delete_demo: true } : {}),
      ...(longStays?.answers.length ? { long_stays: longStays.answers } : {}),
      ...(longStays?.endedAt ? { ended_at: longStays.endedAt } : {}),
    }),
  // Back on the air within 24 hours of closing (backend services/net_reopen.py).
  // undo: only while the closing log hasn't gone out, so nobody was told.
  reopen: (id: number, undo = false) => api.post(`/nets/${id}/reopen`, { undo }),
  // Long stays nobody ended (backend routers/long_stays.py). endedAt reads the
  // list as if the net had ended then; answering is for a closed net.
  getLongStays: (id: number, endedAt?: string | null, background = false) =>
    api.get<LongStaysData>(`/nets/${id}/long-stays`, {
      ...(background ? BACKGROUND_REQUEST_CONFIG : {}),
      params: endedAt ? { ended_at: endedAt } : undefined,
    }),
  answerLongStays: (id: number, answers: LongStayAnswer[], endedAt?: string | null) =>
    api.post<LongStaysData>(`/nets/${id}/long-stays`, { answers, ...(endedAt ? { ended_at: endedAt } : {}) }),
  sendLog: (id: number, ncsCheckInId?: number | null) =>
    api.post(`/nets/${id}/send-log`, { ncs_check_in_id: ncsCheckInId ?? null }),
  // A closed net's log again: to me, the subscribers, or the distribution list
  resendLog: (id: number, to: 'me' | 'subscribers' | 'list') =>
    api.post(`/nets/${id}/resend-log`, { to }),
  ncsNeeded: (id: number) => api.get<{ needed: boolean }>(`/nets/${id}/ncs-needed`),
  archive: (id: number) => api.post(`/nets/${id}/archive`),
  unarchive: (id: number) => api.post(`/nets/${id}/unarchive`),
  cancel: (id: number, reason?: string) => api.post(`/nets/${id}/cancel`, { reason: reason || null }),
  restore: (id: number) => api.post(`/nets/${id}/restore`),
  // status: what the person was shown when confirming. The server refuses
  // when the net has another by now, such as one reopened meanwhile.
  delete: (id: number, status?: string) =>
    api.delete(`/nets/${id}`, { params: { expected_status: status } }),
  setActiveFrequency: (netId: number, frequencyId: number) => 
    api.put(`/nets/${netId}/active-frequency/${frequencyId}`),
  clearActiveFrequency: (netId: number) => 
    api.delete(`/nets/${netId}/active-frequency`),
  claimNcs: (netId: number) => api.post(`/nets/${netId}/claim-ncs`),
  // Attach (or detach with template_id=null) an existing net to a schedule/template.
  // Used by NCS/admin when a net was started outside its schedule and needs to be
  // counted under the right schedule's stats.
  linkToTemplate: (netId: number, templateId: number | null) =>
    api.put(`/nets/${netId}/template`, { template_id: templateId }),
  getTopicResponses: (id: number) => api.get(`/nets/${id}/topic-responses`),
  getPollResults: (id: number) => api.get(`/nets/${id}/poll-results`),
  // Structured (non-CSV) ICS-309 log, for ICS309PrintView's form-accurate PDF.
  // Draws from the same _build_ics309_data() as the CSV download so the two
  // never diverge -- see routers/nets_export.py.
  getLogRevisions: (id: number) => api.get<LogRevision[]>(`/nets/${id}/revisions`),
  getIcs309Log: (id: number, revision?: number) => api.get(`/nets/${id}/export/ics309`, { params: { format: 'json', revision } }),
  uploadLogo: (id: number, file: Blob) => {
    const form = new FormData();
    form.append('file', file, `logo.${logoExtension(file.type)}`);
    return api.post(`/nets/${id}/logo`, form, { headers: { 'Content-Type': 'multipart/form-data' } });
  },
  deleteLogo: (id: number) => api.delete(`/nets/${id}/logo`),
  // The closing email as it would go out with these report sections (null =
  // the default sections), from the net's saved settings otherwise.
  closingEmailPreview: (id: number, reportSections: string[] | null) =>
    api.post<ClosingEmailPreview>(`/nets/${id}/closing-email-preview`, { report_sections: reportSections }),
};

// Closing email sections (services/report_sections.py). The catalogue drives
// the Reports tab on the net and schedule forms; see utils/reportSections.ts.
export interface ClosingEmailPreview {
  subject: string;
  html: string;
  format: 'plain' | 'ics309';
  // "example" when a schedule has no closed net yet to render
  source: 'net' | 'example';
}
export const reportSectionsApi = {
  list: () => api.get<ReportSectionEntry[]>('/report-sections'),
};

// Logo library (routers/net_logos.py): reuse a logo already on the site,
// and pass a replaced logo on to the other nets and schedules showing it.
export interface LogoLibraryEntry { logo_url: string; used_by: string[] }
export interface LogoUses {
  nets: { id: number; name: string; status: string; date: string | null }[];
  schedules: { id: number; name: string }[];
}
export const logoApi = {
  list: () => api.get<LogoLibraryEntry[]>('/logos'),
  uses: (logoUrl: string, exclude: { netId?: number; scheduleId?: number }) =>
    api.get<LogoUses>('/logos/uses', {
      params: { logo_url: logoUrl, exclude_net_id: exclude.netId, exclude_schedule_id: exclude.scheduleId },
    }),
  apply: (logoUrl: string, netIds: number[], scheduleIds: number[]) =>
    api.post('/logos/apply', { logo_url: logoUrl, net_ids: netIds, schedule_ids: scheduleIds }),
};

export interface LogRevision {
  number: number;
  time: string;
  who: string | null;
  action: string;
  summary: string;
}

// Check-in API
export const checkInApi = {
  // Through utils/checkInQueue.ts, which keeps it when there is no connection.
  create: (netId: number, data: any, { timeout, background = false }: { timeout?: number; background?: boolean } = {}) =>
    api.post(`/check-ins/nets/${netId}/check-ins`, data, { ...(background ? BACKGROUND_REQUEST_CONFIG : {}), timeout }),
  list: (netId: number, background = false, revision?: number) =>
    api.get(`/check-ins/nets/${netId}/check-ins`, { ...(background ? BACKGROUND_REQUEST_CONFIG : {}), params: { revision } }),
  update: (id: number, data: any) => 
    api.put(`/check-ins/check-ins/${id}`, data),
  delete: (id: number) => 
    api.delete(`/check-ins/check-ins/${id}`),
  toggleHand: (id: number) =>
    api.post(`/check-ins/check-ins/${id}/toggle-hand`),
  getExpectedCode: (id: number) =>
    api.get(`/check-ins/check-ins/${id}/expected-code`),
  verifyIdentity: (id: number, verified: boolean) =>
    api.post(`/check-ins/check-ins/${id}/verify-identity`, { verified }),
};

// Channels marked offline at a station's place (routers/channel_marks.py)
export const channelMarkApi = {
  list: (netId: number, background = false) =>
    api.get(`/check-ins/nets/${netId}/channel-marks`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  offline: (checkInId: number, frequencyId: number) =>
    api.post(`/check-ins/check-ins/${checkInId}/channels/${frequencyId}/offline`),
  online: (checkInId: number, frequencyId: number) =>
    api.post(`/check-ins/check-ins/${checkInId}/channels/${frequencyId}/online`),
};

// "Can hear" propagation logging API
export const canHearApi = {
  list: (netId: number, background = false) =>
    api.get(`/nets/${netId}/can-hear-reports`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  save: (netId: number, payload: { reporter_check_in_id: number; heard_check_in_ids: number[]; frequency_id?: number | null; operating_position?: string | null; coverage_site_id?: number | null; radio_placement?: string | null; radio_model?: string | null; power?: string | null }) =>
    api.put(`/nets/${netId}/can-hear-reports`, payload),
  updateFrequency: (netId: number, reportId: number, frequencyId: number | null) =>
    api.patch(`/nets/${netId}/can-hear-reports/${reportId}`, { frequency_id: frequencyId }),
};

// Coverage sites, contacts outside the net, and the by-site rollup
// (backend routers/coverage_sites.py). Reads are open to guests.
export const coverageSiteApi = {
  listSites: (netId: number, background = false) =>
    api.get(`/nets/${netId}/coverage-sites`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  saveSites: (netId: number, sites: CoverageSitePayload[]) =>
    api.put(`/nets/${netId}/coverage-sites`, sites),
  // An EMA's spreadsheet read into rows of text, for the import dialog to
  // map. Nothing is saved.
  readSiteFile: (netId: number, file: File, sheet?: string) => {
    const form = new FormData();
    form.append('file', file);
    if (sheet) form.append('sheet', sheet);
    return api.post<{ sheets: string[]; sheet: string | null; rows: string[][]; truncated: boolean }>(
      `/nets/${netId}/coverage-sites/read-file`, form, { headers: { 'Content-Type': 'multipart/form-data' } },
    );
  },
  listContacts: (netId: number, background = false) =>
    api.get(`/nets/${netId}/coverage-contacts`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  saveContacts: (netId: number, reporterCheckInId: number, contacts: { frequency_id: number | null; callsign: string | null; station: string | null; county: string | null; state: string | null; two_way: boolean }[]) =>
    api.put(`/nets/${netId}/coverage-contacts`, { reporter_check_in_id: reporterCheckInId, contacts }),
  listAccess: (netId: number, background = false) =>
    api.get(`/nets/${netId}/coverage-access`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  saveAccess: (netId: number, reporterCheckInId: number, results: { target_site_id: number; reached: boolean; note: string | null }[]) =>
    api.put(`/nets/${netId}/coverage-access`, { reporter_check_in_id: reporterCheckInId, results }),
  summary: (netId: number, background = false) =>
    api.get(`/nets/${netId}/site-coverage`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
};

// Drill plan for one net (routers/drill_plans.py). get 404s when the net
// has none; `background` marks the page's refresh poll.
// Off-net log: a station's activity away from the net, for its ICS-309
// (backend routers/off_net_log.py). A station's own entry waits for review.
export interface OffNetLogEntryPayload {
  occurred_at: string;
  from_station?: string | null;
  to_station: string;
  channel?: string | null;
  message: string;
  message_id?: string | null;
}

export interface OffNetLogEntry extends OffNetLogEntryPayload {
  id: number;
  net_id: number;
  from_station: string;
  status: 'pending' | 'accepted' | 'rejected';
  entered_by_user_id: number | null;
  entered_by_callsign: string | null;
  reviewed_by_callsign: string | null;
  reviewed_at: string | null;
  can_edit: boolean;
  can_review: boolean;
}

export interface OffNetLogList {
  entries: OffNetLogEntry[];
  can_add: boolean;
  adds_accepted: boolean;
  can_review: boolean;
  own_callsign: string | null;
  pending_count: number;
}

export const offNetLogApi = {
  list: (netId: number) => api.get<OffNetLogList>(`/nets/${netId}/off-net-log`),
  add: (netId: number, data: OffNetLogEntryPayload) => api.post<OffNetLogEntry>(`/nets/${netId}/off-net-log`, data),
  update: (netId: number, entryId: number, data: OffNetLogEntryPayload) =>
    api.put<OffNetLogEntry>(`/nets/${netId}/off-net-log/${entryId}`, data),
  review: (netId: number, entryId: number, status: 'accepted' | 'rejected') =>
    api.post<OffNetLogEntry>(`/nets/${netId}/off-net-log/${entryId}/review`, { status }),
  acceptPending: (netId: number) => api.post<{ accepted: number }>(`/nets/${netId}/off-net-log/accept-pending`),
  remove: (netId: number, entryId: number) => api.delete(`/nets/${netId}/off-net-log/${entryId}`),
};

// Training sessions listed in Help > Training (backend routers/training.py).
// Reads are open to guests, who get no online_url (has_online_link says one
// exists); writes are admin only. Times are UTC, sometimes without the 'Z'.
export interface TrainingSessionPayload {
  title: string;
  starts_at: string;
  ends_at: string | null;
  location: string | null;
  online_url: string | null;
  details: string | null;
}

export interface TrainingSession extends TrainingSessionPayload {
  id: number;
  has_online_link: boolean;
  /** The signed-in viewer closed this session's banner (always false for a guest). */
  banner_dismissed: boolean;
}

export const trainingApi = {
  list: () => api.get<TrainingSession[]>('/training/sessions'),
  // The banner's own reads: a background poll, so an open tab doesn't count as activity
  listForBanner: () => api.get<TrainingSession[]>('/training/sessions', BACKGROUND_REQUEST_CONFIG),
  dismissBanner: (id: number) => api.post(`/training/sessions/${id}/dismiss-banner`),
  create: (data: TrainingSessionPayload) => api.post<TrainingSession>('/training/sessions', data),
  update: (id: number, data: TrainingSessionPayload) => api.put<TrainingSession>(`/training/sessions/${id}`, data),
  remove: (id: number) => api.delete(`/training/sessions/${id}`),
};

// Stations net control removed from a net and blocked from checking back in
// (backend routers/net_blocks.py).
export interface NetBlock {
  id: number;
  net_id: number;
  callsign: string;
  user_id: number | null;
  blocked_by_callsign: string | null;
  created_at: string | null;
}

export const netBlockApi = {
  list: (netId: number) => api.get<NetBlock[]>(`/nets/${netId}/blocks`),
  block: (netId: number, checkInId: number) => api.post<NetBlock>(`/nets/${netId}/blocks`, { check_in_id: checkInId }),
  unblock: (netId: number, blockId: number) => api.delete(`/nets/${netId}/blocks/${blockId}`),
};

export const drillPlanApi = {
  get: (netId: number, background = false) =>
    api.get(`/nets/${netId}/drill-plan`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  save: (netId: number, plan: any) => api.put(`/nets/${netId}/drill-plan`, plan),
  remove: (netId: number) => api.delete(`/nets/${netId}/drill-plan`),
  send: (netId: number, eventId: number, data: { handled_by?: string | null }) =>
    api.post(`/nets/${netId}/drill-plan/events/${eventId}/send`, data),
};

// ICS-214 Activity Log of a closed net (routers/ics214.py), net control only
export const ics214Api = {
  get: (netId: number) => api.get(`/nets/${netId}/ics214`),
  save: (netId: number, data: { header: any; line_edits: Record<string, any>; resource_edits: Record<string, any> }) =>
    api.put(`/nets/${netId}/ics214`, data),
  addEntry: (netId: number, data: { occurred_at: string; text: string }) => api.post(`/nets/${netId}/ics214/entries`, data),
  updateEntry: (netId: number, entryId: number, data: { occurred_at: string; text: string }) =>
    api.put(`/nets/${netId}/ics214/entries/${entryId}`, data),
  deleteEntry: (netId: number, entryId: number) => api.delete(`/nets/${netId}/ics214/entries/${entryId}`),
};

// Whether a schedule or a team may be created right now. code is
// 'schedule_requirements_not_met' when early access would lift the refusal
// (services/creation_limits.py), null for the daily limit.
export interface CreationEligibility {
  eligible: boolean;
  message: string;
  code: string | null;
}

// Template API
export const templateApi = {
  create: (data: any) => api.post('/templates/', data),
  // Whether the signed-in user may create a schedule: { eligible, message, code }
  scheduleEligibility: () => api.get<CreationEligibility>('/templates/eligibility'),
  // Emails the admins asking for early access to creating schedules and teams
  // (templates_core.py::request_early_access). 400 if not needed, 429 after 3/day.
  requestEarlyAccess: (note?: string, creating: 'schedules' | 'teams' = 'schedules') =>
    api.post('/templates/early-access-request', { note, creating }),
  list: (params?: { my_templates?: boolean; include_inactive?: boolean }) => 
    api.get('/templates/', { params }),
  get: (id: number) => api.get(`/templates/${id}`),
  // Schedule page month calendar: real nets plus projected future slots
  // starting in [start, end). Window is capped at 62 days server-side.
  calendar: (start: Date, end: Date) =>
    api.get('/templates/calendar', { params: { start: start.toISOString(), end: end.toISOString() } }),
  listSubscriptions: (id: number) => api.get(`/templates/${id}/subscriptions`),
  update: (id: number, data: any) => api.put(`/templates/${id}`, data),
  delete: (id: number) => api.delete(`/templates/${id}`),
  subscribe: (id: number) => api.post(`/templates/${id}/subscribe`),
  unsubscribe: (id: number) => api.delete(`/templates/${id}/subscribe`),
  createNetFromTemplate: (id: number, data?: { scheduled_start_time?: string | null }) =>
    api.post(`/templates/${id}/create-net`, data || {}),
  mergePreview: (data: { target_template_id: number; source_template_ids: number[] }) =>
    api.post('/templates/merge/preview', data),
  merge: (data: { target_template_id: number; source_template_ids: number[] }) =>
    api.post('/templates/merge', data),
  // List nets the current user can attach to a given schedule/template.
  // Returns nets owned by the caller (or all nets if admin) that aren't already
  // attached to this template.
  linkableNets: (templateId: number) =>
    api.get(`/templates/${templateId}/linkable-nets`),
  uploadLogo: (id: number, file: Blob) => {
    const form = new FormData();
    form.append('file', file, `logo.${logoExtension(file.type)}`);
    return api.post(`/templates/${id}/logo`, form, { headers: { 'Content-Type': 'multipart/form-data' } });
  },
  deleteLogo: (id: number) => api.delete(`/templates/${id}/logo`),
  // Renders the schedule's most recent closed net, or example data if none.
  closingEmailPreview: (id: number, reportSections: string[] | null) =>
    api.post<ClosingEmailPreview>(`/templates/${id}/closing-email-preview`, { report_sections: reportSections }),
};


// Frequency API
// The net or schedule form a frequency is changed from. Its own use of a
// frequency doesn't count against the person who added it
// (routers/frequencies.py::change_refusal).
export interface FrequencyFormContext {
  net_id?: number;
  template_id?: number;
}

export const frequencyApi = {
  create: (data: any) => api.post('/frequencies', data),
  list: (context?: FrequencyFormContext) => api.get('/frequencies', { params: context }),
  listWithUsage: () => api.get('/frequencies/admin/with-usage'),
  update: (id: number, data: any, context?: FrequencyFormContext) =>
    api.put(`/frequencies/${id}`, data, { params: context }),
  delete: (id: number, context?: FrequencyFormContext) =>
    api.delete(`/frequencies/${id}`, { params: context }),
  // Ask the admins for a change the server refused (edit_refused / delete_refused)
  requestChange: (id: number, data: { action: 'edit' | 'delete'; proposed?: any; note?: string } & FrequencyFormContext) =>
    api.post(`/frequencies/${id}/change-request`, data),
  // Admin: fold entry drop_id into keep_id (MergeFrequencyDialog). choices:
  // field -> 'keep' | 'drop' (which entry's value the kept entry ends up with)
  mergePreview: (keepId: number, dropId: number) =>
    api.post('/frequencies/admin/merge/preview', { keep_id: keepId, drop_id: dropId }),
  merge: (data: { keep_id: number; drop_id: number; choices: Record<string, 'keep' | 'drop'> }) =>
    api.post('/frequencies/admin/merge', data),
};

// Skip dates on a recurring schedule (routers/templates_skip_dates.py).
// Every call returns the schedule's whole list: { template_id,
// rotation_skip_mode, can_edit, skip_dates: [...] }.
export const skipDatesApi = {
  list: (templateId: number) => api.get(`/templates/${templateId}/skip-dates`),
  add: (templateId: number, data: SkipDateInput) => api.post(`/templates/${templateId}/skip-dates`, data),
  update: (templateId: number, skipId: number, data: SkipDateInput) =>
    api.put(`/templates/${templateId}/skip-dates/${skipId}`, data),
  remove: (templateId: number, skipId: number) => api.delete(`/templates/${templateId}/skip-dates/${skipId}`),
  copyFrom: (templateId: number, fromTemplateId: number) =>
    api.post(`/templates/${templateId}/skip-dates/copy`, { from_template_id: fromTemplateId }),
};

// NCS Rotation API
export const ncsRotationApi = {
  // Rotation members
  listMembers: (templateId: number) => 
    api.get(`/templates/${templateId}/ncs-rotation/members`),
  // An account (user_id) or a callsign with no account yet; see utils/staffPeople.ts.
  addMember: (templateId: number, data: { user_id?: number; callsign?: string; invite_email?: string }) =>
    api.post(`/templates/${templateId}/ncs-rotation/members`, data),
  removeMember: (templateId: number, memberId: number) => 
    api.delete(`/templates/${templateId}/ncs-rotation/members/${memberId}`),
  clearAllMembers: (templateId: number) =>
    api.delete(`/templates/${templateId}/ncs-rotation/members`),
  reorderMembers: (templateId: number, memberIds: number[]) => 
    api.put(`/templates/${templateId}/ncs-rotation/members/reorder`, { member_ids: memberIds }),
  // callsign corrects a callsign-only member's typo; link gives it to the account that now has it.
  updateMember: (templateId: number, memberId: number, data: { is_active?: boolean; callsign?: string; link?: boolean }) =>
    api.patch(`/templates/${templateId}/ncs-rotation/members/${memberId}`, data),
  // The local date (YYYY-MM-DD) the current order begins; null = the next net.
  setStartDate: (templateId: number, startDate: string | null) =>
    api.put(`/templates/${templateId}/ncs-rotation/start-date`, { start_date: startDate }),
  
  // Schedule
  getSchedule: (templateId: number, weeks?: number) => 
    api.get(`/templates/${templateId}/ncs-rotation/schedule`, { params: { weeks } }),
  getNextNCS: (templateId: number) => 
    api.get(`/templates/${templateId}/ncs-rotation/next`),
  
  // Overrides
  listOverrides: (templateId: number) => 
    api.get(`/templates/${templateId}/ncs-rotation/overrides`),
  // Neither replacement field = cancel the net.
  createOverride: (templateId: number, data: { scheduled_date: string; replacement_user_id?: number | null; replacement_callsign?: string | null; reason?: string; shifts_rotation?: boolean; trade_date?: string | null }) =>
    api.post(`/templates/${templateId}/ncs-rotation/overrides`, data),
  deleteOverride: (templateId: number, overrideId: number) => 
    api.delete(`/templates/${templateId}/ncs-rotation/overrides/${overrideId}`),
};

// Template Staff API (who can run nets, separate from rotation schedule)
export const templateStaffApi = {
  list: (templateId: number) =>
    api.get(`/templates/${templateId}/ncs-rotation/staff`),
  add: (templateId: number, data: { user_id?: number; callsign?: string; invite_email?: string }) =>
    api.post(`/templates/${templateId}/ncs-rotation/staff`, data),
  // Callsign-only entries: fix a typo, link to the account that now has the
  // callsign, or (re)send a sign-up invite.
  updatePlaceholder: (templateId: number, staffId: number, data: { callsign?: string; link?: boolean; invite_email?: string }) =>
    api.patch(`/templates/${templateId}/ncs-rotation/staff/${staffId}`, data),
  remove: (templateId: number, staffId: number) =>
    api.delete(`/templates/${templateId}/ncs-rotation/staff/${staffId}`),
  updateActive: (templateId: number, staffId: number, isActive: boolean) =>
    api.patch(`/templates/${templateId}/ncs-rotation/staff/${staffId}`, { is_active: isActive }),
  updateCoManager: (templateId: number, staffId: number, isCoManager: boolean) =>
    api.patch(`/templates/${templateId}/ncs-rotation/staff/${staffId}`, { is_co_manager: isCoManager }),
};

// Statistics API
export const statisticsApi = {
  getGlobal: (days: number = 30) => api.get('/statistics/global', { params: { days } }),
  getNetStats: (netId: number) => api.get(`/statistics/nets/${netId}`),
  getNetOperators: (netId: number) => api.get(`/statistics/nets/${netId}/operators`),
  getNetDaily: (netId: number) => api.get(`/statistics/nets/${netId}/daily`),
  getTemplateStats: (templateId: number, days?: number) =>
    api.get(`/statistics/templates/${templateId}`, { params: days !== undefined ? { days } : undefined }),
  getUserStats: () => api.get('/statistics/users/me'),
  getUserStatsById: (userId: number) => api.get(`/statistics/users/${userId}`),
  getCheckinMap: (days: number = 0) => api.get('/statistics/checkin-map', { params: { days } }),
};

// Credit-only roles for stations with no account (backend
// routers/nets_roles.py). Kept apart from netRoleApi.list on purpose: that
// list is matched to check-ins by user_id, and a guest row's null would match
// one of these. Match these by callsign (utils/stationRole.ts).
export const callsignRoleApi = {
  list: (netId: number, background = false) =>
    api.get(`/nets/${netId}/callsign-roles`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  assign: (netId: number, callsign: string, role: string) =>
    api.post(`/nets/${netId}/callsign-roles`, { callsign, role }),
  remove: (netId: number, roleId: number) => api.delete(`/nets/${netId}/callsign-roles/${roleId}`),
};

// Net Role API (for NCS frequency claiming)
export const netRoleApi = {
  list: (netId: number, background = false) =>
    api.get(`/nets/${netId}/roles`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  toggleSelf: (netId: number) => api.put(`/nets/${netId}/roles/toggle-self`),
  claimFrequency: (netId: number, roleId: number, frequencyId: number) =>
    api.put(`/nets/${netId}/roles/${roleId}/frequency/${frequencyId}`),
  clearFrequency: (netId: number, roleId: number) =>
    api.delete(`/nets/${netId}/roles/${roleId}/frequency`),
};

// Feedback API
export const feedbackApi = {
  submit: (data: {
    type: 'bug' | 'feature';
    subject: string;
    body: string;
    diagnostics?: string;
    screenshot_data?: string;
    screenshot_filename?: string;
    screenshot_mime?: string;
  }) => api.post('/feedback', data),
};

// Traffic API (Assisted Traffic Handling & Forms — radiograms, ICS-213, etc.)
// See docs/concepts/TRAFFIC-HANDLING-DESIGN.md sections 3.1-3.4 for the form
// CRUD/export/import surface and section 3.3 for the chain-of-custody log /
// inbox surface. Reminder endpoints are a later phase.
export const trafficApi = {
  // includeDisabled is admin-only (silently ignored server-side otherwise) --
  // used by AdminTrafficTab.tsx so a previously-disabled definition can be
  // found again and re-enabled.
  listDefinitions: (includeDisabled?: boolean) =>
    api.get('/traffic/definitions', { params: includeDisabled ? { include_disabled: true } : undefined }),
  getDefinition: (formType: string) => api.get(`/traffic/definitions/${formType}`),
  updateDefinition: (id: number, data: any) => api.put(`/traffic/definitions/${id}`, data),
  listArlMessages: () => api.get('/traffic/arl-messages'),

  create: (data: any) => api.post('/traffic/forms', data),
  list: (params?: any) => api.get('/traffic/forms', { params }),
  listForNet: (netId: number, params?: any, background = false) =>
    api.get(`/traffic/nets/${netId}/forms`, { params, ...(background ? BACKGROUND_REQUEST_CONFIG : {}) }),
  summary: (netId: number, background = false) =>
    api.get(`/traffic/nets/${netId}/summary`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  get: (id: number, background = false) =>
    api.get(`/traffic/forms/${id}`, background ? BACKGROUND_REQUEST_CONFIG : undefined),
  update: (id: number, data: any) => api.patch(`/traffic/forms/${id}`, data),
  delete: (id: number) => api.delete(`/traffic/forms/${id}`),
  // Set/clear the drill or demo label. Allowed regardless of append-only
  // state (unlike `update` above), so it also works on already-logged
  // traffic -- see routers/traffic_forms.py::set_test_category.
  setTestCategory: (id: number, testCategory: 'drill' | 'demo' | null) =>
    api.patch(`/traffic/forms/${id}/test-category`, { test_category: testCategory }),
  // responseType 'blob' since this returns a plaintext file download. The
  // printable PDF is rendered client-side now (RadiogramPrintView.tsx /
  // ICS213PrintView.tsx + utils/pdfExport.ts), not a server format option.
  exportForm: (id: number, format: 'text' = 'text') =>
    api.get(`/traffic/forms/${id}/export`, { params: { format }, responseType: 'blob' }),
  // Stateless parse-only preview (TRAFFIC-HANDLING-DESIGN.md D5) -- never
  // creates a Form. The review screen hands the result to FormRenderer/
  // RadiogramAssist pre-filled; only the ordinary `create` above commits.
  importPreview: (text: string) => api.post('/traffic/import/preview', { text }),

  // Define a new, reusable RRI strip type from a pasted example
  // (routers/traffic_strip_templates.py). tokenizeStripTemplate is stateless
  // (D5 shape, like importPreview above); createStripTemplate atomically
  // defines the type and -- unless file_first_form is false -- files the first
  // Form from the labeled values. Net settings defines the type up front and
  // passes false; the Import tab is defining from a real received strip and
  // leaves it true. Response is { definition, form } with form null in the
  // define-only case.
  tokenizeStripTemplate: (text: string) => api.post('/traffic/strip-templates/tokenize', { text }),
  createStripTemplate: (data: {
    form_type: string;
    title: string;
    net_id?: number;
    file_first_form?: boolean;
    fields: { label: string; starts_new_section: boolean; value: string }[];
  }) => api.post('/traffic/strip-templates', data),

  // Chain-of-custody log (routers/traffic_log.py)
  appendLogEntry: (formId: number, data: any) => api.post(`/traffic/forms/${formId}/log`, data),
  listLogEntries: (formId: number) => api.get(`/traffic/forms/${formId}/log`),
  deleteLogEntry: (formId: number, entryId: number) =>
    api.delete(`/traffic/forms/${formId}/log/${entryId}`),
  // `background` marks the navbar badge's 60s poll, so it doesn't count as
  // operator activity. The initial load and any manual refresh leave it off.
  getInbox: (background = false) =>
    api.get('/traffic/inbox', background ? BACKGROUND_REQUEST_CONFIG : undefined),
};

// Contact API (station contacts from check-in history)
export const contactApi = {
  list: (search?: string) => api.get('/contacts', { params: search ? { search } : undefined }),
  get: (id: number) => api.get(`/contacts/${id}`),
  create: (data: any) => api.post('/contacts', data),
  update: (id: number, data: any) => api.put(`/contacts/${id}`, data),
  delete: (id: number) => api.delete(`/contacts/${id}`),
  invite: (id: number) => api.post(`/contacts/${id}/invite`),
};

// Backups (Admin > Backups). Types live in components/admin/backups/types.ts.
// `background` marks the tab's own refresh while a backup runs, so an idle
// admin tab does not count as activity (see BACKGROUND_REQUEST_CONFIG).
export const backupApi = {
  overview: (background = false) =>
    api.get('/backups', background ? BACKGROUND_REQUEST_CONFIG : undefined),
  runs: (background = false) =>
    api.get('/backups/runs', background ? BACKGROUND_REQUEST_CONFIG : undefined),
  updateSettings: (data: any) => api.put('/backups/settings', data),
  setKey: (data: { passphrase: string; current_passphrase?: string; replace?: boolean }) =>
    api.post('/backups/key', data),
  downloadKeyFile: () => api.get('/backups/key/file', { responseType: 'blob' }),
  runNow: () => api.post('/backups/run'),
  verify: (runId: number, passphrase: string) =>
    api.post(`/backups/runs/${runId}/verify`, { passphrase }),
  download: (runId: number, mfaCode: string) =>
    api.post(`/backups/runs/${runId}/download`, { mfa_code: mfaCode }, { responseType: 'blob' }),
  targets: () => api.get('/backups/targets'),
  createTarget: (data: any) => api.post('/backups/targets', data),
  updateTarget: (id: number, data: any) => api.put(`/backups/targets/${id}`, data),
  deleteTarget: (id: number) => api.delete(`/backups/targets/${id}`),
  testTarget: (id: number) => api.post(`/backups/targets/${id}/test`),
  trustHostKey: (id: number, hostKey: string) =>
    api.post(`/backups/targets/${id}/trust-host-key`, { host_key: hostKey }),
  regenerateTargetKey: (id: number) => api.post(`/backups/targets/${id}/regenerate-key`),
};

// ========== SIGN-IN PROVIDERS (Google, Microsoft, other OpenID Connect) ==========
// backend routers/sign_in_providers.py; screens and wording in
// utils/signInProviders.ts.

/** The address that starts a provider sign-in. A full page load, not an
 *  API call: the browser goes to the provider and comes back. */
export const providerStartUrl = (slug: string) =>
  `${API_BASE_URL}/auth/providers/${encodeURIComponent(slug)}/start`;

export interface SignInProviderPublic {
  slug: string;
  label: string;
  kind: 'google' | 'microsoft' | 'oidc';
}

export interface LinkedSignIn {
  id: number;
  provider_slug: string;
  provider_label: string;
  kind: SignInProviderPublic['kind'];
  email_at_link: string | null;
  linked_at: string | null;
  last_used_at: string | null;
}

export interface SignInProviderAdmin {
  id: number;
  slug: string;
  kind: SignInProviderPublic['kind'];
  label: string;
  enabled: boolean;
  client_id: string;
  has_client_secret: boolean;
  client_secret_readable: boolean;
  issuer_url: string | null;
  microsoft_tenant: string | null;
  allowed_domains: string[];
  allow_signup: boolean;
  redirect_uri: string;
  linked_accounts: number;
}

export interface SignInProviderPayload {
  kind?: SignInProviderPublic['kind'];
  slug?: string | null;
  label?: string;
  enabled?: boolean;
  client_id?: string;
  /** Leave out to keep the saved secret. */
  client_secret?: string;
  issuer_url?: string | null;
  microsoft_tenant?: string | null;
  allowed_domains?: string[];
  allow_signup?: boolean;
}

export const signInProvidersApi = {
  list: () => api.get<SignInProviderPublic[]>('/auth/providers'),
  exchange: (code: string) => api.post('/auth/providers/exchange', { code }),
  linkStart: (slug: string) => api.post<{ url: string }>(`/auth/providers/${encodeURIComponent(slug)}/link`),
  linked: () => api.get<LinkedSignIn[]>('/auth/providers/linked'),
  unlink: (id: number) => api.delete(`/auth/providers/linked/${id}`),

  adminList: () => api.get<SignInProviderAdmin[]>('/admin/sign-in-providers'),
  adminRedirectUri: (slug: string) =>
    api.get<{ redirect_uri: string }>(`/admin/sign-in-providers/redirect-uri/${encodeURIComponent(slug)}`),
  adminCreate: (payload: SignInProviderPayload) => api.post<SignInProviderAdmin>('/admin/sign-in-providers', payload),
  adminUpdate: (id: number, payload: SignInProviderPayload) =>
    api.put<SignInProviderAdmin>(`/admin/sign-in-providers/${id}`, payload),
  adminDelete: (id: number) => api.delete(`/admin/sign-in-providers/${id}`),
  adminTest: (id: number) =>
    api.post<{ ok: boolean; problems: string[]; issuer: string | null }>(`/admin/sign-in-providers/${id}/test`),
};
// ========== TEXT MESSAGES ==========
// Backend routers/teams_texting.py (a member's own sign-up) and routers/texting.py (the site's account).
export interface OwnTexting {
  /** They may sign up now: the site takes sign-ups and the team has texting on. */
  offered: boolean;
  /** The site can send the code. False while the phone number is being approved. */
  can_confirm: boolean;
  notice_version: string | null;
  notice_text: string | null;
  agreed_at: string | null;
  number: string | null;
  suggested_number: string | null;
  confirmed: boolean;
  code_sent: boolean;
  /** This phone replied STOP before: it must text START to this number before a code can reach it. */
  text_start_to: string | null;
  /** The number texts come from, once an administrator has entered it. */
  texts_from: string | null;
  /** Teams whose texts stop too if the number changes. */
  other_teams: string[];
}

export interface TextingPublic {
  open: boolean;
  operator_name: string | null;
  support_email: string | null;
  from_number: string | null;
  notice_text: string | null;
  code_sample: string | null;
  welcome_sample: string | null;
  deployment_sample: string | null;
}

export type TextingMode = 'off' | 'signup' | 'on';

export interface TextingAdmin {
  mode: TextingMode;
  account_sid: string | null;
  api_key_sid: string | null;
  has_api_key_secret: boolean;
  has_auth_token: boolean;
  from_number: string | null;
  operator_name: string | null;
  support_email: string | null;
  monthly_limit: number;
  missing: string[];
  /** EMAIL_ENABLED is off on this server, so no text is sent either. */
  outgoing_off: boolean;
  sent_this_month: number;
  /** Where Twilio has to send replies. */
  reply_url: string;
  /** limit and sent_this_month count deployment texts. */
  teams: { id: number; name: string; enabled: boolean; signed_up: number; limit: number; sent_this_month: number }[];
}

export type TextingSettingsUpdate = Partial<Pick<TextingAdmin,
  'mode' | 'account_sid' | 'api_key_sid' | 'from_number' | 'operator_name' | 'support_email' | 'monthly_limit'>>
  & { api_key_secret?: string; auth_token?: string };

export const textingApi = {
  about: () => api.get<TextingPublic>('/texting'),
  mine: (teamId: number) => api.get<OwnTexting>(`/teams/${teamId}/texting/mine`),
  agree: (teamId: number, number: string, noticeVersion: string) =>
    api.put<OwnTexting>(`/teams/${teamId}/texting/mine`, { agree: true, number, notice_version: noticeVersion }),
  stop: (teamId: number) => api.delete<OwnTexting>(`/teams/${teamId}/texting/mine`),
  sendCode: (teamId: number) => api.post<OwnTexting>(`/teams/${teamId}/texting/mine/code`),
  confirm: (teamId: number, code: string) => api.post<OwnTexting>(`/teams/${teamId}/texting/mine/confirm`, { code }),

  adminGet: () => api.get<TextingAdmin>('/admin/texting'),
  adminSave: (changes: TextingSettingsUpdate) => api.put<TextingAdmin>('/admin/texting', changes),
  adminSetTeam: (teamId: number, change: { enabled?: boolean; limit?: number }) => api.put<TextingAdmin>(`/admin/texting/teams/${teamId}`, change),
  adminCheck: () => api.post<{ problems: string[] }>('/admin/texting/check'),
};

// ========== SUPPORT PAGE ==========
export type SupportCurrency = 'USD' | 'CAD' | 'GBP' | 'EUR' | 'AUD';
export interface SupportCost { name: string; note?: string | null; amount_cents: number; per: 'month' | 'year' }
/** month: "2026-12". */
export interface SupportMonth { month: string; amount_cents: number }

export type SupportPublic = { open: false } | {
  open: true;
  kofi_name: string;
  message: string;
  currency: SupportCurrency;
  costs: SupportCost[];
  /** The last twelve entered, newest first. */
  donations: SupportMonth[];
};

export interface SupportForm { kofi_name: string; message: string; currency: SupportCurrency; costs: SupportCost[] }
/** message is null until the first save. */
export type SupportAdmin = Omit<SupportForm, 'kofi_name' | 'message'>
  & { kofi_name: string | null; message: string | null; donations: SupportMonth[] };

export const supportApi = {
  about: () => api.get<SupportPublic>('/support'),
  adminGet: () => api.get<SupportAdmin>('/admin/support'),
  adminSave: (form: SupportForm) => api.put<SupportAdmin>('/admin/support', form),
  adminSaveMonth: (month: string, amountCents: number) =>
    api.put<SupportAdmin>(`/admin/support/donations/${month}`, { amount_cents: amountCents }),
  adminRemoveMonth: (month: string) => api.delete<SupportAdmin>(`/admin/support/donations/${month}`),
};

// ========== TEAMS ==========
export interface TeamActions {
  see_tag_boards?: boolean;
  see_members_view: boolean;
  see_directory: boolean;
  see_full_roster: boolean;
  edit_team: boolean;
  change_settings: boolean;
  manage_units: boolean;
  manage_grants: boolean;
  review_applications: boolean;
  create_member_record: boolean;
  see_history: boolean;
  export_directory: boolean;
  export_staff_roster: boolean;
  link_section: boolean;
  answer_section_link: boolean;
  see_section_share: boolean;
  see_county_sheet: boolean;
  see_counties: boolean;
  see_section_meeting_attendance?: boolean;
  see_section_capabilities?: boolean;
  see_section_check_ins?: boolean;
  see_incidents?: boolean;
  see_section_calendar?: boolean;
  // Sent on the team page: the year's exercises (services/teamExercises.ts).
  see_exercises?: boolean;
  apply: boolean;
  // Sent on the team page (not the roster's actions): Manage > Training.
  manage_training?: boolean;
  // Sent on the team page: the Hours page (services/teamHours.ts).
  see_hours?: boolean;
  // Sent on the team page: Manage > Sign-in tablets (services/teamTablets.ts).
  manage_tag_devices?: boolean;
  // Sent on the team page: guided setup and the decision log (services/teamSetup.ts).
  see_setup?: boolean;
  see_decisions?: boolean;
}
export interface TeamCreate {
  timezone?: string;
  name: string;
  kind?: 'team' | 'section';
  description?: string | null;
  region?: string | null;
  country?: string | null;
  programs?: string[];
}
export interface TeamUpdate {
  version: number;
  name?: string;
  callsign?: string | null;
  description?: string | null;
  region?: string | null;
  country?: string | null;
  programs?: string[];
  discoverable?: boolean;
}
export interface TeamIdentity {
  id: number;
  name: string;
}
export interface TeamLinkedActivity {
  schedules: (TeamIdentity & { is_active: boolean; team_only: boolean })[];
  nets: (TeamIdentity & { team_only: boolean; status: string; scheduled_start_time: string | null; started_at: string | null })[];
  may_unlink: boolean;
}
export interface TeamOverview extends TeamIdentity {
  callsign: string | null;
  kind: string;
  region: string | null;
  country: string | null;
  programs: string[];
  discoverable: boolean;
  archived: boolean;
  /** When an archived team is deleted, if an administrator asked for that. */
  delete_after?: string | null;
  actions: TeamActions;
}
export interface TeamListItem extends TeamOverview {
  member_count: number;
}
export interface MyTeamListItem extends TeamListItem {
  stage: string;
}
export interface TeamList {
  my_teams: MyTeamListItem[];
  other_teams: TeamListItem[];
}
export interface TeamStats {
  member_count: number;
  hours_this_month: number | null;
  hours_this_year: number | null;
}
export interface TeamOwnSectionLink extends TeamVersion {
  id: number;
  section_team_id: number;
  name: string;
  status: 'pending' | 'active';
  requested_at: string;
  accepted_at: string | null;
}
export interface TeamDetail extends TeamOverview {
  may_import_kinds?: TeamImportKind[];
  description: string | null;
  stats?: TeamStats | null;
  /** The team's own pending or active link, for whoever may manage it. */
  section_link?: TeamOwnSectionLink | null;
  section?: TeamIdentity | null;
  version?: number | null;
  /** Sent to a team administrator: Setup is not finished. */
  setup_unfinished?: boolean | null;
  /** Sent to team staff: the decision log has an entry. */
  has_decisions?: boolean | null;
}
export interface TeamSettingUpdate extends TeamVersion {
  value: unknown;
  /** Why, for the decision log. */
  reason?: string | null;
}
export interface TeamSettingResponse extends TeamVersion {
  key: string;
  label: string;
  value: unknown;
  default: unknown;
  governs: string;
  changed_at: string | null;
  may_change: boolean;
}
export interface TeamUnitCreate {
  name: string;
  parent_id?: number | null;
  sort_order?: number;
}
export interface TeamUnitUpdate extends TeamVersion {
  name?: string;
  parent_id?: number | null;
  sort_order?: number;
}
export interface TeamUnitResponse extends TeamIdentity, TeamVersion {
  parent_id: number | null;
  level: number;
  sort_order: number;
  created_at: string;
  archived_at: string | null;
}
export interface TeamGrantCreate {
  membership_id: number;
  kind: string;
  unit_id?: number | null;
  include_descendants?: boolean;
}
export interface TeamGrantResponse extends TeamVersion {
  id: number;
  membership_id: number;
  name: string | null;
  callsign: string | null;
  kind: string;
  unit_id: number | null;
  include_descendants: boolean;
  granted_at: string;
  granted_by_id: number | null;
  granted_by: string | null;
}
export interface TeamSectionLinkCreate {
  section_team_id: number;
}
export interface TeamSectionLinkResponse extends TeamVersion {
  id: number;
  team_id: number;
  section_team_id: number;
  name: string;
  region: string | null;
  status: string;
  requested_at: string;
  accepted_at: string | null;
  ended_at: string | null;
  may_open: boolean;
}
export interface TeamSectionContact {
  email: string | null;
  phone_cell: string | null;
  phone_home: string | null;
  ok_to_text: boolean | null;
  ok_to_call: boolean | null;
}
export interface TeamSectionPerson {
  name: string | null;
  callsign: string | null;
  titles: string[];
  /** Leaders only; the Winlink address only with their contact details. */
  license_class?: string | null;
  winlink_address?: string | null;
  packet_address?: string | null;
  post_offices?: PostOffice[] | null;
  contact?: TeamSectionContact | null;
}
export interface TeamSectionShare {
  leadership?: TeamSectionPerson[] | null;
  member_list?: TeamSectionPerson[] | null;
  deputy_named?: boolean | null;
  monthly_report?: Record<string, unknown> | null;
  net_participation?: number | null;
  meeting_attendance?: SectionMeetingLine[];
  capabilities?: CapabilityShare | null;
  exercises?: ExerciseCounty | null;
}
export type TeamStage = 'interested' | 'trainee' | 'active' | 'reserve' | 'historical' | 'external';
export type TeamDisposition = 'left' | 'transferred' | 'silent_key' | 'other';
export interface TeamMemberCreate {
  first_name?: string | null;
  last_name?: string | null;
  callsign?: string | null;
  email?: string | null;
  phone_cell?: string | null;
  phone_home?: string | null;
  ok_to_text?: boolean | null;
  ok_to_call?: boolean | null;
  stage?: TeamStage;
  historical_disposition?: TeamDisposition | null;
  historical_on?: string | null;
  units?: number[];
}
/** A step of a member's background check (backend teams/background_check.py). */
export type TeamBackgroundCheckStep = 'unknown' | 'not_started' | 'sent' | 'submitted' | 'approved';
/** What the team's setting asks of one record (backend schemas.py::TeamBackgroundCheckInfo). */
export interface TeamBackgroundCheckInfo {
  required: boolean;
  /** Why the record still needs a check: its step, or "renewal"; null when it does not. */
  needed?: Exclude<TeamBackgroundCheckStep, 'approved'> | 'renewal' | null;
  agency?: string | null;
  form?: { id: number; kind: string; title: string } | null;
  renew_months?: number | null;
  renewal_due_on?: string | null;
  /** The viewer may mark the form sent ("I sent the form"). */
  may_submit: boolean;
}
export interface TeamProfileUpdate {
  version: number;
  at_member_request?: boolean;
  first_name?: string | null;
  last_name?: string | null;
  callsign?: string | null;
  gmrs_callsign?: string | null;
  email?: string | null;
  email_mode?: 'account' | 'own' | null;
  phone_cell?: string | null;
  phone_home?: string | null;
  ok_to_text?: boolean | null;
  ok_to_call?: boolean | null;
  address?: string | null;
  town?: string | null;
  county?: string | null;
  deployment?: 'willing' | 'unable' | 'not_willing' | 'conditional' | 'unknown' | null;
  participation?: ('home' | 'mobile' | 'field' | 'remote')[] | null;
  skills?: string | null;
  other_memberships?: string | null;
  license_class?: string | null;
  winlink_address?: string | null;
  packet_address?: string | null;
  ham_extensions?: HamExtension[] | null;
  post_offices?: PostOffice[] | null;
  background_check?: TeamBackgroundCheckStep | null;
  /** The approved date. Each step keeps its own date (sent, submitted, approved). */
  background_check_on?: string | null;
  background_check_sent_on?: string | null;
  background_check_submitted_on?: string | null;
  /** Checked by: one of the team's served agencies. */
  background_check_agency_id?: number | null;
  share_with_team?: boolean | null;
  share_with_section?: boolean | null;
  staff_note?: string | null;
}
/** A profile update that also sets team fields. Kept apart from TeamProfileUpdate, whose keys are the
 * record's own fields (utils/teams.ts::ProfileKey). custom_fields: by key, the value to set, or null to clear. */
export interface TeamProfileUpdateWithCustom extends TeamProfileUpdate {
  custom_fields?: Record<string, string | boolean | number | null>;
}
export interface TeamVersion {
  version: number;
}
export interface TeamMembershipUpdate extends TeamVersion {
  stage?: TeamStage | null;
  historical_disposition?: TeamDisposition | null;
  historical_on?: string | null;
  joined_on?: string | null;
}
export interface TeamNumberUpdate extends TeamVersion {
  number?: number | null;
}
export interface TeamAppointmentCreate extends TeamVersion {
  title: string;
  unit_id?: number | null;
  appointed_by?: string | null;
  starts_on?: string | null;
}
export interface TeamAppointmentEnd extends TeamVersion {
  ends_on: string;
}
export interface TeamAssignmentCreate extends TeamVersion {
  unit_id: number;
  is_primary?: boolean;
}
export interface TeamAssignmentUpdate extends TeamVersion {
  is_primary: boolean;
}
export interface TeamNoteUpdate extends TeamVersion {
  staff_note: string | null;
}
export interface TeamChangeCreate {
  field: 'stage' | 'title' | 'unit_number';
  proposed: unknown;
  note?: string | null;
}
export interface TeamChangeDecision extends TeamVersion  {}
export interface TeamChangeResponse {
  id: number;
  membership_id: number;
  field: string;
  proposed: unknown;
  note: string | null;
  status: string;
  requested_at: string;
  decided_at: string | null;
}
export interface TeamAnswerSection {
  state: 'answered' | 'skipped' | 'private';
  values?: Record<string, unknown>;
}
export interface TeamApplicationInput {
  answers?: Record<string, TeamAnswerSection>;
  data_use_accepted?: boolean;
  submit?: boolean;
}
export interface TeamApplicationUpdate extends TeamApplicationInput {
  version: number;
}
export interface TeamApplicationSubmit extends TeamVersion {
  data_use_accepted: boolean;
}
export interface TeamApplicationApprove extends TeamVersion {
  next_step: 'meeting' | 'coordinator_call' | 'orientation' | 'mentor' | 'training' | 'introductory_net' | 'other';
  /** The reviewer's own wording; required when next_step is 'other'. */
  next_step_note?: string | null;
  stage: 'interested' | 'trainee' | 'active' | 'reserve';
  link_membership_id?: number | null;
}
export interface TeamApplicationDecline extends TeamVersion {
  note?: string | null;
}
export interface TeamMemberActions {
  manage: boolean;
  request_change: boolean;
  confirm: boolean;
  /** Member page only: approve or decline a title an import added (team administrators). */
  review_titles?: boolean;
  /** Member page only: record a phone, paper or in-person follow-up (roster staff over the record). */
  follow_up?: boolean;
  /** Member page only: add, change, return and remove issued items (roster staff over the record). */
  issued_items?: boolean;
  /** Member page only: record tests as reviewed and review reported ones (roster staff over the record). */
  review_station_tests?: boolean;
  /** Member page only, present only when true: a Former record still holds training that staff may delete on request. */
  delete_training?: boolean;
  /** Member page only, present only when true: see what they hold and hand it over (team administrators). */
  hand_over?: boolean;
  /** Member page only, present only when true: give one of their own equipment items to the team. */
  give_equipment?: boolean;
  /** Member page only, present only when true: a Former record still holds contact details to remove. */
  clear_contact?: boolean;
  /** Member page only, present only when true: this person has permissions, so only a team administrator
   * moves them between Trainee, Active or Reserve and the other stages. */
  stage_needs_admin?: boolean;
  /** Member page only, present only when true: the viewer may have the team use the sign-in address (the member). */
  use_account_email?: boolean;
}
export type TeamMemberInviteStatus = 'open' | 'expired' | 'used' | 'revoked' | 'held' | 'declined';
export interface TeamMemberInviteSummary {
  id: number;
  email: string;
  sent_at: string;
  expires_at: string;
  status: TeamMemberInviteStatus;
}
export interface TeamMemberInviteLookup {
  team_id: number;
  team_name: string;
  status: TeamMemberInviteStatus;
  expires_at: string;
  email_matches?: boolean | null;
}
export type TeamMemberInviteClaim = { status: 'linked'; membership_id?: number | null } | { status: 'held'; message: string };
export interface TeamHeldClaim {
  invite_id: number;
  membership_id: number;
  version: number;
  record_name: string | null;
  record_callsign: string | null;
  invite_email: string;
  claimant_callsign: string | null;
  claimant_name: string | null;
  claimant_email: string;
  held_at: string;
}
// ========== ISSUED ITEMS (backend app/teams/issued_items.py) ==========
export type TeamIssuedItemKind = 'id_badge' | 'uniform_shirt' | 'vest' | 'helmet' | 'door_access' | 'kit' | 'other';
export interface TeamIssuedItem {
  id: number;
  kind: TeamIssuedItemKind;
  name: string | null;
  size: string | null;
  number: string | null;
  /** Null is unknown. */
  issued_on: string | null;
  returned_on: string | null;
  /** Sent only to staff over the record. */
  note?: string | null;
  version: number;
}
export interface TeamIssuedItemFields {
  name: string | null;
  size: string | null;
  number: string | null;
  issued_on: string | null;
  returned_on: string | null;
  note: string | null;
}
export interface TeamIssuedItemResult {
  item?: TeamIssuedItem | null;
  /** The record's new version. */
  version: number;
}

// ========== MEMBER STATIONS (backend app/teams/stations.py) ==========
export type TeamStationKind = 'home' | 'vehicle' | 'portable' | 'deployable';
/** Station fields. An empty list means "not stated", never "none". */
export type TeamStationFunction = 'net_control' | 'relay' | 'messages' | 'winlink_client' | 'winlink_rms' | 'packet_bbs'
  | 'aprs' | 'other';
export type TeamStationPath = 'telnet' | 'rf_gateway' | 'rf_peer';
/** One band and mode that work together on a station. No id: a new one; with an id: kept. */
export interface TeamStationCombination {
  id?: number;
  band: string;
  mode: string;
  function: TeamStationFunction | null;
  path: TeamStationPath | null;
}
/** Station fields. An empty list means "not stated", never "none". combinations: the whole list. */
export interface TeamStationFields {
  kind?: TeamStationKind;
  name?: string;
  bands?: string[];
  modes?: string[];
  max_power_watts?: number | null;
  power_sources?: string[];
  backup_hours?: number | null;
  antenna?: string | null;
  notes?: string | null;
  combinations?: TeamStationCombination[];
  /** The member's equipment this station uses: the whole list (backend routers/teams_stations.py::_apply_items). */
  item_ids?: number[];
}
export type TeamReadinessState = 'not_tested' | 'worked' | 'retest' | 'partial' | 'failed';
/** Worked out from the combination's tests (backend stations.readiness), never stored. */
export interface TeamStationReadiness {
  state: TeamReadinessState;
  worked_on: string | null;
  reviewed: boolean;
  last_tested_on: string | null;
  /** Setup fields changed since the newest test: bands, modes, max_power_watts, power_sources, antenna, band... */
  changed: string[];
}
export interface TeamStationCombinationResponse extends TeamStationCombination {
  id: number;
  readiness: TeamStationReadiness;
}
export type TeamStationTestResult = 'worked' | 'partial' | 'failed';
export interface TeamStationTest {
  id: number;
  /** null once the combination was removed; combination still says what was tested. */
  combination_id: number | null;
  combination: { band: string; mode: string; function: TeamStationFunction | null; path: TeamStationPath | null };
  tested_on: string;
  result: TeamStationTestResult;
  path: TeamStationPath | null;
  endpoint: string | null;
  notes: string | null;
  status: 'reported' | 'reviewed';
  recorded_by: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  may_change: boolean;
  version: number;
}
export interface TeamStationTestFields {
  tested_on?: string;
  result?: TeamStationTestResult;
  path?: TeamStationPath | null;
  endpoint?: string | null;
  notes?: string | null;
}
export interface TeamStationResponse {
  id: number;
  kind: TeamStationKind;
  name: string;
  bands: string[];
  modes: string[];
  max_power_watts: number | null;
  power_sources: string[];
  backup_hours: number | null;
  antenna: string | null;
  notes: string | null;
  /** Always "reported": what works is per combination, from its tests. */
  status: string;
  updated_at: string | null;
  version: number;
  combinations?: TeamStationCombinationResponse[];
  /** Newest first. */
  tests?: TeamStationTest[];
  /** Only when the station uses items. Never the serial number or the note. */
  equipment?: TeamStationItem[];
  /** Only where it shares items with another station; derived on read, never stored. */
  shared?: TeamStationShared;
}
// ========== MEMBER EQUIPMENT (backend app/teams/equipment.py) ==========
export type TeamEquipmentCategory = 'radio' | 'computer' | 'interface' | 'antenna' | 'mast' | 'feed_line' | 'battery'
  | 'power_supply' | 'other';
export type TeamEquipmentStatus = 'in_service' | 'out_of_service';
/** An item as a station lists it. */
export interface TeamStationItem {
  id: number;
  category: TeamEquipmentCategory;
  make_model: string;
  status: TeamEquipmentStatus;
  out_of_service_reason: string | null;
}
/** The other station of a pair that shares items, and the items it shares (their make and model). */
export interface TeamStationSharedLine {
  station_id: number;
  station: string;
  kind: TeamStationKind;
  items: string[];
}
/**
 * taken_from: on a portable or deployable station, the home or vehicle stations it shares items with.
 * used_by: on a home or vehicle station, the portable or deployable ones that share items with it
 * (it is without them while those are out). also_used_by: every other pair that shares items.
 */
export interface TeamStationShared {
  taken_from: TeamStationSharedLine[];
  used_by: TeamStationSharedLine[];
  also_used_by: TeamStationSharedLine[];
}
export interface TeamEquipmentFields {
  category?: TeamEquipmentCategory;
  make_model?: string;
  /** Only the member and team staff over the record can read or set it. */
  serial?: string | null;
  note?: string | null;
  status?: TeamEquipmentStatus;
  out_of_service_reason?: string | null;
}
export interface TeamEquipmentResponse {
  id: number;
  category: TeamEquipmentCategory;
  make_model: string;
  /** Left out for anyone who may not read it. */
  serial?: string | null;
  note: string | null;
  status: TeamEquipmentStatus;
  out_of_service_reason: string | null;
  confirmed_on: string;
  updated_at: string | null;
  version: number;
  /** The member's stations that use it, in station order. */
  used_by: { id: number; name: string }[];
}
// ========== ROSTER STATION SEARCH (backend stations.search_member) ==========
/** One requirement line: every part set must hold on one station. */
export interface TeamStationRequirement {
  kinds: TeamStationKind[];
  band: string | null;
  mode: string | null;
  function: TeamStationFunction | null;
  path: TeamStationPath | null;
  power: 'battery' | 'backup' | null;
  min_watts: number | null;
}
export interface TeamStationSearch {
  lines: TeamStationRequirement[];
  join: 'all' | 'any';
  tested: boolean;
  reviewed: boolean;
  include: ('reserve' | 'trainee')[];
  training: 'recorded' | 'checked' | null;
}
export type TeamSavedViewBuiltin = 'all' | 'deployable' | 'unable' | 'reserve' | 'home' | 'trainee' | 'interested' | 'historical'
  | 'unclassified' | 'review_overdue' | 'review_due' | 'training' | 'background' | 'asked' | 'no_account';
export interface TeamSavedView {
  id: number;
  name: string;
  builtin: TeamSavedViewBuiltin;
  search: TeamStationSearch | null;
  /** The stored search no longer fits the search options; search is null until Save changes. */
  needs_update?: boolean;
  /** Callsign, else name; null once the account is gone. */
  saved_by: string | null;
  saved_at: string;
  updated_at: string | null;
  version: number;
  can_change: boolean;
}
export interface TeamSavedViewList { views: TeamSavedView[]; may_save: boolean; limit: number }
export interface TeamSavedViewFields {
  name: string;
  builtin: TeamSavedViewBuiltin;
  search: TeamStationSearch | null;
}
export type TeamStationPart = 'kind' | 'band' | 'mode' | 'function' | 'path' | 'power' | 'watts';
export interface TeamStationSearchLine {
  result: 'match' | 'confirm' | 'no';
  stations: { id: number; name: string; kind: TeamStationKind; combination_ids: number[] }[];
  missing: TeamStationPart[];
  unstated: TeamStationPart[];
  no_combination: boolean;
  lists_only: boolean;
  from_lists: boolean;
  test: 'not_tested' | 'failed' | 'partial' | 'retest' | 'not_reviewed' | null;
  changed: string[];
  /** Only when a station's out-of-service item is why the line needs confirming: their make and model. */
  equipment?: string[];
}
export type TeamStationGroup = 'matches' | 'needs_confirmation' | 'does_not_match' | 'not_stated';
export interface TeamStationSearchMember {
  membership_id: number;
  group: TeamStationGroup;
  /** One per line asked, in order; empty for not stated. */
  lines: TeamStationSearchLine[];
  training: { result: 'match' | 'confirm' | 'no'; missing: number; unchecked: number } | null;
}
export interface TeamStationSearchResponse {
  members: TeamStationSearchMember[];
  /** Records in the searched stages whose stations this viewer may not read (outside a unit manager's units). */
  not_searched: number;
}
export interface TeamMemberResponse {
  /** Their own record only: exercises this year, and the team's goal. */
  exercise_progress?: ExerciseProgress | null;
  id: number;
  actions: TeamMemberActions;
  invite?: TeamMemberInviteSummary | null;
  // True when the record is linked to an account: name and callsign then come from the account.
  has_account?: boolean | null;
  name?: string | null;
  first_name?: string | null;
  last_name?: string | null;
  callsign?: string | null;
  gmrs_callsign?: string | null;
  titles?: string[] | null;
  unit_number?: number | null;
  appointments?: Record<string, unknown>[] | null;
  unit_assignments?: Record<string, unknown>[] | null;
  stage?: string | null;
  historical_disposition?: string | null;
  historical_on?: string | null;
  joined_on?: string | null;
  stage_changed_at?: string | null;
  last_confirmed_at?: string | null;
  last_confirmed_by_id?: number | null;
  deployment?: string | null;
  participation?: string[] | null;
  email?: string | null;
  email_mode?: string | null;
  phone_cell?: string | null;
  phone_home?: string | null;
  ok_to_text?: boolean | null;
  ok_to_call?: boolean | null;
  address?: string | null;
  town?: string | null;
  county?: string | null;
  share_with_team?: boolean | null;
  share_with_section?: boolean | null;
  share_changed_at?: string | null;
  share_changed_by_id?: number | null;
  share_changed_reason?: string | null;
  /** Member page only, for viewers who read skills. */
  stations?: TeamStationResponse[];
  /** The member's own equipment list, only when they have items. */
  equipment?: TeamEquipmentResponse[];
  /** Staff over the record, and the member on their own record (without notes). */
  issued_items?: TeamIssuedItem[];
  skills?: string | null;
  other_memberships?: string | null;
  license_class?: string | null;
  winlink_address?: string | null;
  packet_address?: string | null;
  ham_extensions?: HamExtension[] | null;
  post_offices?: PostOffice[] | null;
  background_check?: TeamBackgroundCheckStep | null;
  background_check_on?: string | null;
  background_check_sent_on?: string | null;
  background_check_submitted_on?: string | null;
  background_check_agency_id?: number | null;
  /** Member page only: the Checked by agency's name. */
  background_check_agency?: string | null;
  /** Member page only, for viewers who read the background check. */
  background_check_info?: TeamBackgroundCheckInfo | null;
  /** Roster staff over the record, once the team asks for a check: why it still needs one, or null. Absent while the setting is off. */
  background_check_needed?: Exclude<TeamBackgroundCheckStep, 'approved'> | 'renewal' | null;
  staff_note?: string | null;
  write_groups?: string[] | null;
  version?: number | null;
  profile_version?: number | null;
  change_requests?: TeamChangeResponse[] | null;
  // Review (backend/app/teams/review.py). review_status and review_due_on arrive only once the team
  // has a review period.
  review_status?: 'due' | 'overdue' | null;
  // Only while a request to check the record is unanswered (backend/app/teams/update_requests.py).
  update_asked_at?: string;
  update_ask_status?: 'waiting' | 'sending' | 'not_sent';
  review_due_on?: string | null;
  /** Member page only: true when the member confirmed it themselves. */
  last_confirmed_by_self?: boolean | null;
  /** Member page only: the staff member who confirmed it, as a callsign or name. */
  last_confirmed_by?: string | null;
  last_review_reminder_at?: string | null;
  /** Restricted: roster staff over the record. Newest first. */
  follow_ups?: TeamFollowUp[] | null;
  /** Member page only, and only when the viewer reads at least one team field here. */
  custom_fields?: TeamMemberCustomValue[] | null;
  // Roster only, once the team has chosen its training: required courses missing and renewals due
  // soon, for staff over the record (null for other rows).
  training_missing?: number | null;
  training_due_soon?: number | null;
  training_needs?: { missing: string[]; due_soon: string[] };
  /** Staff rows: the member's Task Book level (highest signed "recommended"). */
  training_level?: string | null;
}
export type TeamFollowUpMethod = 'phone' | 'paper' | 'in_person' | 'other';
export type TeamFollowUpOutcome = 'confirmed' | 'updated' | 'no_answer' | 'wrong_number' | 'left_message';
export interface TeamFollowUp {
  id: number;
  method: TeamFollowUpMethod;
  contacted_on: string;
  outcome: TeamFollowUpOutcome;
  note?: string | null;
  recorded_at: string;
  recorded_by?: string | null;
}
export interface TeamFollowUpCreate extends TeamVersion {
  method: TeamFollowUpMethod;
  contacted_on?: string | null;
  outcome: TeamFollowUpOutcome;
  note?: string | null;
}
export interface TeamFollowUpResult {
  follow_up: TeamFollowUp;
  version: number;
  last_confirmed_at?: string | null;
}
// Ask members to check their records (backend/app/teams/update_requests.py).
export type TeamAskReason = 'self' | 'stage' | 'held' | 'recent' | 'email_off' | 'no_email' | 'blocked' | 'address_limit' | 'daily_limit';
export interface TeamAskUpdateResult {
  sent: boolean;
  invites: number;
  asks: number;
  skipped: { membership_id: number; reason: TeamAskReason }[];
  reply_to: string;
}
// One Needs attention row (backend/app/schemas.py::TeamAttentionItem); the app words it (utils/teams.ts::attentionRows).
export interface TeamAttentionItem {
  kind: 'applications' | 'change_requests' | 'claims' | 'reviews' | 'own_review' | 'own_asked' | 'training' | 'library_review'
    | 'own_background_check' | 'background_checks' | 'equipment_acknowledge' | 'own_equipment_overdue'
    | 'equipment_overdue' | 'equipment_to_recover' | 'form_8282' | 'grant_inventory' | 'own_maintenance' | 'maintenance_overdue' | 'maintenance_failed_blocking' | 'antenna_sweep_needed' | 'antenna_sweep_review' | 'kit_guide_review' | 'kit_guide_problems'
    | 'second_admin' | 'library_confirm' | 'own_action_overdue' | 'actions_overdue';
  task_id?: number;
  on?: string | null;
  count?: number;
  /** training: members missing a required course (due_soon: members with a renewal due soon). */
  missing?: number;
  overdue?: number;
  due_soon?: number;
  status?: 'due' | 'overdue';
  membership_id?: number;
  item_id?: number;
  item_kind?: string;
  title?: string;
  /** own_background_check: why this member still has a check to do (a step, or "renewal"), and the team's agency. */
  step?: 'unknown' | 'not_started' | 'sent' | 'submitted' | 'renewal';
  agency?: string;
  /** background_checks: members in the viewer's scope by why they still need one. */
  steps?: Record<string, number>;
}
// ========== TRAINING (backend routers/teams_training.py) ==========
export type TeamTrainingStart = 'ares_task_book' | 'cert' | 'nims' | 'blank';
export type TeamTrainingProgram = 'ares' | 'cert' | 'nims' | 'skywarn' | 'comms_unit';
/** A course, or a task (a Task Book line or the team's own, signed off by staff; never expires). */
export type TeamTrainingKind = 'course' | 'task';
export type TeamTrainingCategory = 'participation' | 'proficiency' | 'leadership';
export type TeamTrainingLevelOutcome = 'recommended' | 'needs_training';
/** A built-in item (key set) or the team's own (id set; title is its name, retired once archived). */
export interface TeamTrainingCourse {
  id?: number | null;
  key?: string | null;
  kind?: TeamTrainingKind;
  category?: TeamTrainingCategory | null;
  code?: string | null;
  title: string;
  issuer?: string | null;
  description?: string | null;
  url?: string | null;
  programs: TeamTrainingProgram[];
  renewal_months?: number | null;
  retired: boolean;
}
export interface TeamTrainingOwnCourse {
  id: number;
  kind: TeamTrainingKind;
  category?: TeamTrainingCategory | null;
  name: string;
  description?: string | null;
  url?: string | null;
  renewal_months?: number | null;
  archived: boolean;
  version: number;
}
export interface TeamTrainingOwnCourseFields {
  kind?: TeamTrainingKind;
  category?: TeamTrainingCategory | null;
  name: string;
  description?: string | null;
  url?: string | null;
  renewal_months?: number | null;
}
export interface TeamTrainingStartingPoint {
  key: TeamTrainingStart;
  name: string;
  description: string;
  source: string;
  program?: TeamTrainingProgram | null;
  task_book_edition?: string | null;
  note?: string | null;
  rows: { course_key: string; level?: string | null; source_designation?: string | null; required: boolean }[];
}
export interface TeamTrainingRequirement {
  id: number;
  course_key?: string | null;
  course_id?: number | null;
  level?: string | null;
  level_order: number;
  sort_order: number;
  /** The source's own designation: R (required), E (encouraged) or O (optional). */
  source_designation?: 'R' | 'E' | 'O' | null;
  required: boolean;
  course?: TeamTrainingCourse | null;
  /** Other items that count for this row ("Also accepted"), in the order chosen. */
  accepts?: TeamTrainingNeeded[];
  version: number;
}
export interface TeamTrainingList {
  start?: TeamTrainingStart | null;
  task_book_edition?: string | null;
  start_version?: number | null;
  courses: TeamTrainingCourse[];
  own_courses: TeamTrainingOwnCourse[];
  starting_points: TeamTrainingStartingPoint[];
  requirements: TeamTrainingRequirement[];
  may_manage: boolean;
  /** Managers: the list came from the ARES Task Book and has no tasks yet. */
  task_book_tasks_offered?: boolean;
}
export interface TeamTrainingRecord {
  session?: { name: string; date: string; taught: boolean; board_id?: number | null } | null;
  id: number;
  course_key?: string | null;
  course_id?: number | null;
  completed_on?: string | null;
  certificate_number?: string | null;
  status: 'reported' | 'checked';
  checked_at?: string | null;
  /** Who checked it (a course) or signed it off (a task): callsign, else name. */
  checked_by?: string | null;
  expires_on?: string | null;
  expired: boolean;
  due_soon: boolean;
  /** The course's newest record, the one that counts. */
  current: boolean;
  /** Staff over the record only. */
  note?: string | null;
  /** Whether this viewer may change or remove it, and replace or remove its certificate. */
  may_change: boolean;
  /** Its certificate file, or null. The bytes come from teamApi.downloadTrainingCertificate. */
  certificate?: TeamTrainingCertificate | null;
  version: number;
}
export interface TeamTrainingCertificate {
  file_name: string;
  content_type: string;
  size: number;
  uploaded_at?: string | null;
}
export interface TeamTrainingRecordFields {
  completed_on?: string | null;
  certificate_number?: string | null;
  note?: string | null;
}
export interface TeamTrainingLevelProgress {
  level?: string | null;
  level_order: number;
  required_total: number;
  required_done: number;
  listed_total: number;
  listed_done: number;
}
export interface TeamTrainingNeeded {
  course_key?: string | null;
  course_id?: number | null;
  course?: TeamTrainingCourse | null;
}
export interface TeamMemberTraining {
  start?: TeamTrainingStart | null;
  records: TeamTrainingRecord[];
  courses: TeamTrainingCourse[];
  levels: TeamTrainingLevelProgress[];
  missing: TeamTrainingNeeded[];
  due_soon: TeamTrainingNeeded[];
  may_add: boolean;
  may_check: boolean;
  /** The highest Task Book level signed "recommended". */
  task_book_level?: string | null;
  level_records?: TeamTrainingLevelRecord[];
  /** Staff over the record, on a list from the ARES Task Book. */
  may_sign_levels?: boolean;
  version: number;
}
/** A Task Book level completion record (Task Book pp. 8, 12, 14). */
export interface TeamTrainingLevelRecord {
  id: number;
  level: string;
  signed_on: string;
  signed_by?: string | null;
  outcome: TeamTrainingLevelOutcome;
  comments?: string | null;
  may_change: boolean;
  version: number;
}
export interface TeamTrainingLevelFields {
  signed_on?: string;
  outcome?: TeamTrainingLevelOutcome;
  comments?: string | null;
}
export interface TeamTrainingLevelResult {
  level_record?: TeamTrainingLevelRecord | null;
  task_book_level?: string | null;
  version: number;
}
export interface TeamTrainingRecordResult {
  record?: TeamTrainingRecord | null;
  version: number;
}
// ========== TEAM FIELDS ==========
export type TeamCustomFieldKind = 'text' | 'choice' | 'yes_no' | 'date' | 'number';
export type TeamCustomFieldAudience = 'staff' | 'member' | 'team';
export type TeamCustomFieldEditors = 'staff' | 'member';
export interface TeamCustomChoice {
  code: string;
  label: string;
}
/** A field definition from GET /teams/{id}/custom-fields. The settings after sort_order come to staff only. */
export interface TeamCustomField {
  id: number;
  key: string;
  label: string;
  help: string | null;
  kind: TeamCustomFieldKind;
  choices: TeamCustomChoice[];
  audience: TeamCustomFieldAudience;
  editors: TeamCustomFieldEditors;
  sort_order: number;
  exportable?: boolean;
  contact_detail?: boolean;
  archived?: boolean;
  archived_at?: string | null;
  created_at?: string;
  updated_at?: string | null;
  version?: number;
  /** A record holds a value: the field can't be removed or change kind. */
  in_use?: boolean;
}
export interface TeamCustomFieldSettings {
  label?: string;
  help?: string | null;
  kind?: TeamCustomFieldKind;
  choices?: TeamCustomChoice[];
  audience?: TeamCustomFieldAudience;
  editors?: TeamCustomFieldEditors;
  exportable?: boolean;
  contact_detail?: boolean;
}
export interface TeamCustomFieldCreate extends TeamCustomFieldSettings {
  /** Made from the label when left out; never changes and is never reused. */
  key?: string | null;
  label: string;
  kind: TeamCustomFieldKind;
}
export interface TeamCustomFieldUpdate extends TeamCustomFieldSettings, TeamVersion {}
export interface TeamCustomFieldOrder {
  ids: number[];
}
/** One team field's value on a record. value null is unknown; display is the choice label or Yes/No. */
export interface TeamMemberCustomValue {
  field_id: number;
  key: string;
  label: string;
  help?: string | null;
  kind: TeamCustomFieldKind;
  value: string | null;
  display: string | null;
  archived: boolean;
  /** Removed with a former member's contact details. */
  contact_detail: boolean;
  editable: boolean;
  /** Sent with an editable choice field, for the form. */
  choices?: TeamCustomChoice[];
}
export interface TeamRosterResponse {
  members: TeamMemberResponse[];
  actions: TeamActions;
  // Roster staff only: the grant covers the whole team, or else these units (descendants included).
  manages_whole_team?: boolean | null;
  manageable_unit_ids?: number[] | null;
  /** Roster staff only, and only once the team has a review period: offers the review filters. */
  review_period_days?: number | null;
}
// ========== TEAM HISTORY ==========
export interface TeamHistoryEntry {
  id: number;
  created_at: string;
  action: string;
  actor_label: string | null;
  /** The record the change was about; id is null when the record is gone. */
  member: { id: number | null; name: string | null; callsign: string | null } | null;
  /** As stored: ids, field names and counts, never contact values. */
  details: unknown;
}
export interface TeamHistoryResponse {
  entries: TeamHistoryEntry[];
  next_before_id: number | null;
}
export interface TeamHistoryParams {
  before_id?: number;
  limit?: number;
  membership_id?: number;
}
export interface TeamApplicationResponse {
  id: number;
  status: string;
  answers: Record<string, TeamAnswerSection>;
  data_use_accepted_at: string | null;
  submitted_at: string | null;
  decided_at: string | null;
  next_step: string | null;
  next_step_note?: string | null;
  membership_id: number | null;
  created_at: string;
  updated_at: string | null;
  version: number;
  decision_note?: string | null;
  user_id?: number | null;
}
export interface TeamApplicationSummary {
  id: number;
  name: string | null;
  interests: string | null;
  submitted_at: string | null;
  sections: Record<string, TeamAnswerSection['state']>;
}
export type RosterExportKind = 'directory' | 'staff';
export interface RosterExportPreview {
  columns: { key: string; label: string }[];
  available: { key: string; label: string; group: string }[];
  rows: number;
}
export interface TeamMembershipIdentity {
  membership_id: number | null;
  stage: string | null;
}
export interface TeamNumberResponse {
  unit_number: number | null;
  version: number;
}
export interface TeamRecordVersion {
  id: number;
  version: number;
}
export interface TeamConfirmResponse extends TeamVersion {
  last_confirmed_at: string;
}

const teamPath = (id: number) => `/teams/${id}`;
const memberPath = (teamId: number, memberId: number) => `${teamPath(teamId)}/members/${memberId}`;
const invitePath = (token: string) => `/teams/invites/${encodeURIComponent(token)}`;
export interface TeamGettingStartedStep {
  key: 'add_members' | 'invite_members' | 'name_manager' | 'link_section' | 'add_agency' | 'choose_training' | 'add_library';
  done: boolean;
}

export const teamApi = {
  gettingStarted: (id: number) => api.get<{ steps: TeamGettingStartedStep[] }>(`${teamPath(id)}/getting-started`),
  linkable: () => api.get<TeamIdentity[]>('/teams/linkable'),
  linked: (id: number) => api.get<TeamLinkedActivity>(`${teamPath(id)}/linked`),
  unlink: (teamId: number, kind: 'net' | 'schedule', id: number) =>
    api.delete(`${teamPath(teamId)}/linked/${kind}/${id}`),
  list: () => api.get<TeamList>('/teams'),
  create: (data: TeamCreate) => api.post<TeamDetail>('/teams', data),
  creationEligibility: () => api.get<CreationEligibility>('/teams/eligibility'),
  get: (id: number) => api.get<TeamDetail>(teamPath(id)),
  update: (id: number, data: TeamUpdate) => api.patch<TeamDetail>(teamPath(id), data),
  archive: (id: number, version: number) => api.post<TeamDetail>(`${teamPath(id)}/archive`, { version }),
  restore: (id: number, version: number) => api.post<TeamDetail>(`${teamPath(id)}/restore`, { version }),
  /** Archives the team and sets the date it is deleted. `name` is the team's name, typed to confirm. */
  remove: (id: number, version: number, name: string) => api.post<TeamDetail>(`${teamPath(id)}/delete`, { version, name }),
  settings: (id: number) => api.get<TeamSettingResponse[]>(`${teamPath(id)}/settings`),
  setSetting: (id: number, key: string, data: TeamSettingUpdate) => api.put<TeamSettingResponse>(`${teamPath(id)}/settings/${encodeURIComponent(key)}`, data),
  units: (id: number) => api.get<TeamUnitResponse[]>(`${teamPath(id)}/units`),
  createUnit: (id: number, data: TeamUnitCreate) => api.post<TeamUnitResponse>(`${teamPath(id)}/units`, data),
  updateUnit: (id: number, unitId: number, data: TeamUnitUpdate) => api.patch<TeamUnitResponse>(`${teamPath(id)}/units/${unitId}`, data),
  archiveUnit: (id: number, unitId: number, version: number) => api.post<TeamUnitResponse>(`${teamPath(id)}/units/${unitId}/archive`, { version }),
  grants: (id: number) => api.get<TeamGrantResponse[]>(`${teamPath(id)}/grants`),
  createGrant: (id: number, data: TeamGrantCreate) => api.post<TeamGrantResponse>(`${teamPath(id)}/grants`, data),
  revokeGrant: (id: number, grantId: number, version: number) => api.delete<void>(`${teamPath(id)}/grants/${grantId}`, { data: { version } }),
  requestSectionLink: (id: number, data: TeamSectionLinkCreate) => api.post<TeamSectionLinkResponse>(`${teamPath(id)}/section-link`, data),
  sectionLinks: (id: number) => api.get<TeamSectionLinkResponse[]>(`${teamPath(id)}/section-links`),
  acceptSectionLink: (id: number, linkId: number, version: number) => api.post<TeamSectionLinkResponse>(`${teamPath(id)}/section-links/${linkId}/accept`, { version }),
  declineSectionLink: (id: number, linkId: number, version: number) => api.post<TeamSectionLinkResponse>(`${teamPath(id)}/section-links/${linkId}/decline`, { version }),
  endSectionLink: (id: number, linkId: number, version: number) => api.post<TeamSectionLinkResponse>(`${teamPath(id)}/section-links/${linkId}/end`, { version }),
  endOwnSectionLink: (id: number, linkId: number, version: number) => api.post<TeamSectionLinkResponse>(`${teamPath(id)}/section-link/end`, { version, link_id: linkId }),
  sectionShare: (id: number, includeMeetingAttendance = true, includeCapabilities = true, includeExercises = true) =>
    api.get<TeamSectionShare>(`${teamPath(id)}/section-share`,
      { params: { include_meeting_attendance: includeMeetingAttendance, include_capabilities: includeCapabilities, include_exercises: includeExercises } }),
  roster: (id: number) => api.get<TeamRosterResponse>(`${teamPath(id)}/roster`),
  exportPreview: (id: number, kind: RosterExportKind) =>
    api.get<RosterExportPreview>(`${teamPath(id)}/roster/export/preview`, { params: { kind } }),
  exportRoster: (id: number, kind: RosterExportKind, fields: string[]) =>
    api.get<Blob>(`${teamPath(id)}/roster/export.csv`, { params: { kind, fields: fields.join(',') }, responseType: 'blob' }),
  exportMyRecord: (id: number) => api.get<Blob>(`${teamPath(id)}/me/export.json`, { responseType: 'blob' }),
  me: (id: number) => api.get<TeamMembershipIdentity>(`${teamPath(id)}/me`),
  member: (id: number, memberId: number) => api.get<TeamMemberResponse>(memberPath(id, memberId)),
  // ========== RECORD INVITES AND CLAIMS ==========
  askUpdate: (teamId: number, membershipIds: number[], send: boolean) =>
    api.post<TeamAskUpdateResult>(`${teamPath(teamId)}/members/ask-update`, { membership_ids: membershipIds, send }),
  sendInvite: (teamId: number, membershipId: number, email?: string) =>
    api.post<TeamMemberInviteSummary>(`${memberPath(teamId, membershipId)}/invite`, { email }),
  revokeInvite: (teamId: number, membershipId: number, inviteId: number) =>
    api.post<TeamMemberInviteSummary>(`${memberPath(teamId, membershipId)}/invite/${inviteId}/revoke`),
  lookupInvite: (token: string) => api.get<TeamMemberInviteLookup>(invitePath(token)),
  claimInvite: (token: string) => api.post<TeamMemberInviteClaim>(`${invitePath(token)}/claim`),
  heldClaims: (teamId: number) => api.get<TeamHeldClaim[]>(`${teamPath(teamId)}/claims`),
  approveClaim: (teamId: number, inviteId: number, version: number) =>
    api.post<TeamMemberInviteSummary>(`${teamPath(teamId)}/claims/${inviteId}/approve`, { version }),
  declineClaim: (teamId: number, inviteId: number, version: number) =>
    api.post<TeamMemberInviteSummary>(`${teamPath(teamId)}/claims/${inviteId}/decline`, { version }),

  createMember: (id: number, data: TeamMemberCreate) => api.post<TeamMemberResponse>(`${teamPath(id)}/members`, data),
  updateProfile: (id: number, memberId: number, data: TeamProfileUpdateWithCustom) => api.patch<TeamMemberResponse>(`${memberPath(id, memberId)}/profile`, data),
  // ========== TEAM FIELDS ==========
  customFields: (id: number) => api.get<TeamCustomField[]>(`${teamPath(id)}/custom-fields`),
  createCustomField: (id: number, data: TeamCustomFieldCreate) => api.post<TeamCustomField>(`${teamPath(id)}/custom-fields`, data),
  updateCustomField: (id: number, fieldId: number, data: TeamCustomFieldUpdate) =>
    api.patch<TeamCustomField>(`${teamPath(id)}/custom-fields/${fieldId}`, data),
  archiveCustomField: (id: number, fieldId: number, version: number) =>
    api.post<TeamCustomField>(`${teamPath(id)}/custom-fields/${fieldId}/archive`, { version }),
  restoreCustomField: (id: number, fieldId: number, version: number) =>
    api.post<TeamCustomField>(`${teamPath(id)}/custom-fields/${fieldId}/restore`, { version }),
  removeCustomField: (id: number, fieldId: number, version: number) =>
    api.delete(`${teamPath(id)}/custom-fields/${fieldId}`, { data: { version } }),
  orderCustomFields: (id: number, data: TeamCustomFieldOrder) =>
    api.put<TeamCustomField[]>(`${teamPath(id)}/custom-fields/order`, data),
  addStation: (id: number, memberId: number, data: TeamStationFields) =>
    api.post<TeamStationResponse>(`${memberPath(id, memberId)}/stations`, data),
  updateStation: (id: number, memberId: number, stationId: number, data: TeamStationFields & TeamVersion) =>
    api.patch<TeamStationResponse>(`${memberPath(id, memberId)}/stations/${stationId}`, data),
  removeStation: (id: number, memberId: number, stationId: number, version: number) =>
    api.delete(`${memberPath(id, memberId)}/stations/${stationId}`, { data: { version } }),
  // Member equipment: each item has its own version. A removal that a station uses is refused (409) unless unlinkStations.
  addEquipment: (id: number, memberId: number, data: TeamEquipmentFields & { category: TeamEquipmentCategory; make_model: string }) =>
    api.post<TeamEquipmentResponse>(`${memberPath(id, memberId)}/equipment`, data),
  updateEquipment: (id: number, memberId: number, itemId: number, data: TeamEquipmentFields & TeamVersion) =>
    api.patch<TeamEquipmentResponse>(`${memberPath(id, memberId)}/equipment/${itemId}`, data),
  removeEquipment: (id: number, memberId: number, itemId: number, version: number, unlinkStations: boolean) =>
    api.delete(`${memberPath(id, memberId)}/equipment/${itemId}`, { data: { version, unlink_stations: unlinkStations } }),
  // Station tests: each answers with the station as it now reads (readiness worked out again).
  addStationTest: (id: number, memberId: number, stationId: number, data: TeamStationTestFields & { combination_id: number }) =>
    api.post<TeamStationResponse>(`${memberPath(id, memberId)}/stations/${stationId}/tests`, data),
  updateStationTest: (id: number, memberId: number, stationId: number, testId: number, data: TeamStationTestFields & TeamVersion) =>
    api.patch<TeamStationResponse>(`${memberPath(id, memberId)}/stations/${stationId}/tests/${testId}`, data),
  reviewStationTest: (id: number, memberId: number, stationId: number, testId: number, version: number) =>
    api.post<TeamStationResponse>(`${memberPath(id, memberId)}/stations/${stationId}/tests/${testId}/review`, { version }),
  removeStationTest: (id: number, memberId: number, stationId: number, testId: number, version: number) =>
    api.delete<TeamStationResponse>(`${memberPath(id, memberId)}/stations/${stationId}/tests/${testId}`, { data: { version } }),
  // Issued items: each call takes the record's version, as every Staff tab action does.
  addIssuedItem: (id: number, memberId: number, data: TeamIssuedItemFields & TeamVersion & { kind: TeamIssuedItemKind }) =>
    api.post<TeamIssuedItemResult>(`${memberPath(id, memberId)}/issued-items`, data),
  updateIssuedItem: (id: number, memberId: number, itemId: number, data: TeamIssuedItemFields & TeamVersion) =>
    api.patch<TeamIssuedItemResult>(`${memberPath(id, memberId)}/issued-items/${itemId}`, data),
  returnIssuedItem: (id: number, memberId: number, itemId: number, data: TeamVersion & { returned_on: string }) =>
    api.post<TeamIssuedItemResult>(`${memberPath(id, memberId)}/issued-items/${itemId}/return`, data),
  removeIssuedItem: (id: number, memberId: number, itemId: number, version: number) =>
    api.delete<TeamIssuedItemResult>(`${memberPath(id, memberId)}/issued-items/${itemId}`, { data: { version } }),
  // ========== TRAINING ==========
  training: (id: number) => api.get<TeamTrainingList>(`${teamPath(id)}/training`),
  chooseTrainingStart: (id: number, data: TeamVersion & { start: TeamTrainingStart; reason?: string | null }) =>
    api.put<TeamTrainingList>(`${teamPath(id)}/training/start`, data),
  addTrainingRequirement: (id: number, data: { course_key?: string; course_id?: number; level?: string | null; required?: boolean }) =>
    api.post<TeamTrainingRequirement>(`${teamPath(id)}/training/requirements`, data),
  orderTrainingRequirements: (id: number, ids: number[]) =>
    api.put<TeamTrainingList>(`${teamPath(id)}/training/requirements/order`, { ids }),
  addTaskBookTasks: (id: number) => api.post<TeamTrainingList>(`${teamPath(id)}/training/requirements/task-book-tasks`),
  updateTrainingRequirement: (id: number, rowId: number, data: TeamVersion & {
    required?: boolean; level?: string | null; accepts?: { course_key?: string; course_id?: number }[];
  }) =>
    api.patch<TeamTrainingRequirement>(`${teamPath(id)}/training/requirements/${rowId}`, data),
  removeTrainingRequirement: (id: number, rowId: number, version: number) =>
    api.delete<TeamVersion>(`${teamPath(id)}/training/requirements/${rowId}`, { data: { version } }),
  addTrainingCourse: (id: number, data: TeamTrainingOwnCourseFields) =>
    api.post<TeamTrainingOwnCourse>(`${teamPath(id)}/training/courses`, data),
  updateTrainingCourse: (id: number, courseId: number, data: Partial<TeamTrainingOwnCourseFields> & TeamVersion) =>
    api.patch<TeamTrainingOwnCourse>(`${teamPath(id)}/training/courses/${courseId}`, data),
  archiveTrainingCourse: (id: number, courseId: number, version: number) =>
    api.post<TeamTrainingOwnCourse>(`${teamPath(id)}/training/courses/${courseId}/archive`, { version }),
  memberTraining: (id: number, memberId: number) => api.get<TeamMemberTraining>(`${memberPath(id, memberId)}/training`),
  addTrainingRecord: (id: number, memberId: number, data: TeamTrainingRecordFields & TeamVersion & { course_key?: string; course_id?: number }) =>
    api.post<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training`, data),
  updateTrainingRecord: (id: number, memberId: number, recordId: number, data: TeamTrainingRecordFields & TeamVersion) =>
    api.patch<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training/${recordId}`, data),
  checkTrainingRecord: (id: number, memberId: number, recordId: number, version: number) =>
    api.post<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training/${recordId}/check`, { version }),
  checkAllTraining: (id: number, memberId: number, version: number) =>
    api.post<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training/check-all`, { version }),
  removeTrainingRecord: (id: number, memberId: number, recordId: number, version: number) =>
    api.delete<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training/${recordId}`, { data: { version } }),
  /** A new record and its certificate in one request: a refused file adds no record. */
  addTrainingRecordWithCertificate: (id: number, memberId: number, file: File,
    data: TeamTrainingRecordFields & TeamVersion & { course_key?: string; course_id?: number }) => {
    const form = new FormData();
    form.append('file', file);
    form.append('data', JSON.stringify(data));
    return api.post<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training/with-certificate`, form, { headers: multipart });
  },
  /** Attach a certificate to a record, or replace the one it has. */
  putTrainingCertificate: (id: number, memberId: number, recordId: number, file: File, version: number) => {
    const form = new FormData();
    form.append('file', file);
    form.append('version', String(version));
    return api.post<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training/${recordId}/certificate`, form, { headers: multipart });
  },
  removeTrainingCertificate: (id: number, memberId: number, recordId: number, version: number) =>
    api.delete<TeamTrainingRecordResult>(`${memberPath(id, memberId)}/training/${recordId}/certificate`, { data: { version } }),
  /** The certificate's bytes as a blob: the route needs the sign-in header, so a plain link cannot be used. */
  downloadTrainingCertificate: (id: number, memberId: number, recordId: number) =>
    api.get<Blob>(`${memberPath(id, memberId)}/training/${recordId}/certificate`, { responseType: 'blob' }),
  signTrainingLevel: (id: number, memberId: number, data: Required<Pick<TeamTrainingLevelFields, 'signed_on' | 'outcome'>>
    & TeamTrainingLevelFields & TeamVersion & { level: string }) =>
    api.post<TeamTrainingLevelResult>(`${memberPath(id, memberId)}/training/levels`, data),
  updateTrainingLevel: (id: number, memberId: number, levelId: number, data: TeamTrainingLevelFields & TeamVersion) =>
    api.patch<TeamTrainingLevelResult>(`${memberPath(id, memberId)}/training/levels/${levelId}`, data),
  removeTrainingLevel: (id: number, memberId: number, levelId: number, version: number) =>
    api.delete<TeamTrainingLevelResult>(`${memberPath(id, memberId)}/training/levels/${levelId}`, { data: { version } }),
  // The search travels as one JSON parameter: lines of parts are not flat query values.
  stationSearch: (id: number, search: TeamStationSearch) =>
    api.get<TeamStationSearchResponse>(`${teamPath(id)}/roster/station-search`, { params: { q: JSON.stringify(search) } }),
  // Saved roster views: roster staff only; a view is the team's, run live by whoever opens it.
  savedViews: (id: number) => api.get<TeamSavedViewList>(`${teamPath(id)}/roster/views`),
  saveView: (id: number, data: TeamSavedViewFields) => api.post<TeamSavedView>(`${teamPath(id)}/roster/views`, data),
  changeView: (id: number, viewId: number, data: Partial<TeamSavedViewFields> & TeamVersion) =>
    api.patch<TeamSavedView>(`${teamPath(id)}/roster/views/${viewId}`, data),
  deleteView: (id: number, viewId: number, version: number) =>
    api.delete(`${teamPath(id)}/roster/views/${viewId}`, { data: { version } }),
  updateMembership: (id: number, memberId: number, data: TeamMembershipUpdate) => api.patch<TeamMemberResponse>(`${memberPath(id, memberId)}/membership`, data),
  issueNumber: (id: number, memberId: number, data: TeamNumberUpdate) => api.post<TeamNumberResponse>(`${memberPath(id, memberId)}/unit-number`, data),
  clearNumber: (id: number, memberId: number, data: TeamVersion) => api.delete<TeamNumberResponse>(`${memberPath(id, memberId)}/unit-number`, { data }),
  createAppointment: (id: number, memberId: number, data: TeamAppointmentCreate) => api.post<TeamRecordVersion>(`${memberPath(id, memberId)}/appointments`, data),
  endAppointment: (id: number, memberId: number, appointmentId: number, data: TeamAppointmentEnd) => api.post<TeamRecordVersion>(`${memberPath(id, memberId)}/appointments/${appointmentId}/end`, data),
  approveAppointment: (id: number, memberId: number, appointmentId: number, data: TeamVersion) => api.post<TeamRecordVersion>(`${memberPath(id, memberId)}/appointments/${appointmentId}/approve`, data),
  declineAppointment: (id: number, memberId: number, appointmentId: number, data: TeamVersion) => api.post<TeamRecordVersion>(`${memberPath(id, memberId)}/appointments/${appointmentId}/decline`, data),
  addAssignment: (id: number, memberId: number, data: TeamAssignmentCreate) => api.post<TeamRecordVersion>(`${memberPath(id, memberId)}/units`, data),
  updateAssignment: (id: number, memberId: number, assignmentId: number, data: TeamAssignmentUpdate) => api.patch<TeamRecordVersion>(`${memberPath(id, memberId)}/units/${assignmentId}`, data),
  removeAssignment: (id: number, memberId: number, assignmentId: number, data: TeamVersion) => api.delete<TeamRecordVersion>(`${memberPath(id, memberId)}/units/${assignmentId}`, { data }),
  updateStaffNote: (id: number, memberId: number, data: TeamNoteUpdate) => api.patch<TeamVersion>(`${memberPath(id, memberId)}/staff-note`, data),
  requestChange: (id: number, memberId: number, data: TeamChangeCreate) => api.post<TeamChangeResponse>(`${memberPath(id, memberId)}/change-requests`, data),
  changeRequests: (id: number) => api.get<TeamChangeResponse[]>(`${teamPath(id)}/change-requests`),
  withdrawChange: (id: number, memberId: number, changeId: number) => api.post<TeamChangeResponse>(`${memberPath(id, memberId)}/change-requests/${changeId}/withdraw`),
  approveChange: (id: number, memberId: number, changeId: number, data: TeamChangeDecision) => api.post<TeamChangeResponse>(`${memberPath(id, memberId)}/change-requests/${changeId}/approve`, data),
  declineChange: (id: number, memberId: number, changeId: number) => api.post<TeamChangeResponse>(`${memberPath(id, memberId)}/change-requests/${changeId}/decline`),
  /** delete_training: also delete the former member's training records, level sign-offs and certificates. */
  clearContact: (id: number, memberId: number, data: TeamVersion & { delete_training?: boolean }) =>
    api.post<TeamMemberResponse>(`${memberPath(id, memberId)}/clear-contact`, data),
  history: (id: number, params?: TeamHistoryParams) => api.get<TeamHistoryResponse>(`${teamPath(id)}/history`, { params }),
  confirmMember: (id: number, memberId: number, version: number) => api.post<TeamConfirmResponse>(`${memberPath(id, memberId)}/confirm`, { version }),
  recordFollowUp: (id: number, memberId: number, data: TeamFollowUpCreate) => api.post<TeamFollowUpResult>(`${memberPath(id, memberId)}/follow-ups`, data),
  attention: (id: number) => api.get<{ items: TeamAttentionItem[] }>(`${teamPath(id)}/attention`),
  createApplication: (id: number, data: TeamApplicationInput) => api.post<TeamApplicationResponse>(`${teamPath(id)}/applications`, data),
  myApplication: (id: number) => api.get<TeamApplicationResponse>(`${teamPath(id)}/applications/mine`),
  updateApplication: (id: number, data: TeamApplicationUpdate) => api.patch<TeamApplicationResponse>(`${teamPath(id)}/applications/mine`, data),
  submitApplication: (id: number, data: TeamApplicationSubmit) => api.post<TeamApplicationResponse>(`${teamPath(id)}/applications/mine/submit`, data),
  withdrawApplication: (id: number, version: number) => api.post<TeamApplicationResponse>(`${teamPath(id)}/applications/mine/withdraw`, { version }),
  applications: (id: number) => api.get<TeamApplicationSummary[]>(`${teamPath(id)}/applications`),
  application: (id: number, applicationId: number) => api.get<TeamApplicationResponse>(`${teamPath(id)}/applications/${applicationId}`),
  approveApplication: (id: number, applicationId: number, data: TeamApplicationApprove) => api.post<TeamApplicationResponse>(`${teamPath(id)}/applications/${applicationId}/approve`, data),
  declineApplication: (id: number, applicationId: number, data: TeamApplicationDecline) => api.post<TeamApplicationResponse>(`${teamPath(id)}/applications/${applicationId}/decline`, data),
};

// ========== TEAMS LIBRARY ==========
// Mirrors backend/app/schemas.py "Library" and routers/teams_library.py. Dates are
// calendar days ("2026-12-09"); timestamps come from the server in UTC.
export interface LibraryReference {
  id: number;
  title: string;
  organization: string;
  url: string;
  category: string;
  edition: string | null;
  published_on: string | null;
  last_reviewed_on: string | null;
  applies_to: string[];
  description: string | null;
  status: string;
  superseded_by_id: number | null;
  /** A site admin retired it; only a team that pinned it earlier still shows it. */
  retired: boolean;
  updated_at: string | null;
  version: number;
}
export interface LibraryReferenceInput {
  title: string;
  organization: string;
  url: string;
  category: string;
  edition: string | null;
  published_on: string | null;
  last_reviewed_on: string | null;
  applies_to: string[];
  description: string | null;
  status: string;
  superseded_by_id: number | null;
}
export type TeamLibraryItemKind = 'file' | 'link' | 'page' | 'reference';
export type TeamLibraryStatus = 'draft' | 'adopted' | 'superseded';
export type TeamLibraryVisibility = 'public' | 'members' | 'staff';
export interface TeamLibraryPerson {
  membership_id: number;
  name: string | null;
  callsign: string | null;
}
export interface TeamLibraryFileSummary {
  id: number;
  file_name: string;
  content_type: string;
  size: number;
  uploaded_at: string;
  is_current: boolean;
  /** Only in an item's file history (editors). */
  uploaded_by?: string | null;
}
/** The version in force of a page or file, and who agreed to it. */
export interface TeamLibraryAdoption {
  version_id: number;
  number: number;
  /** Null when it was adopted before versions were kept. */
  adopted_at: string | null;
  effective_on: string | null;
  approved_by: string | null;
  adopted_by: string | null;
}
export interface TeamLibraryItem {
  id: number;
  /** Library editors only; null for everyone else. Every change needs it. */
  version: number | null;
  kind: TeamLibraryItemKind;
  title: string;
  category: string;
  description: string | null;
  url: string | null;
  /** The pinned shared reference, for a reference item. */
  reference: LibraryReference | null;
  edition: string | null;
  effective_on: string | null;
  review_on: string | null;
  /** Sent only to viewers who may see the team's directory. */
  owner: TeamLibraryPerson | null;
  deputy: TeamLibraryPerson | null;
  status: TeamLibraryStatus;
  superseded_by_id: number | null;
  visibility: TeamLibraryVisibility;
  sort_order: number;
  file: TeamLibraryFileSummary | null;
  created_at: string;
  updated_at: string | null;
  adoption: TeamLibraryAdoption | null;
  /** Library editors only; null for everyone else. */
  has_draft: boolean | null;
  confirm_requested: boolean | null;
  /** The viewer's own "read and understood", when they are asked for it. */
  confirmation: { confirmed_at: string | null; number: number | null; recorded_by: string | null } | null;
  actions: {
    edit: boolean; delete: boolean; replace_file: boolean; see_history: boolean;
    adopt: boolean; confirm: boolean; see_confirmations: boolean;
  };
}
export interface TeamLibraryList {
  items: TeamLibraryItem[];
  may_edit: boolean;
}
export interface TeamLibraryPageVersionSummary {
  id: number;
  saved_at: string;
  saved_by: string | null;
  is_current: boolean;
}
export interface TeamLibraryPageVersion extends TeamLibraryPageVersionSummary {
  body: string;
}
export interface TeamLibraryItemDetail extends TeamLibraryItem {
  guide_kits?: TeamAssetRef[] | null;
  body: string | null;
  /** History, for library editors only, newest first. */
  page_versions: TeamLibraryPageVersionSummary[] | null;
  files: TeamLibraryFileSummary[] | null;
  /** Library editors only: the change waiting beside the version in force, and the versions it replaced. */
  draft: {
    number: number; body: string | null; file: TeamLibraryFileSummary | null; updated_at: string; updated_by: string | null;
  } | null;
  earlier: (TeamLibraryAdoption & { file: TeamLibraryFileSummary | null })[] | null;
}
/** Which teammates have confirmed reading the version in force. people is null for a viewer without the directory. */
export interface TeamLibraryConfirmations {
  version_id: number;
  number: number;
  confirmed: number;
  not_confirmed: number;
  people: {
    member: TeamLibraryPerson; confirmed_at: string | null; number: number | null; recorded_by: string | null; may_record: boolean;
  }[] | null;
}
/** What every kind of item has; sent as the upload form's `data` and inside a link, page or pin. */
export interface TeamLibraryItemFields {
  title: string;
  category: string;
  description: string | null;
  edition: string | null;
  effective_on: string | null;
  review_on: string | null;
  owner_membership_id: number | null;
  deputy_membership_id: number | null;
  status: TeamLibraryStatus;
  superseded_by_id: number | null;
  visibility: TeamLibraryVisibility;
}
export type TeamLibraryItemCreate = TeamLibraryItemFields & (
  | { kind: 'link'; url: string }
  | { kind: 'page'; body: string }
  | { kind: 'reference'; reference_id: number }
);
export type TeamLibraryItemUpdate = Partial<TeamLibraryItemFields> & TeamVersion
  & { url?: string; body?: string; confirm_requested?: boolean };

// ========== TEAM LOCATIONS (backend routers/teams_locations.py) ==========
// The places a team supports or works from. Team staff read every location with its address, coordinates, notes and
// extra columns; a member reads the supported ones by name and type, and the server sends nothing more.
export type TeamLocationType = 'eoc' | 'ema_office' | 'shelter' | 'pod' | 'staging' | 'hospital' | 'fire_station'
  | 'warming_cooling' | 'repeater_site' | 'other';
export interface TeamLocation extends TeamVersion {
  id: number;
  name: string;
  location_type: TeamLocationType;
  is_supported: boolean;
  archived: boolean;
  /** Staff only; null for a member. */
  address: string | null;
  coordinates: string | null;
  notes: string | null;
  details: Record<string, string> | null;
  backup_power: TeamBackupPower | null;
  radio_position: string | null;
  antenna_options: string | null;
  installed_radio: string | null;
  /** What works by radio from here, empty when not stated. A member reads it for a supported location. */
  radio_capabilities: SiteRadioLine[];
  shares_station: boolean | null;
  created_at: string | null;
  updated_at: string | null;
}
/** One thing that works by radio from a place, and its last test (backend app/teams/site_radio.py). */
export interface SiteRadioLine {
  band: string;
  mode: string;
  function: TeamStationFunction | null;
  path: TeamStationPath | null;
  tested_on: string | null;
  result: TeamStationTestResult | null;
}
export interface SiteRadio { lines: SiteRadioLine[]; backup_power: TeamBackupPower | null; shares_station: boolean | null }
export type TeamBackupPower = 'none' | 'generator_spot' | 'generator_inlet' | 'fixed';
export interface TeamLocationList {
  locations: TeamLocation[];
  may_manage: boolean;
  may_see_details: boolean;
  archived_count: number;
}
export interface TeamLocationChoice { id: number; name: string; location_type: TeamLocationType }
export interface TeamLocationFields {
  name: string;
  location_type: TeamLocationType;
  address: string | null;
  coordinates: string | null;
  notes: string | null;
  details: Record<string, string> | null;
  is_supported: boolean;
  backup_power: TeamBackupPower | null;
  radio_position: string | null;
  antenna_options: string | null;
  installed_radio: string | null;
  radio_capabilities: SiteRadioLine[];
  shares_station: boolean | null;
}
export type TeamLocationImportStatus = 'new' | 'already_on_list' | 'repeated';
export interface TeamLocationImportPreview {
  rows: { name: string; status: TeamLocationImportStatus }[];
  new: number;
  already_on_list: number;
  repeated: number;
}
export interface TeamLocationImportResult { added: number; already_on_list: number; repeated: number }
const locationPath = (teamId: number, locationId: number) => `${teamPath(teamId)}/locations/${locationId}`;
export const teamLocationApi = {
  template: (teamId: number, example: boolean) =>
    api.get<Blob>(`${teamPath(teamId)}/locations/template.csv`, { params: { example }, responseType: 'blob' }),
  list: (teamId: number, includeArchived = false) =>
    api.get<TeamLocationList>(`${teamPath(teamId)}/locations`, { params: includeArchived ? { include_archived: true } : {} }),
  add: (teamId: number, data: Partial<TeamLocationFields> & Pick<TeamLocationFields, 'name'>) =>
    api.post<TeamLocation>(`${teamPath(teamId)}/locations`, data),
  update: (teamId: number, locationId: number, data: Partial<TeamLocationFields> & TeamVersion) =>
    api.patch<TeamLocation>(locationPath(teamId, locationId), data),
  archive: (teamId: number, locationId: number, version: number) =>
    api.post<TeamLocation>(`${locationPath(teamId, locationId)}/archive`, { version }),
  restore: (teamId: number, locationId: number, version: number) =>
    api.post<TeamLocation>(`${locationPath(teamId, locationId)}/restore`, { version }),
  // An agency's spreadsheet read into rows of text, for the import dialog to map. Nothing is saved.
  readFile: (teamId: number, file: File, sheet?: string) => {
    const form = new FormData();
    form.append('file', file);
    if (sheet) form.append('sheet', sheet);
    return api.post<{ sheets: string[]; sheet: string | null; rows: string[][]; truncated: boolean }>(
      `${teamPath(teamId)}/locations/read-file`, form, { headers: { 'Content-Type': 'multipart/form-data' } });
  },
  previewImport: (teamId: number, items: Partial<TeamLocationFields>[]) =>
    api.post<TeamLocationImportPreview>(`${teamPath(teamId)}/locations/import/preview`, { items }),
  importLocations: (teamId: number, items: Partial<TeamLocationFields>[]) =>
    api.post<TeamLocationImportResult>(`${teamPath(teamId)}/locations/import`, { items }),
};

// ========== TEAM COVERAGE (backend routers/teams_coverage.py) ==========
// Which of the team's locations reached each other, worked out by the server
// from the team's nets and the results typed in.
export type CoverageResult = 'two_way' | 'heard' | 'heard_by' | 'not_reached';
export type CoverageStatus = 'hub' | 'repeater' | 'two_way' | 'relay' | 'one_way' | 'no_path' | 'untested' | 'tested';
export interface CoverageRadio { callsign: string | null; radio_placement: string | null; radio_model: string | null; power: string | null }
export interface CoveragePath {
  to_kind: 'location' | 'site' | 'station' | 'outside' | 'repeater';
  to_location_id: number | null;
  to_name: string;
  channel: string | null;
  /** The server’s case-folded channel for grouping results. */
  channel_key?: string;
  result: CoverageResult;
  tested_on: string;
  net_id: number | null;
  net_name: string | null;
  /** Set for a result typed in. */
  entry_id: number | null;
  source: string | null;
  radios: CoverageRadio[];
  /** Staff only. */
  note: string | null;
}
export interface CoverageLocation {
  id: number;
  name: string;
  location_type: TeamLocationType;
  is_supported: boolean;
  status: CoverageStatus;
  last_tested: string | null;
  relays: string[];
  paths: CoveragePath[];
  /** Staff only. */
  coordinates: string | null;
  /** The server rounds positions for members. */
  position: { lat: number; lon: number; approximate: boolean } | null;
}
export interface TeamCoverageData { locations: CoverageLocation[]; has_hub: boolean; may_manage: boolean; may_see_details: boolean }
export interface CoverageNet {
  id: number;
  name: string;
  date: string;
  sites: { id: number; name: string; location: string | null; site_type: string; team_location_id: number | null; suggested_location_id: number | null }[];
}
export type CoverageSiteMatch = { site_id: number; location_id?: number | null; add?: boolean };
export interface CoverageEntryFields extends Omit<CoverageRadio, 'callsign'> {
  from_location_id: number;
  to_location_id: number | null;
  to_text: string | null;
  channel: string | null;
  result: CoverageResult;
  tested_on: string;
  source: string | null;
  note: string | null;
}
export interface CoverageEntry extends CoverageEntryFields, TeamVersion { id: number }
const coveragePath = (teamId: number) => `${teamPath(teamId)}/coverage`;
export const teamCoverageApi = {
  get: (teamId: number) => api.get<TeamCoverageData>(coveragePath(teamId)),
  nets: (teamId: number) => api.get<CoverageNet[]>(`${coveragePath(teamId)}/nets`),
  match: (teamId: number, netId: number, matches: CoverageSiteMatch[]) => api.put<CoverageNet>(`${coveragePath(teamId)}/nets/${netId}`, { matches }),
  results: (teamId: number) => api.get<CoverageEntry[]>(`${coveragePath(teamId)}/results`),
  add: (teamId: number, data: CoverageEntryFields) => api.post<CoverageEntry>(`${coveragePath(teamId)}/results`, data),
  update: (teamId: number, id: number, data: CoverageEntryFields & TeamVersion) => api.put<CoverageEntry>(`${coveragePath(teamId)}/results/${id}`, data),
  remove: (teamId: number, id: number, version: number) => api.delete(`${coveragePath(teamId)}/results/${id}`, { params: { version } }),
};

// ========== COUNTY INFORMATION SHEETS (backend routers/teams_county_sheets.py) ==========
/** What no other record holds. Empty means not stated. */
export interface CountySheetFields { website: string; meetings: string; meeting_link: string; other_nets: string; repeaters: string; events: string }
export interface SectionCountyFields extends CountySheetFields {
  ec: string; alternate: string; contact: string; agencies: string; eoc_radio: SiteRadio; post_offices?: PostOffice[]; stations?: TeamOwnStation[];
}
export type CountyMissing = 'ec' | 'alternate' | 'nets' | 'repeaters' | 'eoc_radio' | 'confirmed';
export interface CountySheetBase {
  team_id: number;
  team_name: string;
  /** Null: the team doesn't share its leadership. */
  leaders: TeamSectionPerson[] | null;
  agencies: string[];
  nets: { id: number; name: string; when: string; frequencies: string[] }[];
  /** The team's supported EOCs. Null: the team doesn't share what they can work. */
  eocs: (SiteRadio & { name: string })[] | null;
  fields: CountySheetFields;
  team_callsign?: string | null;
  stations?: TeamOwnStation[];
  post_offices?: PostOffice[];
  confirmed_at: string | null;
  missing: CountyMissing[];
  /** 0 until the first save. */
  version: number;
}
export interface CountySheet extends CountySheetBase { may_edit: boolean; shared: boolean }
export interface SectionCountyRow {
  /** Null for a linked team that isn't on the section's list. */
  id: number | null;
  version: number | null;
  name: string;
  vacant: boolean;
  team_id: number | null;
  team_name: string | null;
  source: 'team' | 'section' | 'not_shared';
  section_fields: SectionCountyFields | null;
  sheet: CountySheetBase | null;
  confirmed_at: string | null;
  missing: CountyMissing[];
  /** Months of figures the section typed in, which removing the county deletes. */
  typed_months: number;
}
export interface SectionDirectory { counties: SectionCountyRow[]; may_edit: boolean }
/** fields null: leave what the section wrote down as it is. */
export interface SectionCountyChange { name: string; team_id: number | null; vacant: boolean; fields: SectionCountyFields | null }

export const countySheetApi = {
  get: (teamId: number) => api.get<CountySheet>(`${teamPath(teamId)}/county-sheet`),
  save: (teamId: number, data: TeamVersion & { fields?: CountySheetFields; confirm?: boolean }) => api.put<CountySheet>(`${teamPath(teamId)}/county-sheet`, data),
  counties: (sectionId: number) => api.get<SectionDirectory>(`${teamPath(sectionId)}/counties`),
  workbook: (sectionId: number) => api.get<Blob>(`${teamPath(sectionId)}/counties/workbook`, { responseType: 'blob' }),
  addCounty: (sectionId: number, data: SectionCountyChange) => api.post<SectionDirectory>(`${teamPath(sectionId)}/counties`, data),
  changeCounty: (sectionId: number, id: number, data: SectionCountyChange & TeamVersion) => api.put<SectionDirectory>(`${teamPath(sectionId)}/counties/${id}`, data),
  removeCounty: (sectionId: number, id: number, version: number) => api.delete(`${teamPath(sectionId)}/counties/${id}`, { params: { version } }),
};

// ========== TEAM EQUIPMENT (backend routers/teams_assets.py) ==========
export type TeamAssetCategory = 'radio' | 'antenna' | 'power' | 'kit' | 'computer' | 'cable' | 'other';
export type TeamAssetCondition = 'good' | 'fair' | 'needs_repair' | 'out_of_service' | 'unknown';
export type TeamAssetStatus = 'in_service' | 'out_for_repair' | 'missing';
export interface TeamAssetRef { id: number; name: string }
// ---------- Custody (backend teams/custody.py, routers/teams_custody.py) ----------
export type TeamAssignmentKind = 'location' | 'member' | 'in_kit' | 'out_for_repair' | 'missing';
export type TeamAckMethod = 'in_app' | 'phone' | 'in_person' | 'paper';
/** One assignment: who or where. member is the holder, the repair liaison, or who follows up a missing item;
 * place is "Other place" text or the repair destination; kit is the kit, or the kit a missing item is expected back in.
 * A name the viewer may not read is left out. */
export interface TeamAssetAssignment {
  kind: TeamAssignmentKind;
  member: TeamLibraryPerson | null;
  location_id: number | null;
  location_name: string | null;
  location_archived: boolean;
  place: string | null;
  /** A place is recorded but this viewer may not read it. */
  place_hidden?: boolean;
  kit: TeamAssetRef | null;
  since: string | null;
}
/** The current handoff's terms, for custody staff and the holder only. */
export interface TeamAssetCustodyTerms {
  purpose: string | null;
  due_on: string | null;
  ongoing: boolean;
  review_on: string | null;
  overdue_since: string | null;
  expected_return_on: string | null;
  acknowledgment: TeamAckMethod | null;
  acknowledged_at: string | null;
  acknowledgment_pending: boolean;
  last_confirmed_at: string | null;
  last_confirmed: TeamAssetAssignment | null;
  from_register: boolean;
}
export interface TeamAssetActions {
  see_maintenance: boolean;
  manage_maintenance: boolean;
  see_maintenance_history: boolean;
  edit: boolean;
  retire: boolean;
  restore: boolean;
  /** Read the acquisition fields and the ownership history; record ownership events, documents and donations. */
  see_ownership: boolean;
  manage_ownership: boolean;
  checkout: boolean;
  transfer: boolean;
  return_item: boolean;
  to_repair: boolean;
  from_repair: boolean;
  mark_missing: boolean;
  found: boolean;
  correct: boolean;
  acknowledge: boolean;
  record_acknowledgment: boolean;
  report_problem: boolean;
  see_custody: boolean;
}
export interface TeamCustodyManifestItem { id: number; name: string; parent_id?: number | null; kind?: string | null; kit_id?: number | null }
export interface TeamCustodyManifest {
  present: TeamCustodyManifestItem[];
  away: TeamCustodyManifestItem[];
  came_back: number[] | null;
  not_back: number[];
  damaged: number[];
}
export type TeamCustodyEventKind = 'initial' | 'checkout' | 'transfer' | 'return' | 'to_repair' | 'from_repair' | 'missing'
  | 'found' | 'correction' | 'problem';
export interface TeamCustodyEvent {
  id: number;
  kind: TeamCustodyEventKind;
  asset: TeamAssetRef;
  /** Set when the row is a kit's handoff this item moved with. */
  via_kit: TeamAssetRef | null;
  from_assignment: TeamAssetAssignment | null;
  to_assignment: TeamAssetAssignment | null;
  happened_at: string;
  recorded_at: string;
  recorded_by: string | null;
  purpose: string | null;
  due_on: string | null;
  ongoing: boolean;
  review_on: string | null;
  expected_return_on: string | null;
  acknowledgment: TeamAckMethod | null;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  condition: TeamAssetCondition | null;
  note: string | null;
  manifest: TeamCustodyManifest | null;
  corrects_event_id: number | null;
  corrected_by_event_id: number | null;
  from_register: boolean;
}
export interface TeamCustodyEventList { events: TeamCustodyEvent[]; own_rows_only: boolean }
export interface TeamCustodyResult { asset: TeamAssetDetail; event: TeamCustodyEvent }
/** Where an item goes: a place (a team location or "Other place" text), a member, or inside a kit. */
export interface TeamCustodyPlace {
  kind: 'location' | 'member' | 'in_kit';
  membership_id?: number | null;
  location_id?: number | null;
  place?: string | null;
  kit_id?: number | null;
}
/** Every custody write: the item's version, a retry key, and when it really happened (now when left out). */
export interface TeamCustodyBase extends TeamVersion {
  request_id: string;
  happened_at?: string | null;
  note?: string | null;
  condition?: TeamAssetCondition | null;
  acknowledgment?: 'phone' | 'in_person' | 'paper' | null;
}
export interface TeamCustodyTerms {
  purpose?: string | null;
  due_on?: string | null;
  ongoing?: boolean;
  review_on?: string | null;
}
export interface TeamAsset extends TeamVersion {
  maintenance: { state: 'tasks' | 'not_reviewed' | 'no_scheduled_maintenance'; due: boolean } | null;
  id: number;
  name: string;
  category: TeamAssetCategory;
  make: string | null;
  model: string | null;
  asset_tag: string | null;
  /** The owner's name and type: every teammate reads it. */
  owner: TeamAssetOwnerRef | null;
  /** Acquisition and value: team administrators and equipment managers only. */
  acquisition: TeamAssetAcquisition | null;
  parent: TeamAssetRef | null;
  content_count: number;
  condition: TeamAssetCondition;
  status: TeamAssetStatus;
  retired: boolean;
  /** Last known holder; for an item in a kit, the outermost kit's holder (named in held_with). */
  holder: TeamLibraryPerson | null;
  held_with: TeamAssetRef | null;
  held_by_membership_id: number | null;
  held_since: string | null;
  /** Free text; the "Other place" when the item is not kept at a location on the team's list. */
  usual_location: string | null;
  /** The place picked from the team's locations. The name is sent only to someone who may read that location. */
  usual_location_id: number | null;
  usual_location_name: string | null;
  usual_location_archived: boolean;
  /** Only for staff and equipment managers. */
  serial_number: string | null;
  held_note: string | null;
  notes: string | null;
  /** The current custody assignment. For an item in a kit, kit_assignment is its outermost kit's (outer_kit). */
  assignment: TeamAssetAssignment | null;
  outer_kit: TeamAssetRef | null;
  kit_assignment: TeamAssetAssignment | null;
  /** Due date, acknowledgment and last confirmation: custody staff and the holder only. */
  custody: TeamAssetCustodyTerms | null;
  held_by_me: boolean;
  /** Custody staff only: the holder has left the team, so it is waiting to be recovered. */
  holder_left: boolean;
  created_at: string;
  updated_at: string | null;
  actions: TeamAssetActions;
}
export interface TeamAssetDetail extends TeamAsset { contents: TeamAsset[] }
export interface TeamAssetList {
  may_see_maintenance: boolean;
  items: TeamAsset[];
  may_edit: boolean;
  may_see_details: boolean;
  holder_choices: TeamLibraryPerson[] | null;
  kits: TeamAssetRef[] | null;
  /** Editors only: the team's locations that are not archived. */
  location_choices: TeamLocationChoice[] | null;
}
export interface TeamAssetFields extends Partial<TeamAssetAcquisitionFields> {
  name: string;
  category: TeamAssetCategory;
  make: string | null;
  model: string | null;
  serial_number: string | null;
  asset_tag: string | null;
  /** Adding only: the first owner, which starts the ownership history. Later it changes by transfer. */
  owner_id?: number | null;
  parent_id: number | null;
  condition: TeamAssetCondition;
  status: TeamAssetStatus;
  held_by_membership_id: number | null;
  held_since: string | null;
  held_note: string | null;
  usual_location: string | null;
  usual_location_id: number | null;
  notes: string | null;
}
export interface TeamAssetFilters {
  category?: string;
  status?: string;
  needs_repair?: boolean;
  overdue?: boolean;
  held_by_me?: boolean;
  q?: string;
}
/** The edit form's fields: not the kit, holder or status, which change only through custody. */
export type TeamAssetEditFields = Omit<TeamAssetFields, 'parent_id' | 'owner_id' | 'status' | 'held_by_membership_id' | 'held_since' | 'held_note'>;
export const teamAssetApi = {
  list: (teamId: number, filters: TeamAssetFilters = {}) =>
    api.get<TeamAssetList>(`${teamPath(teamId)}/assets`, { params: filters }),
  get: (teamId: number, assetId: number) => api.get<TeamAssetDetail>(`${teamPath(teamId)}/assets/${assetId}`),
  add: (teamId: number, data: TeamAssetFields) => api.post<TeamAssetDetail>(`${teamPath(teamId)}/assets`, data),
  update: (teamId: number, assetId: number, data: Partial<TeamAssetEditFields> & TeamVersion) =>
    api.patch<TeamAssetDetail>(`${teamPath(teamId)}/assets/${assetId}`, data),
  retire: (teamId: number, assetId: number, version: number) =>
    api.post<TeamAssetDetail>(`${teamPath(teamId)}/assets/${assetId}/retire`, { version }),
  restore: (teamId: number, assetId: number, version: number) =>
    api.post<TeamAssetDetail>(`${teamPath(teamId)}/assets/${assetId}/restore`, { version }),
};

// ========== TEAM EQUIPMENT OWNERS, OWNERSHIP, DONATIONS (backend routers/teams_ownership.py) ==========
// Owners are a team list. An item's owner changes only by a dated ownership row (acquired, transferred,
// disposed), and a correction is a new row. Money is whole cents. Everything but an owner's name is for
// team administrators and equipment managers.
export type TeamOwnerKind = 'agency' | 'organization' | 'member' | 'other';
export type TeamExemptStatus = 'yes' | 'pending' | 'no';
export type TeamAcquiredHow = 'purchased' | 'donated' | 'grant_funded' | 'on_loan' | 'transferred_in' | 'unknown';
export type TeamInsured = 'yes' | 'no' | 'unknown';
export type TeamOwnershipKind = 'acquired' | 'transferred' | 'disposed';
export type TeamDisposalReason = 'sold' | 'scrapped' | 'returned' | 'given_away' | 'consumed_distributed';
export interface TeamAssetOwnerRef { id: number; name: string; kind: TeamOwnerKind; archived: boolean }
/** The acquisition fields on an item (and what its create and edit forms send). */
export interface TeamAssetAcquisitionFields {
  acquired_how: TeamAcquiredHow | null;
  acquired_on: string | null;
  acquired_from: string | null;
  cost_cents: number | null;
  replacement_value_cents: number | null;
  insured: TeamInsured | null;
  insured_note: string | null;
  funding_source: string | null;
  award_number: string | null;
  federal_share_percent: number | null;
  last_inventory_on: string | null;
}
export interface TeamAssetAcquisition extends TeamAssetAcquisitionFields {
  disposed_on: string | null;
  disposal_reason: string | null;
  /** A grant-funded item whose last physical inventory is missing or over two years old. */
  inventory_overdue: boolean;
}
export interface TeamAssetOwnerFields {
  name: string;
  kind: TeamOwnerKind;
  agency_id: number | null;
  membership_id: number | null;
  is_nonprofit: boolean;
  exempt_501c3: TeamExemptStatus | null;
  exempt_effective_on: string | null;
  ein: string | null;
  address: string | null;
  notes: string | null;
}
export interface TeamAssetOwner extends TeamAssetOwnerRef, Partial<Omit<TeamAssetOwnerFields, 'name' | 'kind'>> {
  /** Items not retired that this owner owns: staff only. */
  asset_count?: number | null;
  version?: number | null;
}
export interface TeamAssetOwnerList {
  owners: TeamAssetOwner[];
  may_manage: boolean;
  may_see_details: boolean;
  archived_count: number;
  agency_choices: TeamAssetRef[] | null;
  member_choices: TeamLibraryPerson[] | null;
}
export interface TeamOwnershipDocument { file_name: string; content_type: string; size: number; uploaded_at: string | null }
export interface TeamDonorRecord { membership_id: number | null; name: string | null; address: string | null }
export interface TeamAssetDonationFields {
  donor_membership_id: number | null;
  donor_name: string | null;
  donor_address: string | null;
  received_on: string;
  description: string;
  condition: string | null;
  stated_value_cents: number | null;
  section_b_signed: boolean;
  stated_500_or_less: boolean;
}
export interface TeamAssetDonation {
  id: number;
  event_id: number;
  asset: TeamAssetRef;
  donor: TeamDonorRecord;
  received_on: string;
  description: string;
  condition: string | null;
  stated_value_cents: number | null;
  owner: TeamAssetOwnerRef | null;
  acknowledgment_sent_on: string | null;
  section_b_signed: boolean;
  stated_500_or_less: boolean;
  /** When Form 8282 is due, if the item was disposed of so that it is; and the day staff marked it filed. */
  form_8282_due_on: string | null;
  form_8282_filed_on: string | null;
  /** The owner is a nonprofit, so an acknowledgment letter can be printed. */
  letter_available: boolean;
  version: number;
}
export interface TeamDonationLetter {
  organization_name: string;
  ein: string | null;
  organization_address: string | null;
  donor_name: string;
  donor_address: string | null;
  received_on: string;
  description: string;
  statement: string;
  /** What the owner's record lacks (EIN, mailing address). */
  missing: string[];
}
export interface TeamOwnershipEvent {
  id: number;
  kind: TeamOwnershipKind;
  corrects_event_id: number | null;
  corrected_by_event_id: number | null;
  from_owner: TeamAssetOwnerRef | null;
  to_owner: TeamAssetOwnerRef | null;
  happened_on: string | null;
  recorded_at: string;
  recorded_by: string | null;
  note: string | null;
  disposal_reason: TeamDisposalReason | null;
  sale_price_cents: number | null;
  document: TeamOwnershipDocument | null;
  from_register: boolean;
  donation: TeamAssetDonation | null;
}
export interface TeamAssetOwnership {
  asset: TeamAssetRef;
  owner: TeamAssetOwnerRef | null;
  disposed: boolean;
  events: TeamOwnershipEvent[];
  owner_choices: TeamAssetOwnerRef[];
  may_manage: boolean;
  restore_blocked: string | null;
  version: number;
}
export interface TeamOwnershipResult { asset: TeamAssetDetail; ownership: TeamAssetOwnership }
export interface TeamOwnershipEventFields {
  kind: TeamOwnershipKind;
  to_owner_id?: number | null;
  happened_on?: string | null;
  note?: string | null;
  disposal_reason?: TeamDisposalReason | null;
  sale_price_cents?: number | null;
}
export interface TeamGiveToTeamFields { version: number; owner_id: number; confirm: true; unlink_stations: boolean }
export const teamOwnerApi = {
  list: (teamId: number, includeArchived = false) =>
    api.get<TeamAssetOwnerList>(`${teamPath(teamId)}/asset-owners`, { params: { include_archived: includeArchived } }),
  add: (teamId: number, data: Partial<TeamAssetOwnerFields> & Pick<TeamAssetOwnerFields, 'name' | 'kind'>) =>
    api.post<TeamAssetOwner>(`${teamPath(teamId)}/asset-owners`, data),
  update: (teamId: number, ownerId: number, data: Partial<TeamAssetOwnerFields> & TeamVersion) =>
    api.patch<TeamAssetOwner>(`${teamPath(teamId)}/asset-owners/${ownerId}`, data),
  archive: (teamId: number, ownerId: number, version: number) =>
    api.post<TeamAssetOwner>(`${teamPath(teamId)}/asset-owners/${ownerId}/archive`, { version }),
  restore: (teamId: number, ownerId: number, version: number) =>
    api.post<TeamAssetOwner>(`${teamPath(teamId)}/asset-owners/${ownerId}/restore`, { version }),
  /** The two CSV reports, as blobs: the routes need the sign-in header. */
  reportByOwner: (teamId: number) =>
    api.get<Blob>(`${teamPath(teamId)}/asset-reports/by-owner`, { responseType: 'blob' }),
  reportDonations: (teamId: number, year?: number) =>
    api.get<Blob>(`${teamPath(teamId)}/asset-reports/donations`, { params: year ? { year } : {}, responseType: 'blob' }),
};
const ownershipPath = (teamId: number, assetId: number) => `${teamPath(teamId)}/assets/${assetId}/ownership`;
export const teamOwnershipApi = {
  history: (teamId: number, assetId: number) => api.get<TeamAssetOwnership>(ownershipPath(teamId, assetId)),
  record: (teamId: number, assetId: number, data: TeamOwnershipEventFields & TeamVersion) =>
    api.post<TeamOwnershipResult>(ownershipPath(teamId, assetId), data),
  correct: (teamId: number, assetId: number, eventId: number, data: TeamOwnershipEventFields & TeamVersion & { note: string }) =>
    api.post<TeamOwnershipResult>(`${ownershipPath(teamId, assetId)}/${eventId}/correction`, data),
  uploadDocument: (teamId: number, assetId: number, eventId: number, file: File) => {
    const form = new FormData();
    form.append('file', file);
    return api.post<TeamOwnershipResult>(`${ownershipPath(teamId, assetId)}/${eventId}/document`, form,
      { headers: { 'Content-Type': 'multipart/form-data' } });
  },
  downloadDocument: (teamId: number, assetId: number, eventId: number) =>
    api.get<Blob>(`${ownershipPath(teamId, assetId)}/${eventId}/document`, { responseType: 'blob' }),
  addDonation: (teamId: number, assetId: number, eventId: number, data: TeamAssetDonationFields) =>
    api.post<TeamAssetDonation>(`${ownershipPath(teamId, assetId)}/${eventId}/donation`, data),
  updateDonation: (teamId: number, assetId: number, eventId: number, data: Partial<TeamAssetDonationFields> & TeamVersion) =>
    api.patch<TeamAssetDonation>(`${ownershipPath(teamId, assetId)}/${eventId}/donation`, data),
  letter: (teamId: number, assetId: number, eventId: number) =>
    api.get<TeamDonationLetter>(`${ownershipPath(teamId, assetId)}/${eventId}/donation/letter`),
  /** `on` left out records today; null clears the date. */
  markAcknowledgmentSent: (teamId: number, assetId: number, eventId: number, version: number, on?: string | null) =>
    api.post<TeamAssetDonation>(`${ownershipPath(teamId, assetId)}/${eventId}/donation/acknowledgment-sent`,
      on === undefined ? { version } : { version, on }),
  markForm8282Filed: (teamId: number, assetId: number, eventId: number, version: number, on?: string | null) =>
    api.post<TeamAssetDonation>(`${ownershipPath(teamId, assetId)}/${eventId}/donation/form-8282-filed`,
      on === undefined ? { version } : { version, on }),
  giveToTeam: (teamId: number, membershipId: number, itemId: number, data: TeamGiveToTeamFields) =>
    api.post<{ asset: TeamAssetRef; donation_id: number }>(
      `${teamPath(teamId)}/members/${membershipId}/equipment/${itemId}/give-to-team`, data),
};

// ========== TEAM EQUIPMENT CUSTODY (backend routers/teams_custody.py) ==========
// Each write carries the item's version (409 when it or anything it moves with changed) and a request_id,
// so a retry returns the first result instead of a second handoff.
const assetPath = (teamId: number, assetId: number) => `${teamPath(teamId)}/assets/${assetId}`;
export const teamCustodyApi = {
  timeline: (teamId: number, assetId: number) => api.get<TeamCustodyEventList>(`${assetPath(teamId, assetId)}/custody`),
  checkout: (teamId: number, assetId: number, data: TeamCustodyBase & TeamCustodyTerms & { membership_id: number }) =>
    api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/checkout`, data),
  transfer: (teamId: number, assetId: number, data: TeamCustodyBase & TeamCustodyTerms & { to: TeamCustodyPlace }) =>
    api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/transfer`, data),
  returnItem: (teamId: number, assetId: number, data: TeamCustodyBase & {
    to: TeamCustodyPlace; came_back?: number[] | null; damaged?: number[]; investigator_membership_id?: number | null;
  }) => api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/return`, data),
  toRepair: (teamId: number, assetId: number, data: TeamCustodyBase & {
    destination: string; liaison_membership_id: number; expected_return_on?: string | null;
  }) => api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/to-repair`, data),
  fromRepair: (teamId: number, assetId: number, data: TeamCustodyBase & TeamCustodyTerms & { to: TeamCustodyPlace }) =>
    api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/from-repair`, data),
  missing: (teamId: number, assetId: number, data: TeamCustodyBase & { investigator_membership_id: number }) =>
    api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/missing`, data),
  found: (teamId: number, assetId: number, data: TeamCustodyBase & TeamCustodyTerms & { to: TeamCustodyPlace }) =>
    api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/found`, data),
  correct: (teamId: number, assetId: number, data: TeamCustodyBase & TeamCustodyTerms & {
    corrects_event_id: number; to: TeamCustodyPlace; note: string;
  }) => api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/correction`, data),
  acknowledge: (teamId: number, assetId: number, method?: TeamAckMethod) =>
    api.post<TeamAssetDetail>(`${assetPath(teamId, assetId)}/acknowledge`, { method: method ?? null }),
  problem: (teamId: number, assetId: number, data: { request_id: string; note: string }) =>
    api.post<TeamCustodyResult>(`${assetPath(teamId, assetId)}/problem`, data),
};

// ========== TEAM SERVED AGENCIES ==========
// Mirrors backend/app/routers/teams_agencies.py. People at an agency are never team members:
// they are on this list only, never on the roster.
export type TeamAgencyKind = 'emergency_management' | 'public_safety' | 'health_hospital' | 'shelter_relief' | 'government' | 'other';
export type TeamAgencyContactRole = 'primary' | 'alternate';
export interface TeamAgencyContact {
  id: number;
  name: string;
  title: string | null;
  contact_role: TeamAgencyContactRole | null;
  /** May activate the team for the agency. */
  may_activate: boolean;
  phone: string | null;
  phone_alt: string | null;
  email: string | null;
  /** Sent only to agency staff (may_see_notes). */
  notes: string | null;
  sort_order: number;
  version: number;
}
export interface TeamAgency {
  id: number;
  name: string;
  kind: TeamAgencyKind;
  /** The agreement, its review date and the notes are sent only to agency staff (may_see_notes). */
  agreement: string | null;
  agreement_review_on: string | null;
  notes: string | null;
  activation_by: string | null;
  mission_scope: string | null;
  reporting_chain: string | null;
  /** The team's people who may accept a request. Null when the viewer may not see the directory. */
  acceptors: { membership_id: number; name: string | null; callsign: string | null }[] | null;
  archived: boolean;
  contacts: TeamAgencyContact[];
  created_at: string;
  updated_at: string | null;
  version: number;
}
export interface TeamAgencyList {
  agencies: TeamAgency[];
  may_manage: boolean;
  may_see_notes: boolean;
  archived_count: number;
}
export interface TeamAgencyFields {
  name: string;
  kind: TeamAgencyKind;
  agreement: string | null;
  agreement_review_on: string | null;
  activation_by: string | null;
  mission_scope: string | null;
  reporting_chain: string | null;
  acceptor_ids: number[];
  notes: string | null;
}
export interface TeamAgencyContactFields {
  name: string;
  title: string | null;
  contact_role: TeamAgencyContactRole | null;
  may_activate: boolean;
  phone: string | null;
  phone_alt: string | null;
  email: string | null;
  notes: string | null;
}
const agencyPath = (teamId: number, agencyId: number) => `${teamPath(teamId)}/agencies/${agencyId}`;
export const teamAgencyApi = {
  list: (teamId: number, includeArchived = false) =>
    api.get<TeamAgencyList>(`${teamPath(teamId)}/agencies`, { params: includeArchived ? { include_archived: true } : {} }),
  add: (teamId: number, data: Partial<TeamAgencyFields> & Pick<TeamAgencyFields, 'name'>) =>
    api.post<TeamAgency>(`${teamPath(teamId)}/agencies`, data),
  update: (teamId: number, agencyId: number, data: Partial<TeamAgencyFields> & TeamVersion) =>
    api.patch<TeamAgency>(agencyPath(teamId, agencyId), data),
  archive: (teamId: number, agencyId: number, version: number) =>
    api.post<TeamAgency>(`${agencyPath(teamId, agencyId)}/archive`, { version }),
  restore: (teamId: number, agencyId: number, version: number) =>
    api.post<TeamAgency>(`${agencyPath(teamId, agencyId)}/restore`, { version }),
  addContact: (teamId: number, agencyId: number, data: Partial<TeamAgencyContactFields> & Pick<TeamAgencyContactFields, 'name'>) =>
    api.post<TeamAgency>(`${agencyPath(teamId, agencyId)}/contacts`, data),
  updateContact: (teamId: number, agencyId: number, contactId: number, data: Partial<TeamAgencyContactFields> & TeamVersion) =>
    api.patch<TeamAgency>(`${agencyPath(teamId, agencyId)}/contacts/${contactId}`, data),
  removeContact: (teamId: number, agencyId: number, contactId: number, version: number) =>
    api.delete<TeamAgency>(`${agencyPath(teamId, agencyId)}/contacts/${contactId}`, { data: { version } }),
  orderContacts: (teamId: number, agencyId: number, ids: number[]) =>
    api.put<TeamAgency>(`${agencyPath(teamId, agencyId)}/contacts/order`, { ids }),
};

// Uploads are multipart. The instance's default JSON content type would turn a form into JSON.
const multipart = { 'Content-Type': 'multipart/form-data' };
export const teamLibraryApi = {
  // ---------- Shared references (public; a site admin in admin mode changes them) ----------
  references: () => api.get<LibraryReference[]>('/teams/library/references'),
  addReference: (data: LibraryReferenceInput) => api.post<LibraryReference>('/teams/library/references', data),
  updateReference: (id: number, data: Partial<LibraryReferenceInput> & TeamVersion) =>
    api.patch<LibraryReference>(`/teams/library/references/${id}`, data),
  retireReference: (id: number, version: number) =>
    api.post<LibraryReference>(`/teams/library/references/${id}/retire`, { version }),
  // ---------- A team's library ----------
  list: (teamId: number) => api.get<TeamLibraryList>(`${teamPath(teamId)}/library`),
  item: (teamId: number, itemId: number) => api.get<TeamLibraryItemDetail>(`${teamPath(teamId)}/library/${itemId}`),
  pageVersion: (teamId: number, itemId: number, versionId: number) =>
    api.get<TeamLibraryPageVersion>(`${teamPath(teamId)}/library/${itemId}/versions/${versionId}`),
  addItem: (teamId: number, data: TeamLibraryItemCreate) =>
    api.post<TeamLibraryItemDetail>(`${teamPath(teamId)}/library`, data),
  addFile: (teamId: number, file: File, data: TeamLibraryItemFields, onProgress?: (percent: number) => void) => {
    const form = new FormData();
    form.append('file', file);
    form.append('data', JSON.stringify(data));
    return api.post<TeamLibraryItemDetail>(`${teamPath(teamId)}/library/files`, form, {
      headers: multipart,
      onUploadProgress: (event) => { if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100)); },
    });
  },
  replaceFile: (teamId: number, itemId: number, file: File, version: number, onProgress?: (percent: number) => void) => {
    const form = new FormData();
    form.append('file', file);
    form.append('version', String(version));
    return api.post<TeamLibraryItemDetail>(`${teamPath(teamId)}/library/${itemId}/file`, form, {
      headers: multipart,
      onUploadProgress: (event) => { if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100)); },
    });
  },
  updateItem: (teamId: number, itemId: number, data: TeamLibraryItemUpdate) =>
    api.patch<TeamLibraryItemDetail>(`${teamPath(teamId)}/library/${itemId}`, data),
  removeItem: (teamId: number, itemId: number, version: number) =>
    api.delete<void>(`${teamPath(teamId)}/library/${itemId}`, { data: { version } }),
  // ---------- Adopted versions ----------
  adopt: (teamId: number, itemId: number, data: TeamVersion & { approved_by: string | null; effective_on: string | null; ask_again: boolean }) =>
    api.post<TeamLibraryItemDetail>(`${teamPath(teamId)}/library/${itemId}/adopt`, data),
  discardDraft: (teamId: number, itemId: number, version: number) =>
    api.delete<TeamLibraryItemDetail>(`${teamPath(teamId)}/library/${itemId}/draft`, { data: { version } }),
  adoptedText: (teamId: number, itemId: number, versionId: number) =>
    api.get<TeamLibraryAdoption & { body: string }>(`${teamPath(teamId)}/library/${itemId}/adopted/${versionId}`),
  // ---------- Read and understood: a member for themselves; staff for a member with no account ----------
  confirm: (teamId: number, itemId: number, versionId: number) =>
    api.post<TeamLibraryItemDetail>(`${teamPath(teamId)}/library/${itemId}/confirm`, { version_id: versionId }),
  confirmations: (teamId: number, itemId: number) =>
    api.get<TeamLibraryConfirmations>(`${teamPath(teamId)}/library/${itemId}/confirmations`),
  recordConfirmation: (teamId: number, itemId: number, membershipId: number, versionId: number) =>
    api.post<TeamLibraryConfirmations>(`${teamPath(teamId)}/library/${itemId}/confirmations/${membershipId}`, { version_id: versionId }),
  /** A file's bytes as a blob: the route needs the sign-in header, so a plain link cannot be used. */
  downloadFile: (teamId: number, itemId: number, fileId: number) =>
    api.get<Blob>(`${teamPath(teamId)}/library/${itemId}/files/${fileId}`, { responseType: 'blob' }),
};

// ========== TEAM ROSTER IMPORT ==========
// Mirrors backend/app/routers/teams_imports.py and app/teams/imports/ (docs/DEVELOPMENT.md "Teams: roster
// import"). What comes back holds values from the uploaded file, so a page keeps them in its own state only.

/** Rows by outcome. A draft counts create, update, skip and unmapped; a committed batch counts created, updated
 * and skipped. `reversal` appears once the import has been reversed. */
export interface TeamImportCounts {
  rows?: number;
  create?: number; update?: number; unchanged?: number; review?: number; skip?: number; error?: number; unmapped?: number;
  created?: number; updated?: number; skipped?: number; conflict?: number;
  reversal?: { reversed: number; kept: number };
}
export type TeamImportStatus = 'draft' | 'committed' | 'reversed';
export type TeamImportKind = 'members' | 'equipment' | 'stations' | 'capabilities' | 'assets' | 'sweeps' | 'radio_plans' | 'past_activities';
export interface TeamImportSummary {
  id: number;
  kind: TeamImportKind;
  status: TeamImportStatus;
  /** The uploaded file's name. */
  source_name: string;
  /** The name that makes a re-import find the same people. */
  namespace: string;
  template_version: string | null;
  created_at: string;
  created_by: string | null;
  committed_at: string | null;
  committed_by: string | null;
  reversed_at: string | null;
  reversed_by: string | null;
  purged: boolean;
  /** When the original cells are removed; null once they are, or while a draft. */
  source_purge_after: string | null;
  counts: TeamImportCounts;
  reconciled: boolean;
  version: number;
}
export type TeamImportDateFormat = 'YYYY-MM-DD' | 'M/D/YYYY' | 'D/M/YYYY';
export type TeamImportUpdatePolicy = 'fill_blanks' | 'update';
/** What a stage value means: {stage, historical_disposition?, participation?}; yes or no; a choice code; a list of
 * participation codes; a unit id; null for blank (the screens never offer it). */
export type TeamImportMeaning = Record<string, unknown> | boolean | string | string[] | number | null;
export interface TeamImportMapping {
  columns: Record<string, string>;
  key_column: string | null;
  date_format: TeamImportDateFormat;
  update_policy: TeamImportUpdatePolicy;
  /** {target: {source value: meaning}} */
  value_maps: Record<string, Record<string, TeamImportMeaning>>;
}
export interface TeamImportValueNeed {
  target: string;
  column: string;
  values: { value: string; rows: number; mapped: boolean; maps_to: TeamImportMeaning | undefined; suggestion: TeamImportMeaning | null }[];
  /** More distinct values than are listed. */
  more: boolean;
}
export interface TeamImportTarget {
  key: string;
  label: string;
  kind: string;
  /** The field group a viewer needs for the value; null for the key and for ignored columns. */
  group: string | null;
  choices: { value: string; label: string }[];
}
export interface TeamImportDetail extends TeamImportSummary {
  timezone?: string;
  submitted_months?: string[];
  headers: string[];
  key_column: string | null;
  mapping: TeamImportMapping | null;
  suggested_mapping: TeamImportMapping;
  value_needs: TeamImportValueNeed[];
  /** The first rows as uploaded; none once the batch's cells are removed. */
  sample_rows: { row_number: number; cells: string[] }[];
  targets: TeamImportTarget[];
}
export interface TeamImportMessage {
  column: string;
  text: string;
}
export interface TeamImportItem {
  field: string;
  label: string;
  current: unknown;
  new: unknown;
  action: 'set' | 'change' | 'same' | 'account';
  applied: boolean;
  note?: string;
}
export interface TeamImportSuggestion {
  membership_id: number;
  name: string | null;
  callsign: string | null;
  /** What matched: callsign, email, name. */
  by: string[];
}
export interface TeamImportRow {
  id: number;
  row_number: number;
  key_value: string | null;
  outcome: string;
  decision: 'accept' | 'skip' | null;
  membership_id: number | null;
  match_membership_id: number | null;
  duplicate_activity?: boolean;
  messages: TeamImportMessage[];
  dependency_errors?: { message_index: number; key: string; kind: 'member' | 'item' | 'item_other' | 'station' }[];
  /** The row as uploaded; null once the batch's cells are removed. */
  cells: string[] | null;
  /** While a draft. */
  items?: TeamImportItem[];
  suggestions?: TeamImportSuggestion[];
  not_imported?: string[];
  /** Once committed: {field: [old, new]} */
  applied?: Record<string, [unknown, unknown]>;
  /** Once committed: fields recorded waiting for review (an imported title). */
  pending_review?: string[];
}
export interface TeamImportRows {
  total: number;
  rows: TeamImportRow[];
}
export interface TeamImportRowDecision extends TeamVersion {
  decision: 'accept' | 'skip';
  match_membership_id?: number | null;
}

const importPath = (teamId: number) => `${teamPath(teamId)}/imports`;
export const teamImportApi = {
  list: (teamId: number) => api.get<TeamImportSummary[]>(importPath(teamId)),
  /** The multipart upload; the server reads at most 2 MB and 2,000 rows. */
  upload: (teamId: number, file: File, namespace: string, onProgress?: (percent: number) => void, kind: TeamImportKind = 'members') => {
    const form = new FormData();
    form.append('file', file);
    form.append('kind', kind);
    if (namespace.trim()) form.append('namespace', namespace.trim());
    return api.post<TeamImportDetail>(importPath(teamId), form, {
      headers: multipart,
      onUploadProgress: (event) => { if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100)); },
    });
  },
  get: (teamId: number, batchId: number) => api.get<TeamImportDetail>(`${importPath(teamId)}/${batchId}`),
  remove: (teamId: number, batchId: number, version: number) =>
    api.delete<{ id: number }>(`${importPath(teamId)}/${batchId}`, { data: { version } }),
  saveMapping: (teamId: number, batchId: number, data: TeamVersion & Partial<TeamImportMapping> & { namespace?: string }) =>
    api.put<TeamImportDetail>(`${importPath(teamId)}/${batchId}/mapping`, data),
  rows: (teamId: number, batchId: number, params: { outcome?: string; offset?: number; limit?: number }) =>
    api.get<TeamImportRows>(`${importPath(teamId)}/${batchId}/rows`, { params }),
  decideRow: (teamId: number, batchId: number, rowId: number, data: TeamImportRowDecision) =>
    api.put<{ version: number; counts: TeamImportCounts; row: TeamImportRow }>(`${importPath(teamId)}/${batchId}/rows/${rowId}`, data),
  acceptSuggested: (teamId: number, batchId: number, version: number) =>
    api.post<{ accepted: number; version: number; counts: TeamImportCounts }>(`${importPath(teamId)}/${batchId}/rows/accept-suggested`, { version }),
  commit: (teamId: number, batchId: number, version: number) =>
    api.post<TeamImportSummary>(`${importPath(teamId)}/${batchId}/commit`, { version }),
  reverse: (teamId: number, batchId: number, version: number) =>
    api.post<TeamImportSummary>(`${importPath(teamId)}/${batchId}/reverse`, { version }),
  /** The members template: just the headings, or with three synthetic example rows. */
  template: (teamId: number, example: boolean, kind: TeamImportKind = 'members') =>
    api.get<Blob>(`${importPath(teamId)}/template.csv`, { params: { example, kind }, responseType: 'blob' }),
  referenceKeys: (teamId: number, namespace: string, kind: TeamImportKind = 'members') =>
    api.get<Blob>(`${importPath(teamId)}/reference-keys.csv`, { params: { namespace, kind }, responseType: 'blob' }),
  corrections: (teamId: number, batchId: number) =>
    api.get<Blob>(`${importPath(teamId)}/${batchId}/corrections.csv`, { responseType: 'blob' }),
};
