import React, { useEffect, useState } from 'react';
import {
  Autocomplete,
  Box,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import { canHearApi, coverageSiteApi } from '../../services/api';
import { CoverageAccess, CoverageContact, CoverageSite, coverageFrequencies, infrastructureSites, reportingSites, stationSiteName } from '../../utils/coverageSites';
import RadioFields from '../shared/RadioFields';
import { radioChanges, radioDraftFrom } from '../../utils/radioSetup';
import { POSITION_OPTIONS, stationPlaceKey } from '../../utils/stationPlace';

// ========== "WHO CAN THIS STATION HEAR?" COVERAGE REPORTING DIALOG ==========
// Phase 2 of the "can hear" inter-station propagation logging feature (see
// docs/ROADMAP.md "Relaying & Propagation Mapping"). Lets NCS/Logger/Relay
// record which other checked-in stations the reporting station can hear, on
// a given frequency. Saving reconciles the full set for a (reporter,
// frequency) pair server-side (insert new, delete unchecked, touch kept
// edges) - the dialog itself only ever shows current state, never a diff.
//
// Two layouts, chosen by how many frequencies the net has:
//   - 0 or 1 frequency: the original single-list layout below, with a
//     frequency dropdown (only shown when the net has one) that scopes
//     which set of checkboxes is being edited.
//   - 2+ frequencies: a grid (one column per frequency/band) so a combined
//     repeater/simplex or multi-band drill can record who was heard on
//     which frequency in one pass, instead of re-selecting the dropdown and
//     re-checking stations once per frequency. Each column is still its own
//     independent (reporter, frequency) reconciliation server-side - saving
//     the grid just fires one PUT per column instead of one PUT total.
//
// State is intentionally re-derived (not optimistically patched) after a
// save: the parent's canHearReports list refreshes from the can_hear_changed
// WebSocket broadcast, which every viewer (including the saver) receives.

// Positions with no site, shared with the check-in form's Site box.
const OPERATING_POSITION_OPTIONS = POSITION_OPTIONS;

// One editable row of "Outside the net" - a station reached that never
// checked in (a neighboring county's EOC). Saved as a whole set per reporting
// check-in, like the checkboxes above (routers/coverage_sites.py).
interface ContactDraft {
  callsign: string;
  station: string;
  county: string;
  state: string;
  frequency_id: number | null;
  two_way: boolean;
}

const toDraft = (c: CoverageContact): ContactDraft => ({
  callsign: c.callsign || '',
  station: c.station || '',
  county: c.county || '',
  state: c.state || '',
  frequency_id: c.frequency_id,
  two_way: c.two_way,
});

// A station's callsign, with its site on the line below when it has one, so
// a long site name wraps under the callsign instead of breaking it apart.
const StationName: React.FC<{ station: any; sitesById: Map<number, CoverageSite> }> = ({ station, sitesById }) => {
  const site = stationSiteName(station, sitesById);
  return (
    <>
      <span>{station.callsign}{station.status === 'checked_out' ? ' (checked out)' : ''}</span>
      {site && <Typography
        component="span"
        variant="caption"
        sx={{
          color: "text.secondary",
          display: "block"
        }}>{site}</Typography>}
    </>
  );
};

// ========== ONE ROW PER STATION AND PLACE ==========
// A recheck on a second frequency adds a second live check-in row for the
// same station (check_ins.py::create_check_in), so listing check-ins as-is
// shows KD1OM at Gorham Middle School twice. The dialog lists each callsign
// at each place once instead. A report still names one check-in id: a new
// tick uses the group's representative (its earliest live row), and a group
// counts as heard if any of its rows already is, so reports saved against
// either row before this grouping keep showing.
interface StationGroup {
  station: any; // representative row, shown and saved for a new tick
  ids: number[]; // every check-in row in the group
}

// Keyed the same way the server matches stations for two-way coverage
// (utils/stationPlace.ts stationPlaceKey).
function groupStations(checkIns: any[]): StationGroup[] {
  const groups = new Map<string, any[]>();
  checkIns.forEach((ci) => {
    const key = stationPlaceKey(ci);
    groups.set(key, [...(groups.get(key) ?? []), ci]);
  });
  return Array.from(groups.values()).map((rows) => {
    const byTime = rows.slice().sort((a, b) => a.id - b.id);
    const station = byTime.find((ci) => ci.status !== 'checked_out') ?? byTime[0];
    return { station, ids: byTime.map((ci) => ci.id) };
  });
}

// ========== WHERE EACH STATION IS NOW ==========
// A station that moved has a group at each place it has been. Only the
// place of its newest check-in is offered, or a report made after KD1OM
// left Gorham for Westbrook credits Gorham with what was heard (SET net 137,
// 2026-10-24). Earlier places are a click away, for a report from earlier
// in the net, and one already reported stays shown.
function currentPlaceKeys(checkIns: any[]): Set<string> {
  const newest = new Map<string, any>();
  checkIns.forEach((ci) => {
    const callsign = (ci.callsign || '').trim().toUpperCase();
    const held = newest.get(callsign);
    if (!held || (ci.checked_in_at || '') > (held.checked_in_at || '')
        || ((ci.checked_in_at || '') === (held.checked_in_at || '') && ci.id > held.id)) {
      newest.set(callsign, ci);
    }
  });
  return new Set(Array.from(newest.values()).map(stationPlaceKey));
}

type AccessDraft = Record<number, { result: 'reached' | 'failed'; note: string }>;

// This station's saved repeater and node results, keyed by target site.
const accessFor = (existing: CoverageAccess[], rowIds: Set<number>): AccessDraft => {
  const drafts: AccessDraft = {};
  existing
    .filter((a) => rowIds.has(a.reporter_check_in_id))
    .forEach((a) => { drafts[a.target_site_id] = { result: a.reached ? 'reached' : 'failed', note: a.note || '' }; });
  return drafts;
};

interface CanHearDialogProps {
  open: boolean;
  onClose: () => void;
  netId: number;
  net: any;
  reporterCheckIn: any;
  // Its radio is part of the check-in: the station itself, NCS, Logger or a
  // manager. A Relay records who hears whom without it.
  canEditRadio: boolean;
  allCheckIns: any[];
  existingReports: any[];
  // The net's coverage sites and its contacts outside the net (useSiteCoverage).
  sites?: CoverageSite[];
  existingContacts?: CoverageContact[];
  existingAccess?: CoverageAccess[];
  onSaved: () => void;
  // Reuses NetView's existing app-wide toast/Snackbar (setToastMessage) for
  // error display, matching the pattern already used across checkInActions.ts.
  onToast: (message: string) => void;
}

// Reports are scoped per (reporter, frequency), so which boxes are pre-checked
// depends on whatever frequency is currently selected in the dialog. Normalize
// null/undefined frequency ids to null so "no frequency" reports match cleanly.
function deriveCheckedIds(reports: any[], rowIds: Set<number>, frequencyId: number | null): Set<number> {
  const normalizedFreq = frequencyId ?? null;
  return new Set(
    reports
      .filter((r: any) => rowIds.has(r.reporter_check_in_id) && (r.frequency_id ?? null) === normalizedFreq)
      .map((r: any) => r.heard_check_in_id)
  );
}

// Column header for a net frequency in grid mode: "146.520 FM (2m)". `band`
// comes pre-derived from the backend (Frequency.band, see band_utils.py) -
// this never re-derives it client-side.
function frequencyLabel(freq: any): string {
  const base = `${freq.frequency || freq.network || ''} ${freq.mode || ''}`.trim() || freq.description || `Frequency #${freq.id}`;
  return freq.band ? `${base} (${freq.band})` : base;
}

// Pinned first column of the grid. Needs its own background, or the
// checkboxes scrolling underneath show through it.
const stickyStationCell = {
  position: 'sticky',
  left: 0,
  zIndex: 1,
  bgcolor: 'background.paper',
  borderRight: 1,
  borderColor: 'divider',
  minWidth: 140,
} as const;

const CanHearDialog: React.FC<CanHearDialogProps> = ({
  open,
  onClose,
  netId,
  net,
  reporterCheckIn,
  canEditRadio,
  allCheckIns,
  existingReports,
  sites: allSites = [],
  existingContacts = [],
  existingAccess = [],
  onSaved,
  onToast,
}) => {
  // Only the frequencies this net collects coverage on: a drill's repeater
  // and DMR talkgroup are excluded by its manager, since everyone hears
  // everyone through them.
  const netFrequencies: any[] = coverageFrequencies(net);
  const sitesById = new Map(allSites.map((site) => [site.id, site]));
  // Places a station can be at, and the repeaters and nodes it tries.
  const sites = reportingSites(allSites);
  const targets = infrastructureSites(allSites);
  // 2+ frequencies switches to the per-frequency grid layout - with 0 or 1
  // there's nothing for columns to distinguish, so the original single list
  // (with its own frequency dropdown for the 1-frequency case) stays simpler.
  const gridMode = netFrequencies.length > 1;

  // Starts on the net's active frequency when that one collects coverage,
  // otherwise on the only coverage frequency if there's just one.
  const initialFrequencyId: number | null =
    netFrequencies.some((f) => f.id === net?.active_frequency_id) ? net.active_frequency_id
      : netFrequencies.length === 1 ? netFrequencies[0].id : null;
  const [selectedFrequencyId, setSelectedFrequencyId] = useState<number | null>(initialFrequencyId);
  // The report is the station's at its place, whichever of its rows the
  // dialog was opened from: a recheck on another channel there is the same
  // station (the server saves it the same way, services/station_rows.py).
  const reporterKey = stationPlaceKey(reporterCheckIn);
  const reporterRowIds = new Set<number>(
    [reporterCheckIn.id, ...allCheckIns.filter((ci: any) => stationPlaceKey(ci) === reporterKey).map((ci: any) => ci.id)],
  );
  const [checkedIds, setCheckedIds] = useState<Set<number>>(() =>
    deriveCheckedIds(existingReports, reporterRowIds, initialFrequencyId)
  );
  // Grid mode: one checked-set per net frequency, keyed by frequency_id -
  // each column reconciles independently server-side, so this just mirrors
  // that scoping client-side. Initialized once from existingReports; not
  // re-derived on prop changes since the dialog is remounted (key=checkIn.id
  // in NetView.tsx) whenever a different station's report is opened.
  const [checkedByFrequency, setCheckedByFrequency] = useState<Record<number, Set<number>>>(() => {
    const initial: Record<number, Set<number>> = {};
    netFrequencies.forEach((freq) => {
      initial[freq.id] = deriveCheckedIds(existingReports, reporterRowIds, freq.id);
    });
    return initial;
  });
  // Defaults to "Home" when the station has no operating position recorded
  // yet - most stations reporting on a routine net are home stations, so
  // this saves the common case a click rather than leaving the field blank.
  // On a net with sites, the station's site is offered first and an
  // operator not yet placed starts blank rather than at Home, since most
  // stations on a drill with sites are at one.
  const currentSite = reporterCheckIn.coverage_site_id != null ? sitesById.get(reporterCheckIn.coverage_site_id) : undefined;
  const [operatingPosition, setOperatingPosition] = useState<string>(
    currentSite?.name || reporterCheckIn.operating_position || (sites.length > 0 ? '' : 'Home')
  );
  const positionOptions = [...sites.map((site) => site.name), ...OPERATING_POSITION_OPTIONS];
  const siteForPosition = (text: string) =>
    sites.find((site) => site.name.toLowerCase() === text.trim().toLowerCase());

  const [contacts, setContacts] = useState<ContactDraft[]>(() =>
    existingContacts.filter((c) => reporterRowIds.has(c.reporter_check_in_id)).map(toDraft)
  );
  const [contactsChanged, setContactsChanged] = useState(false);
  // The net's contacts and access results load alongside its sites and can
  // arrive after the dialog opens. Until the user edits a section, follow
  // what's saved, or the section opens empty and Save erases it.
  useEffect(() => {
    if (!contactsChanged) {
      setContacts(existingContacts.filter((c) => reporterRowIds.has(c.reporter_check_in_id)).map(toDraft));
    }
  }, [existingContacts, reporterCheckIn.id, contactsChanged]);
  const updateContact = (index: number, patch: Partial<ContactDraft>) => {
    setContacts((prev) => prev.map((c, i) => (i === index ? { ...c, ...patch } : c)));
    setContactsChanged(true);
  };
  const addContact = () => {
    setContacts((prev) => [...prev, {
      callsign: '', station: '', county: '', state: '',
      frequency_id: netFrequencies.length === 1 ? netFrequencies[0].id : selectedFrequencyId, two_way: true,
    }]);
    setContactsChanged(true);
  };
  const removeContact = (index: number) => {
    setContacts((prev) => prev.filter((_, i) => i !== index));
    setContactsChanged(true);
  };
  // Repeaters and nodes: 'reached', 'failed', or absent for "didn't try".
  const [access, setAccess] = useState<AccessDraft>(() => accessFor(existingAccess, reporterRowIds));
  const [accessChanged, setAccessChanged] = useState(false);
  useEffect(() => {
    if (!accessChanged) setAccess(accessFor(existingAccess, reporterRowIds));
  }, [existingAccess, reporterCheckIn.id, accessChanged]);
  const setAccessResult = (targetId: number, result: '' | 'reached' | 'failed') => {
    setAccess((prev) => {
      const next = { ...prev };
      if (result === '') delete next[targetId];
      else next[targetId] = { result, note: prev[targetId]?.note || '' };
      return next;
    });
    setAccessChanged(true);
  };
  const setAccessNote = (targetId: number, note: string) => {
    setAccess((prev) => (prev[targetId] ? { ...prev, [targetId]: { ...prev[targetId], note } } : prev));
    setAccessChanged(true);
  };
  // The radio in use there. Only a field changed here is sent, so saving
  // never puts back a power someone else has corrected meanwhile.
  const [radio, setRadio] = useState(() => radioDraftFrom(reporterCheckIn));
  const [radioBefore] = useState(radio);
  const [saving, setSaving] = useState(false);
  // Finding a station on a long drill: rows narrow by callsign or site, and
  // the grid can show one frequency's column instead of all of them. Both
  // only change what's shown; hidden ticks are kept and still saved.
  const [stationFilter, setStationFilter] = useState('');
  const [showEarlierPlaces, setShowEarlierPlaces] = useState(false);
  const [columnFilter, setColumnFilter] = useState<number | ''>('');

  // Changing the frequency re-derives which checkboxes are pre-checked, since
  // reports are scoped per frequency - any in-progress (unsaved) toggles for
  // the previous frequency are discarded, matching "the dialog shows current
  // state" rather than accumulating edits across frequencies. Single-list
  // mode only.
  const handleFrequencyChange = (newFrequencyId: number | null) => {
    setSelectedFrequencyId(newFrequencyId);
    setCheckedIds(deriveCheckedIds(existingReports, reporterRowIds, newFrequencyId));
  };

  // Every other station in the net, one row per callsign and place (see
  // groupStations), checked-out ones sorted last (not filtered out - a
  // station reported earlier that has since checked out must remain
  // visible, just deprioritized). The reporter's own callsign is left out
  // entirely, including its rows from a recheck on another frequency.
  // Array.prototype.sort is a stable sort, so check-in order is otherwise
  // preserved.
  const reporterCallsign = (reporterCheckIn.callsign || '').trim().toUpperCase();
  const otherStations: StationGroup[] = groupStations(
    allCheckIns.filter((ci: any) =>
      ci.id !== reporterCheckIn.id && (ci.callsign || '').trim().toUpperCase() !== reporterCallsign)
  ).sort((a, b) => {
    const aOut = a.station.status === 'checked_out' ? 1 : 0;
    const bOut = b.station.status === 'checked_out' ? 1 : 0;
    return aOut - bOut;
  });

  const currentPlaces = currentPlaceKeys(allCheckIns);
  const reportedIds = new Set<number>(
    existingReports.filter((r: any) => reporterRowIds.has(r.reporter_check_in_id)).map((r: any) => r.heard_check_in_id),
  );
  const isEarlierPlace = (group: StationGroup) =>
    !currentPlaces.has(stationPlaceKey(group.station)) && !group.ids.some((id) => reportedIds.has(id));
  const earlierPlaceCount = otherStations.filter(isEarlierPlace).length;

  const filterText = stationFilter.trim().toLowerCase();
  const visibleStations = otherStations
    .filter((group) => showEarlierPlaces || !isEarlierPlace(group))
    .filter((group) => !filterText
      || [group.station.callsign, stationSiteName(group.station, sitesById), group.station.operating_position, group.station.location]
        .some((text) => (text || '').toLowerCase().includes(filterText)));
  const visibleFrequencies = columnFilter === '' ? netFrequencies : netFrequencies.filter((f) => f.id === columnFilter);

  const isGroupChecked = (checked: Set<number> | undefined, group: StationGroup) =>
    group.ids.some((id) => checked?.has(id));

  // Unticking clears every row in the group; ticking adds its representative.
  const toggleGroupIn = (prev: Set<number> | undefined, group: StationGroup): Set<number> => {
    const next = new Set(prev ?? []);
    if (isGroupChecked(next, group)) {
      group.ids.forEach((id) => next.delete(id));
    } else {
      next.add(group.station.id);
    }
    return next;
  };

  const toggleStation = (group: StationGroup) => {
    setCheckedIds((prev) => toggleGroupIn(prev, group));
  };

  const toggleGridStation = (frequencyId: number, group: StationGroup) => {
    setCheckedByFrequency((prev) => ({ ...prev, [frequencyId]: toggleGroupIn(prev[frequencyId], group) }));
  };

  // ========== SELECT ALL ==========
  // "I heard everybody but WA1XYZ" is a common simplex report (GitHub issue
  // #7), so each checkbox set has a select-all toggle. It deliberately
  // includes checked-out stations: one heard earlier in the net and since
  // checked out was still genuinely heard. Partly checked shows the box as
  // indeterminate; clicking it from either partial or empty selects all.
  const selectAllState = (checked: Set<number> | undefined) => {
    const count = visibleStations.filter((group) => isGroupChecked(checked, group)).length;
    return {
      all: visibleStations.length > 0 && count === visibleStations.length,
      some: count > 0 && count < visibleStations.length,
    };
  };
  // Selecting all keeps a group's already-ticked row rather than swapping it
  // for the representative, so a save doesn't churn reports that were right.
  // With a filter on, select-all covers only the stations shown.
  const nextSelection = (checked: Set<number> | undefined) => {
    const next = new Set<number>(checked ?? []);
    if (selectAllState(checked).all) {
      visibleStations.forEach((group) => group.ids.forEach((id) => next.delete(id)));
      return next;
    }
    visibleStations.forEach((group) => { if (!isGroupChecked(next, group)) next.add(group.station.id); });
    return next;
  };

  const toggleAll = () => setCheckedIds((prev) => nextSelection(prev));

  const toggleAllInColumn = (frequencyId: number) => {
    setCheckedByFrequency((prev) => ({ ...prev, [frequencyId]: nextSelection(prev[frequencyId]) }));
  };

  const handleSave = async () => {
    // A row with neither a callsign nor a station name is an empty "Add"
    // nobody filled in: drop it rather than have the save refused.
    const filledContacts = contacts.filter((c) => c.callsign.trim() || c.station.trim());
    const position = operatingPosition.trim() || null;
    const radioFields = radioChanges(radioBefore, radio);
    const coverageSiteId = position ? siteForPosition(position)?.id ?? null : null;
    setSaving(true);
    try {
      if (gridMode) {
        // Each column is its own (reporter, frequency) scope server-side -
        // save every column so an all-unchecked column still reconciles to
        // "delete everything", not "skip this frequency entirely".
        await Promise.all(
          netFrequencies.map((freq) =>
            canHearApi.save(netId, {
              reporter_check_in_id: reporterCheckIn.id,
              heard_check_in_ids: Array.from(checkedByFrequency[freq.id] ?? []),
              frequency_id: freq.id,
              operating_position: position,
              coverage_site_id: coverageSiteId,
              ...radioFields,
            })
          )
        );
      } else {
        await canHearApi.save(netId, {
          reporter_check_in_id: reporterCheckIn.id,
          heard_check_in_ids: Array.from(checkedIds),
          frequency_id: selectedFrequencyId,
          operating_position: position,
          coverage_site_id: coverageSiteId,
          ...radioFields,
        });
      }
      if (accessChanged) {
        await coverageSiteApi.saveAccess(netId, reporterCheckIn.id, Object.entries(access).map(([targetId, a]) => ({
          target_site_id: Number(targetId),
          reached: a.result === 'reached',
          note: a.note.trim() || null,
        })));
      }
      if (contactsChanged) {
        await coverageSiteApi.saveContacts(netId, reporterCheckIn.id, filledContacts.map((c) => ({
          callsign: c.callsign.trim() || null,
          station: c.station.trim() || null,
          county: c.county.trim() || null,
          state: c.state.trim() || null,
          frequency_id: c.frequency_id,
          two_way: c.two_way,
        })));
      }
      onSaved();
    } catch (error: any) {
      // 403 (toggle off / role lost), 400 (self-edge / cross-net), and 409
      // (concurrent save) all carry a human-readable detail from the API -
      // show it and leave the dialog open so the user can retry. In grid
      // mode a column that already saved before a later one failed stays
      // saved server-side; re-clicking Save just resends every column,
      // which is a harmless reconfirmation for the ones that succeeded.
      const detail = error?.response?.data?.detail;
      onToast(typeof detail === 'string' ? detail : 'Failed to save coverage report');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth={gridMode ? 'md' : 'sm'} fullWidth slotProps={{
      paper: { sx: { m: { xs: 1, sm: 4 } } }
    }}>
      <DialogTitle>Who can {reporterCheckIn.callsign} hear?</DialogTitle>
      <DialogContent>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 2
          }}>
          {gridMode
            ? `Check every station ${reporterCheckIn.callsign} can hear, on every frequency it hears them on. Saving replaces the current report for each frequency.`
            : `Check every station ${reporterCheckIn.callsign} can hear on the selected frequency. Saving replaces the current report for this station and frequency.`}
        </Typography>

        {/* Frequency selector - single-list mode only. Reports are scoped
            per frequency, so a combined repeater/simplex drill can tell them
            apart. Defaults to the net's active frequency. Grid mode below
            replaces this with one column per frequency instead. */}
        {!gridMode && netFrequencies.length > 0 && (
          <FormControl fullWidth sx={{ mb: 2 }}>
            <InputLabel id="can-hear-frequency-label">Frequency</InputLabel>
            <Select<number | ''>
              labelId="can-hear-frequency-label"
              label="Frequency"
              value={selectedFrequencyId ?? ''}
              onChange={(e) => handleFrequencyChange(e.target.value === '' ? null : Number(e.target.value))}
            >
              <MenuItem value="">
                <em>No specific frequency</em>
              </MenuItem>
              {netFrequencies.map((freq: any) => (
                <MenuItem key={freq.id} value={freq.id}>
                  {frequencyLabel(freq)}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        )}

        {/* ========== FIND A STATION ========== */}
        {otherStations.length > 0 && (
          <Box sx={{ display: 'flex', gap: 1, mb: 2, flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Find a station"
              placeholder="Callsign or site"
              value={stationFilter}
              onChange={(e) => setStationFilter(e.target.value)}
              sx={{ flex: '1 1 200px' }}
            />
            {/* Shows when a station has been somewhere else earlier in the net */}
            {earlierPlaceCount > 0 && (
              <FormControlLabel
                control={<Checkbox checked={showEarlierPlaces} onChange={(e) => setShowEarlierPlaces(e.target.checked)} />}
                label={`Show earlier places (${earlierPlaceCount})`}
                sx={{ flex: '0 0 auto', m: 0 }}
              />
            )}
            {gridMode && (
              <FormControl size="small" sx={{ flex: '1 1 200px' }}>
                <InputLabel id="can-hear-column-filter">Show frequencies</InputLabel>
                <Select<number | ''>
                  labelId="can-hear-column-filter"
                  label="Show frequencies"
                  value={columnFilter}
                  onChange={(e) => setColumnFilter(e.target.value === '' ? '' : Number(e.target.value))}
                >
                  <MenuItem value="">All frequencies</MenuItem>
                  {netFrequencies.map((freq: any) => (
                    <MenuItem key={freq.id} value={freq.id}>{frequencyLabel(freq)}</MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}
          </Box>
        )}

        {otherStations.length === 0 ? (
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mb: 2
            }}>
            No other stations are checked in yet.
          </Typography>
        ) : gridMode ? (
          /* One column per net frequency/band - a multi-band net records who
             was heard on which frequency in one pass instead of re-selecting
             the dropdown per frequency. */
          <TableContainer sx={{ mb: 2, maxHeight: 360, overflow: 'auto' }}>
            <Table size="small" stickyHeader>
              <TableHead>
                <TableRow>
                  {/* Station column stays pinned while the frequency columns scroll sideways */}
                  <TableCell sx={{ ...stickyStationCell, fontWeight: 'bold', zIndex: 3 }}>Station</TableCell>
                  {visibleFrequencies.map((freq) => (
                    <TableCell key={freq.id} align="center" sx={{ fontWeight: 'bold', whiteSpace: 'nowrap' }}>
                      {frequencyLabel(freq)}
                      {/* Select-all for this frequency's column only */}
                      <Box>
                        <Checkbox
                          checked={selectAllState(checkedByFrequency[freq.id]).all}
                          indeterminate={selectAllState(checkedByFrequency[freq.id]).some}
                          onChange={() => toggleAllInColumn(freq.id)}
                          slotProps={{
                            input: { 'aria-label': `All stations on ${frequencyLabel(freq)}` }
                          }}
                        />
                      </Box>
                    </TableCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {visibleStations.map((group) => (
                  <TableRow key={group.station.id} sx={{ opacity: group.station.status === 'checked_out' ? 0.6 : 1 }}>
                    <TableCell sx={stickyStationCell}>
                      <StationName station={group.station} sitesById={sitesById} />
                    </TableCell>
                    {visibleFrequencies.map((freq) => (
                      <TableCell key={freq.id} align="center" sx={{ p: 0 }}>
                        <Checkbox
                          checked={isGroupChecked(checkedByFrequency[freq.id], group)}
                          onChange={() => toggleGridStation(freq.id, group)}
                          slotProps={{
                            input: { 'aria-label': `${group.station.callsign} on ${frequencyLabel(freq)}` }
                          }}
                        />
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        ) : (
          /* Responsive 2-3 column checkbox grid - a 25-station net fits without scrolling */
          <>
          <FormControlLabel
            control={
              <Checkbox
                checked={selectAllState(checkedIds).all}
                indeterminate={selectAllState(checkedIds).some}
                onChange={toggleAll}
              />
            }
            label={filterText ? 'All stations shown' : 'All stations'}
            sx={{ mb: 1, '& .MuiFormControlLabel-label': { fontWeight: 'medium' } }}
          />
          <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 1, mb: 2 }}>
            {visibleStations.map((group) => (
              <FormControlLabel
                key={group.station.id}
                control={
                  <Checkbox
                    checked={isGroupChecked(checkedIds, group)}
                    onChange={() => toggleStation(group)}
                  />
                }
                label={<StationName station={group.station} sitesById={sitesById} />}
                sx={{ opacity: group.station.status === 'checked_out' ? 0.6 : 1 }}
              />
            ))}
          </Box>
          </>
        )}

        {/* Operating position describes the reporting station, not the pair -
            see docs/ROADMAP.md "Operating position" for why it lives here. */}
        {/* On a net with sites, picking one puts this check-in at that site
            (CheckIn.coverage_site_id), which is what Coverage by site groups
            on. Typed text that isn't a site name is an ordinary position. */}
        <Autocomplete
          freeSolo
          options={positionOptions}
          groupBy={sites.length > 0 ? (option) => (siteForPosition(option) ? 'Sites' : 'Other') : undefined}
          value={operatingPosition}
          onChange={(_, newValue) => setOperatingPosition(newValue || '')}
          onInputChange={(_, newInputValue) => setOperatingPosition(newInputValue)}
          renderInput={(params) => (
            <TextField
              {...params}
              label="Operating Position"
              margin="normal"
              placeholder={sites.length > 0 ? 'Pick a site, or Home, or type your own' : 'Home, Field Deployed, or type your own'}
              helperText={sites.length > 0
                ? `Where ${reporterCheckIn.callsign} is operating from on this net`
                : `Describes ${reporterCheckIn.callsign}'s setup, not this report`}
            />
          )}
        />

        {/* ========== THE RADIO THERE ========== */}
        {/* What reached: a 5W handheld and a 50W radio on the roof are different results. */}
        {canEditRadio && (
          <Box sx={{ mt: 2 }}>
            <RadioFields value={radio} onChange={setRadio} />
          </Box>
        )}

        {/* ========== REPEATERS AND NODES ========== */}
        {/* Whether this station got into each of the net's repeaters, packet
            nodes and gateways. Unlike the checkboxes above, "couldn't reach"
            is recorded: it's a finding. Blank = didn't try. */}
        {targets.length > 0 && (
          <Box sx={{ mt: 2 }}>
            <Typography variant="subtitle2">Repeaters and nodes</Typography>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mb: 1
              }}>
              Could {reporterCheckIn.callsign} get into each one? Leave it at Didn't try if they didn't.
            </Typography>
            {targets.map((target) => {
              const entry = access[target.id];
              return (
                <Box
                  key={target.id}
                  sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1.2fr 1fr 1.6fr' }, gap: 1, alignItems: 'center', mb: 1 }}
                >
                  <Typography variant="body2" sx={{
                    fontWeight: "medium"
                  }}>{target.name}</Typography>
                  <FormControl size="small">
                    <Select
                      value={entry?.result || ''}
                      displayEmpty
                      onChange={(e) => setAccessResult(target.id, e.target.value as '' | 'reached' | 'failed')}
                      inputProps={{ 'aria-label': `Result for ${target.name}` }}
                    >
                      <MenuItem value=""><em>Didn't try</em></MenuItem>
                      <MenuItem value="reached">Reached</MenuItem>
                      <MenuItem value="failed">Couldn't reach</MenuItem>
                    </Select>
                  </FormControl>
                  <TextField
                    size="small"
                    placeholder="Note (optional)"
                    value={entry?.note || ''}
                    disabled={!entry}
                    onChange={(e) => setAccessNote(target.id, e.target.value)}
                    slotProps={{
                      htmlInput: { maxLength: 500, 'aria-label': `Note for ${target.name}` }
                    }}
                  />
                </Box>
              );
            })}
          </Box>
        )}

        {/* ========== OUTSIDE THE NET ========== */}
        {/* Stations reached that never checked in, such as a neighboring
            county's EOC. They feed the Counties reached list. */}
        <Box sx={{ mt: 2 }}>
          <Typography variant="subtitle2">Outside the net</Typography>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mb: 1
            }}>
            Stations {reporterCheckIn.callsign} reached that aren't checked in, such as another county's EOC.
          </Typography>
          {contacts.map((contact, index) => (
            <Box
              key={index}
              sx={{
                display: 'grid',
                gridTemplateColumns: { xs: '1fr 1fr', sm: '1fr 1.4fr 1fr 0.6fr' },
                gap: 1,
                alignItems: 'center',
                mb: 1.5,
                pb: 1.5,
                borderBottom: 1,
                borderColor: 'divider',
              }}
            >
              <TextField size="small" label="Callsign" value={contact.callsign}
                onChange={(e) => updateContact(index, { callsign: e.target.value.toUpperCase() })} />
              <TextField size="small" label="Station or agency" value={contact.station}
                onChange={(e) => updateContact(index, { station: e.target.value })} />
              <TextField size="small" label="County" value={contact.county}
                onChange={(e) => updateContact(index, { county: e.target.value })} />
              <TextField size="small" label="State" value={contact.state}
                onChange={(e) => updateContact(index, { state: e.target.value.toUpperCase() })} />
              {netFrequencies.length > 0 && (
                <FormControl size="small" sx={{ gridColumn: { xs: '1 / -1', sm: 'span 2' } }}>
                  <InputLabel id={`contact-frequency-${index}`}>Frequency</InputLabel>
                  <Select<number | ''>
                    labelId={`contact-frequency-${index}`}
                    label="Frequency"
                    value={contact.frequency_id ?? ''}
                    onChange={(e) => updateContact(index, { frequency_id: e.target.value === '' ? null : Number(e.target.value) })}
                  >
                    <MenuItem value=""><em>No specific frequency</em></MenuItem>
                    {netFrequencies.map((freq: any) => (
                      <MenuItem key={freq.id} value={freq.id}>{frequencyLabel(freq)}</MenuItem>
                    ))}
                  </Select>
                </FormControl>
              )}
              <FormControl size="small">
                <InputLabel id={`contact-direction-${index}`}>Direction</InputLabel>
                <Select
                  labelId={`contact-direction-${index}`}
                  label="Direction"
                  value={contact.two_way ? 'two_way' : 'heard'}
                  onChange={(e) => updateContact(index, { two_way: e.target.value === 'two_way' })}
                >
                  <MenuItem value="two_way">Two-way</MenuItem>
                  <MenuItem value="heard">Heard only</MenuItem>
                </Select>
              </FormControl>
              <Box sx={{ justifySelf: 'end' }}>
                <IconButton aria-label="Remove this contact" onClick={() => removeContact(index)}>
                  <DeleteOutlineIcon />
                </IconButton>
              </Box>
            </Box>
          ))}
          <Button startIcon={<AddIcon />} onClick={addContact}>Add contact</Button>
        </Box>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={saving}>Cancel</Button>
        <Button variant="contained" onClick={handleSave} disabled={saving}>Save</Button>
      </DialogActions>
    </Dialog>
  );
};

export default CanHearDialog;
