// A release replaces the app's files, so a tab open from before it can ask for
// one that is gone. Vite says so with vite:preloadError, and its docs answer it
// with a reload (https://vite.dev/guide/build, "Load Error Handling"). Once a
// minute at most: a file that is really missing must not reload forever.
const KEY = 'ect-reloaded-for-missing-file';
const AGAIN_AFTER_MS = 60_000;

export const mayReload = (last: string | null, now: number): boolean => !(now - Number(last ?? 0) < AGAIN_AFTER_MS);

export const reloadOnMissingFile = () => window.addEventListener('vite:preloadError', (event) => {
  try {
    if (!mayReload(sessionStorage.getItem(KEY), Date.now())) return; // the page's own error message shows
    sessionStorage.setItem(KEY, String(Date.now()));
  } catch {
    return; // no session storage, so nothing would stop a loop
  }
  event.preventDefault();
  window.location.reload();
});
