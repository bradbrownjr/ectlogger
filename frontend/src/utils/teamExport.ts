import axios from 'axios';
import type { RosterExportKind, RosterExportPreview, TeamActions } from '../services/api';
import { getErrorMessage } from './apiErrors';

// ========== TEAM EXPORT HELPERS ==========
// Pure helpers for the roster export dialog and the "Download my record" button.

export const EXPORT_KIND_LABELS: Record<RosterExportKind, string> = {
  directory: 'Directory',
  staff: 'Full roster',
};

export const EXPORT_KIND_CAPTIONS: Record<RosterExportKind, string> = {
  directory: 'Names, callsigns, and the contact details members share with the team.',
  staff: 'Everything you can see on the roster, except staff notes.',
};

// The API names each column's field group. These are the headings the dialog shows.
const GROUP_LABELS: Record<string, string> = {
  identity: 'Identity',
  roster: 'Membership',
  contact: 'Contact',
  address: 'Address',
  sharing: 'Sharing choices',
  skills: 'Skills',
  background: 'Background check',
  team_fields: 'Team fields',
  issued_items: 'Issued items',
  training: 'Training',
};
const GROUP_ORDER = Object.keys(GROUP_LABELS);

/** Which exports this viewer may download, most complete first. */
export function exportKinds(actions: Pick<TeamActions, 'export_directory' | 'export_staff_roster'>): RosterExportKind[] {
  const kinds: RosterExportKind[] = [];
  if (actions.export_staff_roster) kinds.push('staff');
  if (actions.export_directory) kinds.push('directory');
  return kinds;
}

export interface ExportColumnGroup {
  group: string;
  label: string;
  columns: RosterExportPreview['available'];
}

/** Group the offered columns under readable headings, keeping the API's order inside each group. */
export function groupExportColumns(available: RosterExportPreview['available']): ExportColumnGroup[] {
  const groups = new Map<string, ExportColumnGroup>();
  for (const column of available) {
    const existing = groups.get(column.group);
    if (existing) existing.columns.push(column);
    else groups.set(column.group, { group: column.group, label: GROUP_LABELS[column.group] ?? column.group, columns: [column] });
  }
  const rank = (group: string) => (GROUP_ORDER.includes(group) ? GROUP_ORDER.indexOf(group) : GROUP_ORDER.length);
  return [...groups.values()].sort((a, b) => rank(a.group) - rank(b.group));
}

/** The ticked columns, in the order the API offered them. */
export function selectedExportFields(available: RosterExportPreview['available'], selected: ReadonlySet<string>): string[] {
  return available.filter(({ key }) => selected.has(key)).map(({ key }) => key);
}

export function memberCountLabel(rows: number): string {
  return `${rows} ${rows === 1 ? 'member' : 'members'}`;
}

/** The file name the server chose, or a fallback when the header is missing or unreadable. */
export function filenameFromDisposition(header: string | undefined | null, fallback: string): string {
  const match = /filename="?([^";]+)"?/i.exec(header ?? '');
  const name = match?.[1]?.trim();
  return name && !/[\\/]/.test(name) ? name : fallback;
}

/** Save a downloaded blob under a file name, the way the app's other downloads do. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

/** An error from a request made with responseType "blob" arrives as a Blob, so read its detail text. */
export async function blobErrorMessage(err: unknown, fallback: string): Promise<string> {
  const data = axios.isAxiosError(err) ? err.response?.data : undefined;
  if (data instanceof Blob) {
    try {
      const body = JSON.parse(await data.text());
      return getErrorMessage({ response: { data: body } }, fallback);
    } catch {
      return fallback;
    }
  }
  return getErrorMessage(err, fallback);
}
