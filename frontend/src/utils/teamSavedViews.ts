// ========== SAVED ROSTER VIEWS ==========
// A saved view is a team's named roster question: one built-in view (a chip of utils/teams.ts::ROSTER_VIEWS)
// plus, optionally, a station search as the station search endpoint takes it. Nothing about a member is saved.
// Every run is live, so the roster shows it "as of now".
import type { TeamSavedView, TeamStationRequirement, TeamStationSearch } from '../services/api';
import { emptySearch, functionLabel, kindLabel, pathLabel, requirementActive, searchToSend } from './teamStations';
import { rosterViews, type RosterView } from './teams';
import { formatDate } from './dateUtils';

/** A team keeps at most this many (the server sends the same number as `limit`). */
export const SAVED_VIEW_LIMIT = 50;
export const SAVED_VIEW_NAME_MAX = 60;
const PARAM_PREFIX = 'saved-';

/** The page-address value that opens a saved view: ?view=saved-12. */
export const savedViewParam = (id: number) => `${PARAM_PREFIX}${id}`;

/** The saved view named in the page address, if it is still on the list. A deleted or unknown id (or a
 * malformed one) is null, and the roster opens on All with no error. */
export function savedViewFromParam(value: string | null, views: readonly TeamSavedView[]): TeamSavedView | null {
  if (!value?.startsWith(PARAM_PREFIX)) return null;
  const digits = value.slice(PARAM_PREFIX.length);
  if (!/^[1-9]\d{0,9}$/.test(digits)) return null;
  return views.find((view) => view.id === Number(digits)) ?? null;
}

const POWER_WORDS = { battery: 'battery power', backup: 'backup power' } as const;

/** One requirement line in plain words: "Portable or Vehicle, 2m, FM voice, Voice net control, battery power, at least 50 W". */
export function requirementText(line: TeamStationRequirement): string {
  if (!requirementActive(line)) return 'Any station';
  return [
    line.kinds.length ? line.kinds.map(kindLabel).join(' or ') : '',
    line.band, line.mode,
    line.function ? functionLabel(line.function) : '',
    line.path ? pathLabel(line.path) : '',
    line.power ? POWER_WORDS[line.power] : '',
    line.min_watts != null ? `at least ${line.min_watts} W` : '',
  ].filter(Boolean).join(', ');
}

/**
 * A search in plain words, for the line under the chips: "All of: 2m, FM voice; 40m, SSB. Tested only.
 * Also searching reserve and trainees. Required training: checked by staff." A search with no lines
 * and no training says nothing (null).
 */
export function searchSummary(search: TeamStationSearch | null): string | null {
  if (!search) return null;
  const lines = search.lines.filter(requirementActive).map(requirementText);
  const parts: string[] = [];
  if (lines.length === 1) parts.push(lines[0]);
  else if (lines.length > 1) parts.push(`${search.join === 'any' ? 'Any of' : 'All of'}: ${lines.join('; ')}`);
  if (search.reviewed) parts.push('Reviewed only');
  else if (search.tested) parts.push('Tested only');
  const stages = [search.include.includes('reserve') ? 'reserve' : '', search.include.includes('trainee') ? 'trainees' : ''].filter(Boolean);
  if (stages.length) parts.push(`Also searching ${stages.join(' and ')}`);
  if (search.training) parts.push(`Required training: ${search.training === 'checked' ? 'checked by staff' : 'recorded'}`);
  return parts.length ? `${parts.join('. ')}.` : null;
}

/** "Deployable; All of: 2m, FM voice; 40m, SSB. Tested only." The built-in caption, then the question. */
export function viewDefinition(builtinCaption: string, search: TeamStationSearch | null): string {
  const summary = searchSummary(search);
  return summary ? `${builtinCaption}; ${summary}` : builtinCaption;
}

/** "Saved by KC1ABC, Dec 16, 2026" ("Saved Dec 16, 2026" once the account is gone). */
export function savedByLine(view: Pick<TeamSavedView, 'saved_by' | 'saved_at'>, preferUtc = false): string {
  const on = formatDate(view.saved_at, preferUtc);
  return view.saved_by ? `Saved by ${view.saved_by}, ${on}` : `Saved ${on}`;
}

/** The built-in view a saved one opens on in this roster: its own, or All when this roster does not offer it
 * (a review filter before the team has a review period, Training needed before it chose training). */
export function viewForSaved(view: Pick<TeamSavedView, 'builtin'>, reviewPeriodDays: number | null | undefined, training: boolean, background = false): RosterView {
  return rosterViews(reviewPeriodDays, training, background).find((item) => item.id === view.builtin)?.id ?? 'all';
}

/** The search box state a saved view fills: its lines, or one empty line when it has none. */
export function searchFromSaved(view: Pick<TeamSavedView, 'search'>): TeamStationSearch {
  const blank = emptySearch();
  if (!view.search) return blank;
  return { ...blank, ...view.search, lines: view.search.lines.length ? view.search.lines : blank.lines };
}

// A fixed key order, so two spellings of one question compare equal.
const lineKey = (line: TeamStationRequirement) => [
  [...line.kinds].sort().join('+'), line.band ?? '', line.mode ?? '', line.function ?? '', line.path ?? '', line.power ?? '', line.min_watts ?? '',
].join('|');

function questionKey(builtin: string, search: TeamStationSearch | null): string {
  const sent = search ? searchToSend(search) : null;
  if (!sent) return `${builtin}#`;
  return `${builtin}#${sent.lines.map(lineKey).join('/')}#${sent.join}#${sent.tested || sent.reviewed}#${sent.reviewed}#${[...sent.include].sort().join('+')}#${sent.training ?? ''}`;
}

/** True when the roster's view and search ask something other than the saved view does (enables Save changes). */
export const questionChanged = (saved: Pick<TeamSavedView, 'builtin' | 'search'>, builtin: RosterView, search: TeamStationSearch): boolean =>
  questionKey(saved.builtin, saved.search) !== questionKey(builtin, search);

/** What to save: the chip and the search, or no search when it asks nothing yet. */
export const questionToSave = (builtin: RosterView, search: TeamStationSearch) => ({ builtin, search: searchToSend(search) });

/** Why a name cannot be saved, or '' when it can. `others` are the team's other views (case does not count). */
export function viewNameProblem(name: string, others: readonly Pick<TeamSavedView, 'name'>[]): string {
  const clean = name.trim().replace(/\s+/g, ' ');
  if (!clean) return 'Enter a name for the view.';
  if (clean.length > SAVED_VIEW_NAME_MAX) return `A view name is at most ${SAVED_VIEW_NAME_MAX} characters.`;
  if (others.some((other) => other.name.toLocaleLowerCase() === clean.toLocaleLowerCase())) return 'This team already has a view with that name.';
  return '';
}

/** The line shown for a view whose stored search no longer fits (needs_update), or null. */
export function needsUpdateNotice(view: Pick<TeamSavedView, 'needs_update' | 'can_change'>): string | null {
  if (!view.needs_update) return null;
  return view.can_change
    ? "This view's search no longer fits the current search options. Open the search, adjust it and choose Save changes."
    : 'This view needs updating by whoever saved it.';
}
