import { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Alert, Box, Button, CircularProgress, Container, Typography } from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import ICS309PrintView, { type Ics309LogData } from '../components/traffic/print/ICS309PrintView';
import { useAuth } from '../contexts/AuthContext';
import { netApi, type LogRevision } from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import { formDate } from '../utils/ics214';
import { parseRevision, revisionFooter } from '../utils/logRevision';
import { exportPagesToPdf } from '../utils/pdfExport';

// ========== ICS-309 REVISION VIEW ==========
// The same full-page form is shown here and captured for the PDF.
export default function Ics309Page() {
  const { netId } = useParams<{ netId: string }>();
  const [params] = useSearchParams();
  const revisionParam = params.get('revision');
  const navigate = useNavigate();
  const { user } = useAuth();
  const [data, setData] = useState<Ics309LogData | null>(null);
  const [revision, setRevision] = useState<LogRevision | null>(null);
  // Reopened after closing: when the log this one replaces was sent
  const [replaces, setReplaces] = useState<string | null>(null);
  const [isPast, setIsPast] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [ready, setReady] = useState(false);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setReady(false);
      setData(null);
      setRevision(null);
      setError('');
      try {
        const number = parseRevision(revisionParam);
        const [log, net, history] = await Promise.all([
          netApi.getIcs309Log(Number(netId), number ?? undefined),
          netApi.get(Number(netId)),
          netApi.getLogRevisions(Number(netId)),
        ]);
        const selected = number ?? net.data.log_revision;
        const found = history.data.find((item) => item.number === selected) ?? null;
        if (number !== null && !found) throw new Error('Revision does not exist');
        if (active) { setData(log.data); setRevision(found); setReplaces(net.data.log_replaces_sent_at ?? null); setIsPast(number !== null && number !== net.data.log_revision); }
      } catch (err) {
        if (active) setError(getErrorMessage(err, "Couldn't load the ICS-309"));
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => { active = false; };
  }, [netId, revisionParam]);

  const download = async () => {
    setExporting(true);
    setError('');
    try {
      await exportPagesToPdf('ics309-revision-view', { filename: `ICS309_${(data?.incident_name || 'net').replace(/[^a-zA-Z0-9]/g, '_')}` });
    } catch (err) {
      setError(getErrorMessage(err, "Couldn't build the PDF"));
    } finally {
      setExporting(false);
    }
  };
  return (
    <Container maxWidth="lg" sx={{ py: 4 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, flexWrap: 'wrap', mb: 2 }}>
        <Button variant="outlined" color="inherit" startIcon={<ArrowBackIcon />} onClick={() => navigate(`/nets/${netId}`)}>Net</Button>
        <Typography variant="h5" component="h1" sx={{ flexGrow: 1 }}>ICS-309{revision ? ` - Revision ${revision.number}` : ''}</Typography>
        <Button variant="contained" startIcon={exporting ? <CircularProgress size={20} /> : <PictureAsPdfIcon />} onClick={download} disabled={!ready || exporting}>Export PDF</Button>
      </Box>
      {loading && <CircularProgress />}
      {error && <Alert severity="error">{error}</Alert>}
      {!loading && isPast && data && (
        <Alert severity="info" sx={{ mb: 2 }}>Check-ins show revision {revision?.number}. Other entries show the current log.</Alert>
      )}
      {!loading && data && (
        <Box sx={{ overflowX: 'auto' }}>
          <ICS309PrintView id="ics309-revision-view" data={data} revisionNote={isPast ? "Other entries show the current log." : undefined}
            revision={revisionFooter(revision?.number, revision?.time, (date) => formDate(date, !!user?.prefer_utc), replaces)}
            onReady={() => setReady(true)} />
        </Box>
      )}
    </Container>
  );
}
