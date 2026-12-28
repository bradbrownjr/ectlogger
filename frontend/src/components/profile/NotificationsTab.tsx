import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Box,
  Typography,
  Button,
  Alert,
  FormControlLabel,
  Switch,
} from '@mui/material';
import type { ProfileFormData } from './profileFormTypes';
import BlockedEmailNotice from './BlockedEmailNotice';

// ========== NOTIFICATIONS TAB ==========
// Email notification toggles, split out of Settings into their own tab as
// the list grew. formData/handleSubmit are shared with ProfileTab and
// SettingsTab (all three submit the same PUT /users/me), so they're owned
// by the parent Profile page and passed in as props. Room to grow: other
// notification channels (push, SMS, etc.) belong here as the app adds them.

interface NotificationsTabProps {
  formData: ProfileFormData;
  setFormData: (data: ProfileFormData) => void;
  handleSubmit: (e: React.FormEvent) => void;
  saving: boolean;
  error: string;
  success: boolean;
}

const NotificationsTab: React.FC<NotificationsTabProps> = ({
  formData,
  setFormData,
  handleSubmit,
  saving,
  error,
  success,
}) => {
  const navigate = useNavigate();

  return (
    <>
      {/* Shows only when our mail server refused this account's address */}
      <BlockedEmailNotice />
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {success && <Alert severity="success" sx={{ mb: 2 }}>Settings updated successfully!</Alert>}

      <Box component="form" onSubmit={handleSubmit}>
        <Typography variant="h6" gutterBottom>
          Email Notifications
        </Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 2
          }}>
          Control which email notifications you receive for nets you're subscribed to.
        </Typography>

        <Box sx={{ ml: 1 }}>
          <FormControlLabel
            control={
              <Switch
                checked={formData.email_notifications}
                onChange={(e) => setFormData({ ...formData, email_notifications: e.target.checked })}
              />
            }
            label="Enable email notifications"
          />
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              ml: 4,
              mb: 2
            }}>
            Master switch for all email notifications (except login links)
          </Typography>

          <Box sx={{ ml: 2, opacity: formData.email_notifications ? 1 : 0.5 }}>
            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_net_start}
                  onChange={(e) => setFormData({ ...formData, notify_net_start: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="Net start notifications"
            />
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                ml: 4,
                mb: 1
              }}>
              Receive an email when a subscribed net goes active
            </Typography>

            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_net_close}
                  onChange={(e) => setFormData({ ...formData, notify_net_close: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="Net close notifications (with log)"
            />
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                ml: 4,
                mb: 1
              }}>
              Receive the net log when a subscribed net closes
            </Typography>

            {/* ICS-309 format option - nested under close notifications */}
            <Box sx={{ ml: 4, opacity: formData.notify_net_close && formData.email_notifications ? 1 : 0.5 }}>
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.notify_ics309}
                    onChange={(e) => setFormData({ ...formData, notify_ics309: e.target.checked })}
                    disabled={!formData.email_notifications || !formData.notify_net_close}
                    size="small"
                  />
                }
                label="Use ICS-309 format"
              />
              <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  ml: 4,
                  mb: 1
                }}>
                Get net logs as an ICS-309 Communications Log, even from nets that don't use it
              </Typography>
            </Box>

            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_net_reminder}
                  onChange={(e) => setFormData({ ...formData, notify_net_reminder: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="Net reminder (1 hour before)"
            />
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                ml: 4,
                mb: 1
              }}>
              Receive a reminder email 1 hour before scheduled nets start
            </Typography>

            {/* ========== Traffic reminders (on by default) ==========
                Covers both emails from traffic_reminder_service.py: held-message
                reminders to the holder, and the weekly stale-traffic digest to
                a schedule's managers. */}
            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_traffic_reminder}
                  onChange={(e) => setFormData({ ...formData, notify_traffic_reminder: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="Traffic reminders"
            />
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                ml: 4,
                mb: 1
              }}>
              Reminders about formal traffic you're still holding, and the weekly list of stale traffic for schedules you manage
            </Typography>

            {/* ========== Planned team activities (on by default) ==========
                teams/planned_emails.py: the day before, and when one is
                moved, cancelled or put back. */}
            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_team_activities}
                  onChange={(e) => setFormData({ ...formData, notify_team_activities: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="Planned team activities"
            />
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                ml: 4,
                mb: 1
              }}>
              Before a meeting, drill or other activity your team planned, and if it moves or is cancelled
            </Typography>

            {/* ========== Team deployments (on by default) ==========
                teams/callout_emails.py: when one that includes them opens,
                changes or closes. */}
            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_team_deployments}
                  onChange={(e) => setFormData({ ...formData, notify_team_deployments: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="Team deployments"
            />
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                ml: 4,
                mb: 1
              }}>
              When your team asks for help and you're on the list, and when that changes or is over
            </Typography>

            {/* ========== Team announcements (on by default) ==========
                teams/announcements.py: one sent to them by a team or its section. */}
            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_team_announcements}
                  onChange={(e) => setFormData({ ...formData, notify_team_announcements: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="Team announcements"
            />
            <Typography variant="body2" sx={{ color: 'text.secondary', ml: 4, mb: 1 }}>
              When your team or its section has something to tell you
            </Typography>

            {/* ========== "What's New" digest opt-in (off by default) ==========
                Sends a single daily email at 8 AM (user's local TZ, PST fallback)
                summarizing platform updates from the previous day. */}
            <FormControlLabel
              control={
                <Switch
                  checked={formData.notify_whats_new}
                  onChange={(e) => setFormData({ ...formData, notify_whats_new: e.target.checked })}
                  disabled={!formData.email_notifications}
                />
              }
              label="What's New emails"
            />
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                ml: 4,
                mb: 1
              }}>
              Get a daily 8 AM digest of new ECTLogger features and fixes (sent only on days with updates)
            </Typography>
          </Box>
        </Box>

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
    </>
  );
};

export default NotificationsTab;
