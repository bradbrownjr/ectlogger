import { useId, useLayoutEffect, useRef, useState } from 'react';
import {
  Box, Button, Divider, IconButton, ListItemIcon, ListItemText, ListSubheader,
  Menu, MenuItem, Tooltip, alpha, useMediaQuery, useTheme,
} from '@mui/material';
import { keyframes } from '@mui/system';
import CheckIcon from '@mui/icons-material/Check';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import HelpOutlineIcon from '@mui/icons-material/HelpOutlineOutlined';
import MoreHorizIcon from '@mui/icons-material/MoreHoriz';
import { useAuth } from '../../contexts/AuthContext';
import type { TopicPollAction } from './NetControlDialogs';
import { arrangeNetToolbar, computeToolbarLayout } from './netToolbarLayout';
import type { ToolbarItem, ToolbarItemDef, ToolbarMenuEntry } from './netToolbarLayout';
import { attention } from '../../utils/motion';

const shimmerYellow = keyframes`
  0% { background-color: rgba(255, 193, 7, 0.3); }
  50% { background-color: rgba(255, 193, 7, 0.7); }
  100% { background-color: rgba(255, 193, 7, 0.3); }
`;

interface NetToolbarBarProps {
  items: ToolbarItemDef[];
  status?: string;
  isNCS: boolean;
  needsTopicPollConfig: boolean;
  onOpenTopicPollConfig: (action?: TopicPollAction) => void;
  reportsOpen: boolean;
}

export default function NetToolbarBar({
  items, status, isNCS, needsTopicPollConfig, onOpenTopicPollConfig, reportsOpen,
}: NetToolbarBarProps) {
  const { netToolbar, changeNetToolbar } = useAuth();
  const earlier = netToolbar === 'earlier';
  const theme = useTheme();
  const dark = theme.palette.mode === 'dark';
  const phone = useMediaQuery(theme.breakpoints.down('sm'));
  const coarse = useMediaQuery('(any-pointer: coarse)');
  // The earlier bar keeps the sizes it has always had: 30 px on a phone, 26 px elsewhere.
  const touch = !earlier && (phone || coarse);
  const { left, right, more } = arrangeNetToolbar(items, netToolbar, status, isNCS);
  const allItems = [...left, ...right];
  const showDivider = earlier && left.length > 0 && right.length > 0;
  const id = useId();
  const [popup, setPopup] = useState<{ key: string; anchor: HTMLElement } | null>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const measurementRef = useRef<HTMLDivElement>(null);
  const restoreFocus = useRef(false);
  const [fit, setFit] = useState<{
    widths: Record<string, { label: number; icon: number }>;
    available: number;
    moreWidth: number;
    scale: number;
  }>({ widths: {}, available: Infinity, moreWidth: 0, scale: 1 });
  const signature = allItems.map(i => `${i.key}:${i.label}:${!!i.menu}:${!!i.iconOverride}:${!!i.checked}`).join('|');

  // Measure the actual bar and its clones on the same post-zoom basis. The
  // clones include More and the topic warning, both of which take row space.
  useLayoutEffect(() => {
    const bar = barRef.current;
    const samples = measurementRef.current;
    if (!bar || !samples) return;
    const measure = () => {
      const width = bar.getBoundingClientRect().width;
      const scale = bar.offsetWidth > 0 ? width / bar.offsetWidth : 1;
      const css = getComputedStyle(bar);
      const padding = parseFloat(css.paddingLeft) + parseFloat(css.paddingRight);
      const sampleWidth = (name: string) =>
        samples.querySelector<HTMLElement>(`[data-measure="${name}"]`)?.getBoundingClientRect().width ?? 0;
      const widths = Object.fromEntries(
        Array.from(samples.querySelectorAll<HTMLElement>('[data-action]'), el => [
          el.dataset.action!,
          { label: el.getBoundingClientRect().width, icon: sampleWidth(`${el.dataset.action}-icon`) },
        ]),
      );
      const divider = showDivider ? sampleWidth('divider') + scale : 0;
      setFit({ widths, available: width - padding * scale - divider, moreWidth: sampleWidth('more'), scale });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(bar);
    observer.observe(samples);
    measure();
    return () => observer.disconnect();
  }, [signature, showDivider, earlier, touch, phone, needsTopicPollConfig]);

  const modes = computeToolbarLayout(allItems, fit.widths, fit.available, fit.moreWidth, !!more, phone && !earlier, fit.scale);
  const overflow = allItems.filter(i => modes.get(i.key) === 'overflow');
  const showMore = !!more || overflow.length > 0;
  const currentMenu = allItems.find(i => i.key === popup?.key);
  const moreOpen = popup?.key === 'more' && showMore;

  // A switch removes the focused menu entry and may remove its trigger as
  // well. Move focus to the switch's new home, including when Net is in More.
  useLayoutEffect(() => {
    if (!restoreFocus.current) return;
    restoreFocus.current = false;
    const frame = requestAnimationFrame(() => {
      const net = barRef.current?.querySelector<HTMLElement>('[data-toolbar-button="net"]');
      const moreTrigger = barRef.current?.querySelector<HTMLElement>('[data-toolbar-button="more"]');
      (net ?? moreTrigger)?.focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [netToolbar]);

  const closeMenu = () => setPopup(null);
  const dismissMenu = () => {
    popup?.anchor.focus();
    closeMenu();
  };
  const activate = (item: ToolbarItem, anchor: HTMLElement) => {
    if (item.menu || item.key === 'more') {
      setPopup({ key: item.key, anchor });
    } else {
      closeMenu();
      item.onClick?.(anchor);
    }
  };

  const buttonSx = (item: ToolbarItem, iconOnly: boolean) => {
    const tone = item.activeTone ?? 'primary';
    const color = earlier && tone === 'warning' ? '#ed6c02'
      : earlier && tone === 'success' ? '#2e7d32' : theme.palette[tone].main;
    const textColor = earlier
      ? item.emphasis ? (dark ? '#f28b82' : '#c62828') : (dark ? '#e8eaed' : '#25282c')
      : item.emphasis ? 'error.main' : 'text.primary';

    return {
      display: 'inline-flex',
      gap: iconOnly ? 0 : '5px',
      flex: '0 0 auto',
      minWidth: touch ? 44 / fit.scale : 0,
      height: touch ? 44 / fit.scale : !earlier ? 34 : phone ? 30 : 26,
      padding: iconOnly ? '0 6px' : '0 7px',
      borderRadius: '3px',
      border: '1px solid',
      borderColor: item.active ? color : 'transparent',
      bgcolor: item.active ? alpha(color, tone === 'success' ? 0.14 : 0.12) : 'transparent',
      color: textColor,
      fontWeight: item.emphasis ? 500 : 400,
      fontSize: !earlier || phone ? 13 : 12,
      lineHeight: 1,
      textTransform: 'none',
      letterSpacing: '.01em',
      whiteSpace: 'nowrap',
      '&:hover': {
        bgcolor: item.active ? alpha(color, tone === 'success' ? 0.28 : 0.24)
          : earlier ? (dark ? 'rgba(255,255,255,0.08)' : '#e6e9ec') : 'action.hover',
        borderColor: item.active ? color : earlier ? (dark ? 'rgba(255,255,255,0.2)' : '#d3d7dc') : 'divider',
      },
      '&.Mui-disabled': { opacity: 0.4 },
      '&.Mui-focusVisible': { outline: '2px solid', outlineColor: 'primary.main', outlineOffset: '-2px' },
      ...item.extraSx,
    };
  };

  const moreButton: ToolbarItem = {
    key: 'more', label: 'More', tooltip: earlier ? 'More net information' : 'More net actions',
    color: earlier ? (dark ? '#b0b7c0' : '#4a4f55') : 'text.secondary',
    Icon: MoreHorizIcon, priority: 4,
  };
  const renderButton = (item: ToolbarItem, labelled: boolean, sample = false) => {
    const opensMenu = !!item.menu || item.key === 'more' || item.key === 'reports';
    const expanded = item.key === 'reports' ? reportsOpen : popup?.key === item.key;
    const button = (
      <Button
        variant="text"
        disableElevation
        disabled={item.disabled}
        tabIndex={sample ? -1 : undefined}
        onClick={sample ? undefined : event => activate(item, event.currentTarget)}
        aria-label={item.label}
        aria-pressed={!earlier && !item.menu ? item.checked : undefined}
        aria-haspopup={opensMenu ? 'menu' : undefined}
        aria-expanded={opensMenu ? expanded : undefined}
        aria-controls={expanded && item.key !== 'reports' ? `${id}-${item.key}` : undefined}
        data-toolbar-button={sample ? undefined : item.key}
        sx={buttonSx(item, !labelled)}
      >
        {item.iconOverride ? <Box component="span" sx={{ display: 'flex', color: item.color }}>{item.iconOverride}</Box>
          : <item.Icon sx={{ fontSize: 18, color: item.color }} />}
        {labelled && <Box component="span">{item.label}</Box>}
        {!earlier && item.checked && <CheckIcon sx={{ fontSize: 15, color: 'primary.main' }} />}
        {!earlier && labelled && opensMenu && item.key !== 'more' && <ExpandMoreIcon sx={{ fontSize: 15, color: 'text.secondary' }} />}
      </Button>
    );
    const showWarning = needsTopicPollConfig && (item.key === 'start-net' || item.key === 'go-live');
    const warning = showWarning && (
      <IconButton
        size="small"
        tabIndex={sample ? -1 : undefined}
        aria-label="Set the topic or poll question"
        onClick={sample ? undefined : () => onOpenTopicPollConfig(item.key === 'go-live' ? 'go-live' : 'start')}
        sx={{ p: 0.5, minWidth: touch ? 44 / fit.scale : 0, minHeight: touch ? 44 / fit.scale : 0,
          ...attention(`${shimmerYellow} 2s ease-in-out infinite`, { backgroundColor: 'rgba(255, 193, 7, 0.5)' }) }}
      >
        <HelpOutlineIcon fontSize="small" sx={{ color: 'warning.dark' }} />
      </IconButton>
    );
    return (
      <Box key={item.key} sx={{ display: 'inline-flex', alignItems: 'center', flex: '0 0 auto', gap: '1px' }}>
        {sample ? button : (
          <Tooltip title={item.tooltip} describeChild={!earlier}>
            <span>{button}</span>
          </Tooltip>
        )}
        {warning && (sample ? warning : (
          <Tooltip title="Topic or poll question needs to be set before starting" describeChild>{warning}</Tooltip>
        ))}
      </Box>
    );
  };

  const renderInline = (group: ToolbarItem[]) => group.map(item => modes.get(item.key) === 'overflow'
    ? null : renderButton(item, modes.get(item.key) !== 'icon'));

  const renderEntry = (item: ToolbarItem & ToolbarMenuEntry) => (
    <MenuItem
      key={item.key}
      title={item.tooltip}
      aria-description={item.tooltip}
      role={earlier || item.checked === undefined ? 'menuitem' : 'menuitemcheckbox'}
      aria-checked={earlier ? undefined : item.checked}
      aria-haspopup={item.menu || item.key === 'reports' ? 'menu' : undefined}
      disabled={item.disabled}
      onClick={(event) => {
        if (item.switchTo) {
          restoreFocus.current = true;
          closeMenu();
          changeNetToolbar(item.switchTo);
        } else {
          // More remains on the bar as the anchor when a menu comes from it.
          activate(item, popup?.anchor ?? event.currentTarget);
        }
      }}
      sx={{ minHeight: touch ? 44 / fit.scale : undefined, color: item.emphasis ? 'error.main' : undefined }}
    >
      <ListItemIcon>{item.iconOverride ?? <item.Icon sx={{ fontSize: 18, color: item.color }} />}</ListItemIcon>
      <ListItemText>{item.label}</ListItemText>
      {!earlier && item.checked && <CheckIcon sx={{ ml: 2, fontSize: 17, color: 'primary.main' }} />}
      {!earlier && (item.menu || item.key === 'reports') && <ChevronRightIcon sx={{ ml: 2, fontSize: 17 }} />}
    </MenuItem>
  );

  const divider = (
    <Box aria-hidden sx={{
      width: '1px', height: 20, mx: 0.5, flex: '0 0 auto',
      bgcolor: dark ? 'rgba(255,255,255,0.16)' : '#dcdfe3',
    }} />
  );
  const menuProps = {
    anchorEl: popup?.anchor,
    onClose: dismissMenu,
    anchorOrigin: { vertical: 'bottom', horizontal: 'left' } as const,
  };

  return (
    <>
      {/* The samples use the same buttons and spacing as the visible bar. */}
      <Box ref={measurementRef} aria-hidden sx={{ position: 'fixed', top: -9999, left: -9999,
        visibility: 'hidden', pointerEvents: 'none', display: 'flex', width: 'max-content' }}>
        {allItems.map(item => (
          <Box key={item.key} sx={{ display: 'flex' }}>
            <Box data-action={item.key}>{renderButton(item, true, true)}</Box>
            <Box data-measure={`${item.key}-icon`}>{renderButton(item, false, true)}</Box>
          </Box>
        ))}
        <Box data-measure="divider" sx={{ display: 'flex' }}>{divider}</Box>
        <Box data-measure="more">{renderButton(moreButton, !earlier, true)}</Box>
      </Box>

      <Box
        ref={barRef}
        role="group"
        aria-label="Net toolbar"
        sx={{
          display: 'flex', alignItems: 'center', gap: '1px', flexWrap: 'nowrap',
          overflowX: 'auto', px: 1, py: 0.5, mx: -0.5,
          bgcolor: earlier ? (dark ? 'rgba(255,255,255,0.04)' : '#f7f8f9') : 'background.paper',
          borderBlock: '1px solid',
          borderColor: earlier ? (dark ? 'rgba(255,255,255,0.12)' : '#e4e6e9') : 'divider',
        }}
      >
        {renderInline(left)}
        {showMore && renderButton(moreButton, !earlier)}
        {showDivider && divider}
        {earlier ? renderInline(right) : (
          <Box sx={{ ml: 'auto', display: 'flex', alignItems: 'center', gap: '1px' }}>
            {renderInline(right)}
          </Box>
        )}
      </Box>

      {/* Extra groups open from More using the same menus as their bar buttons. */}
      <Menu {...menuProps} open={moreOpen} slotProps={{
        list: { id: `${id}-more`, 'aria-label': 'More' }
      }}>
        {overflow.map(renderEntry)}
        {more && overflow.length > 0 && <Divider />}
        {more && renderEntry(more)}
      </Menu>
      {currentMenu?.menu && (
        <Menu
          {...menuProps}
          open={!!popup}
          transformOrigin={{ vertical: 'top', horizontal: currentMenu.key === 'you' && modes.get('you') !== 'overflow' ? 'right' : 'left' }}
          anchorOrigin={{ vertical: 'bottom', horizontal: currentMenu.key === 'you' && modes.get('you') !== 'overflow' ? 'right' : 'left' }}
          slotProps={{
            list: { id: `${id}-${currentMenu.key}`, 'aria-label': currentMenu.label }
          }}
        >
          {currentMenu.menuHeading && <ListSubheader component="li" disableSticky>{currentMenu.menuHeading}</ListSubheader>}
          {currentMenu.menu.flatMap((group, i) => [
            ...(i > 0 ? [<Divider key={`divider-${i}`} />] : []),
            ...group.map(renderEntry),
          ])}
        </Menu>
      )}
    </>
  );
}
