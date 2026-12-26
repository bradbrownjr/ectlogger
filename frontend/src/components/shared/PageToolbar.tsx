import { useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import { Box, Button, MenuList, Paper } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import MoreHorizIcon from '@mui/icons-material/MoreHoriz';
import MoreMenu, { moreMenuRows, type MoreMenuItem } from './MoreMenu';
import { fitToolbar } from '../../utils/toolbarFit';

export interface ToolbarItem {
  label: string;
  icon: ReactNode;
  /** One of these: what it does, the page it opens, or the actions behind it. */
  onClick?: () => void;
  to?: string;
  menu?: readonly (MoreMenuItem | false | null | undefined)[];
  disabled?: boolean;
  status?: string;
  current?: boolean;
  alignRight?: boolean;
  /** Red, at the right end. For the one action that ends or closes the thing on the page. */
  danger?: boolean;
  /** When the row is too narrow, the lowest goes into More first. 1 when left out. */
  keep?: number;
}

const GAP = 4;
// The icons carry the color; the words stay the page's text color, as on the net view's command bar.
const look = (danger?: boolean) => (({
  minHeight: { xs: 44, sm: 36 },
  '@media (pointer: coarse)': { minHeight: 44 },
  px: { xs: 0.75, sm: 1.25 },
  flexShrink: 0,
  whiteSpace: 'nowrap',
  textTransform: 'none',
  // Inside the button: the bar is only as tall as its buttons and would cut the outline off
  '&.Mui-focusVisible': { outlineOffset: '-2px' },
  fontWeight: danger ? 500 : 400,
  fontSize: '0.875rem',
  color: danger ? 'error.main' : 'text.primary',
  '& .MuiButton-startIcon': { color: danger ? 'error.main' : 'primary.main', mr: 0.75 },
  '& .MuiButton-endIcon': { ml: 0.25 }
}) as const);

// ========== A PAGE'S TOOLBAR ==========
// One row of labelled buttons and drop-downs, built like the net view's command bar (DESIGN.md "Page Toolbar").
// It never wraps and never drops a label: what doesn't fit moves into More, in words, a line above each group.
export default function PageToolbar({ label, items, navigation = false }: {
  label: string; items: readonly (ToolbarItem | false | null | undefined)[]; navigation?: boolean;
}) {
  const shownItems = items.filter((item): item is ToolbarItem => Boolean(item) && (!(item as ToolbarItem).menu || (item as ToolbarItem).menu!.some(Boolean)));
  const bar = useRef<HTMLDivElement>(null);
  const clones = useRef<HTMLDivElement>(null);
  const [fits, setFits] = useState<boolean[]>([]);
  const id = useId();
  const { key: page } = useLocation();
  const [openOn, setOpenOn] = useState<string>();
  const expanded = openOn === page;
  const trigger = useRef<HTMLButtonElement>(null);
  const signature = shownItems.map((item) => `${item.label}:${item.keep ?? 1}`).join('|');

  // ---------- Measured, not guessed from the screen's width ----------
  useLayoutEffect(() => {
    const measure = () => {
      if (!bar.current || !clones.current) return;
      const widths = [...clones.current.children].map((child) => child.getBoundingClientRect().width);
      const more = widths.pop() ?? 0;
      const style = getComputedStyle(bar.current);
      const room = bar.current.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      const keeps = signature.split('|').map((part) => Number(part.slice(part.lastIndexOf(':') + 1)));
      const next = fitToolbar(widths.map((width, index) => ({ width, keep: keeps[index] })), room, more, GAP);
      setFits((was) => (was.length === next.length && was.every((value, index) => value === next[index]) ? was : next));
    };
    const watch = new ResizeObserver(measure);
    if (bar.current) watch.observe(bar.current);
    // The words change width once the page's font has loaded.
    if (clones.current) watch.observe(clones.current);
    measure();
    return () => watch.disconnect();
  }, [signature, navigation]);

  if (!shownItems.length) return null;
  const activeLook = (active?: boolean) => navigation ? {
    border: '1px solid', borderColor: active ? 'primary.main' : 'transparent',
    bgcolor: active ? 'action.selected' : undefined,
  } : {};
  const draw = (item: ToolbarItem, measuring = false) => item.menu
    ? <MoreMenu key={item.label} label={item.label} items={item.menu} disabled={item.disabled} areaMenu={navigation}
      button={{ variant: 'text', color: 'inherit', startIcon: item.icon, sx: { ...look(item.danger), ...activeLook(item.menu.some((entry) => entry && entry.current)) } }} />
    : <Button key={item.label} color="inherit" startIcon={item.icon} disabled={item.disabled} title={item.status}
      aria-current={!measuring && item.current ? 'page' : undefined} sx={{ ...look(item.danger), ...activeLook(item.current) }}
      {...(item.to ? { component: RouterLink, to: item.to } : { onClick: item.onClick })}>{item.label}</Button>;
  const more = (rest: MoreMenuItem[]) => <MoreMenu items={rest} button={{ variant: 'text', color: 'inherit', sx: look() }} />;
  const inRow = (index: number) => fits[index] ?? true;
  const left = shownItems.filter((item, index) => inRow(index) && !item.danger && !item.alignRight);
  const ending = shownItems.filter((item, index) => inRow(index) && (item.danger || item.alignRight));
  const rest = shownItems.filter((_, index) => !inRow(index)).flatMap((item): MoreMenuItem[] => item.menu
    ? item.menu.filter((entry): entry is MoreMenuItem => Boolean(entry)).map((entry, index) => ({ ...entry, divided: !navigation && index === 0 }))
    : [{ label: item.label, icon: item.icon, disabled: item.disabled, danger: item.danger, divided: item.danger,
      status: item.status, current: item.current, to: item.to, onClick: item.onClick }]);

  const closeAreas = () => { setOpenOn(undefined); trigger.current?.focus(); };
  const allAreas = (measuring = false) => <Button color="inherit" startIcon={<MoreHorizIcon />} endIcon={<ExpandMoreIcon />}
    sx={{ ...look(), ...activeLook(expanded || rest.some((item) => item.current)) }}
    {...(!measuring && { ref: trigger, id: `${id}-button`, 'aria-haspopup': 'menu', 'aria-expanded': expanded,
      'aria-controls': expanded ? id : undefined, onClick: () => setOpenOn(expanded ? undefined : page) })}>All areas</Button>;
  const row = <Paper ref={bar} variant="outlined" role={navigation ? undefined : 'group'} aria-label={navigation ? undefined : label}
    sx={{ position: 'relative', display: 'flex', alignItems: 'center', gap: `${GAP}px`, px: 0.5, py: 0.25, bgcolor: 'action.hover', overflow: 'hidden',
      ...(navigation && { borderRadius: 0, borderLeft: 0, borderRight: 0, displayPrint: 'none', px: { xs: 1, sm: 1.5 } }) }}>
    {left.map((item) => draw(item))}
    {rest.length > 0 && (navigation ? <Box sx={{ ml: 'auto' }}>{allAreas()}</Box> : more(rest))}
    {/* The navigation links share the measured gap. Action bars keep their existing closing group. */}
    {ending.length > 0 && <Box sx={{ ml: 'auto', ...(navigation && { display: 'flex', gap: `${GAP}px` }) }}>{ending.map((item) => draw(item))}</Box>}
    {/* ---------- The same buttons off screen, for their widths. More is the last. ---------- */}
    <Box ref={clones} aria-hidden sx={{ position: 'absolute', top: 0, left: 0, height: 0, overflow: 'hidden', display: 'flex', visibility: 'hidden' }}>
      {shownItems.map((item) => draw(item, true))}
      {navigation ? allAreas(true) : more([{ label: 'More' }])}
    </Box>
  </Paper>;

  return navigation ? <Box component="nav" aria-label={label} sx={{ displayPrint: 'none' }}>
    {row}
    {/* Expand beneath the bar so the first dashboard panel stays readable. */}
    {expanded && rest.length > 0 && <Paper square variant="outlined" sx={{ bgcolor: 'action.hover' }}>
      <MenuList id={id} aria-labelledby={`${id}-button`} autoFocusItem
        onKeyDown={(event) => {
          if (event.key === 'Escape') { event.preventDefault(); closeAreas(); }
        }}
        sx={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', px: 0.5 }}>
        {moreMenuRows(rest, closeAreas, true, true)}
      </MenuList>
    </Paper>}
  </Box> : row;
}
