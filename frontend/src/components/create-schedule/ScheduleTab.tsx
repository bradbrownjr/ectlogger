import React from 'react';
import {
  TextField,
  Typography,
  Box,
  FormControl,
  Select,
  MenuItem,
  Checkbox,
  FormControlLabel,
  FormGroup,
  InputLabel,
  Autocomplete,
  Switch,
} from '@mui/material';
import { useCreateScheduleContext, User } from '../../contexts/CreateScheduleContext';
import { demoOffered } from '../../utils/demoNet';
import { personKey, personLabel, SchedulePerson, toPerson, userToPerson, uniquePeople } from '../../utils/staffPeople';
import { isRecurringScheduleType } from '../../utils/skipDates';
import SkipDatesSection from './SkipDatesSection';

// ========== TAB 1: SCHEDULE CONFIGURATION ==========
// Schedule type (one-time, ad-hoc, daily, weekly, monthly), recurrence time/day,
// and optional fifth-week operator (weekly schedules only)

const ScheduleTab: React.FC = () => {
  const {
    scheduleType, setScheduleType,
    originalScheduleType,
    scheduleConfig, setScheduleConfig,
    fifthWeekUserId, setFifthWeekUserId,
    fifthWeekCallsign, setFifthWeekCallsign,
    timezoneAbbr,
    currentUser,
    ownerId,
    users,
    staff,
    isEdit,
    scheduleId,
    autoLobbyEnabled, setAutoLobbyEnabled,
    autoLobbyMinutes, setAutoLobbyMinutes,
    autoCloseEnabled, setAutoCloseEnabled,
    autoCloseAfterMinutes, setAutoCloseAfterMinutes,
    oneTimeScheduledStartTime, setOneTimeScheduledStartTime,
    chatGracePeriodEnabled, setChatGracePeriodEnabled,
    chatGracePeriodMinutes, setChatGracePeriodMinutes,
    isActive, setIsActive,
  } = useCreateScheduleContext();

  // Editing an existing one-time schedule never recreates its net, so its
  // start-time and lobby controls only matter at initial creation.
  const showOneTimeControls = scheduleType === 'one_time' && !isEdit;

  // A one-time net only has a real time to count down from once the manager
  // enters one; until then it behaves like Ad-Hoc (no offset, staged on manual
  // Start) instead of like the recurring types (offset dropdown).
  const showOffsetFreeLobby = scheduleType === 'ad_hoc' || scheduleType === 'demo' ||
    (showOneTimeControls && !oneTimeScheduledStartTime);
  const showOffsetLobby =
    scheduleType === 'daily' || scheduleType === 'weekly' || scheduleType === 'monthly' ||
    (showOneTimeControls && !!oneTimeScheduledStartTime);

  // Whether the current user can configure the fifth-week operator:
  // admins, the schedule manager, and active co-managers.
  const canConfigureFifthWeekOperator = !!currentUser && (
    currentUser.role === 'admin' ||
    currentUser.id === ownerId ||
    staff.some(s => s.user_id === currentUser.id && s.is_active && s.is_co_manager)
  );

  // The schedule manager plus active staff (accounts and callsign-only
  // operators), plus whoever is already picked so the field never blanks.
  const owner = users.find((u: User) => u.id === ownerId);
  const fifthWeekPeople = uniquePeople([
    ...(owner ? [userToPerson(owner)] : []),
    ...staff.filter(s => s.is_active).map(s => toPerson(s)),
    ...(fifthWeekUserId ? users.filter((u: User) => u.id === fifthWeekUserId).map((u: User) => userToPerson(u)) : []),
    ...(!fifthWeekUserId && fifthWeekCallsign ? [toPerson({ user_id: null, callsign: fifthWeekCallsign })] : []),
  ]);
  const fifthWeekKey = fifthWeekUserId ? personKey(fifthWeekUserId, null) : fifthWeekCallsign ? personKey(null, fifthWeekCallsign) : null;


  return (
    <>
      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mb: 2
        }}>
        Choose how often this net runs:
      </Typography>
      <Box component="ul" sx={{ mt: 0, mb: 2, pl: 2, color: 'text.secondary', fontSize: '0.875rem' }}>
        <li><strong>Ad-Hoc</strong> — Save as a template to start nets manually whenever needed</li>
        {/* Only listed where it can be chosen */}
        {demoOffered(isEdit, originalScheduleType) && (
          <li><strong>Demo</strong> — Try the app. Each net deletes itself 24 hours after it closes</li>
        )}
        <li><strong>One-Time</strong> — Create a single net, optionally with its own start date and time</li>
        <li><strong>Daily/Weekly/Monthly</strong> — Set up a recurring schedule</li>
      </Box>

      <FormControl fullWidth margin="normal">
        <InputLabel>Schedule Type</InputLabel>
        <Select
          value={scheduleType}
          label="Schedule Type"
          onChange={(e) => {
            setScheduleType(e.target.value);
            if (e.target.value === 'ad_hoc' || e.target.value === 'demo' || e.target.value === 'one_time') {
              setScheduleConfig({ day_of_week: 1, week_of_month: [], time: '18:00' });
            }
          }}
        >
          <MenuItem value="ad_hoc">Ad-Hoc (Start Manually)</MenuItem>
          {/* Not offered on a real schedule: the server refuses the change */}
          {demoOffered(isEdit, originalScheduleType) && (
            <MenuItem value="demo">Demo (deletes itself)</MenuItem>
          )}
          <MenuItem value="one_time">One-Time Net</MenuItem>
          <MenuItem value="daily">Daily</MenuItem>
          <MenuItem value="weekly">Weekly</MenuItem>
          <MenuItem value="monthly">Monthly</MenuItem>
        </Select>
      </FormControl>

      {/* ========== Demo help ==========
          What a demo schedule does, and, when a demo schedule is being turned
          into a real one, what happens to the nets already run as demos. */}
      {scheduleType === 'demo' && (
        <Typography
          variant="caption"
          sx={{
            color: "text.secondary",
            display: "block",
            mb: 1
          }}>
          Start it by hand. Each net is deleted 24 hours after it closes, with its check-ins, chat and
          reports. Demo nets stay out of statistics and the calendar.
        </Typography>
      )}
      {scheduleType !== 'demo' && originalScheduleType === 'demo' && (
        <Typography
          variant="caption"
          sx={{
            color: "text.secondary",
            display: "block",
            mb: 1
          }}>
          Nets already run as demos are still deleted.
        </Typography>
      )}

      {/* ========== One-Time config ==========
          Optional — leaving it blank keeps today's behavior (create the net
          immediately with no scheduled time). Filling it in gives the net a
          real start time, which unlocks the offset-style lobby control below,
          the same one Daily/Weekly/Monthly use. */}
      {showOneTimeControls && (
        <TextField
          fullWidth
          type="datetime-local"
          label={`Net Start Time (${timezoneAbbr})`}
          value={oneTimeScheduledStartTime}
          onChange={(e) => setOneTimeScheduledStartTime(e.target.value)}
          margin="normal"
          helperText="Optional. Leave blank to create the net now with no scheduled start."
          slotProps={{
            inputLabel: { shrink: true }
          }}
        />
      )}

      {/* ========== Daily config ========== */}
      {scheduleType === 'daily' && (
        <TextField
          fullWidth
          type="time"
          label={`Time (${timezoneAbbr})`}
          value={scheduleConfig.time}
          onChange={(e) => setScheduleConfig({ ...scheduleConfig, time: e.target.value })}
          margin="normal"
          slotProps={{
            inputLabel: { shrink: true }
          }}
        />
      )}

      {/* ========== Weekly config ========== */}
      {scheduleType === 'weekly' && (
        <Box sx={{ mt: 2 }}>
          <Box sx={{ display: 'flex', gap: 2 }}>
            <FormControl fullWidth>
              <InputLabel>Day of Week</InputLabel>
              <Select
                value={scheduleConfig.day_of_week}
                label="Day of Week"
                onChange={(e) => setScheduleConfig({ ...scheduleConfig, day_of_week: Number(e.target.value) })}
              >
                <MenuItem value={0}>Sunday</MenuItem>
                <MenuItem value={1}>Monday</MenuItem>
                <MenuItem value={2}>Tuesday</MenuItem>
                <MenuItem value={3}>Wednesday</MenuItem>
                <MenuItem value={4}>Thursday</MenuItem>
                <MenuItem value={5}>Friday</MenuItem>
                <MenuItem value={6}>Saturday</MenuItem>
              </Select>
            </FormControl>
            <TextField
              type="time"
              label={`Time (${timezoneAbbr})`}
              value={scheduleConfig.time}
              onChange={(e) => setScheduleConfig({ ...scheduleConfig, time: e.target.value })}
              sx={{ minWidth: 150 }}
              slotProps={{
                inputLabel: { shrink: true }
              }}
            />
          </Box>
          {canConfigureFifthWeekOperator && (
            <Autocomplete
              options={fifthWeekPeople}
              getOptionLabel={(option: SchedulePerson) => personLabel(option)}
              isOptionEqualToValue={(a: SchedulePerson, b: SchedulePerson) => a.key === b.key}
              value={fifthWeekPeople.find(p => p.key === fifthWeekKey) || null}
              onChange={(_: any, value: SchedulePerson | null) => {
                setFifthWeekUserId(value?.user_id ?? null);
                setFifthWeekCallsign(value && value.user_id == null ? value.callsign : null);
              }}
              renderInput={(params: any) => (
                <TextField
                  {...params}
                  margin="normal"
                  label="Optional Fifth Week Operator"
                  helperText="Optional. Runs the net on months with a fifth week. The main rotation pauses and resumes the following week."
                />
              )}
            />
          )}
        </Box>
      )}

      {/* ========== Monthly config ========== */}
      {scheduleType === 'monthly' && (
        <Box sx={{ mt: 2 }}>
          <Typography variant="body2" sx={{ mb: 1 }}>Which weeks of the month?</Typography>
          <FormGroup sx={{ flexDirection: 'row', gap: 2, mb: 2 }}>
            {[1, 2, 3, 4, 5].map((week) => (
              <FormControlLabel
                key={week}
                control={
                  <Checkbox
                    checked={scheduleConfig.week_of_month?.includes(week) || false}
                    onChange={(e) => {
                      const weeks = scheduleConfig.week_of_month || [];
                      if (e.target.checked) {
                        setScheduleConfig({ ...scheduleConfig, week_of_month: [...weeks, week] });
                      } else {
                        setScheduleConfig({ ...scheduleConfig, week_of_month: weeks.filter(w => w !== week) });
                      }
                    }}
                  />
                }
                label={week === 5 ? 'Last' : `${week}${week === 1 ? 'st' : week === 2 ? 'nd' : week === 3 ? 'rd' : 'th'}`}
              />
            ))}
          </FormGroup>
          <Box sx={{ display: 'flex', gap: 2 }}>
            <FormControl fullWidth>
              <InputLabel>Day of Week</InputLabel>
              <Select
                value={scheduleConfig.day_of_week}
                label="Day of Week"
                onChange={(e) => setScheduleConfig({ ...scheduleConfig, day_of_week: Number(e.target.value) })}
              >
                <MenuItem value={0}>Sunday</MenuItem>
                <MenuItem value={1}>Monday</MenuItem>
                <MenuItem value={2}>Tuesday</MenuItem>
                <MenuItem value={3}>Wednesday</MenuItem>
                <MenuItem value={4}>Thursday</MenuItem>
                <MenuItem value={5}>Friday</MenuItem>
                <MenuItem value={6}>Saturday</MenuItem>
              </Select>
            </FormControl>
            <TextField
              type="time"
              label={`Time (${timezoneAbbr})`}
              value={scheduleConfig.time}
              onChange={(e) => setScheduleConfig({ ...scheduleConfig, time: e.target.value })}
              sx={{ minWidth: 150 }}
              slotProps={{
                inputLabel: { shrink: true }
              }}
            />
          </Box>
        </Box>
      )}

      {/* ========== Skip dates ==========
          Recurring schedules only, and only once saved: each change is
          saved as it is made (SkipDatesSection). */}
      {isRecurringScheduleType(scheduleType) && (
        isEdit && scheduleId ? (
          <SkipDatesSection templateId={Number(scheduleId)} />
        ) : (
          <Box sx={{ mt: 3 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>Skip dates</Typography>
            <Typography
              variant="caption"
              sx={{
                color: "text.secondary",
                display: "block"
              }}>
              Save the schedule first, then add the dates it doesn't meet, such as holidays.
            </Typography>
          </Box>
        )
      )}

      {/* ========== Auto-open lobby ==========
          Same underlying setting (auto_lobby_minutes) everywhere. Ad-Hoc and a
          One-Time net with no start time entered above have nothing to count
          down from, so the toggle is offset-free; everything else (the
          recurring types, and a One-Time net once it has a start time) gets
          the same offset dropdown. */}
      {showOffsetFreeLobby && (
        <Box sx={{ mt: 3 }}>
          <FormControlLabel
            control={<Switch checked={autoLobbyEnabled} onChange={(e) => setAutoLobbyEnabled(e.target.checked)} />}
            label="Enable lobby"
          />
          <Typography
            variant="caption"
            sx={{
              color: "text.secondary",
              display: "block",
              ml: 4.5
            }}>
            {scheduleType === 'ad_hoc'
              ? "Ad-hoc nets have no scheduled time, so there's nothing to count down from."
              : scheduleType === 'demo'
              ? "Demo nets have no scheduled time, so there's nothing to count down from."
              : "This net has no start time set above, so there's nothing to count down from."}
            {' '}When this is on, the net shows an Open lobby button next to Start net, so stations
            can check in and chat before Net Control clicks Go Live.
          </Typography>
        </Box>
      )}

      {showOffsetLobby && (
        <Box sx={{ mt: 3 }}>
          <FormControlLabel
            control={<Switch checked={autoLobbyEnabled} onChange={(e) => setAutoLobbyEnabled(e.target.checked)} />}
            label="Open the lobby automatically before the net"
          />
          <Typography
            variant="caption"
            sx={{
              color: "text.secondary",
              display: "block",
              ml: 4.5,
              mb: autoLobbyEnabled ? 1 : 0
            }}>
            Stations can check in and chat ahead of the official start without waiting for Net
            Control to open the net. Net Control can still open the lobby by hand at any time,
            and can turn this off for a single net from that net's settings.
          </Typography>
          {autoLobbyEnabled && (
            <Box sx={{ ml: 4.5 }}>
              <Select
                size="small"
                value={autoLobbyMinutes}
                onChange={(e) => setAutoLobbyMinutes(Number(e.target.value))}
              >
                <MenuItem value={15}>15 minutes before</MenuItem>
                <MenuItem value={30}>30 minutes before</MenuItem>
                <MenuItem value={60}>60 minutes before</MenuItem>
              </Select>
            </Box>
          )}
        </Box>
      )}

      {/* ========== Auto-close on inactivity ==========
          Default for nets created from this schedule; unlike auto-lobby above
          this needs no scheduled time to count from, since it's based on the
          last check-in/recheck or chat message instead of the clock. Each
          occurrence can still override it from that net's own settings. */}
      <Box sx={{ ml: 1, mt: 3 }}>
        <FormControlLabel
          control={<Switch checked={autoCloseEnabled} onChange={(e) => setAutoCloseEnabled(e.target.checked)} />}
          label="Close nets automatically after inactivity"
        />
        <Typography
          variant="caption"
          sx={{
            color: "text.secondary",
            display: "block",
            ml: 4.5,
            mb: autoCloseEnabled ? 1 : 0
          }}>
          If nobody checks in, rechecks, or chats for this long, the net closes itself and the usual closing log still goes out. Off by default — leave off for a SKYWARN/ARES activation that may go hours between check-ins.
        </Typography>
        {autoCloseEnabled && (
          <Box sx={{ ml: 4.5 }}>
            <Select
              size="small"
              value={autoCloseAfterMinutes}
              onChange={(e) => setAutoCloseAfterMinutes(Number(e.target.value))}
            >
              <MenuItem value={60}>1 hour of inactivity</MenuItem>
              <MenuItem value={120}>2 hours of inactivity</MenuItem>
              <MenuItem value={180}>3 hours of inactivity</MenuItem>
              <MenuItem value={240}>4 hours of inactivity</MenuItem>
            </Select>
          </Box>
        )}
      </Box>

      {/* ========== Keep chat open after closing ========== */}
      <Box sx={{ ml: 1, mt: 3 }}>
        <FormControlLabel
          control={
            <Switch
              checked={chatGracePeriodEnabled}
              onChange={(e) => setChatGracePeriodEnabled(e.target.checked)}
            />
          }
          label="Keep chat open after closing"
        />
        <Typography
          variant="caption"
          sx={{
            color: "text.secondary",
            display: "block",
            ml: 4.5,
            mb: chatGracePeriodEnabled ? 1 : 0
          }}>
          Chat stays open for a set time after the net closes, so participants can finish off-air conversations before it goes read-only.
        </Typography>
        {chatGracePeriodEnabled && (
          <Box sx={{ ml: 4.5 }}>
            <Select
              size="small"
              value={chatGracePeriodMinutes}
              onChange={(e) => setChatGracePeriodMinutes(Number(e.target.value))}
            >
              <MenuItem value={15}>15 minutes</MenuItem>
              <MenuItem value={30}>30 minutes</MenuItem>
              <MenuItem value={60}>60 minutes</MenuItem>
            </Select>
          </Box>
        )}
      </Box>

      {/* ========== Schedule is active ========== */}
      {isEdit && (
        <FormControlLabel
          control={
            <Checkbox
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
            />
          }
          label="Schedule is active (can be used to create nets)"
          sx={{ mt: 2, display: 'block' }}
        />
      )}
    </>
  );
};

export default ScheduleTab;
