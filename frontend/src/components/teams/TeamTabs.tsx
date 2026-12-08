import { useId, useRef, type ReactNode, type TouchEvent } from 'react';
import { Box, Paper, Tab } from '@mui/material';
import ScrollableTabs from '../shared/ScrollableTabs';

// ========== SHARED SCROLLABLE AND SWIPEABLE TABS ==========

export default function TeamTabs({ label, tabs, value, onChange, children }: {
  label: string;
  tabs: readonly { id: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
}) {
  const id = useId();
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
    const index = tabs.findIndex((tab) => tab.id === value);
    const next = tabs[index + (x < 0 ? 1 : -1)];
    if (next) onChange(next.id);
  };

  return (
    <Paper onTouchStart={onTouchStart} onTouchEnd={onTouchEnd} onTouchCancel={() => { start.current = null; }}>
      <ScrollableTabs
        value={value}
        onChange={(_, next: string) => onChange(next)}
        aria-label={label}
        sx={{ borderBottom: 1, borderColor: 'divider', '& .MuiTab-root': { minWidth: { xs: 80, sm: 120 }, px: { xs: 1.5, sm: 2 }, minHeight: 48 } }}
      >
        {tabs.map((tab) => (
          <Tab key={tab.id} value={tab.id} label={tab.label} id={`${id}-tab-${tab.id}`} aria-controls={`${id}-panel-${tab.id}`} />
        ))}
      </ScrollableTabs>
      <Box role="tabpanel" id={`${id}-panel-${value}`} aria-labelledby={`${id}-tab-${value}`} sx={{ p: { xs: 2, sm: 3 } }}>
        {children}
      </Box>
    </Paper>
  );
}
