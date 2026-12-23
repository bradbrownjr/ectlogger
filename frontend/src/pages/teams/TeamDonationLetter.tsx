import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Stack, Typography } from '@mui/material';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import ReportPaper from '../../components/report/ReportPaper';
import Sensitive from '../../components/shared/Sensitive';
import { useAuth } from '../../contexts/AuthContext';
import { teamOwnershipApi, type TeamDonationLetter } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { exportElementToPdf } from '../../utils/pdfExport';
import { libraryDate } from '../../utils/teamLibrary';
import { todayInput } from '../../utils/teamOwnership';

const LETTER_ID = 'donation-letter';

// An address on the letter, lines kept as typed. Public mode hides it on screen like any other address;
// the PDF is made while `printing` is true, so the file the club sends carries the real one.
function Lines({ text, printing }: { text: string; printing: boolean }) {
  const lines = <Typography sx={{ whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>{text}</Typography>;
  return printing ? lines : <Sensitive kind="address" value={text}>{lines}</Sensitive>;
}

// ========== DONATION ACKNOWLEDGMENT LETTER ==========
// What a nonprofit owner sends a donor after a gift (IRS Publication 1771, Rev. 11-2023, p. 3): the
// organization's name, a description of the property and no value, and the statement that nothing was
// given in return. The server builds the words (`GET .../donation/letter`) and never includes a value;
// this page lays them out. Download PDF draws a light copy for paper whatever the app's theme. The app
// files nothing: the club reviews the letter and sends it, then marks it sent on the item's page.
function LetterPage({ teamId, assetId, eventId }: { teamId: number; assetId: number; eventId: number }) {
  const [letter, setLetter] = useState<TeamDonationLetter>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [printing, setPrinting] = useState(false); // true only while the PDF is drawn: shows addresses Public mode hides

  useEffect(() => {
    let active = true;
    teamOwnershipApi.letter(teamId, assetId, eventId).then(({ data }) => { if (active) setLetter(data); }).catch((err) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Letter not found.' : getErrorMessage(err, 'Could not load the letter.'));
    });
    return () => { active = false; };
  }, [teamId, assetId, eventId]);

  const download = async () => {
    if (!letter) return;
    setBusy(true); setError('');
    try {
      // Show the addresses for the capture, then hide them again if Public mode is on.
      setPrinting(true);
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      await exportElementToPdf(LETTER_ID, { filename: `acknowledgment-letter-${letter.donor_name.replace(/[^A-Za-z0-9]+/g, '-').toLowerCase()}`, addTimestamp: false, margin: 18 });
    } catch (err) {
      setError(getErrorMessage(err, 'Could not make the PDF.'));
    } finally {
      setPrinting(false);
      setBusy(false);
    }
  };

  return <Stack spacing={2}>
    {/* ========== TITLE ROW: back to the item ========== */}
    <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
      <BackArrow to={`/teams/${teamId}/equipment/${assetId}`} label="Back to the item" />
      Acknowledgment letter
    </Typography>
    {error && <Alert severity="error">{error}</Alert>}
    {!letter && !error && <CircularProgress aria-label="Loading the letter" />}
    {/* Shows when the owner's record lacks something the letter should carry. */}
    {letter && letter.missing.length > 0 && <Alert severity="warning">
      The letter has no {letter.missing.join(' or ')} yet. Add {letter.missing.length === 1 ? 'it' : 'them'} to {letter.organization_name} on the Owners page, then open this letter again.
    </Alert>}
    {letter && <>
      <Box><Button variant="contained" startIcon={busy ? <CircularProgress size={20} color="inherit" /> : <PictureAsPdfIcon />} disabled={busy}
        sx={{ minHeight: 44 }} onClick={() => void download()}>Download PDF</Button></Box>

      {/* ========== THE LETTER: light on paper in the PDF, themed on screen ========== */}
      <ReportPaper id={LETTER_ID}>
        <Stack spacing={2.5} sx={{ maxWidth: 640, mx: 'auto' }}>
          <Box>
            <Typography variant="h6" component="p" sx={{ fontWeight: 700 }}>{letter.organization_name}</Typography>
            {letter.organization_address && <Lines printing={printing} text={letter.organization_address} />}
            {letter.ein && <Typography>EIN {letter.ein}</Typography>}
          </Box>
          <Typography>{libraryDate(todayInput())}</Typography>
          <Box>
            <Typography>{letter.donor_name}</Typography>
            {letter.donor_address && <Lines printing={printing} text={letter.donor_address} />}
          </Box>
          <Typography>Dear {letter.donor_name},</Typography>
          <Typography>
            Thank you for your donation. {letter.organization_name} received the following property from you on {libraryDate(letter.received_on)}.
          </Typography>
          <Typography sx={{ pl: 2, borderLeft: 3, borderColor: 'divider', overflowWrap: 'anywhere' }}>{letter.description}</Typography>
          <Typography>{letter.statement}</Typography>
          <Typography>Sincerely,</Typography>
          <Box sx={{ pt: 3 }}>
            <Box sx={{ borderTop: 1, borderColor: 'text.primary', width: 260, pt: 0.5 }}>
              <Typography variant="body2">Name and title</Typography>
            </Box>
          </Box>
        </Stack>
      </ReportPaper>
    </>}
  </Stack>;
}

export default function TeamDonationLetterPage() {
  const { teamId, assetId, eventId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const team = Number(teamId);
  const asset = Number(assetId);
  const event = Number(eventId);
  if (![team, asset, event].every((n) => Number.isSafeInteger(n) && n > 0)) {
    return <Container maxWidth="md" sx={{ mt: 4 }}><Alert severity="info">Letter not found.</Alert></Container>;
  }
  return <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 10 }}>
    <TeamTrail />
    <LetterPage key={`${team}-${asset}-${event}-${user?.id}-${adminModeOpen}`} teamId={team} assetId={asset} eventId={event} />
  </Container>;
}
