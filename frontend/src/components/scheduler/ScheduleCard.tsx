import React, { useState } from 'react';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import {
  Link,
  Card,
  CardContent,
  CardActions,
  Typography,
  Box,
  Chip,
  IconButton,
  Tooltip,
} from '@mui/material';
import EditIcon from '@mui/icons-material/Edit';
import DeleteIcon from '@mui/icons-material/Delete';
import NotificationsActiveIcon from '@mui/icons-material/NotificationsActive';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import PersonIcon from '@mui/icons-material/Person';
import GroupsIcon from '@mui/icons-material/Groups';
import CalendarMonthIcon from '@mui/icons-material/CalendarMonth';
import RadioIcon from '@mui/icons-material/Radio';
import LanguageIcon from '@mui/icons-material/Language';
import BarChartIcon from '@mui/icons-material/BarChart';
import StarIcon from '@mui/icons-material/Star';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import Avatar from '@mui/material/Avatar';
import ExpandableDescription from '../ExpandableDescription';
import CardActionButton from '../CardActionButton';
import { scheduleHomePath } from '../../utils/scheduleLinks';
import ImageLightbox from '../ImageLightbox';
import DemoChip from '../DemoChip';
import { isDemoScheduleType } from '../../utils/demoNet';
import ScheduleAnnouncementsLink from './ScheduleAnnouncementsLink';
import ScheduleSubscribeButton from './ScheduleSubscribeButton';
import { formatFrequencyList } from '../../utils/frequencyList';
import { nextScheduleEvent, recurrenceRule, type CalendarEvent } from '../../utils/calendarExport';
import CalendarButton from '../CalendarButton';

// ---- Types ----

interface NextNCS {
  date: string;
  user_id: number;
  user_callsign: string;
  user_name: string | null;
}

export interface Schedule {
  id: number;
  name: string;
  description: string;
  info_url?: string;
  logo_url?: string | null;
  logo_accent_colors?: string[];
  announcements?: string | null;
  owner_id: number;
  owner_callsign?: string | null;
  owner_name?: string | null;
  is_active: boolean;
  subscriber_count: number;
  frequencies: any[];
  is_subscribed: boolean;
  can_manage?: boolean;
  can_create_net?: boolean;
  // True owner/staff/rotation-member access, without the admin bypass
  // can_manage/can_create_net carry while admin mode is open -- see
  // permissions.py's check_template_staff_access().
  is_owner_or_staff?: boolean;
  // The schedule's manager or an active co-manager, no admin bypass: may
  // merge or delete it (templates_core.may_administer_schedule).
  is_owner_or_co_manager?: boolean;
  schedule_type?: string;
  schedule_config?: {
    day_of_week?: number;
    week_of_month?: number[];
    time?: string;
    timezone?: string;
  };
  nextNCS?: NextNCS | null;
}

// ---- Utilities (pure — safe to use in both ScheduleCard and Scheduler) ----

export const computeNextOccurrence = (schedule: Schedule): number => {
  const { schedule_type: type, schedule_config: config } = schedule;
  if (!type || type === 'ad_hoc' || type === 'demo' || type === 'one_time' || !config) return Infinity;

  const now = new Date();
  const [hour, minute] = (config.time || '19:00').split(':').map(Number);

  if (type === 'daily') {
    const next = new Date(now.getFullYear(), now.getMonth(), now.getDate(), hour, minute, 0, 0);
    if (next <= now) next.setDate(next.getDate() + 1);
    return next.getTime();
  }

  if (type === 'weekly') {
    const targetDay = config.day_of_week ?? 0;
    const daysUntil = (targetDay - now.getDay() + 7) % 7;
    const next = new Date(now.getFullYear(), now.getMonth(), now.getDate() + daysUntil, hour, minute, 0, 0);
    if (next <= now) next.setDate(next.getDate() + 7);
    return next.getTime();
  }

  if (type === 'monthly') {
    const targetDay = config.day_of_week ?? 0;
    const weeksOfMonth = config.week_of_month || [1];
    const limit = new Date(now);
    limit.setDate(limit.getDate() + 56);
    const check = new Date(now.getFullYear(), now.getMonth(), now.getDate(), hour, minute, 0, 0);
    if (check <= now) check.setDate(check.getDate() + 1);
    while (check <= limit) {
      if (check.getDay() === targetDay) {
        let occurrence = 0;
        for (let d = 1; d <= check.getDate(); d++) {
          if (new Date(check.getFullYear(), check.getMonth(), d).getDay() === targetDay) occurrence++;
        }
        if (weeksOfMonth.includes(occurrence)) return check.getTime();
      }
      check.setDate(check.getDate() + 1);
    }
    return Infinity;
  }

  return Infinity;
};

// A schedule with no recurrence: its nets are started on demand. The column
// defaults to ad_hoc, so a missing type is one too, and a demo schedule is
// started by hand the same way. The Schedules page groups by this (card, list
// and calendar views).
export const isAdHocSchedule = (schedule: Pick<Schedule, 'schedule_type'>): boolean =>
  !schedule.schedule_type || schedule.schedule_type === 'ad_hoc' || schedule.schedule_type === 'demo';

// Only reads the recurrence fields, so the schedule report can pass just those.
export const formatSchedule = (schedule: Pick<Schedule, 'schedule_type' | 'schedule_config'>): string => {
  // Same rule as isAdHocSchedule, written out so TypeScript knows
  // schedule_type is set below.
  if (!schedule.schedule_type || schedule.schedule_type === 'ad_hoc') {
    return 'Ad-hoc (no recurring schedule)';
  }
  if (schedule.schedule_type === 'demo') {
    return 'Demo (start by hand, deleted 24 hours after it closes)';
  }
  const config = schedule.schedule_config;
  if (!config) return schedule.schedule_type;

  const days = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const dayName = config.day_of_week !== undefined ? days[config.day_of_week] : '';
  const time = config.time || '';

  let timeStr = '';
  if (time) {
    const [hours, minutes] = time.split(':').map(Number);
    const ampm = hours >= 12 ? 'PM' : 'AM';
    const hour12 = hours % 12 || 12;
    timeStr = `${hour12}:${minutes.toString().padStart(2, '0')} ${ampm}`;
  }

  switch (schedule.schedule_type) {
    case 'daily':
      return `Daily at ${timeStr}`;
    case 'weekly':
      return `${dayName}s at ${timeStr}`;
    case 'monthly': {
      const weeks = config.week_of_month || [];
      const weekNames = weeks.map(w =>
        w === 5 ? 'Last' : `${w}${w === 1 ? 'st' : w === 2 ? 'nd' : w === 3 ? 'rd' : 'th'}`
      ).join(', ');
      return `${weekNames} ${dayName} at ${timeStr}`;
    }
    default:
      return schedule.schedule_type;
  }
};

// ---- Props ----

interface ScheduleCardProps {
  schedule: Schedule;
  favorites: Set<number>;
  onToggleFavorite: (id: number) => void;
  isAuthenticated: boolean;
  /** Whether the current user can manage (edit) this schedule (pre-computed by parent). */
  canManage: boolean;
  /** Whether the current user may delete or merge this schedule: its manager,
   *  a co-manager, or an admin (pre-computed by parent). */
  canAdminister: boolean;
  onCreateNet: () => void;
  onOpenRotationModal: () => void;
  onSubscribe: () => void;
  onUnsubscribe: () => void;
  onDelete: () => void;
  /** The calendar popover's date: offered as "This date". Undefined offers
   *  the schedule's next date instead; null offers no single date (past). */
  calendarDate?: CalendarEvent | null;
}

// ========== SCHEDULE CARD COMPONENT ==========
// Card tile for a single schedule, used in the Scheduler card view.

const ScheduleCard: React.FC<ScheduleCardProps> = ({
  schedule,
  favorites,
  onToggleFavorite,
  isAuthenticated,
  canManage,
  canAdminister,
  onCreateNet,
  onOpenRotationModal,
  onSubscribe,
  onUnsubscribe,
  onDelete,
  calendarDate,
}) => {
  const navigate = useNavigate();
  const isFavorite = favorites.has(schedule.id);
  const [logoLightboxOpen, setLogoLightboxOpen] = useState(false);

  return (
    // height: 100% stretches sibling cards to equal height in a Grid row.
    // minHeight keeps short/lone cards from looking uneven.
    <Card sx={{ display: 'flex', flexDirection: 'column', width: '100%', height: '100%', minHeight: 260 }}>
      <CardContent sx={{ flex: 1 }}>
        {/* ---- Title with inactive chip and favorite toggle ---- */}
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 0.5 }}>
          <Typography
            variant="h6"
            component="h2"
            sx={{
              display: '-webkit-box',
              WebkitLineClamp: 2,
              WebkitBoxOrient: 'vertical',
              overflow: 'hidden',
              flex: 1,
              mr: 0.5,
            }}
          >
            {/* The name opens the schedule's home page */}
            <Link component={RouterLink} to={scheduleHomePath(schedule.id)} color="inherit" underline="hover">
              {schedule.name}
            </Link>
          </Typography>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, flexShrink: 0 }}>
            {schedule.logo_url && (
              <Avatar
                variant="rounded"
                src={schedule.logo_url}
                onClick={(e) => { e.stopPropagation(); setLogoLightboxOpen(true); }}
                sx={{ width: 28, height: 28, cursor: 'pointer' }}
              />
            )}
            {!schedule.is_active && <Chip label="Inactive" color="default" size="small" />}
            <Tooltip title={isFavorite ? 'Remove from favorites' : 'Add to favorites'}>
              <IconButton
                size="small"
                onClick={() => onToggleFavorite(schedule.id)}
                sx={{ color: isFavorite ? 'warning.main' : 'action.disabled', p: 0.25 }}
              >
                {isFavorite ? <StarIcon fontSize="small" /> : <StarBorderIcon fontSize="small" />}
              </IconButton>
            </Tooltip>
          </Box>
        </Box>

        {/* ---- Demo label ---- */}
        {isDemoScheduleType(schedule.schedule_type) && (
          <Box sx={{ mb: 0.75 }}>
            <DemoChip />
          </Box>
        )}

        {/* ---- Description ---- */}
        <ExpandableDescription text={schedule.description} />

        {/* ---- Info list ---- */}
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
          {/* Schedule recurrence */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <CalendarMonthIcon fontSize="small" color="action" />
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {formatSchedule(schedule)}
            </Typography>
          </Box>

          {/* Frequencies */}
          {schedule.frequencies.length > 0 && (
            <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
              <RadioIcon fontSize="small" color="action" sx={{ mt: 0.25 }} />
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {formatFrequencyList(schedule.frequencies)}
              </Typography>
            </Box>
          )}

          {/* ---- Net Manager (owner) ----
              Always shown so it's clear who maintains the schedule. */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <PersonIcon fontSize="small" color="action" />
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              <strong>Net Manager:</strong> {schedule.owner_callsign || 'Unknown'}
              {schedule.owner_name && ` (${schedule.owner_name})`}
            </Typography>
          </Box>

          {/* ---- Next NCS ----
              Suppressed when no rotation is set, or when the next NCS is the manager. */}
          {schedule.nextNCS && schedule.nextNCS.user_callsign !== schedule.owner_callsign && (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              <PersonIcon fontSize="small" color="action" />
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                <strong>Next NCS:</strong> {schedule.nextNCS.user_callsign}
                {schedule.nextNCS.user_name && ` (${schedule.nextNCS.user_name})`}
                {' - '}
                {new Date(schedule.nextNCS.date).toLocaleDateString(undefined, {
                  weekday: 'short', month: 'short', day: 'numeric'
                })}
              </Typography>
            </Box>
          )}

          {/* Subscribers */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <NotificationsActiveIcon fontSize="small" color="action" />
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {schedule.subscriber_count} subscriber{schedule.subscriber_count !== 1 ? 's' : ''}
            </Typography>
          </Box>

          {/* ---- Announcements (only when the schedule has some) ---- */}
          <ScheduleAnnouncementsLink
            scheduleName={schedule.name}
            announcements={schedule.announcements}
            logoUrl={schedule.logo_url}
            logoAccentColors={schedule.logo_accent_colors}
          />
        </Box>
      </CardContent>

      {/* Action groups. flexWrap + space-between gives a width-responsive layout
          with no breakpoint: when both groups fit on one line (wide cards) they
          are pushed to opposite edges — management left, standard right. When
          they no longer fit side by side, each group wraps onto its own line,
          and space-between places a lone item on a line at its start, so the
          stacked groups stay left-aligned. Non-staff render only the standard
          group, which then sits alone at the left.
          disableSpacing: MUI's default CardActions applies margin-left to
          sibling children, which would offset the second group. */}
      <CardActions
        disableSpacing
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 0.5,
        }}
      >
        {/* ---- Management row (staff/admin only) ----
            Above the standard row so managers reach Create/Edit/Delete
            without hunting past the info controls everyone else sees.
            Create leads (primary action, left-aligned like it was before
            the row split), then Edit, then Delete last as the most
            destructive action. */}
        {(canManage || canAdminister || schedule.can_create_net) && (
          <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 }}>
            {schedule.can_create_net && (
              <CardActionButton
                icon={<PlayArrowIcon />}
                label="Create"
                color="primary"
                tooltip="Create net now (skip auto-schedule)"
                onClick={onCreateNet}
              />
            )}
            {canManage && (
              <CardActionButton
                icon={<EditIcon />}
                label="Edit"
                tooltip="Edit schedule"
                onClick={() => navigate(`/scheduler/${schedule.id}/edit`)}
              />
            )}
            {/* Delete is for the manager, co-managers and admins only */}
            {canAdminister && (
              <CardActionButton
                icon={<DeleteIcon />}
                label="Delete"
                color="error"
                tooltip="Delete schedule"
                onClick={onDelete}
              />
            )}
          </Box>
        )}

        {/* ---- Standard row (everyone) ---- */}
        <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 }}>
          {schedule.info_url && (
            <CardActionButton
              icon={<LanguageIcon />}
              label="Info"
              color="primary"
              tooltip="Net/Club info"
              onClick={() => window.open(schedule.info_url, '_blank')}
            />
          )}
          {/* Calendar: this or the next date, plus every date when the schedule repeats */}
          {(recurrenceRule(schedule) || calendarDate) && <CalendarButton
            event={calendarDate !== undefined ? calendarDate : nextScheduleEvent(schedule, window.location.origin, formatFrequencyList(schedule.frequencies))}
            eventLabel={calendarDate !== undefined ? 'This date' : 'Next date'}
            schedule={recurrenceRule(schedule) ? schedule : undefined}
            location={formatFrequencyList(schedule.frequencies)}
          />}
          <CardActionButton
            icon={<BarChartIcon sx={{ color: '#ff9800' }} />}
            label="Stats"
            tooltip="Schedule statistics"
            onClick={() => navigate(`/statistics/schedules/${schedule.id}`)}
          />
          <CardActionButton
            icon={<GroupsIcon sx={{ color: '#9c27b0' }} />}
            label="Staff"
            tooltip="View net staff"
            onClick={onOpenRotationModal}
          />
          {isAuthenticated && (
            <ScheduleSubscribeButton
              isSubscribed={schedule.is_subscribed}
              onSubscribe={onSubscribe}
              onUnsubscribe={onUnsubscribe}
            />
          )}
        </Box>
      </CardActions>
      {schedule.logo_url && (
        <ImageLightbox
          imageUrl={logoLightboxOpen ? schedule.logo_url : null}
          alt={`${schedule.name} logo`}
          onClose={() => setLogoLightboxOpen(false)}
        />
      )}
    </Card>
  );
};

export default ScheduleCard;
