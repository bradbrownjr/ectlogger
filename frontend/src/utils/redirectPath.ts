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
