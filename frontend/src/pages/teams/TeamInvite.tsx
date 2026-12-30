import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Stack, Typography } from '@mui/material';
import { SensitiveText } from '../../components/shared/Sensitive';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi, type TeamMemberInviteClaim, type TeamMemberInviteLookup } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { signInPath } from '../../utils/redirectPath';
import { inviteStatusMessage } from '../../utils/teamInvites';

const touchTarget = { minHeight: 44 };
const invalidInvite = "This invite link isn't valid.";

// ========== PUBLIC INVITE ROUTE ==========
export default function TeamInvite() {
  const { token = '' } = useParams();
  const { user } = useAuth();

  // Lookup and claim state belong to this invite and the account that opened it.
  return <InvitePage key={`${user?.id ?? 'guest'}:${token}`} token={token} />;
}

function InvitePage({ token }: { token: string }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const loginPath = signInPath(location.pathname);
  const [invite, setInvite] = useState<TeamMemberInviteLookup>();
  const [claim, setClaim] = useState<TeamMemberInviteClaim>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const claiming = useRef(false);
  const open = !claim && invite?.status === 'open';

  // ========== LOOKUP ==========
  // Opening the link only reads the team and invite status.
  useEffect(() => {
    let active = true;
    teamApi.lookupInvite(token).then(({ data }) => {
      if (active) setInvite(data);
    }).catch((err) => {
      if (!active) return;
      setError(axios.isAxiosError(err) && err.response?.status === 404
        ? invalidInvite : getErrorMessage(err, 'Could not open this invite.'));
    });
    return () => { active = false; };
  }, [token]);

  // ========== EXPLICIT CLAIM ==========
  const linkAccount = async () => {
    if (!user || invite?.status !== 'open' || invite.email_matches == null || claim || claiming.current) return;
    claiming.current = true;
    setBusy(true);
    setError('');
    try {
      const { data } = await teamApi.claimInvite(token);
      setClaim(data);
    } catch (err) {
      setError(axios.isAxiosError(err) && err.response?.status === 404
        ? invalidInvite : getErrorMessage(err, 'Could not link your account.'));
    } finally {
      claiming.current = false;
      setBusy(false);
    }
  };
  const switchAccount = () => {
    logout();
    navigate(loginPath, { replace: true });
  };

  return (
    <Container maxWidth="md" sx={{ mt: { xs: 2, sm: 4 }, mb: 4 }}>
      <Paper sx={{ p: { xs: 2, sm: 4 }, overflowWrap: 'anywhere' }}>
        <Stack spacing={2}>
          {/* ========== INVITE STATUS AND ACTIONS ========== */}
          {!invite && !error && <CircularProgress size={24} aria-label="Loading invite" />}
          {invite && <>
            <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' } }}>{invite.team_name}</Typography>
            {claim?.status === 'linked' && <>
              <Alert severity="success">Your account is linked to {invite.team_name}.</Alert>
              {Boolean(claim.membership_id) && <Typography>Next, please check your status, availability and equipment, then choose Confirm record.</Typography>}
              <Box><Button component={Link} to={claim.membership_id ? `/teams/${invite.team_id}/members/${claim.membership_id}` : `/teams/${invite.team_id}`} variant="contained" sx={touchTarget}>
                {claim.membership_id ? 'Check my record' : 'Go to the team'}</Button></Box>
            </>}
            {claim?.status === 'held' && <Alert severity="info">{claim.message}</Alert>}
            {!claim && invite.status !== 'open' && <Typography>{inviteStatusMessage(invite.status)}</Typography>}
            {open && !user && <>
              <Typography>Sign in with the email address this invite was sent to. If you're new to ECTLogger, that creates your account.</Typography>
              <Box><Button component={Link} to={loginPath} variant="contained" sx={touchTarget}>Sign in</Button></Box>
            </>}
            {/* An open lookup can omit the match result if the server did not recognize the session. */}
            {open && user && invite.email_matches == null && <>
              <Typography>Sign in again to link your account to {invite.team_name}.</Typography>
              <Box><Button variant="outlined" onClick={switchAccount} sx={touchTarget}>Sign in with another account</Button></Box>
            </>}
            {open && user && invite.email_matches != null && <>
              <Typography>Link your ECTLogger account to your record on {invite.team_name}.</Typography>
              {invite.email_matches === false && <Alert severity="info">
                You're signed in with a different address from the one this invite was sent to. You can still ask to link your account; a team lead will review it first.
              </Alert>}
              <Stack direction="row" spacing={1} useFlexGap sx={{
                flexWrap: "wrap"
              }}>
                <Button variant="contained" disabled={busy} onClick={linkAccount} sx={touchTarget}
                  startIcon={busy ? <CircularProgress size={20} /> : undefined}>Link my account</Button>
                {invite.email_matches === false && <Button variant="outlined" disabled={busy} onClick={switchAccount} sx={touchTarget}>
                  Sign in with another account
                </Button>}
              </Stack>
            </>}
          </>}
          {error && <Alert severity="error"><SensitiveText text={error} /></Alert>}
        </Stack>
      </Paper>
    </Container>
  );
}
