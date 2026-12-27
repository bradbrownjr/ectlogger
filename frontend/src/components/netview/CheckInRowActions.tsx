import React, { useState } from 'react';
import { Box, IconButton, ListItemIcon, ListItemText, Menu, MenuItem } from '@mui/material';
import DeleteIcon from '@mui/icons-material/Delete';
import EditNoteIcon from '@mui/icons-material/EditNote';
import HearingIcon from '@mui/icons-material/Hearing';
import MoreVertIcon from '@mui/icons-material/MoreVert';
import PanToolIcon from '@mui/icons-material/PanTool';
import PauseCircleOutlineIcon from '@mui/icons-material/PauseCircleOutlineOutlined';
import { canRecordHeard } from '../../utils/netLog';
import { StationRow } from '../../utils/stationRows';

// ========== ROW ACTION SLOTS ==========
// Which per-row buttons a check-in gets. A button any row in the table has
// keeps its slot on every row (an invisible stand-in where that row doesn't
// get it), so Delete and the rest line up down the column instead of
// shifting left on a checked-out row that only has Delete.
export type ActionSlot = 'edit' | 'away' | 'hand' | 'speaker' | 'delete' | 'hear';
export const ACTION_SLOTS: ActionSlot[] = ['edit', 'away', 'hand', 'speaker', 'delete', 'hear'];

interface ActionSlotContext {
  net: any;
  user: any;
  canManage: boolean;
  canReportCanHear: boolean;
  // Whether this list can open Edit your check-in.
  canEditOwn: boolean;
  // The phone list: a station's own controls are in the toolbar there, so its
  // own row gets only what net staff have on every row.
  staffOnly?: boolean;
}

export function actionSlotsFor(
  checkIn: any, { net, user, canManage, canReportCanHear, canEditOwn, staffOnly }: ActionSlotContext,
): Record<ActionSlot, boolean> {
  const own = !staffOnly && checkIn.user_id === user?.id;
  const live = (net.status === 'active' || net.status === 'lobby') && checkIn.status !== 'checked_out';
  return {
    // Your own row only: a station fixes its own check-in here, which net
    // control does by clicking the row.
    edit: own && live && canEditOwn,
    away: (canManage || own) && live,
    hand: (canManage || own) && live,
    speaker: canManage && live,
    delete: canManage,
    // Relay staff can report without managing check-ins, and a station can
    // report what it itself hears unless the net turned that off.
    hear: !!net.propagation_logging_enabled
      && (canReportCanHear || (own && net.self_can_hear_enabled !== false))
      && canRecordHeard(net, checkIn.status),
  };
}

// The buttons any row has, in order: the ones the Actions column holds a place for.
export const tableSlotsFor = (stationRows: StationRow<any>[], context: ActionSlotContext): ActionSlot[] =>
  ACTION_SLOTS.filter((slot) => stationRows.some((group) => actionSlotsFor(group.row, context)[slot]));

// ========== ONE STATION'S ACTIONS ==========
// Shared by the desktop and phone check-in lists, so both offer the same
// controls. On a phone the buttons are finger-sized (`touch`), and where they
// don't all fit beside the callsign (`compact`, a phone held upright) the
// active speaker button stays and the rest open from a menu, in words.

interface CheckInRowActionsProps {
  checkIn: any;
  // Every check-in behind this row: Delete removes them all.
  groupIds: number[];
  tableSlots: ActionSlot[];
  rowSlots: Record<ActionSlot, boolean>;
  isActiveSpeaker: boolean;
  hasHeardReports: boolean;
  touch?: boolean;
  compact?: boolean;
  onEditOwn?: (checkInId: number) => void;
  onStatusChange: (checkInId: number, newStatus: string) => Promise<any> | void;
  onToggleHand: (checkInId: number) => Promise<any> | void;
  onSetActiveSpeaker: (checkInId: number) => void;
  onDelete: (checkInId: number, groupIds?: number[]) => void;
  onOpenCanHear: (checkInId: number) => void;
}

interface RowAction {
  label: string;
  icon: React.ReactNode;
  color: 'default' | 'primary' | 'warning' | 'info';
  // Drawn faint: the station isn't away, its hand is down, nothing is recorded.
  faint?: boolean;
  run: () => void;
}

const CheckInRowActions: React.FC<CheckInRowActionsProps> = ({
  checkIn, groupIds, tableSlots, rowSlots, isActiveSpeaker, hasHeardReports, touch = false, compact = false,
  onEditOwn, onStatusChange, onToggleHand, onSetActiveSpeaker, onDelete, onOpenCanHear,
}) => {
  const [menuAnchor, setMenuAnchor] = useState<HTMLElement | null>(null);
  const away = checkIn.status === 'away';
  const actions: Record<ActionSlot, RowAction> = {
    edit: {
      label: 'Edit your check-in', icon: <EditNoteIcon fontSize="small" />, color: 'primary',
      run: () => onEditOwn?.(checkIn.id),
    },
    away: {
      label: away ? 'Return from break' : 'Step away', icon: <PauseCircleOutlineIcon fontSize="small" />,
      color: away ? 'warning' : 'default', faint: !away,
      run: () => { void onStatusChange(checkIn.id, away ? 'checked_in' : 'away'); },
    },
    hand: {
      label: checkIn.hand_raised ? 'Lower hand' : 'Raise hand', icon: <PanToolIcon fontSize="small" />,
      color: checkIn.hand_raised ? 'warning' : 'default', faint: !checkIn.hand_raised,
      run: () => { void onToggleHand(checkIn.id); },
    },
    speaker: {
      label: 'Mark as active speaker', icon: '🗣️', color: isActiveSpeaker ? 'primary' : 'default',
      run: () => onSetActiveSpeaker(checkIn.id),
    },
    delete: {
      label: groupIds.length > 1 ? `Delete all ${groupIds.length} check-ins here` : 'Delete check-in',
      icon: <DeleteIcon fontSize="small" />, color: 'default',
      run: () => onDelete(checkIn.id, groupIds),
    },
    hear: {
      label: 'Who can this station hear?', icon: <HearingIcon fontSize="small" />,
      color: hasHeardReports ? 'info' : 'default', faint: !hasHeardReports,
      run: () => onOpenCanHear(checkIn.id),
    },
  };
  const has = (slot: ActionSlot) => !checkIn.deleted && rowSlots[slot];
  const size = touch ? 44 : 30;

  // Two buttons fit on the narrowest phone, so a menu holds only what's past that.
  const useMenu = compact && tableSlots.length > 2;
  const inMenu: ActionSlot[] = useMenu ? tableSlots.filter((slot) => slot !== 'speaker') : [];
  // Delete comes last in the menu, away from the one people reach for
  const menuSlots = [...inMenu.filter((slot) => slot !== 'delete'), ...inMenu.filter((slot) => slot === 'delete')].filter(has);

  return (
    <Box sx={{ display: 'flex', alignItems: 'center' }}>
      {tableSlots.filter((slot) => !inMenu.includes(slot)).map((slot) => {
        const action = actions[slot];
        // This row doesn't get the button: hold its place, so the rest line up
        if (!has(slot)) return <Box key={slot} aria-hidden sx={{ width: size, height: size, flexShrink: 0 }} />;
        return (
          <IconButton
            key={slot}
            size="small"
            onClick={action.run}
            color={action.color}
            title={action.label}
            sx={{
              ...(action.faint ? { opacity: 0.4 } : {}),
              ...(touch || slot === 'speaker' ? { width: size, height: size, flexShrink: 0 } : {}),
              ...(slot === 'speaker' ? { fontSize: touch ? '1.25rem' : '1rem' } : {}),
            }}
          >
            {action.icon}
          </IconButton>
        );
      })}
      {/* Shows on a phone held upright, on a row with anything to put in it */}
      {menuSlots.length > 0 && (
        <>
          <IconButton
            aria-label={`Actions for ${checkIn.callsign}`}
            aria-haspopup="menu"
            aria-expanded={!!menuAnchor}
            onClick={(event) => setMenuAnchor(event.currentTarget)}
            sx={{ width: size, height: size, flexShrink: 0 }}
          >
            <MoreVertIcon />
          </IconButton>
          <Menu anchorEl={menuAnchor} open={!!menuAnchor} onClose={() => setMenuAnchor(null)}>
            {menuSlots.map((slot) => (
              <MenuItem
                key={slot}
                onClick={() => { setMenuAnchor(null); actions[slot].run(); }}
                sx={slot === 'delete' && menuSlots.length > 1 ? { borderTop: 1, borderColor: 'divider' } : undefined}
              >
                <ListItemIcon sx={{ color: actions[slot].color === 'default' ? undefined : `${actions[slot].color}.main` }}>{actions[slot].icon}</ListItemIcon>
                <ListItemText>{actions[slot].label}</ListItemText>
              </MenuItem>
            ))}
          </Menu>
        </>
      )}
    </Box>
  );
};

export default CheckInRowActions;
