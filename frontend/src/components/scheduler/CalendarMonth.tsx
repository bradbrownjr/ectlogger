import type { ReactNode } from 'react';
import { Box, Button, CircularProgress, IconButton, Paper, Tooltip, Typography } from '@mui/material';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import { addMonths, localDayKey } from '../../utils/calendarGrid';

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
type Month = { year: number; month: number };
type Days = { days: Date[]; todayKey: string; renderDay: (key: string) => ReactNode };

// ========== MONTH NAVIGATION ==========
export function CalendarMonthNavigation({ year, month, today, setMonth, atMax, maxHint, loading }: Month & {
  today: Date; setMonth: (month: Month) => void; atMax?: boolean; maxHint?: string; loading: boolean;
}) {
  const monthLabel = new Date(year, month, 1).toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: { xs: 0.5, sm: 1 }, mb: 1.5 }}>
      <Tooltip title="Previous month">
        <IconButton aria-label="previous month" onClick={() => setMonth(addMonths(year, month, -1))}>
          <ChevronLeftIcon />
        </IconButton>
      </Tooltip>
      <Typography variant="h6" component="h2" noWrap sx={{ minWidth: { sm: 180 }, textAlign: 'center' }}>
        {monthLabel}
      </Typography>
      <Tooltip title={atMax ? maxHint : 'Next month'}>
        <span>
          <IconButton aria-label="next month" disabled={atMax} onClick={() => setMonth(addMonths(year, month, 1))}>
            <ChevronRightIcon />
          </IconButton>
        </span>
      </Tooltip>
      <Button
        size="small"
        variant="outlined"
        sx={{ ml: { xs: 'auto', sm: 1 }, minHeight: { xs: 44, sm: 32 }, flexShrink: 0 }}
        disabled={year === today.getFullYear() && month === today.getMonth()}
        onClick={() => setMonth({ year: today.getFullYear(), month: today.getMonth() })}
      >
        Today
      </Button>
      {loading && <CircularProgress size={20} sx={{ ml: 1 }} />}
    </Box>
  );
}

// ========== MONTH GRID (tablet and up) ==========
export function CalendarMonthGrid({ days, month, todayKey, renderDay }: Days & { month: number }) {
  return (
    <Paper variant="outlined" sx={{ overflow: 'hidden' }}>
      <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(7, minmax(0, 1fr))' }}>
        {WEEKDAYS.map((d) => (
          <Typography
            key={d}
            variant="caption"
            sx={{
              color: "text.secondary",
              py: 0.5,
              textAlign: 'center',
              fontWeight: 600,
              borderBottom: 1,
              borderColor: 'divider'
            }}>
            {d}
          </Typography>
        ))}
        {days.map((day, i) => {
          const key = localDayKey(day);
          const inMonth = day.getMonth() === month;
          const isToday = key === todayKey;
          return (
            <Box
              key={key}
              sx={{
                minHeight: 104,
                p: 0.5,
                borderRight: (i + 1) % 7 ? 1 : 0,
                borderBottom: i < 35 ? 1 : 0,
                borderColor: 'divider',
                bgcolor: inMonth ? 'background.paper' : 'action.hover',
                display: 'flex',
                flexDirection: 'column',
                gap: 0.5,
                minWidth: 0,
              }}
            >
              {/* Day number; today gets a filled marker */}
              <Typography
                variant="caption"
                sx={{
                  alignSelf: 'flex-end',
                  px: 0.75,
                  borderRadius: 1,
                  fontWeight: isToday ? 700 : 400,
                  color: isToday ? 'primary.contrastText' : inMonth ? 'text.primary' : 'text.disabled',
                  bgcolor: isToday ? 'primary.main' : 'transparent',
                }}
              >
                {day.getDate()}
              </Typography>
              {renderDay(key)}
            </Box>
          );
        })}
      </Box>
    </Paper>
  );
}

// ========== AGENDA LIST (phones) ==========
export function CalendarAgenda({ days, todayKey, hasEntries, renderDay, empty }: Days & {
  hasEntries: (key: string) => boolean; empty: string | null;
}) {
  const withEntries = days.filter((d) => hasEntries(localDayKey(d)));
  if (!withEntries.length) {
    return !empty ? null : (
      <Typography
        sx={{
          color: "text.secondary",
          py: 4,
          textAlign: 'center'
        }}>
        {empty}
      </Typography>
    );
  }
  return (
    <Paper variant="outlined">
      {withEntries.map((d, i) => {
        const key = localDayKey(d);
        return (
          <Box key={key} sx={{ borderTop: i ? 1 : 0, borderColor: 'divider', p: 1 }}>
            <Typography
              variant="subtitle2"
              color={key === todayKey ? 'primary' : 'text.secondary'}
              sx={{ mb: 0.5 }}
            >
              {d.toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })}
              {key === todayKey && ' · Today'}
            </Typography>
            {renderDay(key)}
          </Box>
        );
      })}
    </Paper>
  );
}

