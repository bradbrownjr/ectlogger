// ========== WHERE THE DOCUMENTATION SITE LIVES ==========
// Production links to https://ectlogger.us, which GitHub Pages builds from main. A test
// instance that serves its own branch's documentation (ectteams.lynwood.us, for a feature
// branch whose pages aren't on main yet) sets VITE_DOCS_ORIGIN at build time. Links in the
// code stay written as full https://ectlogger.us/docs/ addresses, so scripts/check-docs.py
// still checks every one of them.
const PRODUCTION_ORIGIN = 'https://ectlogger.us';

export const DOCS_ORIGIN = (import.meta.env.VITE_DOCS_ORIGIN || PRODUCTION_ORIGIN).replace(/\/+$/, '');

// The same page on this build's documentation site.
export function docsLink(url: string, origin: string = DOCS_ORIGIN): string {
  return url.startsWith(`${PRODUCTION_ORIGIN}/`) ? origin + url.slice(PRODUCTION_ORIGIN.length) : url;
}
