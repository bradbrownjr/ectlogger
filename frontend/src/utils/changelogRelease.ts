// ========== MAJOR RELEASES ==========
// An entry in changelog.json with a "major" title ("ECTLogger Version 2") is
// announced: the title heads What's New and its email (backend
// email/digest.py::major_title), and MajorReleaseNotice points at the button
// until the reader opens it.

/** How long after its date a release is still announced, so somebody new next year isn't told about it. */
const ANNOUNCE_DAYS = 60;

interface ReleaseEntry { version: string; date: string; major?: string }

/** The title to announce, or null. Versions are YYYY.MM.DD with an optional letter, so they sort as text. */
export function majorToAnnounce(entries: ReleaseEntry[], lastRead: string | null, now = new Date()): string | null {
  const found = entries.find((entry) => entry.major && (!lastRead || entry.version > lastRead));
  if (!found) return null;
  const age = now.getTime() - new Date(`${found.date}T00:00:00Z`).getTime();
  return age < ANNOUNCE_DAYS * 86_400_000 ? found.major! : null;
}
