import React, { useRef, useState } from 'react';
import { Menu, MenuItem } from '@mui/material';
import CalendarMonthIcon from '@mui/icons-material/CalendarMonth';
import CardActionButton from './CardActionButton';
import { googleCalendarUrl, netCalendar, scheduleCalendar, type CalendarEvent, type CalendarSchedule } from '../utils/calendarExport';

interface Props {
  event?: CalendarEvent;
  schedule?: CalendarSchedule;
  location?: string;
  tooltip?: string;
  label?: string;
}

// The same labelled action is used in card footers and occurrence details.
const CalendarButton: React.FC<Props> = ({ event, schedule, location = '', tooltip, label = 'Calendar' }) => {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const buttonAnchor = useRef<HTMLSpanElement>(null);
  const download = () => {
    const content = event ? netCalendar(event) : schedule ? scheduleCalendar(schedule, window.location.origin, location) : null;
    if (content) {
      const address = URL.createObjectURL(new Blob([content], { type: 'text/calendar;charset=utf-8' }));
      const link = document.createElement('a');
      link.href = address;
      // File named after the net or schedule, e.g. "wssm-weekly-net.ics"
      const name = (event?.title || schedule?.name || 'calendar').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'calendar';
      link.download = `${name}.ics`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(address), 1000);
    }
    setAnchor(null);
  };
  return <>
    <span ref={buttonAnchor}><CardActionButton icon={<CalendarMonthIcon />} label={label} tooltip={tooltip || (schedule ? 'Add every date to your calendar' : 'Add to calendar')} onClick={() => setAnchor(buttonAnchor.current)} /></span>
    <Menu anchorEl={anchor} open={Boolean(anchor)} onClose={() => setAnchor(null)}>
      {event && <MenuItem component="a" href={googleCalendarUrl(event)} target="_blank" rel="noopener noreferrer" onClick={() => setAnchor(null)}>Google Calendar</MenuItem>}
      <MenuItem onClick={download}>Download</MenuItem>
      {schedule && <MenuItem disabled>Schedule changes won't update this file</MenuItem>}
    </Menu>
  </>;
};
export default CalendarButton;
