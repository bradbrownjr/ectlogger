import Sensitive, { SensitiveText, SensitiveTextField } from '../shared/Sensitive';
import React, { useState, useEffect } from 'react';
import { isAxiosError } from 'axios';
import { useNavigate } from 'react-router-dom';
import {
  Box,
  Typography,
  Button,
  Alert,
  AlertTitle,
  CircularProgress,
  FormControlLabel,
  Switch,
  Divider,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
  Snackbar,
} from '@mui/material';
import { useAuth } from '../../contexts/AuthContext';
import { useThemeMode } from '../../contexts/ThemeContext';
import api, { emailBlockApi, type EmailBlockResponse, type EmailTestResult } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDate } from '../../utils/dateUtils';
import type { ProfileFormData } from './profileFormTypes';
import ThemeSwatchPicker from '../ThemeSwatchPicker';
import { STORAGE_KEYS, clearNetViewLayoutPrefs } from '../../utils/localStorageKeys';
import useLocalStorage from '../../hooks/useLocalStorage';
import CalendarFeedSection from './CalendarFeedSection';

// ========== BLOCKED EMAIL NOTICE ==========
function BlockedEmailNotice({ preferUtc }: { preferUtc: boolean }) {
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
        <Alert severity="error" sx={{ mt: 1 }}><SensitiveText text={loadError} /></Alert>
      )}
      {/* The warning is only for a block returned for the signed-in address. */}
      {block && (
        <Alert severity="warning" sx={{ mt: 1, overflowWrap: 'anywhere', '& .MuiAlert-message': { minWidth: 0 } }}>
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
        <Alert severity="success" sx={{ mt: 1, overflowWrap: 'anywhere' }}>
          <SensitiveText text={result.message} />
        </Alert>
      )}
    </>
  );
}

// ========== SETTINGS TAB ==========
// Display/notification toggle switches. formData/handleSubmit are shared
// with ProfileTab (both submit the same PUT /users/me), so they're owned by
// the parent Profile page and passed in as props. Everything else (user,
// login, navigate) this tab looks up itself.

interface SettingsTabProps {
  formData: ProfileFormData;
  setFormData: (data: ProfileFormData) => void;
  handleSubmit: (e: React.FormEvent) => void;
  saving: boolean;
  error: string;
  success: boolean;
}

const SettingsTab: React.FC<SettingsTabProps> = ({
  formData,
  setFormData,
  handleSubmit,
  saving,
  error,
  success,
}) => {
  const { user, login } = useAuth();
  const { mode, toggleColorMode, setPreviewThemeKey } = useThemeMode();
  const navigate = useNavigate();
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);
  const [resetDone, setResetDone] = useState(false);
  // Always plain useLocalStorage, never the gated useNetViewLayoutStorage -
  // this preference has to persist regardless of its own value, or turning
  // it off would forget that it was ever turned off.
  const [rememberLayout, setRememberLayout] = useLocalStorage<boolean>(STORAGE_KEYS.REMEMBER_NET_VIEW_LAYOUT, true);

  // Reverts to the user's actually-saved theme (or the system default) the
  // moment this tab goes away - whether by switching Profile tabs or
  // navigating off the page entirely - so an unsaved preview never lingers.
  useEffect(() => () => setPreviewThemeKey(undefined), [setPreviewThemeKey]);

  const handleResetLayout = () => {
    clearNetViewLayoutPrefs();
    setResetConfirmOpen(false);
    setResetDone(true);
  };

  return (
    <>
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {success && <Alert severity="success" sx={{ mb: 2 }}>Settings updated successfully!</Alert>}

      <Box component="form" onSubmit={handleSubmit}>
        <Typography variant="h6" gutterBottom>
          Appearance
        </Typography>

        <Box sx={{ mb: 2 }}>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Choose a color theme for your account, or follow the system default.
          </Typography>
          <ThemeSwatchPicker
            value={formData.theme}
            onSelect={(key) => {
              setFormData({ ...formData, theme: key });
              setPreviewThemeKey(key);
            }}
            allowSystemDefault
            allowCustom={false}
          />
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            Applies instantly as a preview — click Save Changes to keep it, or leave without saving to revert.
          </Typography>

          <FormControlLabel
            sx={{ mt: 2 }}
            control={<Switch checked={mode === 'dark'} onChange={toggleColorMode} />}
            label="Dark mode"
          />
          <Typography variant="body2" color="text.secondary" sx={{ ml: 4 }}>
            Switch between light and dark display. Applies immediately — also available from the navbar icon.
          </Typography>
        </Box>

        <Divider sx={{ my: 3 }} />

        <Box sx={{ mt: 1, mb: 2 }}>
          <FormControlLabel
            control={
              <Switch
                checked={formData.prefer_utc}
                onChange={(e) => setFormData({ ...formData, prefer_utc: e.target.checked })}
              />
            }
            label="Display times in UTC"
          />
          <Typography variant="body2" color="text.secondary" sx={{ ml: 4 }}>
            Show all timestamps in UTC instead of your local timezone
          </Typography>
        </Box>

        <Box sx={{ mb: 2 }}>
          <FormControlLabel
            control={
              <Switch
                checked={formData.show_activity_in_chat}
                onChange={(e) => setFormData({ ...formData, show_activity_in_chat: e.target.checked })}
              />
            }
            label="Show activity in chat"
          />
          <Typography variant="body2" color="text.secondary" sx={{ ml: 4 }}>
            Display check-in/out and net events as system messages in chat (IRC-style)
          </Typography>
        </Box>

        {/* Off by default: net control's watchers list (WatchersChip) names you
            until you check in. On, you are counted there but not named. */}
        <Box sx={{ mb: 2 }}>
          <FormControlLabel
            control={
              <Switch
                checked={formData.hide_while_watching}
                onChange={(e) => setFormData({ ...formData, hide_while_watching: e.target.checked })}
              />
            }
            label="Hide my callsign while watching a net"
          />
          <Typography variant="body2" color="text.secondary" sx={{ ml: 4 }}>
            Until you check in, net control and admins see you counted, not named.
          </Typography>
        </Box>

        <Box sx={{ mb: 2 }}>
          <FormControlLabel
            control={
              <Switch
                checked={formData.location_awareness}
                onChange={(e) => setFormData({ ...formData, location_awareness: e.target.checked })}
              />
            }
            label="Enable location awareness"
          />
          <Typography variant="body2" color="text.secondary" sx={{ ml: 4 }}>
            Show your Maidenhead grid square and town in the navbar, and fill in your town as your location on check-ins.
            Your browser will prompt for location permission.
          </Typography>
          {formData.location_awareness && user?.live_location && (
            <Box sx={{ ml: 4, mt: 1, display: 'flex', alignItems: 'center', gap: 1 }}>
              <Typography variant="body2" color="text.secondary">
                Current GPS-derived location: <strong>{user.live_location_town ? `${user.live_location_town} (${user.live_location})` : user.live_location}</strong>
                {user.live_location_updated && (
                  <> (last updated {new Date(user.live_location_updated).toLocaleString()})</>
                )}
              </Typography>
              <Button
                size="small"
                variant="outlined"
                color="warning"
                onClick={async () => {
                  try {
                    await api.put('/users/me/location', { location: '' });
                    const token = localStorage.getItem('token');
                    if (token) await login(token);
                  } catch (err) {
                    console.error('Failed to clear live location', err);
                  }
                }}
              >
                Clear GPS location
              </Button>
            </Box>
          )}
        </Box>

        <Divider sx={{ my: 3 }} />

        <Typography variant="h6" gutterBottom>
          Net View Layout
        </Typography>

        <Box sx={{ mb: 2 }}>
          <FormControlLabel
            control={
              <Switch
                checked={rememberLayout}
                onChange={(e) => setRememberLayout(e.target.checked)}
              />
            }
            label="Remember Net View Layout"
          />
          <Typography variant="body2" color="text.secondary" sx={{ ml: 4 }}>
            Whether Chat, Activity Log, Script, Announcements, Notes, and the Map stay
            docked, floating, minimized, or popped out, along with panel and column
            sizes, is saved on this device so each net opens the way you left it.
            Turn this off to start every net from the defaults. It affects no other
            setting.
          </Typography>
        </Box>

        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          If a net's layout gets into a state you don't like, reset it back to defaults here.
        </Typography>
        <Button
          variant="outlined"
          color="warning"
          onClick={() => setResetConfirmOpen(true)}
        >
          Reset Net View Layout
        </Button>

        <SensitiveTextField kind="email"
          fullWidth
          label="Email"
          value={user?.email}
          margin="normal"
          disabled
          helperText="Email cannot be changed"
        />

        {/* Start a fresh lookup if the signed-in account or its address changes. */}
        {user && <BlockedEmailNotice key={`${user.id}:${user.email}`} preferUtc={user.prefer_utc ?? false} />}

        <Box sx={{ mt: 3, display: 'flex', gap: 2 }}>
          <Button
            type="submit"
            variant="contained"
            disabled={saving || !formData.name}
            fullWidth
          >
            {saving ? 'Saving...' : 'Save Changes'}
          </Button>
          <Button
            variant="outlined"
            onClick={() => navigate('/dashboard')}
            disabled={saving}
            fullWidth
          >
            Cancel
          </Button>
        </Box>
      </Box>

      <Divider sx={{ my: 3 }} />
      <CalendarFeedSection preferUtc={formData.prefer_utc} />

      <Dialog open={resetConfirmOpen} onClose={() => setResetConfirmOpen(false)}>
        <DialogTitle>Reset Net View Layout?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            This clears every remembered panel position, size, dock state, minimized
            state, and resize ratio for Net View on this device — Chat, Activity Log,
            Script, Announcements, Notes, the Map, and the check-in list. It doesn't
            affect any other settings. This can't be undone.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setResetConfirmOpen(false)}>Cancel</Button>
          <Button color="warning" variant="contained" onClick={handleResetLayout}>
            Reset Layout
          </Button>
        </DialogActions>
      </Dialog>

      <Snackbar
        open={resetDone}
        autoHideDuration={4000}
        onClose={() => setResetDone(false)}
        message="Net View layout reset to defaults"
      />
    </>
  );
};

export default SettingsTab;
