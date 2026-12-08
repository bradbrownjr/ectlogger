import { useRef, type ReactNode, type TouchEvent } from 'react';
import { Box, Paper, Tab } from '@mui/material';
import ScrollableTabs from '../components/shared/ScrollableTabs';

// ========== SHARED SCROLLABLE AND SWIPEABLE TABS ==========

export default function MockTabs({ labels, value, onChange, children }: {
  labels: readonly string[];
  value: number;
  onChange: (value: number) => void;
  children: ReactNode;
}) {
  const start = useRef<{ x: number; y: number; scrollable: boolean } | null>(null);

  const onTouchStart = (event: TouchEvent) => {
    let element = event.target as HTMLElement | null;
    let scrollable = false;
    while (element && element !== event.currentTarget) {
      if (element.scrollWidth > element.clientWidth) scrollable = true;
      element = element.parentElement;
    }
    start.current = { x: event.touches[0].clientX, y: event.touches[0].clientY, scrollable };
  };

  const onTouchEnd = (event: TouchEvent) => {
    const initial = start.current;
    start.current = null;
    if (!initial || initial.scrollable) return;
    const x = event.changedTouches[0].clientX - initial.x;
    const y = event.changedTouches[0].clientY - initial.y;
    if (Math.abs(x) < 50 || Math.abs(y) > Math.abs(x)) return;
    onChange(Math.max(0, Math.min(labels.length - 1, value + (x < 0 ? 1 : -1))));
  };

  return (
    <Paper onTouchStart={onTouchStart} onTouchEnd={onTouchEnd}>
      <ScrollableTabs
        value={value}
        onChange={(_, next: number) => onChange(next)}
        aria-label="Team page sections"
        sx={{ borderBottom: 1, borderColor: 'divider', '& .MuiTab-root': { minWidth: { xs: 80, sm: 120 }, px: { xs: 1.5, sm: 2 }, minHeight: 48 } }}
      >
        {labels.map((label, index) => (
          <Tab key={label} label={label} id={`mock-tab-${index}`} aria-controls={`mock-panel-${index}`} />
        ))}
      </ScrollableTabs>
      <Box role="tabpanel" id={`mock-panel-${value}`} aria-labelledby={`mock-tab-${value}`} sx={{ p: { xs: 2, sm: 3 } }}>
        {children}
      </Box>
    </Paper>
  );
}
