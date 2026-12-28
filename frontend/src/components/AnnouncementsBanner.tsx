import { useEffect, useState } from 'react';
import { Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Typography } from '@mui/material';
import CampaignIcon from '@mui/icons-material/Campaign';
import CloseIcon from '@mui/icons-material/Close';
import { useAuth } from '../contexts/AuthContext';
import { announcementApi, announcementsNow, type AnnouncementNow } from '../services/teamAnnouncements';
import { formatShortDateTime } from '../utils/dateUtils';
import MarkdownRender from './shared/MarkdownRender';

const EVERY = 60_000;
const SHOWN = 2;

// ========== A TEAM'S ANNOUNCEMENT, ON EVERY PAGE ==========
// Beside the email (backend teams/announcements.py), until its last day or until this person closes it, on every device
// they use. One line each, so it takes little from a net. Laid out as the other sitewide banners (DESIGN.md "Sitewide
// Alert Banners").
export default function AnnouncementsBanner() {
  const { user } = useAuth();
  const [items, setItems] = useState<AnnouncementNow[]>([]);
  const [closed, setClosed] = useState<number[]>([]);
  const [reading, setReading] = useState<AnnouncementNow>();
  const userId = user?.id;
  useEffect(() => {
    if (!userId) return undefined;
    let active = true;
    const ask = () => announcementsNow().then(({ data }) => { if (active) setItems(data); }).catch(() => undefined);
    void ask();
    const timer = setInterval(ask, EVERY);
    return () => { active = false; clearInterval(timer); setItems([]); };
  }, [userId]);
  const open = items.filter(({ id }) => !closed.includes(id));
  const close = (item: AnnouncementNow) => {
    setClosed((ids) => [...ids, item.id]);
    setReading(undefined);
    // If this fails it comes back on the next visit.
    announcementApi(item.team.id).hide(item.id).catch(() => undefined);
  };
  const more = open.length - SHOWN;
  return <>
    {open.slice(0, SHOWN).map((item, index) => <Alert key={item.id} role="status" variant="filled" severity="info" icon={<CampaignIcon fontSize="inherit" />}
      sx={{ borderRadius: 0, '& .MuiAlert-message': { flexGrow: 1, minWidth: 0, overflowWrap: 'anywhere' }, ...(index > 0 && { borderTop: '1px solid rgba(255, 255, 255, 0.4)' }) }}
      action={<>
        <Button color="inherit" size="small" variant="outlined" sx={{ mr: 1 }} onClick={() => setReading(item)}>Read</Button>
        <IconButton aria-label={`Close "${item.subject}"`} color="inherit" size="small" onClick={() => close(item)}><CloseIcon fontSize="inherit" /></IconButton>
      </>}>
      {item.exercise && 'EXERCISE: '}<strong>{item.subject}</strong>. {item.team.name}{more > 0 && index === SHOWN - 1 && `. ${more} more after this.`}
    </Alert>)}
    {reading && <Dialog open fullWidth maxWidth="sm" onClose={() => setReading(undefined)} aria-labelledby="announcement-title">
      <DialogTitle id="announcement-title" sx={{ overflowWrap: 'anywhere' }}>{reading.exercise && 'EXERCISE: '}{reading.subject}</DialogTitle>
      <DialogContent>
        <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>{[reading.team.name, reading.sent_by, formatShortDateTime(reading.sent_at, user?.prefer_utc)].filter(Boolean).join(' · ')}</Typography>
        <Box sx={{ overflowWrap: 'anywhere' }}><MarkdownRender content={reading.message} emptyText="" imagesAsText /></Box>
      </DialogContent>
      <DialogActions>
        <Button sx={{ minHeight: 44 }} onClick={() => setReading(undefined)}>Keep showing it</Button>
        <Button variant="contained" sx={{ minHeight: 44 }} onClick={() => close(reading)}>Done</Button>
      </DialogActions>
    </Dialog>}
  </>;
}
