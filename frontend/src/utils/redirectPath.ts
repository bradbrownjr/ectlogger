// Where to go after sign-in, read from a `?redirect=` query parameter. Only a
// path inside this app is honoured, so a crafted link can never use sign-in to
// send someone to another site. Mirrors backend/app/utils.py::safe_redirect_path.
export const safeRedirectPath = (value: string | null | undefined): string | null => {
  if (!value || value.length > 300) return null;
  if (!value.startsWith('/') || value.startsWith('//') || value.includes('\\')) return null;
  // Browsers drop a tab or line break inside an address, so '/<tab>/host' is '//host'.
  if ([...value].some((ch) => ch < ' ' || ch === '\x7f')) return null;
  return value;
};

// The sign-in page's address, carrying the page to come back to. Every link or
// redirect to sign-in is built here: a bare '/login' forgets where the person
// was going (a scanned QR code on a phone with an expired session, 2026-12-24).
export const signInPath = (from: string): string => {
  // The router matches a page in any case and with a slash after it.
  const page = from.split(/[?#]/)[0].toLowerCase().replace(/\/+$/, '') || '/';
  // Already there: keep the destination it holds.
  if (page === '/login') return from;
  const back = safeRedirectPath(from);
  // Nowhere worth coming back to: the front page, a used-up emailed link, or
  // Unsubscribe, which would unsubscribe someone again after they undid it.
  if (!back || page === '/' || page === '/unsubscribe' || page.startsWith('/auth/')) return '/login';
  return `/login?redirect=${encodeURIComponent(back)}`;
};

// signInPath for the page showing now.
export const signInPathFromHere = (): string => signInPath(window.location.pathname + window.location.search);
