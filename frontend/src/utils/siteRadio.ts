// ========== WHAT WORKS BY RADIO FROM A PLACE (backend app/teams/site_radio.py) ==========
// An EOC or another location, and a county the section keeps itself. The bands, modes, uses and results are the member
// stations' own lists (teamStations.ts). Nothing listed means "not stated", never "no".
import type { SiteRadio, SiteRadioLine, TeamStationFunction, TeamStationPath } from '../services/api';
import { recordDate } from './dateUtils';
import { combinationText, isWinlink, sameCombination, STATION_BANDS, STATION_MODES, testResultLabel } from './teamStations';

export const MAX_SITE_LINES = 40;

/** What is picked in the form's add row, before Add turns it into lines. */
export interface SiteRadioAdding { mode: string; bands: string[]; function: TeamStationFunction | null; path: TeamStationPath | null }
export interface SiteRadioDraft { lines: SiteRadioLine[]; adding: SiteRadioAdding }

export const emptySiteRadio = (): SiteRadio => ({ lines: [], backup_power: null, shares_station: null });
const nothingPicked = (): SiteRadioAdding => ({ mode: '', bands: [], function: null, path: null });
export const radioDraftFrom = (lines: SiteRadioLine[]): SiteRadioDraft => ({ lines, adding: nothingPicked() });
export const emptyRadioDraft = (): SiteRadioDraft => radioDraftFrom([]);

const order = (line: SiteRadioLine) => STATION_BANDS.indexOf(line.band) * 100 + STATION_MODES.indexOf(line.mode);
export const canAdd = ({ mode, bands }: SiteRadioAdding): boolean => mode !== '' && bands.length > 0;

/** The add row turned into one line per band. A line already listed is kept as it is, with its test. */
export function addPicked({ lines, adding }: SiteRadioDraft): SiteRadioDraft {
  if (!canAdd(adding)) return { lines, adding };
  const path = isWinlink(adding.mode, adding.function) ? adding.path : null;
  const picked = adding.bands.map((band): SiteRadioLine => ({ band, mode: adding.mode, function: adding.function, path, tested_on: null, result: null }));
  const fresh = picked.filter((line) => !lines.some((other) => sameCombination(other, line)));
  return radioDraftFrom([...lines, ...fresh].sort((a, b) => order(a) - order(b)));
}

/** What a save sends: whatever is still picked in the add row counts, so it is never lost by missing the Add button. */
export const linesToSend = (draft: SiteRadioDraft): SiteRadioLine[] => addPicked(draft).lines;

/** Why the lines can't be saved yet, or nothing. */
export function siteRadioProblem(draft: SiteRadioDraft): string {
  const lines = linesToSend(draft);
  if (lines.length > MAX_SITE_LINES) return `List at most ${MAX_SITE_LINES}.`;
  if (lines.some((line) => !line.tested_on !== !line.result)) return 'A test needs both a date and a result.';
  return '';
}

/** "2m · FM voice · Voice net control" */
export const siteLineText = (line: SiteRadioLine): string => combinationText(line);
/** "Worked Nov 4, 2026", or "Not tested". */
export const siteLineTested = (line: SiteRadioLine): string =>
  (line.result && line.tested_on ? `${testResultLabel(line.result)} ${recordDate(line.tested_on)}` : 'Not tested');
export const sharesText = (value: boolean | null): string => (value === null ? 'not stated' : value ? 'yes' : 'no');
