import { parseUtc } from '../../utils/dateUtils';
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Card,
  CardContent,
  CardActions,
  Typography,
  Box,
  Chip,
  IconButton,
  Tooltip,
} from '@mui/material';
import AccessTimeIcon from '@mui/icons-material/AccessTime';
import RadioIcon from '@mui/icons-material/Radio';
import PersonIcon from '@mui/icons-material/Person';
import SearchIcon from '@mui/icons-material/Search';
import EditIcon from '@mui/icons-material/Edit';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import MeetingRoomIcon from '@mui/icons-material/MeetingRoom';
import ArchiveIcon from '@mui/icons-material/Archive';
import DownloadIcon from '@mui/icons-material/Download';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import DeleteIcon from '@mui/icons-material/Delete';
import ReportIcon from '@mui/icons-material/Report';
import LanguageIcon from '@mui/icons-material/Language';
import BarChartIcon from '@mui/icons-material/BarChart';
import GroupsIcon from '@mui/icons-material/Groups';
import StarIcon from '@mui/icons-material/Star';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import EmailIcon from '@mui/icons-material/Email';
import ParticipantsOnlyChip from '../netview/ParticipantsOnlyChip';
import TeamOnlyChip from '../netview/TeamOnlyChip';
import DemoChip from '../DemoChip';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import { demoDeleteLine, isDemoNet } from '../../utils/demoNet';
import Avatar from '@mui/material/Avatar';
import ExpandableDescription from '../ExpandableDescription';
import CardActionButton from '../CardActionButton';
import type { Schedule } from '../scheduler/ScheduleCard';
import ScheduleAnnouncementsLink from '../scheduler/ScheduleAnnouncementsLink';
import ScheduleSubscribeButton from '../scheduler/ScheduleSubscribeButton';
import ImageLightbox from '../ImageLightbox';
import { formatDateTime } from '../../utils/dateUtils';
import { NetActions } from '../../utils/netActions';
import { canOpenLobby } from '../../utils/netStart';
import { formatFrequencyList } from '../../utils/frequencyList';
import CalendarButton from '../CalendarButton';
import { canArchiveNet, isLogHeld } from '../../utils/netLog';

// ---- Types ----

export interface Net {
  id: number;
  name: string;
  description: string;
  info_url?: string;
  status: string;
  owner_id: number;
  owner_callsign?: string | null;
  owner_name?: string | null;
  // Assigned NCS for this net (most recent NetRole with role='NCS')
  ncs_callsign?: string | null;
  ncs_name?: string | null;
  logo_url?: string | null;
  template_id?: number | null;
  started_at?: string;
  closed_at?: string;
  cancelled_at?: string | null;
  cancel_reason?: string | null;
  created_at: string;
  scheduled_start_time?: string;
  auto_lobby_minutes?: number | null;
  topic_of_week_enabled?: boolean;
  topic_of_week_prompt?: string | null;
  poll_enabled?: boolean;
  poll_question?: string | null;
  participants_only?: boolean;
  team_only?: boolean;
  is_demo?: boolean;
  delete_after?: string | null;
  frequencies: any[];
  log_held_since?: string | null;
  check_in_count?: number;
  can_manage?: boolean;
  is_owner_or_ncs?: boolean;
  actions?: Partial<NetActions> | null;
  user_attended?: boolean | null;
  user_ran?: boolean | null;
}

// ---- Utility ----

export function getStatusColor(status: string): 'success' | 'warning' | 'default' | 'info' {
  switch (status) {
    case 'active': return 'success';
    case 'lobby': return 'warning';
    case 'closed': return 'default';
    case 'scheduled': return 'info';
    case 'cancelled': return 'default';
    default: return 'default';
  }
}

// ---- Props ----

interface NetCardProps {
  net: Net;
  favorites: Set<number>;
  onToggleFavorite: (templateId: number) => void;
  /** Whether the current user can manage this specific net (pre-computed by parent). */
  canManage: boolean;
  /** Per-action permissions (utils/netActions.ts); each management button is gated on its own. */
  actions: NetActions;
  preferUtc: boolean;
  onStaffClick: () => void;
  onDeleteClick: () => void;
  onStartNet: () => void;
  onOpenLobby: () => void;
  onEmailClick: () => void;
  onExportCSV: () => void;
  onArchiveNet: () => void;
  /** The net's schedule, when it has one: drives Announcements and Subscribe. */
  schedule?: Schedule;
  isAuthenticated: boolean;
  onSetSubscription: (scheduleId: number, subscribe: boolean) => void;
}

// ========== NET CARD COMPONENT ==========
// Card tile for a single net, used in the Dashboard card view.

const NetCard: React.FC<NetCardProps> = ({
  net,
  favorites,
  onToggleFavorite,
  canManage,
  actions,
  preferUtc,
  onStaffClick,
  onDeleteClick,
  onStartNet,
  onOpenLobby,
  onEmailClick,
  onExportCSV,
  onArchiveNet,
  schedule,
  isAuthenticated,
  onSetSubscription,
}) => {
  const navigate = useNavigate();
  const isFavorite = net.template_id != null && favorites.has(net.template_id);
  const [logoLightboxOpen, setLogoLightboxOpen] = useState(false);

  return (
    <Card sx={{ display: 'flex', flexDirection: 'column', width: '100%' }}>
      <CardContent sx={{ flex: 1 }}>
        {/* ---- Title with status chip and favorite toggle ---- */}
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 0.5 }}>
          <Typography
            variant="h6"
            component="h2"
            onClick={() => navigate(`/nets/${net.id}`)}
            sx={{
              cursor: 'pointer',
              '&:hover': { textDecoration: 'underline' },
              display: '-webkit-box',
              WebkitLineClamp: 2,
              WebkitBoxOrient: 'vertical',
              overflow: 'hidden',
              flex: 1,
              mr: 0.5,
            }}
          >
            {net.name}
          </Typography>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, flexShrink: 0 }}>
            {net.logo_url && (
              <Avatar
                variant="rounded"
                src={net.logo_url}
                onClick={(e) => { e.stopPropagation(); setLogoLightboxOpen(true); }}
                sx={{ width: 28, height: 28, cursor: 'pointer' }}
              />
            )}
            <Chip label={net.status} color={getStatusColor(net.status)} size="small" />
            {net.template_id != null && (
              <Tooltip title={isFavorite ? 'Remove from favorites' : 'Add to favorites'}>
                <IconButton
                  size="small"
                  onClick={() => onToggleFavorite(net.template_id!)}
                  sx={{ color: isFavorite ? 'warning.main' : 'action.disabled', p: 0.25 }}
                >
                  {isFavorite ? <StarIcon fontSize="small" /> : <StarBorderIcon fontSize="small" />}
                </IconButton>
              </Tooltip>
            )}
          </Box>
        </Box>

        {/* ---- Participants only and Team only labels ---- */}
        {/* Own line rather than beside the status chip: the title row keeps
            its chips at full width, so a second one there squeezes the
            net's name on a narrow card. */}
        {(net.participants_only || net.team_only) && (
          <Box sx={{ mb: 0.75, display: 'flex', gap: 0.75, flexWrap: 'wrap' }}>
            {net.participants_only && <ParticipantsOnlyChip />}
            {net.team_only && <TeamOnlyChip />}
          </Box>
        )}

        {/* ---- Demo label ---- */}
        {/* Own line, same reason as the participants-only label above */}
        {isDemoNet(net) && (
          <Box sx={{ mb: 0.75 }}>
            <DemoChip net={net} preferUtc={preferUtc} />
          </Box>
        )}

        {/* ---- Description ---- */}
        <ExpandableDescription text={net.description} />

        {/* ---- Info list ---- */}
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.75 }}>
          {/* Time based on status */}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <AccessTimeIcon fontSize="small" color="action" />
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {net.status === 'closed' && net.closed_at && (
                <>Closed: {formatDateTime(net.closed_at, preferUtc)}{isLogHeld(net) && ', log not sent yet'}</>
              )}
              {net.status === 'active' && net.started_at && (
                <>Started: {formatDateTime(net.started_at, preferUtc)}</>
              )}
              {net.status === 'lobby' && net.scheduled_start_time && (
                <>Starts at: {formatDateTime(net.scheduled_start_time, preferUtc)}</>
              )}
              {(net.status === 'draft' || net.status === 'scheduled') && net.scheduled_start_time && (
                <>Scheduled: {formatDateTime(net.scheduled_start_time, preferUtc)}</>
              )}
              {(net.status === 'draft' || net.status === 'scheduled') && !net.scheduled_start_time && (
                <>Created: {formatDateTime(net.created_at, preferUtc)}</>
              )}
            </Typography>
          </Box>

          {/* Demo net that has closed: when it will be deleted (viewer's local time) */}
          {demoDeleteLine(net, { preferUtc }) && (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              <DeleteOutlineIcon fontSize="small" color="action" />
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{demoDeleteLine(net, { preferUtc })}</Typography>
            </Box>
          )}

          {/* Frequencies */}
          {net.frequencies.length > 0 && (
            <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
              <RadioIcon fontSize="small" color="action" sx={{ mt: 0.25 }} />
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {formatFrequencyList(net.frequencies)}
              </Typography>
            </Box>
          )}

          {/* ---- Net Manager (owner) ----
              The owner created/scheduled the net. Shown when set. */}
          {net.owner_callsign && (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              <PersonIcon fontSize="small" color="action" />
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                <strong>Net Manager:</strong> {net.owner_callsign}
                {net.owner_name && ` (${net.owner_name})`}
              </Typography>
            </Box>
          )}

          {/* ---- Current / Next NCS ----
              For draft/scheduled: always show (duty operator is upcoming).
              For active/closed: suppress when NCS == manager to avoid redundancy. */}
          {net.ncs_callsign && (
            (net.status === 'draft' || net.status === 'scheduled')
              ? true
              : net.ncs_callsign !== net.owner_callsign
          ) && (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              <PersonIcon fontSize="small" color="action" />
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                <strong>{net.status === 'draft' || net.status === 'scheduled' ? 'Next NCS' : 'NCS'}:</strong> {net.ncs_callsign}
                {net.ncs_name && ` (${net.ncs_name})`}
              </Typography>
            </Box>
          )}

          {/* ---- Schedule announcements (only when the schedule has some) ---- */}
          {schedule && (
            <ScheduleAnnouncementsLink
              scheduleName={schedule.name}
              announcements={schedule.announcements}
              logoUrl={schedule.logo_url}
              logoAccentColors={schedule.logo_accent_colors}
            />
          )}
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
        {/* ---- Management group (staff/admin only) ----
            First in DOM order so it takes the left/top position, letting
            managers reach these without hunting past the view-only controls
            everyone else sees. Mirrors the Schedule card's group split. */}
        {(canManage || Object.values(actions).some(Boolean)) && (
          <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 }}>
            {/* Draft/Scheduled: email, edit, cancel, open lobby, start —
                ordered by severity (neutral, then destructive, then the
                primary actions last) so Start sits away from Cancel and is
                easy to hit without risking an accidental cancel. Open lobby
                only until the scheduled start (utils/netStart.ts). */}
            {(net.status === 'draft' || net.status === 'scheduled') && (
              <>
                {net.template_id && actions.email_subscribers && (
                  <CardActionButton
                    icon={<EmailIcon />}
                    label="Email"
                    tooltip="Email subscribers"
                    onClick={onEmailClick}
                  />
                )}
                {actions.edit && (
                  <CardActionButton
                    icon={<EditIcon />}
                    label="Edit"
                    tooltip="Edit net"
                    onClick={() => navigate(`/nets/${net.id}/edit`)}
                  />
                )}
                {actions.lifecycle && (
                  <CardActionButton
                    icon={<ReportIcon />}
                    label="Cancel"
                    color="error"
                    tooltip="Cancel this net"
                    onClick={onDeleteClick}
                  />
                )}
                {actions.start && canOpenLobby(net) && (
                  <CardActionButton
                    icon={<MeetingRoomIcon />}
                    label="Lobby"
                    color="warning"
                    tooltip="Open the lobby so stations can gather before the net starts"
                    onClick={onOpenLobby}
                  />
                )}
                {actions.start && (
                  <CardActionButton
                    icon={<PlayArrowIcon />}
                    label="Start"
                    color="success"
                    tooltip="Start net"
                    onClick={onStartNet}
                  />
                )}
              </>
            )}

            {/* Active/Lobby: delete */}
            {(net.status === 'active' || net.status === 'lobby') && actions.lifecycle && (
              <CardActionButton
                icon={<DeleteIcon />}
                label="Delete"
                color="error"
                tooltip="Delete net"
                onClick={onDeleteClick}
              />
            )}

            {/* Closed: archive, delete (stats, export and report are in the standard row) */}
            {net.status === 'closed' && (
              <>
                {actions.lifecycle && (
                  <>
                    {/* Held until a "Finish the log later" net's log is sent */}
                    {canArchiveNet(net) && (
                      <CardActionButton
                        icon={<ArchiveIcon />}
                        label="Archive"
                        tooltip="Archive net"
                        onClick={onArchiveNet}
                      />
                    )}
                    <CardActionButton
                      icon={<DeleteIcon />}
                      label="Delete"
                      color="error"
                      tooltip="Delete net"
                      onClick={onDeleteClick}
                    />
                  </>
                )}
              </>
            )}
          </Box>
        )}

        {/* ---- Standard row (everyone) ---- */}
        <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 }}>
          <CardActionButton
            icon={<SearchIcon />}
            label="View"
            color="primary"
            tooltip="View net"
            onClick={() => navigate(`/nets/${net.id}`)}
          />
          <CardActionButton
            icon={<GroupsIcon sx={{ color: '#9c27b0' }} />}
            label="Staff"
            tooltip="View net staff"
            onClick={onStaffClick}
          />
          {(net.status === 'active' || net.status === 'lobby' || net.status === 'closed') && (
            <CardActionButton
              icon={<BarChartIcon sx={{ color: '#ff9800' }} />}
              label="Stats"
              tooltip="Net statistics"
              onClick={() => navigate(`/statistics/nets/${net.id}`)}
            />
          )}
          {/* Closed: the log's downloads are open to everyone, like the
              toolbar's; nothing here changes the net. */}
          {net.status === 'closed' && (
            <>
              <CardActionButton
                icon={<DownloadIcon sx={{ color: '#4caf50' }} />}
                label="Export"
                tooltip="Export log"
                onClick={onExportCSV}
              />
              <CardActionButton
                icon={<PictureAsPdfIcon sx={{ color: '#4caf50' }} />}
                label="Report"
                tooltip="Net report (PDF)"
                onClick={() => navigate(`/nets/${net.id}/report`)}
              />
            </>
          )}
          {net.info_url && (
            <CardActionButton
              icon={<LanguageIcon />}
              label="Info"
              tooltip="Net/Club info"
              onClick={() => window.open(net.info_url, '_blank')}
            />
          )}
          {/* Upcoming nets only: a net already running or over has nothing to add */}
          {net.scheduled_start_time && (net.status === 'draft' || net.status === 'scheduled') && <CalendarButton event={{
            uid: `net-${net.id}@${window.location.host}`,
            title: net.name,
            start: parseUtc(net.scheduled_start_time).toISOString(),
            description: net.description || '',
            location: formatFrequencyList(net.frequencies),
            url: `${window.location.origin}/nets/${net.id}`,
          }} />}
          {/* Subscribes to the net's schedule, so the same subscription can
              be managed wherever that schedule's nets are listed. */}
          {isAuthenticated && schedule && (
            <ScheduleSubscribeButton
              isSubscribed={schedule.is_subscribed}
              onSubscribe={() => onSetSubscription(schedule.id, true)}
              onUnsubscribe={() => onSetSubscription(schedule.id, false)}
            />
          )}
        </Box>
      </CardActions>
      {net.logo_url && (
        <ImageLightbox
          imageUrl={logoLightboxOpen ? net.logo_url : null}
          alt={`${net.name} logo`}
          onClose={() => setLogoLightboxOpen(false)}
        />
      )}
    </Card>
  );
};

export default NetCard;
