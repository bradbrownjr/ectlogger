import { useId, useState, type MouseEvent, type ReactNode } from 'react';
import { Box, Collapse, IconButton, Stack } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';

// ========== COMPACT LIBRARY ROW ==========
// The one row both library pages draw (a team's own materials, a shared reference). Two lines at rest:
// line 1 the title with its status chips at the end, line 2 muted facts (publisher, edition, program
// chips). The description, dates and a team's note sit in `details`, shown when the row is expanded by
// its chevron or a click on the row. Item actions sit with the details; from md up they also appear
// on hover or keyboard focus, laid over the end of line 2 so the row never changes height. On a phone
// they show only when expanded. Rows are divided by a rule (docs/DESIGN.md "Paginated and Searchable Lists").

export interface CompactRowProps {
  /** A leading icon, for a team's own materials. */
  icon?: ReactNode;
  /** Line 1: the title, already a link or button. */
  title: ReactNode;
  /** Line 1, at the end: status and visibility chips. */
  chips?: ReactNode;
  /** Line 2, muted: publisher, edition, program chips. */
  facts?: ReactNode;
  /** Shown when expanded: description, "Checked", the team's note. */
  details?: ReactNode;
  /** Buttons for someone who may change the entry. */
  actions?: ReactNode;
  /** The row's name for the chevron's label. */
  label: string;
}

export default function CompactRow({ icon, title, chips, facts, details, actions, label }: CompactRowProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const expandable = Boolean(details || actions);

  // A click on the row toggles it, but never when it lands on a link, button or chip inside it.
  const onRowClick = (event: MouseEvent<HTMLElement>) => {
    if (!expandable) return;
    if ((event.target as HTMLElement).closest('a,button,input,[role="button"]')) return;
    setOpen((current) => !current);
  };

  const actionRow = actions && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mx: -0.5 }}>{actions}</Box>;

  return (
    <Box component="li" sx={{
      listStyle: 'none', position: 'relative', minWidth: 0, overflowWrap: 'anywhere', py: 1, borderBottom: 1, borderColor: 'divider',
      '&:last-of-type': { borderBottom: 0 },
    }}>
      <Box onClick={onRowClick} sx={{ display: 'flex', gap: 1, alignItems: 'flex-start', cursor: expandable ? 'pointer' : 'default' }}>
        {icon && <Box sx={{ color: 'text.secondary', pt: 0.25, flexShrink: 0 }}>{icon}</Box>}
        <Box sx={{ minWidth: 0, flex: 1 }}>
          {/* ---------- Line 1: title, then chips ---------- */}
          <Stack
            direction="row"
            useFlexGap
            sx={{
              flexWrap: "wrap",
              columnGap: 1,
              rowGap: 0.25,
              alignItems: "center"
            }}>
            <Box sx={{ minWidth: 0 }}>{title}</Box>
            {chips}
          </Stack>
          {/* ---------- Line 2: muted facts ---------- */}
          {facts && <Stack
            direction="row"
            useFlexGap
            sx={{
              flexWrap: "wrap",
              columnGap: 0.75,
              rowGap: 0.25,
              alignItems: "center",
              color: 'text.secondary',
              typography: 'body2'
            }}>{facts}</Stack>}
        </Box>
        {expandable && <IconButton size="small" onClick={() => setOpen((current) => !current)} aria-expanded={open} aria-controls={panelId}
          aria-label={`${open ? 'Hide' : 'Show'} details for ${label}`} sx={{ flexShrink: 0, mt: -0.5, width: 44, height: 44 }}>
          <ExpandMoreIcon sx={{ transition: 'transform 0.2s', transform: open ? 'rotate(180deg)' : 'none' }} />
        </IconButton>}
      </Box>
      {/* ---------- Hover and focus actions (md and up, collapsed rows only) ---------- */}
      {actionRow && !open && <Box sx={{
        display: { xs: 'none', md: 'block' }, position: 'absolute', right: 52, bottom: 2, bgcolor: 'background.paper', opacity: 0, pointerEvents: 'none',
        'li:hover > &, li:focus-within > &': { opacity: 1, pointerEvents: 'auto' },
      }}>{actionRow}</Box>}
      {/* ---------- Expanded: details, then the actions on one row ---------- */}
      <Collapse in={open} unmountOnExit id={panelId}>
        <Stack spacing={0.75} sx={{ pt: 0.75, pl: icon ? 4 : 0 }}>
          {details}
          {actionRow}
        </Stack>
      </Collapse>
    </Box>
  );
}
