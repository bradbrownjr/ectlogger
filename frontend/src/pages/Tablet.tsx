import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import {
  Alert, Box, Button, ButtonBase, CircularProgress, CssBaseline, IconButton, InputAdornment, Paper, Stack, TextField, Typography,
} from '@mui/material';
import { ThemeProvider, type Theme } from '@mui/material/styles';
import ClearIcon from '@mui/icons-material/Clear';
import DarkModeIcon from '@mui/icons-material/DarkMode';
import LightModeIcon from '@mui/icons-material/LightMode';
import { useVisibilityAwareInterval } from '../hooks/useVisibilityAwareInterval';
import {
  signOutHere, someoneSignedIn, tablet, tabletKey, type TabletMeeting, type TabletPeople, type TabletPerson, type TabletState,
} from '../services/tablet';
import { DEFAULT_THEME_KEY, type ThemeDefinition } from '../theme/themes';
import { STORAGE_KEYS } from '../utils/localStorageKeys';
import { codeFromHash, noMatch, searchable, tabletFailure, tagDone, tagQuestion, type Failure } from '../utils/tablet';

// The team sign-in tablet (M1A-10): a screen by the door of a meeting, with
// nobody signed in. App.tsx draws it instead of the app, so nothing here may
// use the router, useAuth or the shared API client. Everybody in the room can
// read it and touch it: show only what GET /api/tablet and a search return.

const POLL_MS = 20_000;
const RETRY_MS = 5_000;
const TYPING_PAUSE_MS = 350;
const DONE_MS = 4_000;
const IDLE_MS = 20_000;

type Mode = 'light' | 'dark';
type MakeTheme = (mode: Mode, key: string, custom: ThemeDefinition | null) => Theme;

/** Take the code out of the address bar, where it would stay on show. */
function hideCode() {
  if (window.location.hash) window.history.replaceState(null, '', window.location.pathname);
}

// ========== PAGE: COLORS, AND PAIRED OR NOT ==========
export default function Tablet({ makeTheme }: { makeTheme: MakeTheme }) {
  const [mode, setMode] = useState<Mode>(() => localStorage.getItem(STORAGE_KEYS.THEME_MODE) === 'dark' ? 'dark' : 'light');
  const [colors, setColors] = useState<{ key: string; custom: ThemeDefinition | null }>({ key: DEFAULT_THEME_KEY, custom: null });
  useEffect(() => {
    document.title = 'Sign-in tablet';
    tablet.theme().then(data => {
      setColors({ key: data.default_theme ?? DEFAULT_THEME_KEY, custom: data.custom_theme ?? null });
      // The site's own light or dark applies until somebody picks one here.
      if (!localStorage.getItem(STORAGE_KEYS.THEME_MODE) && data.default_color_mode === 'dark') setMode('dark');
    }).catch(() => { /* The built-in colors stay. */ });
  }, []);
  const theme = useMemo(() => makeTheme(mode, colors.key, colors.custom), [makeTheme, mode, colors]);
  const switchMode = () => {
    const next = mode === 'dark' ? 'light' : 'dark';
    localStorage.setItem(STORAGE_KEYS.THEME_MODE, next);
    setMode(next);
  };

  const [key, setKey] = useState(() => tabletKey.read());
  const [code, setCode] = useState(() => codeFromHash(window.location.hash));
  const [notice, setNotice] = useState('');
  // Scanning another code while this page is open changes only the fragment.
  useEffect(() => {
    hideCode();
    const read = () => { setCode(codeFromHash(window.location.hash)); hideCode(); };
    window.addEventListener('hashchange', read);
    return () => window.removeEventListener('hashchange', read);
  }, []);
  // A paired tablet is nobody's browser: an account signed in on it since goes too.
  useEffect(() => { if (key) signOutHere(); }, [key]);
  const unpaired = useCallback((message: string) => {
    tabletKey.forget();
    setKey(null);
    setNotice(message);
  }, []);

  return <ThemeProvider theme={theme}>
    <CssBaseline />
    <Box component="main" sx={{
      minHeight: '100dvh', display: 'flex', flexDirection: 'column', bgcolor: 'background.default', color: 'text.primary',
      p: { xs: 2, sm: 3 }, gap: 2, overflowWrap: 'anywhere',
    }}>
      {/* Not paired, or a new code was opened on a tablet that is. */}
      {!key || code
        ? <Pair key={code} code={code} notice={notice} paired={Boolean(key)} onCancel={() => setCode('')}
          onPaired={next => { setKey(next); setCode(''); setNotice(''); }} />
        : <Door key={key} tabletKeyValue={key} onUnpaired={unpaired} />}
      <Box sx={{ mt: 'auto', display: 'flex', justifyContent: 'flex-end' }}>
        <IconButton onClick={switchMode} aria-label={mode === 'dark' ? 'Use light colors' : 'Use dark colors'} sx={{ width: 48, height: 48 }}>
          {mode === 'dark' ? <LightModeIcon /> : <DarkModeIcon />}
        </IconButton>
      </Box>
    </Box>
  </ThemeProvider>;
}

// ========== PAIRING ==========
function Pair({ code, notice, paired, onCancel, onPaired }: {
  code: string; notice: string; paired: boolean; onCancel: () => void; onPaired: (key: string) => void;
}) {
  const [text, setText] = useState(code);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [signedIn] = useState(someoneSignedIn);
  // Opening the address pairs nothing: this runs only from the button.
  const pair = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || !text.trim()) return;
    setBusy(true);
    setError('');
    // Signed out before the key exists, so a browser never holds both.
    signOutHere();
    try {
      const key = await tablet.pair(text);
      tabletKey.save(key);
      onPaired(key);
    } catch (err) {
      const failure = tabletFailure(err);
      setError(failure.offline ? 'No connection. Check the network and try again.' : failure.message);
      setBusy(false);
    }
  };
  return (
    <Paper component="form" onSubmit={pair} sx={{ p: { xs: 2, sm: 4 }, width: '100%', maxWidth: 560, mx: 'auto', my: 'auto' }}>
      <Stack spacing={2.5}>
        <Typography variant="h4" component="h1">Sign-in tablet</Typography>
        {notice && <Alert severity="warning">{notice}</Alert>}
        {paired
          ? <Typography>This device is already paired. Pairing it again replaces that.</Typography>
          : <Typography>A team administrator gets a code from Manage, Sign-in tablets on the team's page.</Typography>}
        {/* Somebody's account is open in this browser. */}
        {signedIn && <Alert severity="info">Someone is signed in to ECTLogger in this browser. Pairing signs them out.</Alert>}
        <TextField label="Pairing code" value={text} onChange={event => setText(event.target.value)} fullWidth
          autoComplete="off" slotProps={{
          htmlInput: { maxLength: 40, autoCapitalize: 'characters', autoCorrect: 'off', spellCheck: false, style: { fontFamily: 'monospace', fontSize: 28 } }
        }} />
        {error && <Alert severity="error">{error}</Alert>}
        <Button type="submit" variant="contained" size="large" disabled={busy || !text.trim()} sx={{ minHeight: 64, fontSize: 20 }}
          startIcon={busy ? <CircularProgress size={22} color="inherit" /> : undefined}>Pair this device</Button>
        {paired && <Button size="large" onClick={onCancel} disabled={busy} sx={{ minHeight: 56 }}>Cancel</Button>}
      </Stack>
    </Paper>
  );
}

// ========== THE SCREEN BY THE DOOR ==========
function Door({ tabletKeyValue, onUnpaired }: { tabletKeyValue: string; onUnpaired: (message: string) => void }) {
  const [state, setState] = useState<TabletState>();
  const [offline, setOffline] = useState(false);
  const [busyNotice, setBusyNotice] = useState('');
  const load = useCallback(async () => {
    try {
      setState(await tablet.state(tabletKeyValue));
      setOffline(false);
      setBusyNotice('');
    } catch (err) {
      const failure = tabletFailure(err);
      if (failure.unpaired) onUnpaired(failure.message);
      setOffline(failure.offline);
      setBusyNotice(failure.offline || failure.unpaired ? '' : failure.message);
    }
  }, [tabletKeyValue, onUnpaired]);
  useEffect(() => { void load(); }, [load]);
  useVisibilityAwareInterval(load, offline ? RETRY_MS : POLL_MS);

  const failed = useCallback((failure: Failure) => {
    if (failure.unpaired) onUnpaired(failure.message);
    else if (failure.offline) setOffline(true);
    // The meeting may have closed.
    else void load();
  }, [load, onUnpaired]);

  const meeting = state?.meeting;
  return (
    <>
      {offline && <Alert severity="error" variant="filled" sx={{ fontSize: 18 }}>No connection. Trying again…</Alert>}
      {!state && !offline && !busyNotice && <CircularProgress sx={{ m: 'auto' }} aria-label="Loading" />}
      {!state && busyNotice && <Alert severity="warning">{busyNotice}</Alert>}
      {state && <Box component="header">
        <Typography variant="subtitle1" component="p" sx={{
          color: "text.secondary"
        }}>{state.team} · {state.device}</Typography>
        {meeting && <Typography variant="h4" component="h1" sx={{ fontSize: { xs: '1.6rem', sm: '2.1rem' } }}>{meeting.name}</Typography>}
        {meeting?.place && <Typography variant="h6" component="p">{meeting.place}</Typography>}
      </Box>}
      {/* Several are open, and the tablet never guesses which one it is standing at. */}
      {state?.choose && <Box sx={{ m: 'auto', textAlign: 'center' }}>
        <Typography variant="h4" component="h1">More than one meeting is open</Typography>
        <Typography
          variant="h6"
          component="p"
          sx={{
            color: "text.secondary",
            mt: 1
          }}>Ask whoever is running yours to choose it for this tablet.</Typography>
      </Box>}
      {/* Also when a drill or an activation is open: the server says nothing about it. */}
      {state && !meeting && !state.choose && <Box sx={{ m: 'auto', textAlign: 'center' }}>
        <Typography variant="h4" component="h1">No meeting is open</Typography>
        <Typography
          variant="h6"
          component="p"
          sx={{
            color: "text.secondary",
            mt: 1
          }}>Names appear here once one starts.</Typography>
      </Box>}
      {meeting && <Meeting key={meeting.code_image} meeting={meeting} tabletKeyValue={tabletKeyValue} offline={offline} onFailure={failed} />}
    </>
  );
}

// ========== A MEETING IS OPEN ==========
function Meeting({ meeting, tabletKeyValue, offline, onFailure }: {
  meeting: TabletMeeting; tabletKeyValue: string; offline: boolean; onFailure: (failure: Failure) => void;
}) {
  return (
    <Box sx={{
      display: 'grid', gap: { xs: 2, sm: 3 }, alignItems: 'start',
      // Side by side on a tablet on its side, the code underneath when it stands up.
      gridTemplateColumns: meeting.search ? { xs: 'minmax(0, 1fr)', md: 'minmax(0, 1fr) 300px' } : 'minmax(0, 1fr)',
      '@media (orientation: landscape) and (min-width: 800px)': meeting.search ? { gridTemplateColumns: 'minmax(0, 1fr) 300px' } : {},
      '@media (orientation: portrait)': { gridTemplateColumns: 'minmax(0, 1fr)' },
    }}>
      {/* Off while the team keeps its directory from members. */}
      {meeting.search && <Search tabletKeyValue={tabletKeyValue} offline={offline} onFailure={onFailure} />}
      <Stack
        spacing={1}
        sx={{
          alignItems: "center",
          textAlign: 'center'
        }}>
        <Typography variant="h6" component="h2">{meeting.search ? 'Or use your phone' : 'Use your phone'}</Typography>
        <Box component="img" src={meeting.code_image} alt="QR code that opens this meeting"
          sx={{ width: '100%', maxWidth: meeting.search ? 260 : 420, display: 'block', borderRadius: 1 }} />
        <Typography sx={{ fontSize: 18 }}>Scan, sign in, then tap Tag me in.</Typography>
        {!meeting.search && <Typography>No phone? See whoever is running the meeting.</Typography>}
      </Stack>
    </Box>
  );
}

// ========== FIND A NAME, CONFIRM, DONE ==========
type Step = { kind: 'search' } | { kind: 'confirm'; person: TabletPerson } | { kind: 'done'; message: string };
const SEARCH: Step = { kind: 'search' };

function Search({ tabletKeyValue, offline, onFailure }: {
  tabletKeyValue: string; offline: boolean; onFailure: (failure: Failure) => void;
}) {
  const [text, setText] = useState('');
  const [found, setFound] = useState<TabletPeople>();
  const [step, setStep] = useState<Step>(SEARCH);
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  const [touched, setTouched] = useState(0);
  const clear = useCallback(() => {
    setText('');
    setFound(undefined);
    setStep(SEARCH);
    setProblem('');
  }, []);

  // ---------- Search after a pause in typing; a newer search drops the older ----------
  useEffect(() => {
    setFound(undefined);
    // Runs again by itself when the connection comes back.
    if (offline || !searchable(text)) return;
    const request = new AbortController();
    const timer = setTimeout(() => {
      tablet.search(tabletKeyValue, text.trim(), request.signal).then(result => {
        if (request.signal.aborted) return;
        setFound(result);
        setProblem('');
      }).catch(err => {
        if (request.signal.aborted) return;
        const failure = tabletFailure(err);
        // The banner says so when there is no connection.
        setProblem(failure.offline ? '' : failure.message);
        onFailure(failure);
      });
    }, TYPING_PAUSE_MS);
    return () => { clearTimeout(timer); request.abort(); };
  }, [text, tabletKeyValue, offline, onFailure]);

  // ---------- Nobody leaves a name on the screen for the next person ----------
  const idle = !busy && (Boolean(text) || step.kind !== 'search' || Boolean(problem));
  useEffect(() => {
    if (!idle) return;
    const timer = setTimeout(clear, step.kind === 'done' ? DONE_MS : IDLE_MS);
    return () => clearTimeout(timer);
  }, [idle, step, text, touched, clear]);

  const tag = async (person: TabletPerson) => {
    if (busy) return;
    setBusy(true);
    try {
      const result = await tablet.tag(tabletKeyValue, person.person);
      clear();
      setStep({ kind: 'done', message: tagDone(result) });
    } catch (err) {
      const failure = tabletFailure(err);
      // After a lost answer the tap may have counted, so the next step is always a new search.
      clear();
      setProblem(failure.offline ? 'No connection. Search again to check whether you were tagged.' : failure.message);
      onFailure(failure);
    } finally {
      setBusy(false);
    }
  };

  if (step.kind === 'done') return <Panel>
    <Alert severity="success" variant="filled" role="status" sx={{ fontSize: { xs: 22, sm: 28 }, alignItems: 'center', '& .MuiAlert-icon': { fontSize: 40 } }}>{step.message}</Alert>
    <Button size="large" variant="outlined" onClick={clear} sx={{ minHeight: 64, fontSize: 20 }}>Next person</Button>
  </Panel>;

  if (step.kind === 'confirm') return <Panel>
    <Typography variant="h4" component="h2" role="status">{tagQuestion(step.person)}</Typography>
    <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 2 }}>
      <Button variant="outlined" size="large" disabled={busy} onClick={clear} sx={{ flex: '1 1 140px', minHeight: 72, fontSize: 22 }}>Cancel</Button>
      <Button variant="contained" size="large" disabled={busy || offline} onClick={() => void tag(step.person)}
        startIcon={busy ? <CircularProgress size={24} color="inherit" /> : undefined}
        sx={{ flex: '1 1 140px', minHeight: 72, fontSize: 22 }}>Tag {step.person.action}</Button>
    </Box>
  </Panel>;

  return (
    <Box onPointerDown={() => setTouched(count => count + 1)}><Panel>
        <TextField
          label="Your name or callsign"
          value={text}
          onChange={event => { setText(event.target.value); setProblem(''); }}
          fullWidth
          autoComplete="off"
          disabled={offline}
          slotProps={{
            input: { sx: { fontSize: 22 }, endAdornment: text ? <InputAdornment position="end">
              <IconButton onClick={clear} aria-label="Clear" sx={{ width: 48, height: 48 }}><ClearIcon /></IconButton>
            </InputAdornment> : undefined },

            htmlInput: { maxLength: 100, autoCorrect: 'off', autoCapitalize: 'words', spellCheck: false, style: { fontSize: 28 } },
            inputLabel: { sx: { fontSize: 22 } }
          }} />
        {problem && <Alert severity="warning" sx={{ fontSize: 18 }}>{problem}</Alert>}
        {/* One big target for each person, with what a tap would do. */}
        {found?.people.map(person => <ButtonBase key={person.person} disabled={offline} onClick={() => setStep({ kind: 'confirm', person })} sx={{
          minHeight: 72, px: 2, py: 1, gap: 2, justifyContent: 'space-between', textAlign: 'left', borderRadius: 1,
          border: 1, borderColor: 'divider', '&:hover, &.Mui-focusVisible': { bgcolor: 'action.hover' },
        }}>
          <Box sx={{ minWidth: 0 }}>
            <Typography component="span" sx={{ display: 'block', fontSize: 24, lineHeight: 1.25 }}>{person.name ?? person.callsign}</Typography>
            {person.name && person.callsign && <Typography
              component="span"
              sx={{
                color: "text.secondary",
                fontSize: 18
              }}>{person.callsign}</Typography>}
          </Box>
          <Typography component="span" color="primary" sx={{ fontSize: 20, fontWeight: 600, flexShrink: 0 }}>Tag {person.action}</Typography>
        </ButtonBase>)}
        <Typography role="status" sx={{ fontSize: 18 }}>
          {found?.more && 'Keep typing to see more names.'}
          {found && !found.people.length && noMatch(found.keeper_callsign)}
        </Typography>
      </Panel></Box>
  );
}

function Panel({ children }: { children: ReactNode }) {
  return <Paper sx={{ p: { xs: 2, sm: 3 } }}><Stack spacing={2}>{children}</Stack></Paper>;
}
