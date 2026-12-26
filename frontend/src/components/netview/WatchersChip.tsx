import React, { useEffect, useRef, useState } from 'react';
import {
  Box, Chip, CircularProgress, List, ListItemButton, ListItemText, Popover, Typography,
} from '@mui/material';
import { netApi } from '../../services/api';
import { hasWatchers, NetWatchers, watcherCountLines } from '../../utils/netWatchers';

// ========== ONLINE CHIP / WHO'S WATCHING ==========
// The "N Online" chip in the net header. For an active NCS on the net
// (actions.see_watchers, permissions.py::may_see_watchers) it opens a list
// of who is watching without checking in, so net control can help them find
// the check-in button (GitHub #20). Everyone else gets the plain chip.
//
// The list is fetched when the popover opens and again on each stats refresh
// (netStats changes every 10 s, useNetData's poll) while it stays open.

interface WatchersChipProps {
  netId: number;
  onlineCount: number;
  canSeeWatchers: boolean;
  // Changes on every stats refresh; used only as the refresh tick.
  statsTick: unknown;
  onShowProfile: (userId: number) => void;
}

const WatchersChip: React.FC<WatchersChipProps> = ({
  netId, onlineCount, canSeeWatchers, statsTick, onShowProfile,
}) => {
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);
  const [data, setData] = useState<NetWatchers | null>(null);
  const [failed, setFailed] = useState(false);
  const open = Boolean(anchorEl);
  // The first fetch after opening is the operator's click; refreshes are not.
  const fetchedOnce = useRef(false);

  useEffect(() => {
    if (!open) {
      fetchedOnce.current = false;
      return;
    }
    let cancelled = false;
    netApi.getWatchers(netId, fetchedOnce.current)
      .then((response) => {
        if (cancelled) return;
        setData(response.data);
        setFailed(false);
      })
      .catch(() => { if (!cancelled) setFailed(true); });
    fetchedOnce.current = true;
    return () => { cancelled = true; };
  }, [open, netId, statsTick]);

  const label = `${onlineCount} Online`;

  // Shows for everyone without the NCS rule: the chip as it always was.
  if (!canSeeWatchers) {
    return <Chip label={label} size="small" color="success" variant="outlined" />;
  }

  const close = () => { setAnchorEl(null); setData(null); };

  return (
    <>
      <Chip
        label={label}
        size="small"
        color="success"
        variant="outlined"
        onClick={(e) => setAnchorEl(e.currentTarget)}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={`${label}: show who is watching without checking in`}
        sx={{
          position: 'relative',
          // 24 px chip + 10 px above and below = 44 px target
          '&::after': { content: '""', position: 'absolute', top: -10, bottom: -10, left: 0, right: 0 },
        }}
      />
      {/* Shows when the NCS opens the Online chip */}
      <Popover
        open={open}
        anchorEl={anchorEl}
        onClose={close}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
        slotProps={{ paper: { sx: { minWidth: 220, maxWidth: 320 } } }}
      >
        <Box sx={{ px: 2, pt: 1.5, pb: 1 }}>
          <Typography variant="subtitle2" component="h2">Watching, not checked in</Typography>
        </Box>
        {!data && !failed && (
          <Box sx={{ display: 'flex', justifyContent: 'center', pb: 2 }}>
            <CircularProgress size={20} />
          </Box>
        )}
        {failed && !data && (
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              px: 2,
              pb: 1.5
            }}>
            Could not load the list.
          </Typography>
        )}
        {data && !hasWatchers(data) && (
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              px: 2,
              pb: 1.5
            }}>
            Nobody is watching without checking in.
          </Typography>
        )}
        {data && data.watchers.length > 0 && (
          <List dense disablePadding sx={{ maxHeight: 280, overflowY: 'auto' }}>
            {data.watchers.map((watcher) => (
              <ListItemButton
                key={watcher.user_id}
                onClick={() => { close(); onShowProfile(watcher.user_id); }}
                sx={{ minHeight: 44, px: 2 }}
              >
                <ListItemText
                  primary={watcher.callsign}
                  secondary={watcher.name || undefined}
                  slotProps={{
                    primary: { sx: { fontFamily: 'monospace', fontWeight: 500 } }
                  }}
                />
              </ListItemButton>
            ))}
          </List>
        )}
        {data && watcherCountLines(data).length > 0 && (
          <Box sx={{ px: 2, pt: 0.5, pb: 1.5 }}>
            {watcherCountLines(data).map((line) => (
              <Typography key={line} variant="body2" sx={{
                color: "text.secondary"
              }}>{line}</Typography>
            ))}
          </Box>
        )}
      </Popover>
    </>
  );
};

export default WatchersChip;
