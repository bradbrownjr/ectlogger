import { useEffect, useState } from 'react';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import { Alert, Button, IconButton } from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import NotificationsActiveIcon from '@mui/icons-material/NotificationsActive';
import { useAuth } from '../contexts/AuthContext';
import { netsDue, type NetDue } from '../services/teamIncidents';
import { startsIn } from '../utils/incidents';

const EVERY = 60_000;

// ========== A NET OF AN INCIDENT IS ABOUT TO START ==========
// Beside the email (backend teams/incident_reminders.py). Closing it is for
// that net only; the next one shows again. Laid out as the other sitewide
// banners (DESIGN.md "Sitewide Alert Banners").
export default function NetsDueBanner() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const [due, setDue] = useState<NetDue[]>([]);
  const [closed, setClosed] = useState<number[]>([]);
  const userId = user?.id;
  useEffect(() => {
    if (!userId) return undefined;
    let active = true;
    const ask = () => netsDue().then(({ data }) => { if (active) setDue(data); }).catch(() => undefined);
    void ask();
    const timer = setInterval(ask, EVERY);
    return () => { active = false; clearInterval(timer); setDue([]); };
  }, [userId]);
  // Not on the net's own page.
  const net = due.find((item) => !closed.includes(item.net_id) && pathname !== `/nets/${item.net_id}`);
  if (!net) return null;
  return (
    <Alert variant="filled" severity="info" icon={<NotificationsActiveIcon fontSize="inherit" />} sx={{ borderRadius: 0, '& .MuiAlert-message': { flexGrow: 1 } }}
      action={<>
        <Button color="inherit" size="small" variant="outlined" component={RouterLink} to={`/nets/${net.net_id}`} sx={{ mr: 1 }}>Open</Button>
        <IconButton aria-label="Close this reminder" color="inherit" size="small" onClick={() => setClosed((ids) => [...ids, net.net_id])}><CloseIcon fontSize="inherit" /></IconButton>
      </>}>
      <strong>{net.name}</strong> starts {startsIn(net.starts_at)}. {net.incident}
    </Alert>
  );
}
