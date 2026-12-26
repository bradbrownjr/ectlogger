import React, { useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import { useSnackbar } from 'notistack';
import {
  Alert, Box, Button, CircularProgress, Dialog, DialogActions, DialogContent,
  DialogContentText, DialogTitle, Link, TextField, Typography,
} from '@mui/material';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import { calendarFeedApi, type CalendarFeed } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { googleCalendarFeedUrl } from '../../utils/calendarFeed';
import { formatDateTime } from '../../utils/dateUtils';

interface Props {
  preferUtc: boolean;
}

// ========== CALENDAR FEED ==========
// Profile's link is managed independently of the settings form.
const CalendarFeedSection: React.FC<Props> = ({ preferUtc }) => {
  const { hash } = useLocation();
  const sectionRef = useRef<HTMLDivElement>(null);
  const { enqueueSnackbar } = useSnackbar();
  const [feed, setFeed] = useState<CalendarFeed | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<'new' | 'off' | null>(null);

  useEffect(() => {
    // The Settings panel mounts after Profile reads its tab query parameter.
    if (hash === '#calendar-feed') {
      const frame = requestAnimationFrame(() => sectionRef.current?.scrollIntoView({ block: 'start' }));
      return () => cancelAnimationFrame(frame);
    }
  }, [hash]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const response = await calendarFeedApi.get();
        if (active) setFeed(response.data);
      } catch (err) {
        if (active) setError(getErrorMessage(err, "Couldn't load your calendar feed."));
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => { active = false; };
  }, []);

  const create = async () => {
    setBusy(true);
    setError('');
    try {
      const response = await calendarFeedApi.create();
      setFeed(response.data);
      setConfirm(null);
      enqueueSnackbar(confirm === 'new' ? 'New calendar link created' : 'Calendar link created', { variant: 'success' });
    } catch (err) {
      setError(getErrorMessage(err, "Couldn't create the calendar link. Try again."));
      setConfirm(null);
    } finally {
      setBusy(false);
    }
  };

  const turnOff = async () => {
    setBusy(true);
    setError('');
    try {
      await calendarFeedApi.turnOff();
      setFeed((current) => current && { ...current, enabled: false, url: null, webcal_url: null, created_at: null, last_fetched_at: null });
      setConfirm(null);
      enqueueSnackbar('Calendar feed turned off', { variant: 'success' });
    } catch (err) {
      setError(getErrorMessage(err, "Couldn't turn off the calendar feed. Try again."));
      setConfirm(null);
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    if (!feed?.url) return;
    try {
      await navigator.clipboard.writeText(feed.url);
      enqueueSnackbar('Calendar link copied', { variant: 'success' });
    } catch {
      enqueueSnackbar("Couldn't copy automatically. Select the link and copy it manually.", { variant: 'error' });
    }
  };

  return (
    <Box id="calendar-feed" ref={sectionRef} sx={{ scrollMarginTop: 80 }}>
      <Typography variant="h6" gutterBottom>Calendar feed</Typography>
      {/* Loading and errors stay visible instead of presenting an incorrect off state. */}
      {loading && <CircularProgress size={24} aria-label="Loading calendar feed" />}
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {/* Shows when the feed would be empty: no active subscribed schedule */}
      {feed && feed.subscribed_schedules === 0 && (
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 2
          }}>
          Your feed will be empty until you subscribe to a schedule on the <Link component={RouterLink} to="/scheduler">Schedule page</Link>.
        </Typography>
      )}
      {/* An off feed offers creation; an enabled feed shows its link and controls. */}
      {feed && !feed.enabled && (
        <>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mb: 2
            }}>
            Keep the nets from your subscribed schedules up to date in your calendar app.
          </Typography>
          <Button variant="contained" onClick={create} disabled={busy} sx={{ minHeight: 44 }}
            startIcon={busy ? <CircularProgress size={20} color="inherit" /> : undefined}>
            Create link
          </Button>
        </>
      )}
      {feed?.enabled && (
        <>
          {/* A key change can leave an enabled feed whose saved link can't be read. */}
          {feed.url ? (
            <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', mb: 2 }}>
              <TextField label="Calendar link" value={feed.url} size="small"
                onFocus={(event) => event.target.select()} sx={{ flex: '1 1 240px' }}
                slotProps={{
                  input: { readOnly: true }
                }} />
              <Button variant="outlined" startIcon={<ContentCopyIcon />} onClick={copy} sx={{ minHeight: 44 }}>
                Copy
              </Button>
            </Box>
          ) : (
            <Alert severity="warning" sx={{ mb: 2 }}>Your calendar link can't be shown. Create a new link to copy it.</Alert>
          )}
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mb: 2
            }}>
            {feed.last_fetched_at
              ? `Last fetched ${formatDateTime(new Date(feed.last_fetched_at).toISOString(), preferUtc)}`
              : 'No calendar has fetched this feed yet.'}
          </Typography>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
            {feed.webcal_url && (
              <>
                <Button component="a" href={googleCalendarFeedUrl(feed.webcal_url)} target="_blank" rel="noopener noreferrer"
                  variant="contained" sx={{ minHeight: 44 }}>Add to Google Calendar</Button>
                <Button component="a" href={feed.webcal_url} variant="outlined" sx={{ minHeight: 44 }}>
                  Open in calendar app
                </Button>
              </>
            )}
            <Button variant="outlined" onClick={() => setConfirm('new')} disabled={busy} sx={{ minHeight: 44 }}>New link</Button>
            <Button variant="outlined" color="error" onClick={() => setConfirm('off')} disabled={busy} sx={{ minHeight: 44 }}>
              Turn off
            </Button>
          </Box>
        </>
      )}
      {feed && (
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 2
          }}>
          Calendar apps refresh on their own schedule, so changes can take hours to appear.
        </Typography>
      )}
      <Dialog open={confirm !== null} onClose={() => { if (!busy) setConfirm(null); }}>
        <DialogTitle>{confirm === 'new' ? 'Create a new link?' : 'Turn off calendar feed?'}</DialogTitle>
        <DialogContent>
          <DialogContentText>
            {confirm === 'new'
              ? 'The old link will stop working in every calendar that uses it. Add the new link to those calendars.'
              : 'The link will stop working in every calendar that uses it.'}
          </DialogContentText>
        </DialogContent>
        <DialogActions disableSpacing sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', gap: 1, px: 3, pb: 2 }}>
          <Button variant="outlined" color="inherit" onClick={() => setConfirm(null)} disabled={busy}>Cancel</Button>
          <Button variant="contained" color="error" onClick={confirm === 'new' ? create : turnOff} disabled={busy}
            startIcon={busy ? <CircularProgress size={20} color="inherit" /> : undefined}>
            {confirm === 'new' ? 'New link' : 'Turn off'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default CalendarFeedSection;
