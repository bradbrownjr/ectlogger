import { useEffect, useState } from 'react';
import { isAxiosError } from 'axios';
import { Alert, AlertTitle, Button, CircularProgress, Typography } from '@mui/material';
import { useAuth } from '../../contexts/AuthContext';
import { emailBlockApi, type EmailBlockResponse, type EmailTestResult } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDate } from '../../utils/dateUtils';
import Sensitive, { SensitiveText } from '../shared/Sensitive';

// ========== BLOCKED EMAIL NOTICE ==========
function Notice({ preferUtc }: { preferUtc: boolean }) {
  const [block, setBlock] = useState<EmailBlockResponse | null>(null);
  const [loadError, setLoadError] = useState('');
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<EmailTestResult | null>(null);

  useEffect(() => {
    let active = true;
    emailBlockApi.mine()
      .then(({ data }) => { if (active) setBlock(data); })
      .catch((err) => {
        if (active) setLoadError(getErrorMessage(err, 'Could not check whether your email is blocked.'));
      });
    return () => { active = false; };
  }, []);

  const handleSendTest = async () => {
    if (sending) return;
    setSending(true);
    setResult(null);
    try {
      const { data } = await emailBlockApi.sendTest();
      setResult(data);
      if (data.delivered) {
        // An accepted test lifts the block. Keep the result visible after the warning closes.
        setBlock(null);
        try {
          const response = await emailBlockApi.mine();
          setBlock(response.data);
        } catch (err) {
          setLoadError(getErrorMessage(err, 'Could not check whether your email is blocked.'));
        }
      }
    } catch (err) {
      const message = isAxiosError(err) && err.response?.status === 429
        ? 'You can send 3 tests an hour. Try again later.'
        : getErrorMessage(err, 'Could not send a test email.');
      setResult({ delivered: false, message });
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      {loadError && (
        <Alert severity="error" sx={{ mb: 2 }}><SensitiveText text={loadError} /></Alert>
      )}
      {/* The warning is only for a block returned for the signed-in address. */}
      {block && (
        <Alert severity="warning" sx={{ mb: 2, overflowWrap: 'anywhere', '& .MuiAlert-message': { minWidth: 0 } }}>
          <AlertTitle>Email to your address is blocked</AlertTitle>
          <Typography variant="body2">
            Your mail server refused our email to <Sensitive kind="email" value={block.email} /> on{' '}
            {formatDate(block.blocked_at, preferUtc)}, so we stopped sending to it.
            It replied: <SensitiveText text={block.smtp_reply} />
          </Typography>
          <Typography variant="body2" sx={{ mt: 1 }}>
            Check the address, or ask your email provider to accept our email, then send a test.
          </Typography>
          <Button
            type="button"
            variant="contained"
            disabled={sending}
            startIcon={sending ? <CircularProgress size={20} color="inherit" /> : undefined}
            onClick={handleSendTest}
            sx={{ mt: 1, minHeight: 44 }}
          >
            Send test
          </Button>
          {result && (
            <Typography role="status" variant="body2" color={result.delivered ? 'success.main' : 'error.main'} sx={{ mt: 1 }}>
              <SensitiveText text={result.message} />
            </Typography>
          )}
        </Alert>
      )}
      {!block && result?.delivered && (
        <Alert severity="success" sx={{ mb: 2, overflowWrap: 'anywhere' }}>
          <SensitiveText text={result.message} />
        </Alert>
      )}
    </>
  );
}

// Shown at the top of Profile > Notifications, where someone missing our
// email looks. A fresh lookup when the account or its address changes.
export default function BlockedEmailNotice() {
  const { user } = useAuth();
  if (!user) return null;
  return <Notice key={`${user.id}:${user.email}`} preferUtc={user.prefer_utc ?? false} />;
}
