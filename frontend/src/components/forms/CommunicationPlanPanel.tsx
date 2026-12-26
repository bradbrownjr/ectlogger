import React, { useEffect, useRef, useState } from 'react';
import {
  TextField,
  Typography,
  Box,
  FormControl,
  Select,
  MenuItem,
  Checkbox,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TableSortLabel,
  TablePagination,
  IconButton,
  InputAdornment,
  Button,
  Tooltip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
  FormControlLabel,
  Switch,
} from '@mui/material';
import SearchIcon from '@mui/icons-material/Search';
import ClearIcon from '@mui/icons-material/Clear';
import EditIcon from '@mui/icons-material/Edit';
import DeleteIcon from '@mui/icons-material/Delete';
import DescriptionIcon from '@mui/icons-material/Description';
import { Link as RouterLink } from 'react-router-dom';
import { frequencyApi, FrequencyFormContext } from '../../services/api';
import { teamRadioPlanApi, type RadioPlanNetChannels } from '../../services/teamRadioPlans';
import { useAuth } from '../../contexts/AuthContext';
import { getErrorMessage } from '../../utils/apiErrors';
import { FREQUENCY_MODES, frequencyEntryFor } from '../../utils/frequencyModes';
import FrequencyChangeRequestDialog, { FrequencyChangeRequest } from './FrequencyChangeRequestDialog';
import FrequencyRadioFieldsEditor, { EMPTY_RADIO_DRAFT, RadioDraft, radioDraftFrom } from './FrequencyRadioFields';
import ChannelPlanEditor from './ChannelPlanEditor';
import { ChannelPlanEntry, FrequencyRadioFields, frequencyDetails, radioFieldsPayload } from '../../utils/channelPlan';
import {
  FrequencySortField,
  SortDirection,
  clampPage,
  filterFrequencies,
  pageRows,
  sortFrequencies,
} from '../../utils/communicationPlanTable';
import { planChannelsFirst, planUses } from '../../utils/radioPlan';

// ========== SHARED COMMUNICATION PLAN PANEL ==========
// Frequency / channel selection table used by both CreateSchedule and CreateNet.
// Frequencies are one list shared by every net and schedule. Whoever added a
// frequency may edit or delete it here while no other net, schedule or
// check-in uses it; admins may edit any (routers/frequencies.py::
// change_refusal). Anything refused can be sent to the admins as a request
// (FrequencyChangeRequestDialog).

export interface FrequencyItem extends FrequencyRadioFields {
  id?: number;
  frequency?: string;
  mode: string;
  network?: string;
  talkgroup?: string;
  description?: string;
  // Server's reason the viewer can't change it, or null when they can
  edit_refused?: string | null;
  delete_refused?: string | null;
}

// Fields of the add row, of a row being edited and of a team radio plan's
// New frequency window (NewFrequencyDialog.tsx), with the repeater
// fields (offset, tones, N/W) in FrequencyRadioFields.tsx
export interface FrequencyDraft extends RadioDraft {
  frequency: string;
  mode: string;
  network: string;
  talkgroup: string;
  description: string;
}

export const EMPTY_DRAFT: FrequencyDraft = { frequency: '', mode: 'FM', network: '', talkgroup: '', description: '', ...EMPTY_RADIO_DRAFT };

export const toPayload = (d: FrequencyDraft) => ({
  frequency: d.frequency || null,
  mode: d.mode,
  network: d.network || null,
  talkgroup: d.talkgroup || null,
  description: d.description || null,
  ...radioFieldsPayload(d.mode, d),
});

const toDraft = (f: FrequencyItem): FrequencyDraft => ({
  frequency: f.frequency || '',
  mode: f.mode,
  network: f.network || '',
  talkgroup: f.talkgroup || '',
  description: f.description || '',
  ...radioDraftFrom(f),
});

// "3.940 SSB (ME ARES 75m)", "146.940 FM −0.600 PL 100.0 W (Club repeater)"
const describeFrequency = (f: { frequency?: string | null; network?: string | null; mode: string; talkgroup?: string | null; description?: string | null } & FrequencyRadioFields) => {
  const text = [f.frequency || f.network, f.mode, f.talkgroup ? `TG ${f.talkgroup}` : '', frequencyDetails(f)]
    .filter(Boolean).join(' ');
  return f.description ? `${text} (${f.description})` : text;
};

// The Build an ICS-205 switch and what it shows. The page holds the state
// (CreateNet, CreateSchedule) and keeps the plan in step with the
// selection (utils/channelPlan.ts::syncChannelPlan).
export interface Ics205Settings {
  enabled: boolean;
  setEnabled: (enabled: boolean) => void;
  plan: ChannelPlanEntry[];
  setPlan: React.Dispatch<React.SetStateAction<ChannelPlanEntry[]>>;
  specialInstructions: string;
  setSpecialInstructions: (text: string) => void;
  // Edit Net only: the net's ICS-205 page
  openLink?: string;
}

interface CommunicationPlanPanelProps {
  frequencies: FrequencyItem[];
  setFrequencies: React.Dispatch<React.SetStateAction<FrequencyItem[]>>;
  selectedFrequencyIds: number[];
  setSelectedFrequencyIds: React.Dispatch<React.SetStateAction<number[]>>;
  // Coverage logging on: which of the selected frequencies collect coverage
  // reports. Stored as an exclusion list (Net/NetTemplate
  // .coverage_excluded_frequency_ids) so a frequency added later collects
  // them by default. Omit both to hide the section.
  coverageExcludedFrequencyIds?: number[];
  setCoverageExcludedFrequencyIds?: React.Dispatch<React.SetStateAction<number[]>>;
  // The net or schedule being edited, whose own use of a frequency doesn't
  // stop its creator from fixing it. Omit when creating a new one.
  context?: FrequencyFormContext;
  // The linked team, whose adopted radio plans' channels are listed first.
  // Null (no team) sends nothing and lists as it does without the feature.
  teamId?: number | null;
  // Build an ICS-205. Omit to hide the section.
  ics205?: Ics205Settings;
}

const CommunicationPlanPanel: React.FC<CommunicationPlanPanelProps> = ({
  frequencies,
  setFrequencies,
  selectedFrequencyIds,
  setSelectedFrequencyIds,
  coverageExcludedFrequencyIds,
  setCoverageExcludedFrequencyIds,
  context,
  teamId = null,
  ics205,
}) => {
  const { user } = useAuth();
  const [newFrequency, setNewFrequency] = useState<FrequencyDraft>(EMPTY_DRAFT);
  // Row being edited in place, and its fields
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<FrequencyDraft>(EMPTY_DRAFT);
  // The server's reason it refused an add or an edit (a 422), shown under the row
  const [addError, setAddError] = useState<string | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<FrequencyItem | null>(null);
  const [changeRequest, setChangeRequest] = useState<FrequencyChangeRequest | null>(null);
  const [frequencyFilter, setFrequencyFilter] = useState('');
  // Narrows the shared list to this net's or schedule's own frequencies.
  const [selectedOnly, setSelectedOnly] = useState(false);
  const [frequencySortField, setFrequencySortField] = useState<FrequencySortField>('mode');
  const [frequencySortDirection, setFrequencySortDirection] = useState<SortDirection>('asc');
  // Default order lists the frequencies already in use first; clicking a
  // column heading turns that off and sorts by the column alone.
  const [selectedFirst, setSelectedFirst] = useState(true);
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(25);

  // ---- Snapshot of the selection when the tab opened ----
  // Listed first by default. Follows the selection until the user first
  // ticks, adds or deletes something (an edit form's net or schedule loads
  // after this tab can mount), then stays put so rows don't move under the
  // pointer. A frequency added here joins it, so it shows at the top.
  const [pinnedIds, setPinnedIds] = useState<number[]>(selectedFrequencyIds);
  const pinnedFrozen = useRef(false);
  useEffect(() => {
    if (!pinnedFrozen.current) setPinnedIds(selectedFrequencyIds);
  }, [selectedFrequencyIds]);

  // ---- The linked team's radio plan ----
  // The server decides which plans this user may use; someone outside the
  // team gets none and sees the ordinary list. Changing or clearing the team
  // drops the group at once and leaves the ticked boxes alone. The answer is
  // kept with the team it is for, so a late one never shows under another.
  const [teamPlan, setTeamPlan] = useState<RadioPlanNetChannels & { teamId: number }>();
  const [planRevision, setPlanRevision] = useState(0);
  const netId = context?.net_id;
  const templateId = context?.template_id;
  useEffect(() => {
    if (teamId === null) return undefined;
    let active = true;
    teamRadioPlanApi.channels(teamId, { net_id: netId, template_id: templateId })
      .then(({ data }) => { if (active) setTeamPlan({ ...data, teamId }); })
      // The plan is a suggestion: without it the ordinary list still works.
      .catch((error) => console.error('Failed to load the team radio plan:', error));
    return () => { active = false; };
  }, [teamId, netId, templateId, planRevision]);
  const planChannels = teamPlan && teamPlan.teamId === teamId ? teamPlan.channels : [];
  const planById = new Map(planChannels.map((channel) => [channel.frequency.id, channel]));

  // The page loads the shared list up to a limit; a plan's channel past it joins the list.
  useEffect(() => {
    const listed = new Set(frequencies.map((f) => f.id));
    const missing = planChannels.map((channel) => channel.frequency).filter((f) => !listed.has(f.id));
    if (frequencies.length && missing.length) setFrequencies((prev) => [...prev, ...missing]);
    // planChannels follows teamPlan and teamId
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [frequencies, teamPlan, teamId]);

  // ---- Filtering, sorting and paging (utils/communicationPlanTable.ts) ----
  // Filter and Selected only apply to the whole list, before paging.
  const filteredFrequencies = filterFrequencies(frequencies, frequencyFilter, selectedOnly, selectedFrequencyIds);
  // The team's plan stays first whatever the filter or sort; the sort orders the rest.
  const { rows: sortedFrequencies, planned } = planChannelsFirst(
    sortFrequencies(
      filteredFrequencies,
      frequencySortField,
      frequencySortDirection,
      selectedFirst ? pinnedIds : null,
    ),
    planChannels.map((channel) => channel.frequency.id),
  );
  const currentPage = clampPage(page, sortedFrequencies.length, rowsPerPage);
  const firstVisible = rowsPerPage < 0 ? 0 : currentPage * rowsPerPage;
  const visibleFrequencies = pageRows(sortedFrequencies, currentPage, rowsPerPage);

  const handleFrequencySort = (field: FrequencySortField) => {
    if (selectedFirst) {
      // First heading click: plain ascending sort by that column
      setSelectedFirst(false);
      setFrequencySortField(field);
      setFrequencySortDirection('asc');
    } else if (frequencySortField === field) {
      setFrequencySortDirection(frequencySortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setFrequencySortField(field);
      setFrequencySortDirection('asc');
    }
    setPage(0);
  };

  // ---- Add a frequency ----
  const handleAddFrequency = async (e?: React.KeyboardEvent) => {
    if (e && e.key !== 'Enter') return;
    if (!newFrequency.frequency && !newFrequency.network) return;
    try {
      const response = await frequencyApi.create(toPayload(newFrequency));
      setFrequencies([...frequencies, response.data]);
      setSelectedFrequencyIds([...selectedFrequencyIds, response.data.id]);
      pinnedFrozen.current = true;
      setPinnedIds((prev) => [...prev, response.data.id]);
      setNewFrequency(EMPTY_DRAFT);
      setAddError(null);
    } catch (error) {
      console.error('Failed to create frequency:', error);
      setAddError(getErrorMessage(error, 'Failed to create the frequency. Check that you filled in required fields.'));
    }
  };

  // ---- Edit or delete a frequency ----
  // The list says up front whether the server will refuse (edit_refused /
  // delete_refused); a refusal opens the request-to-admins dialog instead.
  // A 403 from a list gone stale (another net started using it meanwhile)
  // lands in the same dialog.
  const openChangeRequest = (freq: FrequencyItem, action: 'edit' | 'delete', message: string) => {
    const proposed = action === 'edit' ? toPayload(editDraft) : undefined;
    setChangeRequest({
      frequencyId: freq.id!,
      action,
      message,
      current: describeFrequency(freq),
      proposed,
      proposedText: proposed ? describeFrequency(proposed as any) : undefined,
    });
  };

  const refusalFrom = (error: any): string | null => {
    const detail = error.response?.data?.detail;
    return error.response?.status === 403 && detail?.code === 'frequency_change_refused' ? detail.message : null;
  };

  const startEdit = (freq: FrequencyItem) => {
    setEditingId(freq.id!);
    setEditDraft(toDraft(freq));
    setEditError(null);
  };

  const handleSaveEdit = async (e?: React.KeyboardEvent) => {
    if (e && e.key !== 'Enter') return;
    const freq = frequencies.find((f) => f.id === editingId);
    if (!freq || (!editDraft.frequency && !editDraft.network)) return;
    if (freq.edit_refused) {
      openChangeRequest(freq, 'edit', freq.edit_refused);
      return;
    }
    try {
      const response = await frequencyApi.update(freq.id!, toPayload(editDraft), context);
      setFrequencies(frequencies.map((f) => (f.id === freq.id ? response.data : f)));
      // The plan's own copy may differ from the entry now
      if (planById.has(freq.id!)) setPlanRevision((n) => n + 1);
      setEditingId(null);
    } catch (error: any) {
      const refusal = refusalFrom(error);
      if (refusal) {
        openChangeRequest(freq, 'edit', refusal);
      } else {
        setEditError(getErrorMessage(error, 'Failed to save the frequency.'));
      }
    }
  };

  const handleDeleteClick = (freq: FrequencyItem) => {
    if (!freq.delete_refused) {
      setDeleteTarget(freq);
    } else if (user?.role === 'admin') {
      // An admin can't be refused for permission, only because it's in use
      alert(freq.delete_refused);
    } else {
      openChangeRequest(freq, 'delete', freq.delete_refused);
    }
  };

  const handleConfirmDelete = async () => {
    const freq = deleteTarget;
    if (!freq) return;
    setDeleteTarget(null);
    try {
      await frequencyApi.delete(freq.id!, context);
      pinnedFrozen.current = true;
      setFrequencies(frequencies.filter((f) => f.id !== freq.id));
      setTeamPlan((prev) => prev && { ...prev, channels: prev.channels.filter((channel) => channel.frequency.id !== freq.id) });
      setSelectedFrequencyIds((prev) => prev.filter((id) => id !== freq.id));
      setCoverageExcludedFrequencyIds?.((prev) => prev.filter((id) => id !== freq.id));
      if (editingId === freq.id) setEditingId(null);
    } catch (error: any) {
      const refusal = refusalFrom(error);
      if (refusal) {
        openChangeRequest(freq, 'delete', refusal);
      } else {
        alert(getErrorMessage(error, 'Failed to delete the frequency.'));
      }
    }
  };

  const toggleSelection = (id: number) => {
    pinnedFrozen.current = true;
    setSelectedFrequencyIds((prev: number[]) =>
      prev.includes(id) ? prev.filter((fid: number) => fid !== id) : [...prev, id]
    );
  };

  const getDisplayText = (freq: FrequencyItem) => {
    if (freq.frequency) return freq.frequency;
    if (freq.network) return freq.network;
    return 'N/A';
  };

  // ---- Row renderers ----
  // Mode / frequency / TG / description inputs, shared by the add row and a
  // row being edited so the two can't drift.
  const renderEditorCells = (
    draft: FrequencyDraft,
    setDraft: (d: FrequencyDraft) => void,
    onKeyPress: (e: React.KeyboardEvent) => void,
  ) => {
    const entry = frequencyEntryFor(draft.mode);
    const isAnalog = entry === 'frequency';
    const isYSF = entry === 'room';

    return (
      <>
        <TableCell>
          <FormControl size="small" fullWidth>
            <Select
              value={draft.mode}
              onChange={(e: any) => setDraft({ ...draft, mode: e.target.value })}
            >
              {FREQUENCY_MODES.map((m) => (
                <MenuItem key={m.value} value={m.value}>{m.label}</MenuItem>
              ))}
            </Select>
          </FormControl>
        </TableCell>
        <TableCell>
          {isAnalog ? (
            <TextField size="small" fullWidth value={draft.frequency}
              onChange={(e: any) => setDraft({ ...draft, frequency: e.target.value, network: '', talkgroup: '' })}
              onKeyPress={onKeyPress} placeholder="146.520 MHz"
            />
          ) : (
            <TextField size="small" fullWidth value={draft.network}
              onChange={(e: any) => setDraft({ ...draft, network: e.target.value, frequency: '' })}
              onKeyPress={onKeyPress} placeholder={isYSF ? 'UFB, America-Link...' : 'Network name'}
            />
          )}
        </TableCell>
        <TableCell>
          {!isAnalog && !isYSF ? (
            <TextField size="small" fullWidth value={draft.talkgroup}
              onChange={(e: any) => setDraft({ ...draft, talkgroup: e.target.value })}
              onKeyPress={onKeyPress} placeholder="TG"
            />
          ) : '-'}
        </TableCell>
        <TableCell>
          <TextField size="small" fullWidth value={draft.description}
            onChange={(e: any) => setDraft({ ...draft, description: e.target.value })}
            onKeyPress={onKeyPress} placeholder="Optional"
          />
        </TableCell>
      </>
    );
  };

  // Second line under the add row and a row being edited: the repeater
  // fields, and the server's reason when it refused the save.
  const renderRadioRow = (
    draft: FrequencyDraft,
    setDraft: (d: FrequencyDraft) => void,
    onKeyPress: (e: React.KeyboardEvent) => void,
    error: string | null,
  ) => (
    <TableRow>
      <TableCell padding="checkbox" sx={{ borderTop: 0 }} />
      <TableCell colSpan={5} sx={{ pt: 0 }}>
        {/* On a phone the table scrolls sideways, and this cell is as wide
            as the whole table. Held to the visible width (100cqw of the
            TableContainer) and pinned to its left edge, so every field shows. */}
        <Box sx={{ position: 'sticky', left: 0, maxWidth: 'calc(100cqw - 96px)' }}>
          <FrequencyRadioFieldsEditor
            mode={draft.mode}
            value={draft}
            onChange={(radio) => setDraft({ ...draft, ...radio })}
            onKeyPress={onKeyPress}
          />
          {/* Shows when the server refused the frequency (a 422) */}
          {error && (
            <Typography variant="body2" color="error" role="alert" sx={{ mt: 1 }}>{error}</Typography>
          )}
        </Box>
      </TableCell>
    </TableRow>
  );

  const renderRow = (freq: FrequencyItem) => {
    // ========== ROW BEING EDITED ==========
    if (freq.id === editingId) {
      return (
        <React.Fragment key={freq.id}>
          {/* No line between this row and its repeater fields below */}
          <TableRow sx={{ '& > td': { borderBottom: 0 } }}>
            <TableCell padding="checkbox">
              <Checkbox
                checked={selectedFrequencyIds.includes(freq.id!)}
                onChange={() => toggleSelection(freq.id!)}
              />
            </TableCell>
            {renderEditorCells(editDraft, setEditDraft, handleSaveEdit)}
            <TableCell sx={{ whiteSpace: 'nowrap' }}>
              <Button type="button" size="small" variant="contained" onClick={() => handleSaveEdit()}
                disabled={!editDraft.frequency && !editDraft.network}
              >
                Save
              </Button>
              <Button type="button" size="small" onClick={() => setEditingId(null)} sx={{ ml: 1 }}>
                Cancel
              </Button>
            </TableCell>
          </TableRow>
          {renderRadioRow(editDraft, setEditDraft, handleSaveEdit, editError)}
        </React.Fragment>
      );
    }

    const hasTalkgroup = frequencyEntryFor(freq.mode) === 'network';
    const planned = planById.get(freq.id!);

    return (
      <TableRow key={freq.id}>
        <TableCell padding="checkbox">
          <Checkbox
            checked={selectedFrequencyIds.includes(freq.id!)}
            onChange={() => toggleSelection(freq.id!)}
          />
        </TableCell>
        <TableCell>{freq.mode}</TableCell>
        <TableCell>
          {getDisplayText(freq)}
          {/* A repeater's offset, tones and N/W, in the chips' wording */}
          {frequencyDetails(freq) && (
            <Typography
              variant="caption"
              sx={{
                color: "text.secondary",
                display: "block"
              }}>
              {frequencyDetails(freq)}
            </Typography>
          )}
          {/* A channel in the team's plan: its role and the plan, and whether the entry has changed since */}
          {planned && (
            <Typography
              variant="caption"
              sx={{
                color: "text.secondary",
                display: "block"
              }}>{planUses(planned)}</Typography>
          )}
          {planned?.changed && (
            <Typography
              variant="caption"
              sx={{
                color: "warning.main",
                display: "block"
              }}>Changed since the plan was adopted</Typography>
          )}
        </TableCell>
        <TableCell>{hasTalkgroup && freq.talkgroup ? freq.talkgroup : '-'}</TableCell>
        <TableCell>{freq.description || '-'}</TableCell>
        {/* Offered on every row: one the viewer can't change opens a request to the admins */}
        <TableCell sx={{ whiteSpace: 'nowrap' }}>
          <Tooltip title={freq.edit_refused ? 'Request a change' : 'Edit frequency'}>
            <IconButton size="small" onClick={() => startEdit(freq)} aria-label={`Edit ${describeFrequency(freq)}`}>
              <EditIcon fontSize="small" />
            </IconButton>
          </Tooltip>
          <Tooltip title={freq.delete_refused ? 'Request deletion' : 'Delete frequency'}>
            <IconButton size="small" color="error" onClick={() => handleDeleteClick(freq)} aria-label={`Delete ${describeFrequency(freq)}`}>
              <DeleteIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        </TableCell>
      </TableRow>
    );
  };

  // Names the rows below it. Shows only while the linked team's plan has channels in the list.
  const renderGroupRow = (label: string) => (
    <TableRow key={label}>
      <TableCell colSpan={6} component="th" scope="rowgroup" sx={{ bgcolor: 'action.hover', fontWeight: 600 }}>
        <Box component="span" sx={{ position: 'sticky', left: 16 }}>{label}</Box>
      </TableCell>
    </TableRow>
  );

  const renderNewRow = () => (
    <>
      <TableRow sx={{ '& > td': { borderBottom: 0 } }}>
        <TableCell padding="checkbox"></TableCell>
        {renderEditorCells(newFrequency, setNewFrequency, handleAddFrequency)}
        <TableCell>
          <Button type="button" size="small" variant="contained" onClick={() => handleAddFrequency()}
            disabled={!newFrequency.frequency && !newFrequency.network}
          >
            Add
          </Button>
        </TableCell>
      </TableRow>
      {renderRadioRow(newFrequency, setNewFrequency, handleAddFrequency, addError)}
    </>
  );

  return (
    <>
      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mb: 2
        }}>
        Check the boxes to select frequencies. Press Enter in any field to add a new frequency. You can edit or delete a frequency you added until another net uses it.
      </Typography>

      {/* ========== FREQUENCY FILTER ========== */}
      <Box sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 2, flexWrap: 'wrap' }}>
        <TextField
          size="small" placeholder="Filter frequencies..." value={frequencyFilter}
          onChange={(e) => { setFrequencyFilter(e.target.value); setPage(0); }}
          sx={{ flexGrow: 1, maxWidth: 400 }}
          slotProps={{
            input: {
              startAdornment: (
                <InputAdornment position="start"><SearchIcon color="action" fontSize="small" /></InputAdornment>
              ),
              endAdornment: frequencyFilter && (
                <InputAdornment position="end">
                  <IconButton size="small" aria-label="Clear filter" onClick={() => { setFrequencyFilter(''); setPage(0); }}><ClearIcon fontSize="small" /></IconButton>
                </InputAdornment>
              ),
            }
          }}
        />
        <FormControlLabel
          control={<Switch size="small" checked={selectedOnly} onChange={(e) => { setSelectedOnly(e.target.checked); setPage(0); }} />}
          label="Selected only"
          sx={{ mr: 0, whiteSpace: 'nowrap' }}
        />
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            whiteSpace: 'nowrap'
          }}>
          {filteredFrequencies.length} of {frequencies.length}
        </Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            whiteSpace: 'nowrap'
          }}>
          {selectedFrequencyIds.length} selected
        </Typography>
      </Box>

      {/* A size container, so the repeater-fields line can fit the visible width */}
      <TableContainer sx={{ containerType: 'inline-size' }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell padding="checkbox">Use</TableCell>
              {(['mode', 'frequency', 'talkgroup', 'description'] as FrequencySortField[]).map((field) => (
                // No heading shows as sorted while the default selected-first order is on
                <TableCell key={field} sortDirection={!selectedFirst && frequencySortField === field ? frequencySortDirection : false}>
                  <TableSortLabel
                    active={!selectedFirst && frequencySortField === field}
                    direction={frequencySortField === field ? frequencySortDirection : 'asc'}
                    onClick={() => handleFrequencySort(field)}
                  >
                    {field === 'frequency' ? 'Frequency/Network' : field === 'talkgroup' ? 'TG/Room' : field.charAt(0).toUpperCase() + field.slice(1)}
                  </TableSortLabel>
                </TableCell>
              ))}
              <TableCell>Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {visibleFrequencies.map((freq: FrequencyItem, i) => (
              <React.Fragment key={freq.id}>
                {/* The plan's heading on each page it reaches, then one where the other frequencies start */}
                {planned > 0 && i === 0 && firstVisible < planned && renderGroupRow(`${teamPlan?.team} radio plan`)}
                {planned > 0 && firstVisible + i === planned && renderGroupRow('Other frequencies')}
                {renderRow(freq)}
              </React.Fragment>
            ))}
            {/* The add row is on every page */}
            {renderNewRow()}
          </TableBody>
        </Table>
      </TableContainer>
      <TablePagination
        component="div"
        count={sortedFrequencies.length}
        page={currentPage}
        onPageChange={(_, newPage) => setPage(newPage)}
        rowsPerPage={rowsPerPage}
        onRowsPerPageChange={(e) => { setRowsPerPage(parseInt(e.target.value, 10)); setPage(0); }}
        rowsPerPageOptions={[25, 50, { label: 'All', value: -1 }]}
        labelRowsPerPage="Per page:"
      />

      {/* ========== BUILD AN ICS-205 ========== */}
      {/* The switch, and when it's on, the channel plan and block 5 */}
      {ics205 && (
        <Box sx={{ mt: 3 }}>
          <FormControlLabel
            control={<Switch checked={ics205.enabled} onChange={(e) => ics205.setEnabled(e.target.checked)} />}
            label="Build an ICS-205"
          />
          <Typography
            variant="caption"
            sx={{
              color: "text.secondary",
              display: "block",
              mb: 1
            }}>
            Gives each channel a role and an ICS function, and adds the ICS-205 radio plan to the net's Reports menu.
          </Typography>
          {/* Edit Net, with the switch on: the net's ICS-205 page */}
          {ics205.enabled && ics205.openLink && (
            <Button component={RouterLink} to={ics205.openLink} size="small" target="_blank" rel="noopener" startIcon={<DescriptionIcon />} sx={{ mb: 1 }}>
              Open ICS-205
            </Button>
          )}
          {/* Shows while the switch is on */}
          {ics205.enabled && (
            <>
              <Typography variant="subtitle2" sx={{ mt: 1 }}>ICS-205 channel plan</Typography>
              <Typography
                variant="caption"
                sx={{
                  color: "text.secondary",
                  display: "block",
                  mb: 1
                }}>
                The selected frequencies, in the order they print as channels 1, 2, 3.
              </Typography>
              <ChannelPlanEditor plan={ics205.plan} setPlan={ics205.setPlan} frequencies={frequencies} />
              <TextField
                label="Special instructions"
                value={ics205.specialInstructions}
                onChange={(e) => ics205.setSpecialInstructions(e.target.value)}
                multiline
                minRows={3}
                fullWidth
                sx={{ mt: 2 }}
                helperText="For example: cross-band repeaters, linked repeaters, or what to do when the primary channel fails."
                slotProps={{
                  htmlInput: { maxLength: 5000 }
                }}
              />
            </>
          )}
        </Box>
      )}

      {/* ========== DELETE CONFIRMATION ========== */}
      <Dialog open={!!deleteTarget} onClose={() => setDeleteTarget(null)}>
        <DialogTitle>Delete frequency?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            {deleteTarget && describeFrequency(deleteTarget)} will be removed from the shared list.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteTarget(null)}>Cancel</Button>
          <Button onClick={handleConfirmDelete} color="error" variant="contained">Delete</Button>
        </DialogActions>
      </Dialog>

      {/* ========== REQUEST A CHANGE FROM THE ADMINS ========== */}
      <FrequencyChangeRequestDialog
        request={changeRequest}
        context={context}
        onClose={() => {
          setChangeRequest(null);
          setEditingId(null);
        }}
      />

      {/* ========== COVERAGE FREQUENCIES ========== */}
      {/* Only when coverage logging is on: a drill's repeater or DMR
          talkgroup says nothing about who hears whom directly, so the
          manager can leave it out of the "who can you hear?" dialog. */}
      {coverageExcludedFrequencyIds && setCoverageExcludedFrequencyIds && selectedFrequencyIds.length > 0 && (
        <Box sx={{ mt: 3 }}>
          <Typography variant="subtitle2">Coverage reports</Typography>
          <Typography
            variant="caption"
            sx={{
              color: "text.secondary",
              display: "block",
              mb: 1
            }}>
            Untick repeaters and talkgroups. Everyone hears everyone through them, so only direct (simplex) frequencies
            say who can reach whom. To record whether a site could get into a repeater, add it as a site of type
            Repeater or node instead.
          </Typography>
          {frequencies
            .filter((f) => f.id != null && selectedFrequencyIds.includes(f.id))
            .map((f) => (
              <Box key={f.id}>
                <Checkbox
                  size="small"
                  checked={!coverageExcludedFrequencyIds.includes(f.id!)}
                  onChange={(e) => setCoverageExcludedFrequencyIds((prev) =>
                    e.target.checked ? prev.filter((id) => id !== f.id) : [...prev, f.id!]
                  )}
                  slotProps={{
                    input: { 'aria-label': `Collect coverage reports on ${getDisplayText(f)} ${f.mode}` }
                  }}
                />
                <Typography variant="body2" component="span">
                  {getDisplayText(f)} {f.mode}{f.talkgroup ? ` TG ${f.talkgroup}` : ''}{f.description ? ` (${f.description})` : ''}
                </Typography>
              </Box>
            ))}
        </Box>
      )}
    </>
  );
};

export default CommunicationPlanPanel;
