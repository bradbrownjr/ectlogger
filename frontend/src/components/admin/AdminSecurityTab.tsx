import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Chip,
  Alert,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  CircularProgress,
  TextField,
  Switch,
  Link,
} from '@mui/material';
import SecurityIcon from '@mui/icons-material/Security';
import ShieldIcon from '@mui/icons-material/Shield';
import HistoryIcon from '@mui/icons-material/History';
import BlockIcon from '@mui/icons-material/Block';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ErrorIcon from '@mui/icons-material/Error';
import WarningIcon from '@mui/icons-material/Warning';
import InfoIcon from '@mui/icons-material/Info';
import RefreshIcon from '@mui/icons-material/Refresh';
import LockOpenIcon from '@mui/icons-material/LockOpen';
import NotificationsActiveIcon from '@mui/icons-material/NotificationsActive';
import Sensitive, { SensitiveText } from '../shared/Sensitive';
import { usePublicMode } from '../../contexts/PublicModeContext';
import api from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import SignInProvidersSection from './SignInProvidersSection';

interface Fail2BanStatus {
  installed: boolean;
  running: boolean;
  jail_enabled: boolean;
  currently_banned: number;
  total_banned: number;
  banned_ips: string[];
  log_file_configured: boolean;
  log_file_path: string | null;
  max_retries: number;
  find_time: number;
  ban_time: number;
}

interface SecurityLogEntry {
  timestamp: string;
  level: string;
  category: string;
  message: string;
  ip: string | null;
}

interface SecurityInfo {
  fail2ban: Fail2BanStatus;
  recent_auth_events: SecurityLogEntry[];
}

interface Props {
  showSnackbar: (message: string, severity: 'success' | 'error') => void;
}

const AdminSecurityTab: React.FC<Props> = ({ showSnackbar }) => {
  const { enabled: publicMode } = usePublicMode();
  const [securityInfo, setSecurityInfo] = useState<SecurityInfo | null>(null);
  const [securityLoading, setSecurityLoading] = useState(false);

  const [scheduleSettings, setScheduleSettings] = useState({
    schedule_min_account_age_days: 7,
    schedule_min_net_participations: 1,
    schedule_max_per_day: 5,
  });
  const [scheduleSettingsLoading, setScheduleSettingsLoading] = useState(false);
  const [scheduleSettingsSaving, setScheduleSettingsSaving] = useState(false);

  const [sessionSettings, setSessionSettings] = useState({
    session_lifetime_days: 90,
    session_rolling_renewal: true,
  });
  const [sessionSettingsSaving, setSessionSettingsSaving] = useState(false);

  // Security alerts (backend app/security_alerts.py)
  const [alertSettings, setAlertSettings] = useState({
    signin_alert_enabled: true,
    signin_alert_threshold: 5,
    signin_alert_window_minutes: 15,
    mute_alert_enabled: true,
    mute_alert_threshold: 3,
    mute_alert_window_days: 30,
  });
  const [alertSettingsSaving, setAlertSettingsSaving] = useState(false);

  // Avatar privacy: master switch for third-party Gravatar lookups.
  const [gravatarEnabled, setGravatarEnabled] = useState(true);
  const [gravatarSaving, setGravatarSaving] = useState(false);

  // Callsign lookup: fill in new stations from HamDB.org.
  const [hamdbEnabled, setHamdbEnabled] = useState(false);
  const [hamdbSaving, setHamdbSaving] = useState(false);

  const fetchSecurityInfo = async () => {
    setSecurityLoading(true);
    try {
      const response = await api.get('/security/info');
      setSecurityInfo(response.data);
    } catch (error) {
      console.error('Failed to fetch security info:', error);
    } finally {
      setSecurityLoading(false);
    }
  };

  const fetchSettings = async () => {
    setScheduleSettingsLoading(true);
    try {
      const response = await api.get('/settings');
      setScheduleSettings({
        schedule_min_account_age_days: response.data.schedule_min_account_age_days ?? 7,
        schedule_min_net_participations: response.data.schedule_min_net_participations ?? 1,
        schedule_max_per_day: response.data.schedule_max_per_day ?? 5,
      });
      setSessionSettings({
        session_lifetime_days: response.data.session_lifetime_days ?? 90,
        session_rolling_renewal: response.data.session_rolling_renewal ?? true,
      });
      setGravatarEnabled(response.data.gravatar_enabled ?? true);
      setHamdbEnabled(response.data.hamdb_lookup_enabled ?? false);
      setAlertSettings({
        signin_alert_enabled: response.data.signin_alert_enabled ?? true,
        signin_alert_threshold: response.data.signin_alert_threshold ?? 5,
        signin_alert_window_minutes: response.data.signin_alert_window_minutes ?? 15,
        mute_alert_enabled: response.data.mute_alert_enabled ?? true,
        mute_alert_threshold: response.data.mute_alert_threshold ?? 3,
        mute_alert_window_days: response.data.mute_alert_window_days ?? 30,
      });
    } catch (error) {
      console.error('Failed to fetch settings:', error);
    } finally {
      setScheduleSettingsLoading(false);
    }
  };

  useEffect(() => {
    fetchSecurityInfo();
    fetchSettings();
  }, []);

  const handleUnbanIp = async (ip: string) => {
    try {
      await api.post(`/security/unban/${ip}`);
      showSnackbar(`IP ${publicMode ? 'address' : ip} has been unbanned`, 'success');
      fetchSecurityInfo();
    } catch (error: any) {
      const message = getErrorMessage(error, 'Failed to unban IP');
      showSnackbar(message, 'error');
    }
  };

  const handleSaveScheduleSettings = async () => {
    setScheduleSettingsSaving(true);
    try {
      await api.put('/settings', scheduleSettings);
      showSnackbar('Schedule and team creation settings saved', 'success');
    } catch (error: any) {
      const message = getErrorMessage(error, 'Failed to save settings');
      showSnackbar(message, 'error');
    } finally {
      setScheduleSettingsSaving(false);
    }
  };

  const handleSaveSessionSettings = async () => {
    setSessionSettingsSaving(true);
    try {
      await api.put('/settings', sessionSettings);
      showSnackbar('Session settings saved', 'success');
    } catch (error: any) {
      const message = getErrorMessage(error, 'Failed to save session settings');
      showSnackbar(message, 'error');
    } finally {
      setSessionSettingsSaving(false);
    }
  };

  const handleSaveAlertSettings = async () => {
    setAlertSettingsSaving(true);
    try {
      await api.put('/settings', alertSettings);
      showSnackbar('Security alert settings saved', 'success');
    } catch (error: any) {
      showSnackbar(getErrorMessage(error, 'Failed to save security alert settings'), 'error');
    } finally {
      setAlertSettingsSaving(false);
    }
  };

  // A whole number in [min, max] from a number field, for the alert settings.
  const bounded = (value: string, min: number, max: number) =>
    Math.min(max, Math.max(min, parseInt(value) || min));

  const handleSaveGravatar = async (enabled: boolean) => {
    setGravatarSaving(true);
    setGravatarEnabled(enabled);
    try {
      await api.put('/settings', { gravatar_enabled: enabled });
      showSnackbar(enabled ? 'Gravatar enabled' : 'Gravatar disabled', 'success');
    } catch (error: any) {
      setGravatarEnabled(!enabled); // revert so the switch reflects what is stored
      showSnackbar(getErrorMessage(error, 'Failed to save avatar settings'), 'error');
    } finally {
      setGravatarSaving(false);
    }
  };

  const handleSaveHamdb = async (enabled: boolean) => {
    setHamdbSaving(true);
    setHamdbEnabled(enabled);
    try {
      await api.put('/settings', { hamdb_lookup_enabled: enabled });
      showSnackbar(enabled ? 'HamDB.org lookup turned on' : 'HamDB.org lookup turned off', 'success');
    } catch (error: any) {
      setHamdbEnabled(!enabled); // revert so the switch reflects what is stored
      showSnackbar(getErrorMessage(error, 'Failed to save the callsign lookup setting'), 'error');
    } finally {
      setHamdbSaving(false);
    }
  };

  return (
    <>
      {/* ========== SECURITY TAB ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
        <Typography variant="h6">
          <SecurityIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
          Security & Fail2Ban
        </Typography>
        <Button
          startIcon={securityLoading ? <CircularProgress size={20} /> : <RefreshIcon />}
          onClick={fetchSecurityInfo}
          disabled={securityLoading}
        >
          Refresh
        </Button>
      </Box>

      {/* ========== SIGN-IN PROVIDERS CARD ========== */}
      <SignInProvidersSection />

      {/* ========== PROFILE PHOTO PRIVACY CARD ========== */}
      {/* Lives on Security rather than Branding because the reason to turn
          it off is third-party network contact, not appearance. */}
      <Card variant="outlined" sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" gutterBottom>
            <ShieldIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
            Profile Photos
          </Typography>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mb: 3
            }}>
            Controls whether this instance uses Gravatar, a third-party service that supplies profile photos based on a hash of the user's email address.
          </Typography>
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <Box sx={{ pr: 2 }}>
              <Typography variant="body1">Use Gravatar</Typography>
              <Typography variant="caption" component="div" sx={{
                color: "text.secondary"
              }}>
                When enabled, users without an uploaded photo get their Gravatar image if they have one, and their initials otherwise. Their browser fetches it directly from gravatar.com.
                When disabled, no Gravatar address is ever sent to a browser, so nothing on this site contacts gravatar.com. That suits isolated or restricted networks. Uploaded profile photos are served by this server and keep working either way.
              </Typography>
            </Box>
            <Switch
              checked={gravatarEnabled}
              disabled={gravatarSaving}
              onChange={(e) => handleSaveGravatar(e.target.checked)}
            />
          </Box>
        </CardContent>
      </Card>

      {/* ========== CALLSIGN LOOKUP CARD ========== */}
      <Card variant="outlined" sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" gutterBottom>
            Callsign Lookup
          </Typography>
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <Box sx={{ pr: 2 }}>
              <Typography variant="body1">Look up new stations on HamDB.org</Typography>
              <Typography variant="caption" color="textSecondary" component="div">
                When a callsign has no saved name or town, this server fills them in from{' '}
                <Link href="https://hamdb.org" target="_blank" rel="noopener noreferrer">HamDB.org</Link>, a free callbook of public license records. It keeps a copy of the callbook (125 MB), updated weekly, and sends HamDB.org only the callsigns the copy doesn't have. Street addresses are not kept or shown.
              </Typography>
            </Box>
            <Switch
              checked={hamdbEnabled}
              disabled={hamdbSaving}
              onChange={(e) => handleSaveHamdb(e.target.checked)}
              slotProps={{ input: { 'aria-label': 'Look up new stations on HamDB.org' } }}
            />
          </Box>
        </CardContent>
      </Card>

      {securityLoading && !securityInfo ? (
        <Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}>
          <CircularProgress />
        </Box>
      ) : securityInfo ? (
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
          {/* Fail2Ban Status Card */}
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h6" gutterBottom>
                <ShieldIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Fail2Ban Status
              </Typography>

              <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 2, mb: 2 }}>
                <Chip
                  icon={securityInfo.fail2ban.installed ? <CheckCircleIcon /> : <ErrorIcon />}
                  label={securityInfo.fail2ban.installed ? 'Installed' : 'Not Installed'}
                  color={securityInfo.fail2ban.installed ? 'success' : 'error'}
                />
                <Chip
                  icon={securityInfo.fail2ban.running ? <CheckCircleIcon /> : <ErrorIcon />}
                  label={securityInfo.fail2ban.running ? 'Running' : 'Not Running'}
                  color={securityInfo.fail2ban.running ? 'success' : 'error'}
                />
                <Chip
                  icon={securityInfo.fail2ban.jail_enabled ? <CheckCircleIcon /> : <WarningIcon />}
                  label={securityInfo.fail2ban.jail_enabled ? 'ECTLogger Jail Active' : 'Jail Not Active'}
                  color={securityInfo.fail2ban.jail_enabled ? 'success' : 'warning'}
                />
                <Chip
                  icon={securityInfo.fail2ban.log_file_configured ? <CheckCircleIcon /> : <WarningIcon />}
                  label={securityInfo.fail2ban.log_file_configured ? 'Logging Enabled' : 'Logging Not Configured'}
                  color={securityInfo.fail2ban.log_file_configured ? 'success' : 'warning'}
                />
              </Box>

              {!securityInfo.fail2ban.installed && (
                <Alert severity="info" sx={{ mb: 2 }}>
                  Fail2Ban is not installed. See FAIL2BAN.md for installation instructions.
                </Alert>
              )}

              {securityInfo.fail2ban.installed && !securityInfo.fail2ban.jail_enabled && (
                <Alert severity="warning" sx={{ mb: 2 }}>
                  Fail2Ban is installed but the ECTLogger jail is not active. Check /etc/fail2ban/jail.d/ectlogger.conf
                </Alert>
              )}

              {securityInfo.fail2ban.jail_enabled && (
                <>
                  <Box sx={{ display: 'flex', gap: 4, mt: 2, flexWrap: 'wrap' }}>
                    <Box>
                      <Typography variant="h4" sx={{
                        color: "error.main"
                      }}>
                        {securityInfo.fail2ban.currently_banned}
                      </Typography>
                      <Typography variant="body2" sx={{
                        color: "text.secondary"
                      }}>
                        Currently Banned
                      </Typography>
                    </Box>
                    <Box>
                      <Typography variant="h4" sx={{
                        color: "text.secondary"
                      }}>
                        {securityInfo.fail2ban.total_banned}
                      </Typography>
                      <Typography variant="body2" sx={{
                        color: "text.secondary"
                      }}>
                        Total Banned (All Time)
                      </Typography>
                    </Box>
                  </Box>
                  <Alert severity="info" sx={{ mt: 2 }}>
                    <strong>Ban Settings:</strong> After {securityInfo.fail2ban.max_retries} failed login attempts within {Math.round(securityInfo.fail2ban.find_time / 60)} minutes, the IP is banned for {Math.round(securityInfo.fail2ban.ban_time / 60)} minutes.
                    {' '}Settings can be adjusted in <code>/etc/fail2ban/jail.d/ectlogger.conf</code>
                  </Alert>
                </>
              )}

              {securityInfo.fail2ban.log_file_path && (
                <Typography
                  variant="body2"
                  sx={{
                    color: "text.secondary",
                    mt: 2
                  }}>
                  Log file: <code>{securityInfo.fail2ban.log_file_path}</code>
                </Typography>
              )}
            </CardContent>
          </Card>

          {/* Banned IPs - always show when jail is enabled */}
          {securityInfo.fail2ban.jail_enabled && (
            <Card variant="outlined">
              <CardContent>
                <Typography variant="h6" gutterBottom>
                  <BlockIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                  Currently Banned IPs
                </Typography>
                {securityInfo.fail2ban.banned_ips.length === 0 ? (
                  <Typography variant="body2" sx={{
                    color: "text.secondary"
                  }}>
                    No IPs are banned. IPs are automatically unbanned after {Math.round(securityInfo.fail2ban.ban_time / 60)} minutes.
                  </Typography>
                ) : (
                  <>
                    <Alert severity="warning" sx={{ mb: 2 }}>
                      These IPs are blocked from accessing ECTLogger. They are unbanned when the ban period expires,
                      or you can unban them with the button below.
                    </Alert>
                    <TableContainer>
                      <Table size="small">
                        <TableHead>
                          <TableRow>
                            <TableCell>IP Address</TableCell>
                            <TableCell>Status</TableCell>
                            <TableCell align="right">Actions</TableCell>
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {securityInfo.fail2ban.banned_ips.map((ip) => (
                            <TableRow key={ip}>
                              <TableCell>
                                <Typography variant="body2" sx={{ fontFamily: 'monospace' }}>
                                  <Sensitive kind="ip" value={ip} />
                                </Typography>
                              </TableCell>
                              <TableCell>
                                <Chip size="small" label="Banned" color="error" icon={<BlockIcon />} />
                              </TableCell>
                              <TableCell align="right">
                                <Button
                                  size="small"
                                  variant="outlined"
                                  color="success"
                                  startIcon={<LockOpenIcon />}
                                  onClick={() => handleUnbanIp(ip)}
                                >
                                  Unban
                                </Button>
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </TableContainer>
                    <Typography
                      variant="caption"
                      sx={{
                        color: "text.secondary",
                        mt: 2,
                        display: 'block'
                      }}>
                      To unban via command line: <code>sudo fail2ban-client set ectlogger unbanip IP_ADDRESS</code>
                    </Typography>
                  </>
                )}
              </CardContent>
            </Card>
          )}

          {/* Recent Security Events */}
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h6" gutterBottom>
                <HistoryIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Recent Authentication Events
              </Typography>
              {securityInfo.recent_auth_events.length === 0 ? (
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  No recent authentication events found.
                </Typography>
              ) : (
                <TableContainer sx={{ maxHeight: 400 }}>
                  <Table size="small" stickyHeader>
                    <TableHead>
                      <TableRow>
                        <TableCell>Time</TableCell>
                        <TableCell>Level</TableCell>
                        <TableCell>Message</TableCell>
                        <TableCell>IP</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {securityInfo.recent_auth_events.map((event, index) => (
                        <TableRow key={index}>
                          <TableCell>
                            <Typography variant="body2" sx={{ fontFamily: 'monospace', fontSize: '0.75rem' }}>
                              {event.timestamp}
                            </Typography>
                          </TableCell>
                          <TableCell>
                            <Chip
                              size="small"
                              label={event.level}
                              color={
                                event.level === 'ERROR' ? 'error' :
                                event.level === 'WARNING' ? 'warning' :
                                event.level === 'INFO' ? 'info' : 'default'
                              }
                              icon={
                                event.level === 'ERROR' ? <ErrorIcon /> :
                                event.level === 'WARNING' ? <WarningIcon /> :
                                <InfoIcon />
                              }
                            />
                          </TableCell>
                          <TableCell>
                            <Typography variant="body2" sx={{ fontSize: '0.85rem' }}>
                              <SensitiveText text={event.message} />
                            </Typography>
                          </TableCell>
                          <TableCell>
                            {event.ip && (
                              <Typography variant="body2" sx={{ fontFamily: 'monospace', fontSize: '0.75rem' }}>
                                <Sensitive kind="ip" value={event.ip} />
                              </Typography>
                            )}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              )}
            </CardContent>
          </Card>

          {/* Schedule and Team Creation Limits Card */}
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h6" gutterBottom>
                <ShieldIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Schedule and Team Creation Limits
              </Typography>
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mb: 3
                }}>
                Configure requirements for non-admin users to create schedules and teams. Admins bypass all restrictions.
              </Typography>

              {scheduleSettingsLoading ? (
                <Box sx={{ display: 'flex', justifyContent: 'center', p: 2 }}>
                  <CircularProgress size={24} />
                </Box>
              ) : (
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                  <TextField
                    label="Minimum Account Age (days)"
                    type="number"
                    value={scheduleSettings.schedule_min_account_age_days}
                    onChange={(e) => setScheduleSettings({
                      ...scheduleSettings,
                      schedule_min_account_age_days: parseInt(e.target.value) || 0
                    })}
                    helperText="New accounts must wait this many days before creating schedules or teams. Set to 0 to disable."
                    fullWidth
                    slotProps={{
                      htmlInput: { min: 0, max: 365 }
                    }}
                  />
                  <TextField
                    label="Minimum Net Participations"
                    type="number"
                    value={scheduleSettings.schedule_min_net_participations}
                    onChange={(e) => setScheduleSettings({
                      ...scheduleSettings,
                      schedule_min_net_participations: parseInt(e.target.value) || 0
                    })}
                    helperText="Users must have checked in to this many nets before creating schedules or teams. Set to 0 to disable."
                    fullWidth
                    slotProps={{
                      htmlInput: { min: 0, max: 100 }
                    }}
                  />
                  <TextField
                    label="Maximum Schedules or Teams Per Day"
                    type="number"
                    value={scheduleSettings.schedule_max_per_day}
                    onChange={(e) => setScheduleSettings({
                      ...scheduleSettings,
                      schedule_max_per_day: parseInt(e.target.value) || 0
                    })}
                    helperText="Schedules and teams are counted separately: a user can create this many of each in one day. Set to 0 for unlimited."
                    fullWidth
                    slotProps={{
                      htmlInput: { min: 0, max: 100 }
                    }}
                  />
                  <Box sx={{ display: 'flex', justifyContent: 'flex-end' }}>
                    <Button
                      variant="contained"
                      onClick={handleSaveScheduleSettings}
                      disabled={scheduleSettingsSaving}
                      startIcon={scheduleSettingsSaving ? <CircularProgress size={20} /> : null}
                    >
                      {scheduleSettingsSaving ? 'Saving...' : 'Save Settings'}
                    </Button>
                  </Box>
                </Box>
              )}
            </CardContent>
          </Card>

          {/* Session Settings Card */}
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h6" gutterBottom>
                <SecurityIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Session Settings
              </Typography>
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mb: 3
                }}>
                Control how long user sessions last and whether they renew automatically. Changes apply to newly issued tokens only — existing sessions keep their current expiry.
              </Typography>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                <TextField
                  label="Session Lifetime (days)"
                  type="number"
                  value={sessionSettings.session_lifetime_days}
                  onChange={(e) => setSessionSettings({
                    ...sessionSettings,
                    session_lifetime_days: Math.max(1, parseInt(e.target.value) || 1),
                  })}
                  helperText="How long a login session lasts before the user must re-authenticate. Default: 90 days."
                  fullWidth
                  slotProps={{
                    htmlInput: { min: 1, max: 365 }
                  }}
                />
                <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <Box>
                    <Typography variant="body1">Rolling renewal</Typography>
                    <Typography variant="caption" sx={{
                      color: "text.secondary"
                    }}>
                      When enabled, sessions with fewer than 7 days remaining are refreshed on each request, so active users are never logged out.
                    </Typography>
                  </Box>
                  <Switch
                    checked={sessionSettings.session_rolling_renewal}
                    onChange={(e) => setSessionSettings({
                      ...sessionSettings,
                      session_rolling_renewal: e.target.checked,
                    })}
                  />
                </Box>
                <Box sx={{ display: 'flex', justifyContent: 'flex-end' }}>
                  <Button
                    variant="contained"
                    onClick={handleSaveSessionSettings}
                    disabled={sessionSettingsSaving}
                    startIcon={sessionSettingsSaving ? <CircularProgress size={20} /> : null}
                  >
                    {sessionSettingsSaving ? 'Saving...' : 'Save Settings'}
                  </Button>
                </Box>
              </Box>
            </CardContent>
          </Card>

          {/* ========== SECURITY ALERTS CARD ========== */}
          <Card variant="outlined">
            <CardContent>
              <Typography variant="h6" gutterBottom>
                <NotificationsActiveIcon sx={{ verticalAlign: 'middle', mr: 1 }} />
                Security Alerts
              </Typography>
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mb: 3
                }}>
                Emails sent when the activity log shows trouble. Each alert goes out at most once per account per period.
              </Typography>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                {/* Failed sign-ins: the account's owner and every admin */}
                <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <Box>
                    <Typography variant="body1">Failed sign-in alerts</Typography>
                    <Typography variant="caption" sx={{
                      color: "text.secondary"
                    }}>
                      Emails the account's owner and every admin, with each attempt's address and approximate location. A wrong two-factor code alerts on the first one, because it means the password was right.
                    </Typography>
                  </Box>
                  <Switch
                    checked={alertSettings.signin_alert_enabled}
                    onChange={(e) => setAlertSettings({ ...alertSettings, signin_alert_enabled: e.target.checked })}
                    slotProps={{
                      input: { 'aria-label': 'Failed sign-in alerts' }
                    }}
                  />
                </Box>
                <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap' }}>
                  <TextField
                    label="Wrong passwords"
                    type="number"
                    value={alertSettings.signin_alert_threshold}
                    onChange={(e) => setAlertSettings({ ...alertSettings, signin_alert_threshold: bounded(e.target.value, 1, 50) })}
                    disabled={!alertSettings.signin_alert_enabled}
                    sx={{ flex: '1 1 200px' }}
                    slotProps={{
                      htmlInput: { min: 1, max: 50 }
                    }}
                  />
                  <TextField
                    label="Within (minutes)"
                    type="number"
                    value={alertSettings.signin_alert_window_minutes}
                    onChange={(e) => setAlertSettings({ ...alertSettings, signin_alert_window_minutes: bounded(e.target.value, 1, 1440) })}
                    disabled={!alertSettings.signin_alert_enabled}
                    sx={{ flex: '1 1 200px' }}
                    slotProps={{
                      htmlInput: { min: 1, max: 1440 }
                    }}
                  />
                </Box>

                {/* Muted by others: admins only, never the muted station */}
                <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <Box>
                    <Typography variant="body1">Muted-by-others alerts</Typography>
                    <Typography variant="caption" sx={{
                      color: "text.secondary"
                    }}>
                      Emails admins when this many different people have muted one station in chat, counting net-wide mutes by net control. The station is never told, and personal mutes are counted without saying who.
                    </Typography>
                  </Box>
                  <Switch
                    checked={alertSettings.mute_alert_enabled}
                    onChange={(e) => setAlertSettings({ ...alertSettings, mute_alert_enabled: e.target.checked })}
                    slotProps={{
                      input: { 'aria-label': 'Muted-by-others alerts' }
                    }}
                  />
                </Box>
                <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap' }}>
                  <TextField
                    label="Different people"
                    type="number"
                    value={alertSettings.mute_alert_threshold}
                    onChange={(e) => setAlertSettings({ ...alertSettings, mute_alert_threshold: bounded(e.target.value, 1, 100) })}
                    disabled={!alertSettings.mute_alert_enabled}
                    sx={{ flex: '1 1 200px' }}
                    slotProps={{
                      htmlInput: { min: 1, max: 100 }
                    }}
                  />
                  <TextField
                    label="Within (days)"
                    type="number"
                    value={alertSettings.mute_alert_window_days}
                    onChange={(e) => setAlertSettings({ ...alertSettings, mute_alert_window_days: bounded(e.target.value, 1, 365) })}
                    disabled={!alertSettings.mute_alert_enabled}
                    sx={{ flex: '1 1 200px' }}
                    slotProps={{
                      htmlInput: { min: 1, max: 365 }
                    }}
                  />
                </Box>
                <Box sx={{ display: 'flex', justifyContent: 'flex-end' }}>
                  <Button
                    variant="contained"
                    onClick={handleSaveAlertSettings}
                    disabled={alertSettingsSaving}
                    startIcon={alertSettingsSaving ? <CircularProgress size={20} /> : null}
                  >
                    {alertSettingsSaving ? 'Saving...' : 'Save Settings'}
                  </Button>
                </Box>
              </Box>
            </CardContent>
          </Card>

        </Box>
      ) : (
        <Alert severity="error">
          Failed to load security information. Make sure you have admin access.
        </Alert>
      )}
    </>
  );
};

export default AdminSecurityTab;
