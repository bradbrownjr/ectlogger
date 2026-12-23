import React, { useRef, useState } from 'react';
import { Divider, ListSubheader, Menu, MenuItem } from '@mui/material';
import CalendarMonthIcon from '@mui/icons-material/CalendarMonth';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import CardActionButton from './CardActionButton';
import { googleCalendarUrl, netCalendar, scheduleCalendar, type CalendarEvent, type CalendarSchedule } from '../utils/calendarExport';

interface Props {
  /** One date: offered as Google Calendar or a download. */
  event?: CalendarEvent | null;
  /** Heading over the one-date choices, e.g. "This date" or "Next date". */
  eventLabel?: string;
  /** A recurring schedule: offered as one repeating event to download. */
  schedule?: CalendarSchedule;
  location?: string;
  /** Whether these dates are in the person's own calendar feed, which the menu then links to. */
  feed?: boolean;
}

// File named after the net or schedule, e.g. "wssm-weekly-net.ics"
const fileName = (title: string) =>
  `${title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'calendar'}.ics`;

const download = (content: string, title: string) => {
  const address = URL.createObjectURL(new Blob([content], { type: 'text/calendar;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = address;
  link.download = fileName(title);
  link.click();
  setTimeout(() => URL.revokeObjectURL(address), 1000);
};

// ========== CALENDAR BUTTON ==========
// One labelled card action. Its menu offers one date, every date of the
// schedule, or both, depending on what the caller passes.
const CalendarButton: React.FC<Props> = ({ event, eventLabel = 'This date', schedule, location = '', feed = true }) => {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const buttonAnchor = useRef<HTMLSpanElement>(null);
  const close = () => setAnchor(null);
  const both = !!event && !!schedule;

  if (!event && !schedule) return null;

  return <>
    <span ref={buttonAnchor}>
      <CardActionButton icon={<CalendarMonthIcon />} label="Calendar" tooltip="Add to calendar" onClick={() => setAnchor(buttonAnchor.current)} />
    </span>
    <Menu anchorEl={anchor} open={Boolean(anchor)} onClose={close}>
      {/* ---- One date ---- */}
      {event && both && <ListSubheader>{eventLabel}</ListSubheader>}
      {event && <MenuItem component="a" href={googleCalendarUrl(event)} target="_blank" rel="noopener noreferrer" onClick={close}>Google Calendar</MenuItem>}
      {event && <MenuItem onClick={() => { download(netCalendar(event), event.title); close(); }}>Download</MenuItem>}
      {/* ---- Every date (one repeating event) ---- */}
      {schedule && both && <ListSubheader>Every date</ListSubheader>}
      {schedule && <MenuItem onClick={() => {
        const content = scheduleCalendar(schedule, window.location.origin, location);
        if (content) download(content, schedule.name);
        close();
      }}>Download</MenuItem>}
      {schedule && <MenuItem disabled>Schedule changes won't update this file</MenuItem>}
      {/* Signed-in users can manage their calendar feed from Profile. The
          divider keeps it from reading as part of the Every date group. */}
      {isAuthenticated && feed && <Divider />}
      {isAuthenticated && feed && <MenuItem onClick={() => {
        close();
        navigate('/profile?tab=settings#calendar-feed');
      }}>Your calendar feed</MenuItem>}
    </Menu>
  </>;
};
export default CalendarButton;
