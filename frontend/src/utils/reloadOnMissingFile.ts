// A release replaces the app's files, so a tab open from before it can ask for
// one that is gone. Vite says so with vite:preloadError, and its docs answer it
// with a reload (https://vite.dev/guide/build, "Load Error Handling"). The same
// event comes when the connection has dropped, and a reload then would lose the
// net on the screen, so the server is asked first and only a new release
// reloads. Once a minute at most: a file that is really missing must not reload
// forever.
const KEY = 'ect-reloaded-for-missing-file';
const AGAIN_AFTER_MS = 60_000;

export const mayReload = (last: string | null, now: number): boolean => !(now - Number(last ?? 0) < AGAIN_AFTER_MS);

/** True only when the server answers and is on another build than this tab. */
export const isNewRelease = async (ownBuildId: string): Promise<boolean> => {
  try {
    const response = await fetch('/version.json', { cache: 'no-store' });
    const { buildId } = await response.json();
    return typeof buildId === 'string' && buildId !== ownBuildId;
  } catch {
    return false; // no connection, or no version file
  }
};

// The error still reaches the page that asked, which shows its own message.
export const reloadOnMissingFile = () => window.addEventListener('vite:preloadError', async () => {
  if (!(await isNewRelease(__BUILD_ID__))) return;
  try {
    if (!mayReload(sessionStorage.getItem(KEY), Date.now())) return;
    sessionStorage.setItem(KEY, String(Date.now()));
  } catch {
    return; // no session storage, so nothing would stop a loop
  }
  window.location.reload();
});
