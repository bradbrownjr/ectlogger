import { useEffect, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import { Alert, Box, Button, Container, Dialog, DialogActions, DialogContent, DialogTitle, Link, Stack, TextField, Typography } from '@mui/material';
import DownloadIcon from '@mui/icons-material/Download';
import LinkIcon from '@mui/icons-material/Link';
import { CalendarAgenda, CalendarMonthGrid, CalendarMonthNavigation } from '../../components/scheduler/CalendarMonth';
import PageToolbar from '../../components/shared/PageToolbar';
import BackArrow from '../../components/teams/BackArrow';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import useLayoutTier from '../../hooks/useLayoutTier';
import { sectionCalendarApi, type SectionCalendarEntry, type SectionCalendarFeed } from '../../services/sectionCalendar';
import { kindLabels } from '../../utils/activities';
import { getErrorMessage } from '../../utils/apiErrors';
import { usePageName } from '../../utils/pageTitle';
import { groupByLocalDay, localDayKey, monthGridDays } from '../../utils/calendarGrid';
import { blobErrorMessage, saveBlob } from '../../utils/teamExport';

const OFF: SectionCalendarFeed = { enabled: false, url: null, last_fetched_at: null };
const EMPTY = 'No entries this month. Public nets and activities marked for the section calendar appear here.';

export default function SectionCalendar() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  // Sign-in and admin mode change what the server sends, so the page starts over when either does.
  return <SectionCalendarPage key={`${id}:${user?.id}:${adminModeOpen}`} section={id} />;
}

// ========== SECTION CALENDAR ==========
function SectionCalendarPage({ section }: { section: number }) {
  const { hasBar } = useTeamWorkspace();
  const today = new Date();
  const [{ year, month }, setMonth] = useState({ year: today.getFullYear(), month: today.getMonth() });
  const [name, setName] = useState('');
  usePageName(name);
  const [entries, setEntries] = useState<SectionCalendarEntry[]>();
  const [feed, setFeed] = useState(OFF);
  const [mayManage, setMayManage] = useState(false);
  const [showLink, setShowLink] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const compact = useLayoutTier() === 'compact';
  const api = sectionCalendarApi(section);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setEntries(undefined);
    setError('');
    // The whole grid, so the days it shows of the months either side aren't left blank.
    const grid = monthGridDays(year, month);
    const last = grid[grid.length - 1];
    sectionCalendarApi(section).read(grid[0], new Date(last.getFullYear(), last.getMonth(), last.getDate() + 1))
      .then(({ data }) => {
        if (!active) return;
        setName(data.section);
        setEntries(data.entries);
        setFeed(data.feed);
        setMayManage(data.actions.manage_feed);
      })
      .catch(err => { if (active) setError(getErrorMessage(err, 'Could not open the section calendar.')); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [section, year, month]);

  const download = async () => {
    try {
      const { data } = await api.download(new Date(year, month, 1), new Date(year, month + 1, 1));
      saveBlob(data, 'section-calendar.ics');
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the calendar.'));
    }
  };

  const days = monthGridDays(year, month);
  const todayKey = localDayKey(today);
  const grouped = groupByLocalDay(entries ?? []);
  const emptyMonth = !(entries ?? []).some(entry => new Date(entry.start).getMonth() === month);
  const renderDay = (key: string) => grouped.get(key)?.map((entry, index) =>
    <Entry key={index} entry={entry} />);
  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
      <Stack spacing={2}>
        {/* ========== PAGE HEADER ========== */}
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
          {!hasBar && <BackArrow to={`/teams/${section}`} label={name ? `Back to ${name}` : 'Back to the section'} />}
          Section calendar
          {!hasBar && name && <Typography
            component="span"
            variant="subtitle1"
            sx={{
              color: "text.secondary",
              minWidth: 0
            }}>{name}</Typography>}
        </Typography>
        {entries && <PageToolbar label="Section calendar actions" items={[
          { label: 'Download', icon: <DownloadIcon />, onClick: () => void download() },
          (feed.enabled || mayManage) && { label: 'Calendar link', icon: <LinkIcon />, onClick: () => setShowLink(true) },
        ]} />}
        <CalendarMonthNavigation year={year} month={month} today={today} setMonth={setMonth} loading={loading} />
        {error && <Alert severity="error">{error}</Alert>}

        {/* ========== DATES ========== */}
        {entries && (compact
          ? <CalendarAgenda days={days.filter(day => day.getMonth() === month)} todayKey={todayKey}
            hasEntries={key => grouped.has(key)} renderDay={renderDay} empty={EMPTY} />
          : <>
            {emptyMonth && <Typography sx={{
              color: "text.secondary"
            }}>{EMPTY}</Typography>}
            <CalendarMonthGrid days={days} month={month} todayKey={todayKey} renderDay={renderDay} />
          </>)}
      </Stack>
      {/* A member can copy an existing link. Only the managers can change it. */}
      {showLink && <FeedDialog section={section} feed={feed} mayManage={mayManage} changed={setFeed}
        close={() => setShowLink(false)} />}
    </Container>
  );
}

function Entry({ entry }: { entry: SectionCalendarEntry }) {
  const start = new Date(entry.start);
  const end = new Date(entry.end);
  const when = (date: Date) => date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  const time = entry.kind === 'net' ? when(start) : `${when(start)} – ${localDayKey(start) === localDayKey(end)
    ? when(end)
    : end.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}`;
  return (
    <Box sx={{ px: 0.75, py: 0.5, borderLeft: 3, borderColor: entry.cancelled ? 'divider' : 'primary.main', overflowWrap: 'anywhere' }}>
      <Typography component="div" variant="caption" sx={{ textDecoration: entry.cancelled ? 'line-through' : 'none' }}>
        {entry.path ? <Link component={RouterLink} to={entry.path} underline="hover">{entry.name}</Link> : entry.name}
      </Typography>
      <Typography component="div" variant="caption" sx={{
        color: "text.secondary"
      }}>
        {entry.team && `${entry.team} · `}{entry.kind === 'net' ? 'Net' : kindLabels[entry.kind]}
      </Typography>
      <Typography component="div" variant="caption" sx={{
        color: "text.secondary"
      }}>{time}{entry.cancelled && ' · Cancelled'}</Typography>
    </Box>
  );
}

// ========== PUBLIC SUBSCRIPTION LINK ==========
function FeedDialog({ section, feed, mayManage, changed, close }: {
  section: number; feed: SectionCalendarFeed; mayManage: boolean;
  changed: (feed: SectionCalendarFeed) => void; close: () => void;
}) {
  const [pending, setPending] = useState<'replace' | 'off'>();
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState('');
  const save = async (off: boolean) => {
    setBusy(true);
    setError('');
    try {
      const api = sectionCalendarApi(section);
      if (off) {
        await api.revoke();
        changed(OFF);
      } else {
        changed((await api.issue()).data);
      }
      setCopied(false);
      setPending(undefined);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not change the calendar link.'));
    } finally {
      setBusy(false);
    }
  };
  const copy = async (url: string) => {
    setError('');
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      setError('Could not copy the link. You can select it and copy it yourself.');
    }
  };
  return (
    <Dialog open onClose={busy ? undefined : close} fullWidth maxWidth="sm" aria-labelledby="section-calendar-link">
      <DialogTitle id="section-calendar-link">Calendar link</DialogTitle>
      <DialogContent><Stack spacing={2}>
        <Typography>Anyone with this link can subscribe to the section calendar.</Typography>
        {feed.url && <TextField fullWidth label="Public calendar link" value={feed.url} onFocus={event => event.target.select()}
          slotProps={{
            input: { readOnly: true }
          }} />}
        {!feed.enabled && <Typography>The link is off.</Typography>}
        {feed.enabled && !feed.url && <Typography>The saved link could not be shown.</Typography>}
        {pending && <Alert severity="warning">The current link will stop working for everyone who uses it.</Alert>}
        {error && <Alert severity="error">{error}</Alert>}
        {copied && <Typography role="status">Link copied.</Typography>}
      </Stack></DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 0.5, '& .MuiButton-root': { minHeight: 44 } }}>
        {pending ? <>
          <Button disabled={busy} onClick={() => setPending(undefined)}>Cancel</Button>
          <Button disabled={busy} color={pending === 'off' ? 'error' : 'primary'} onClick={() => void save(pending === 'off')}>
            {pending === 'off' ? 'Turn off link' : 'Replace link'}
          </Button>
        </> : <>
          {feed.url && <Button onClick={() => void copy(feed.url!)}>Copy link</Button>}
          {mayManage && (feed.enabled ? <>
            <Button onClick={() => setPending('replace')}>Replace link</Button>
            <Button color="error" onClick={() => setPending('off')}>Turn off link</Button>
          </> : <Button disabled={busy} onClick={() => void save(false)}>Create link</Button>)}
          <Button disabled={busy} onClick={close}>Done</Button>
        </>}
      </DialogActions>
    </Dialog>
  );
}
