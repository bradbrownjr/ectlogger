import { createContext, useContext, useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { Outlet, useLocation, useSearchParams } from 'react-router-dom';
import { Alert, Container, MenuItem, Stack, TextField } from '@mui/material';

const viewLabels = {
  lead: 'Team lead',
  member: 'Member',
  section: 'Section leadership',
  public: 'Public visitor',
} as const;

export type TeamsView = keyof typeof viewLabels;

interface TeamsMockContextValue {
  view: TeamsView;
  setView: (view: TeamsView) => void;
  linkTo: (path: string, query?: Record<string, string>) => string;
}

const TeamsMockContext = createContext<TeamsMockContextValue | null>(null);

export function useTeamsMock(): TeamsMockContextValue {
  const context = useContext(TeamsMockContext);
  if (!context) throw new Error('Teams mock pages require TeamsMockLayout');
  return context;
}

// ========== VIEW AND SHAREABLE LINKS ==========

export default function TeamsMockLayout() {
  const [params, setParams] = useSearchParams();
  const requested = params.get('as');
  const view = Object.keys(viewLabels).find((choice) => choice === requested) as TeamsView | undefined;
  const activeView = view ?? 'lead';

  // The URL is the source of truth, including when the user goes back or opens a shared link.
  useEffect(() => {
    if (requested === activeView) return;
    const next = new URLSearchParams(params);
    next.set('as', activeView);
    setParams(next, { replace: true });
  }, [activeView, params, requested, setParams]);

  const setView = (nextView: TeamsView) => {
    const next = new URLSearchParams(params);
    next.set('as', nextView);
    next.delete('item');
    setParams(next);
  };

  const linkTo = (path: string, query?: Record<string, string>) => (
    `${path}?${new URLSearchParams({ ...query, as: activeView })}`
  );

  return (
    <TeamsMockContext.Provider value={{ view: activeView, setView, linkTo }}>
      <Outlet />
    </TeamsMockContext.Provider>
  );
}

// ========== MOCK PAGE FRAME ==========

export function TeamsMockFrame({ children, maxWidth = 'md' }: { children: ReactNode; maxWidth?: 'md' | 'lg' }) {
  const { view, setView } = useTeamsMock();
  const { pathname } = useLocation();
  const frame = useRef<HTMLDivElement>(null);

  // The app scrolls its main pane. Keep the mock banner in view on page changes,
  // and leave the scroll position alone when opening a detail on the same page.
  useLayoutEffect(() => {
    frame.current?.closest('main')?.scrollTo(0, 0);
  }, [pathname]);

  return (
    <Container ref={frame} maxWidth={maxWidth} sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
      <Stack spacing={2}>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} alignItems={{ sm: 'center' }}>
          <Alert severity="info" variant="outlined" role="note" sx={{ flex: 1, py: 0.5 }}>
            Mock-up with sample data. Nothing here is saved.
          </Alert>
          <TextField
            select
            id="teams-view-as"
            label="View as"
            value={view}
            onChange={(event) => setView(event.target.value as TeamsView)}
            sx={{ minWidth: { sm: 210 } }}
          >
            {Object.entries(viewLabels).map(([value, label]) => (
              <MenuItem key={value} value={value}>{label}</MenuItem>
            ))}
          </TextField>
        </Stack>
        {children}
      </Stack>
    </Container>
  );
}
