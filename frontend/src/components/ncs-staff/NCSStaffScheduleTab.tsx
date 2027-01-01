import React, { useState } from 'react';
import {
  Box,
  Typography,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  IconButton,
  Chip,
  TextField,
  Autocomplete,
  Tooltip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControlLabel,
  Radio,
  RadioGroup,
} from '@mui/material';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import UndoIcon from '@mui/icons-material/Undo';
import BlockIcon from '@mui/icons-material/Block';
import EventBusyIcon from '@mui/icons-material/EventBusy';
import { ncsRotationApi } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { personLabel, samePerson, SchedulePerson, toPerson, userToPerson, uniquePeople } from '../../utils/staffPeople';

interface ScheduleEntry {
  date: string;
  user_id: number | null;
  user_callsign: string | null;
  user_name: string | null;
  is_override: boolean;
  is_fifth_week: boolean;
  is_cancelled: boolean;
  override_reason: string | null;
  override_id: number | null;
  shifts_rotation?: boolean;
  trade_date?: string | null;
  is_skipped?: boolean;
  skip_label?: string | null;
}

// user_id is null for an operator added by callsign with no account yet.
interface StaffMember {
  id: number;
  user_id: number | null;
  user_callsign: string;
  user_name: string | null;
  avatar_url?: string | null;
  is_active: boolean;
  is_co_manager: boolean;
}

interface User {
  id: number;
  callsign: string;
  name: string | null;
  email: string;
}

interface TemplateSummary {
  id: number;
  name: string;
  schedule_type?: string;
  schedule_config?: Record<string, any>;
  fifth_week_user_id: number | null;
  fifth_week_user_callsign: string | null;
  fifth_week_user_name: string | null;
}

// What a swap does to the dates after it.
type SwapKind = 'once' | 'trade' | 'shift';

interface NCSStaffScheduleTabProps {
  hasTemplateContext: boolean;
  templateSummary: TemplateSummary | null;
  scheduleEntries: ScheduleEntry[];
  canEdit: boolean;
  isScheduleContext: boolean;
  scheduleId?: number;
  scheduleOwnerId?: number;
  staff: StaffMember[];
  users: User[];
  refetch: () => Promise<void>;
  reportError: (message: string) => void;
}

// ========== SCHEDULE TAB ==========
// The Schedule tab of NCSStaffModal: the upcoming-instances table plus the
// swap/cancel dialog for creating rotation overrides. The swap dialog's
// state and handlers (handleOpenSwapDialog/handleCreateOverride/
// handleCancelOverride) are exclusive to this tab — nothing else in the
// modal reads them — so they're fully self-contained here rather than
// prop-drilled from the parent. `refetch`/`reportError` map to the parent's
// shared fetchData/setError, since a successful swap needs to refresh
// scheduleEntries (owned by the parent, shared with the Rotation tab).

export const formatScheduleEntryDate = (dateStr: string) => {
  const date = new Date(dateStr);
  return date.toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  });
};

const NCSStaffScheduleTab: React.FC<NCSStaffScheduleTabProps> = ({
  hasTemplateContext,
  templateSummary,
  scheduleEntries,
  canEdit,
  isScheduleContext,
  scheduleId,
  scheduleOwnerId,
  staff,
  users,
  refetch,
  reportError,
}) => {
  const [swapDialogOpen, setSwapDialogOpen] = useState(false);
  const [selectedEntry, setSelectedEntry] = useState<ScheduleEntry | null>(null);
  const [swapUser, setSwapUser] = useState<SchedulePerson | null>(null);
  const [swapReason, setSwapReason] = useState('');
  const [isCancellation, setIsCancellation] = useState(false);
  const [swapKind, setSwapKind] = useState<SwapKind>('once');

  const handleOpenSwapDialog = (entry: ScheduleEntry) => {
    setSelectedEntry(entry);
    setSwapUser(null);
    setSwapReason('');
    setIsCancellation(false);
    setSwapKind('once');
    setSwapDialogOpen(true);
  };

  // A fifth-week operator's date is outside the rotation: nobody to move
  // down, and no turn of theirs to trade.
  const inRotation = !!selectedEntry && !selectedEntry.is_fifth_week;
  const stepLabel = templateSummary?.schedule_type === 'weekly' ? 'a week' : 'one date';

  // The next turn of whoever is picked, which a trade gives to the operator
  // they replace. Swapped, cancelled and fifth-week dates aren't their turn.
  const nextTurnOf = (person: SchedulePerson | null) => {
    if (!person || !selectedEntry) return undefined;
    const who = { user_id: person.user_id, user_callsign: person.callsign };
    return scheduleEntries.find((e) => e.date > selectedEntry.date
      && !e.is_override && !e.is_cancelled && !e.is_fifth_week && samePerson(who, e));
  };
  const tradeEntry = nextTurnOf(swapUser);
  const onDuty = selectedEntry?.user_callsign || 'The operator on duty';
  const tradeHelp = !swapUser
    ? 'Each operator takes the other one\'s turn.'
    : tradeEntry
      ? `${onDuty} takes ${swapUser.callsign}'s next turn, ${formatScheduleEntryDate(tradeEntry.date)}.`
      : `${swapUser.callsign} has no later turn to trade.`;

  const handleCreateOverride = async () => {
    if (!scheduleId || !selectedEntry) return;

    try {
      await ncsRotationApi.createOverride(scheduleId, {
        scheduled_date: selectedEntry.date,
        replacement_user_id: isCancellation ? null : swapUser?.user_id ?? null,
        replacement_callsign: isCancellation || !swapUser || swapUser.user_id != null ? null : swapUser.callsign,
        reason: swapReason || undefined,
        shifts_rotation: inRotation && !isCancellation && swapKind === 'shift',
        trade_date: inRotation && !isCancellation && swapKind === 'trade' ? tradeEntry?.date : undefined,
      });

      setSwapDialogOpen(false);
      await refetch();
    } catch (err: any) {
      reportError(getErrorMessage(err, 'Failed to create override'));
    }
  };

  const handleCancelOverride = async (entry: ScheduleEntry) => {
    const overrideId = entry.override_id;
    const question = entry.trade_date
      ? `Undo this trade? ${formatScheduleEntryDate(entry.date)} and ${formatScheduleEntryDate(entry.trade_date)} both go back to the normal rotation.`
      : entry.shifts_rotation
      ? `Undo this swap? Everyone it moved down ${stepLabel} moves back up.`
      : 'Cancel this swap and revert to the normal rotation?';
    if (!scheduleId || overrideId == null || !confirm(question)) return;

    try {
      await ncsRotationApi.deleteOverride(scheduleId, overrideId);
      await refetch();
    } catch (err: any) {
      reportError(getErrorMessage(err, 'Failed to cancel swap'));
    }
  };

  // Who can take a swap: the manager and active staff, including staff on the
  // list by callsign only, but not whoever already has the date.
  const swapCandidates: SchedulePerson[] = uniquePeople([
    ...users.filter((u: User) => u.id === scheduleOwnerId).map((u: User) => userToPerson(u)),
    ...staff.filter((s: StaffMember) => s.is_active).map((s: StaffMember) => {
      const account = s.user_id != null ? users.find((u: User) => u.id === s.user_id) : undefined;
      return account ? userToPerson(account) : toPerson(s);
    }),
  ]).filter((p: SchedulePerson) => !selectedEntry || !samePerson({ user_id: p.user_id, user_callsign: p.callsign }, selectedEntry));

  if (!hasTemplateContext) {
    return (
      <Typography
        sx={{
          color: "text.secondary",
          py: 2
        }}>This net is not linked to a schedule.
              </Typography>
    );
  }

  return (
    <Box>
      <Typography variant="subtitle2" sx={{ mb: 1 }}>
        Schedule
      </Typography>
      {templateSummary && (
        <Typography
          variant="caption"
          sx={{
            color: "text.secondary",
            display: "block",
            mb: 2
          }}>
          {templateSummary.name}
          {templateSummary.schedule_type ? ` • ${templateSummary.schedule_type}` : ''}
        </Typography>
      )}

      {scheduleEntries.length > 0 ? (
        <TableContainer component={Paper} variant="outlined">
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Date</TableCell>
                <TableCell>NCS</TableCell>
                {canEdit && isScheduleContext && <TableCell align="right">Actions</TableCell>}
              </TableRow>
            </TableHead>
            <TableBody>
              {scheduleEntries.slice(0, 12).map((entry: ScheduleEntry, idx: number) => (
                <TableRow key={idx}>
                  <TableCell>{formatScheduleEntryDate(entry.date)}</TableCell>
                  <TableCell>
                    {/* A skip date or cancelled net: "Skipped" and its name */}
                    {entry.is_skipped ? (
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                        <Chip icon={<EventBusyIcon />} label="Skipped" size="small" variant="outlined" />
                        <Typography
                          variant="body2"
                          sx={{
                            color: "text.secondary",
                            wordBreak: 'break-word'
                          }}>
                          {entry.skip_label}
                        </Typography>
                      </Box>
                    ) : entry.is_cancelled ? (
                      <Chip icon={<BlockIcon />} label="Cancelled" size="small" color="default" />
                    ) : (
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                        <Typography variant="body2">
                          {entry.user_callsign || 'TBD'}
                          {entry.user_name && ` (${entry.user_name})`}
                        </Typography>
                        {entry.is_override && <Chip label={entry.trade_date ? 'Trade' : 'Swap'} size="small" color="warning" />}
                        {entry.is_fifth_week && <Chip label="5th" size="small" color="info" variant="outlined" />}
                      </Box>
                    )}
                  </TableCell>
                  {canEdit && isScheduleContext && (
                    <TableCell align="right">
                      {entry.override_id != null && (entry.is_override || entry.is_skipped) && (
                        <Tooltip title="Revert to normal rotation">
                          <IconButton size="small" onClick={() => handleCancelOverride(entry)} color="error">
                            <UndoIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      )}
                      {!entry.is_cancelled && !entry.is_override && (
                        <Tooltip title="Swap or cancel">
                          <IconButton size="small" onClick={() => handleOpenSwapDialog(entry)}>
                            <SwapHorizIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      ) : (
        <Typography
          sx={{
            color: "text.secondary",
            py: 2
          }}>
          No upcoming schedule entries.
        </Typography>
      )}

      {/* Swap/Cancel Dialog for schedule overrides */}
      <Dialog open={swapDialogOpen} onClose={() => setSwapDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>
          {isCancellation ? 'Cancel Net' : 'Swap NCS Duty'}
        </DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ mb: 2 }}>
            {selectedEntry && (
              <>
                <strong>Date:</strong> {formatScheduleEntryDate(selectedEntry.date)}<br />
                <strong>Current NCS:</strong> {selectedEntry.user_callsign || 'TBD'}
              </>
            )}
          </Typography>

          <Box sx={{ mb: 2 }}>
            <Button
              variant={isCancellation ? 'contained' : 'outlined'}
              color={isCancellation ? 'error' : 'inherit'}
              size="small"
              onClick={() => setIsCancellation(!isCancellation)}
              sx={{ mr: 1 }}
            >
              Cancel this net
            </Button>
            <Typography variant="caption" sx={{
              color: "text.secondary"
            }}>
              (no replacement)
            </Typography>
          </Box>

          {!isCancellation && (
            <Autocomplete
              options={swapCandidates}
              getOptionLabel={(option: SchedulePerson) => personLabel(option)}
              isOptionEqualToValue={(a: SchedulePerson, b: SchedulePerson) => a.key === b.key}
              value={swapUser}
              onChange={(_: any, value: SchedulePerson | null) => {
                setSwapUser(value);
                // Nothing to trade with the new pick
                if (swapKind === 'trade' && !nextTurnOf(value)) setSwapKind('once');
              }}
              renderInput={(params: any) => (
                <TextField {...params} label="Replacement NCS" fullWidth />
              )}
              sx={{ mb: 2 }}
            />
          )}

          {/* ========== What the swap does to later dates ========== */}
          {!isCancellation && inRotation && (
            <RadioGroup
              aria-label="Later dates"
              value={swapKind}
              onChange={(e) => setSwapKind(e.target.value as SwapKind)}
              sx={{ mb: 2 }}
            >
              {[
                { value: 'once', label: 'Just this date', help: 'Everyone else keeps their dates.' },
                { value: 'trade', label: 'Trade dates', help: tradeHelp, disabled: !tradeEntry },
                {
                  value: 'shift',
                  label: `Move everyone down ${stepLabel}`,
                  help: `${onDuty} takes the next date in the rotation, and all later dates move too.`,
                },
              ].map((choice) => (
                <FormControlLabel
                  key={choice.value}
                  value={choice.value}
                  disabled={choice.disabled}
                  control={<Radio />}
                  sx={{ alignItems: 'flex-start', mb: 0.5 }}
                  label={
                    <Box sx={{ pt: 1 }}>
                      <Typography variant="body2">{choice.label}</Typography>
                      <Typography variant="caption" color="textSecondary">{choice.help}</Typography>
                    </Box>
                  }
                />
              ))}
            </RadioGroup>
          )}

          <TextField
            label="Reason (optional)"
            value={swapReason}
            onChange={(e) => setSwapReason(e.target.value)}
            fullWidth
            multiline
            rows={2}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setSwapDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={handleCreateOverride}
            color={isCancellation ? 'error' : 'primary'}
            // A swap with nobody picked used to send no replacement, which the
            // server reads as cancelling the net.
            disabled={!isCancellation && !swapUser}
          >
            {isCancellation ? 'Cancel Net' : 'Create Swap'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default NCSStaffScheduleTab;
