import type { ComponentType, ReactNode } from 'react';
import DashboardOutlinedIcon from '@mui/icons-material/DashboardOutlined';
import SettingsOutlinedIcon from '@mui/icons-material/SettingsOutlined';
import WorkspacePremiumIcon from '@mui/icons-material/WorkspacePremium';
import CheckIcon from '@mui/icons-material/Check';
import PauseCircleOutlineIcon from '@mui/icons-material/PauseCircleOutlineOutlined';
import HeadphonesIcon from '@mui/icons-material/Headphones';
import GroupIcon from '@mui/icons-material/Group';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import type { NetToolbar } from '../../services/api';

type Slot = 'left' | 'right' | 'reports' | 'panels' | 'net-details' | 'net-manage'
  | 'net-lifecycle' | 'you-role' | 'you-status' | 'you-exit';

export interface ToolbarButton {
  key: string;
  // Priority 4 keeps the label and stays on the bar when it gets narrow.
  priority: 1 | 2 | 3 | 4;
  Icon: ComponentType<{ sx?: { fontSize: number; color?: string } }>;
  color: string;
  checked?: boolean;
  label: string;
  tooltip: string;
  onClick?: (anchor?: HTMLElement | null) => void;
  disabled?: boolean;
  active?: boolean;
  activeTone?: 'primary' | 'warning' | 'success';
  emphasis?: boolean;
  extraSx?: object;
  iconOverride?: ReactNode;
}

export interface ToolbarItemDef extends ToolbarButton {
  visible: boolean;
  group: 'info' | 'management';
  grouped: [Slot, number];
  groupedColor?: string;
  // Used in place of priority in the grouped bar
  groupedPriority?: ToolbarButton['priority'];
}

export interface ToolbarMenuEntry extends ToolbarButton {
  // Both role choices stand for the same toggle when comparing action sets.
  actionKey?: string;
  switchTo?: NetToolbar;
}

export interface ToolbarItem extends ToolbarButton {
  menu?: ToolbarMenuEntry[][];
  menuHeading?: string;
}

interface ToolbarArrangement {
  left: ToolbarItem[];
  right: ToolbarItem[];
  more?: ToolbarMenuEntry;
}

export function arrangeNetToolbar(
  definitions: ToolbarItemDef[],
  choice: NetToolbar,
  status: string | undefined,
  isNCS: boolean,
): ToolbarArrangement {
  const visible = definitions.filter(item => item.visible);
  const switchItem: ToolbarMenuEntry = {
    key: 'switch-toolbar', priority: 1, Icon: SwapHorizIcon, color: 'primary.main',
    label: choice === 'earlier' ? 'New toolbar' : 'Earlier toolbar',
    tooltip: choice === 'earlier' ? 'Switch to the new toolbar' : 'Switch to the earlier toolbar',
    switchTo: choice === 'earlier' ? 'grouped' : 'earlier',
  };

  if (choice === 'earlier') {
    return {
      left: visible.filter(item => item.group === 'info'),
      right: visible.filter(item => item.group === 'management'),
      more: switchItem,
    };
  }

  const inSlot = (slot: Slot) => visible
    .filter(item => item.grouped[0] === slot)
    .sort((a, b) => a.grouped[1] - b.grouped[1])
    .map(item => ({ ...item, color: item.groupedColor ?? item.color, priority: item.groupedPriority ?? item.priority }));
  const compactMenu = (button: ToolbarItem, groups: ToolbarMenuEntry[][]): ToolbarItem[] => {
    const menu = groups.filter(group => group.length > 0);
    if (menu.length === 0) return [];
    if (menu.length === 1 && menu[0].length === 1) return menu[0];
    return [{ ...button, menu }];
  };

  const panels = compactMenu(
    { key: 'panels', label: 'Panels', tooltip: 'Net panels', Icon: DashboardOutlinedIcon, color: 'primary.main', priority: 2 },
    [inSlot('panels')],
  );
  const net: ToolbarItem = {
    key: 'net', label: 'Net', tooltip: 'Net information and settings',
    Icon: SettingsOutlinedIcon, color: 'primary.main', priority: 2,
    menu: [inSlot('net-details'), inSlot('net-manage'),
      inSlot('net-lifecycle').map(item => ({ ...item, emphasis: item.key === 'delete' })),
      [switchItem]].filter(group => group.length > 0),
  };

  const away = status === 'away';
  const listening = status === 'listening';
  const youStatus = away ? 'Away' : isNCS ? 'NCS' : listening ? 'Listening' : 'Checked in';
  const youIcon = away ? PauseCircleOutlineIcon : isNCS ? WorkspacePremiumIcon : listening ? HeadphonesIcon : CheckIcon;
  const [role] = inSlot('you-role');
  const roles: ToolbarMenuEntry[] = role ? [
    {
      ...role, key: 'acting-ncs', label: 'NCS', checked: isNCS, actionKey: role.key,
      tooltip: isNCS ? 'Acting as NCS' : role.tooltip, onClick: isNCS ? undefined : role.onClick,
    },
    {
      ...role, key: 'acting-participant', label: 'Participant', Icon: GroupIcon, checked: !isNCS,
      actionKey: role.key, tooltip: isNCS ? role.tooltip : 'Acting as Participant',
      onClick: isNCS ? role.onClick : undefined,
    },
  ] : [];
  const statusActions = inSlot('you-status');
  const [returnAction] = away ? statusActions.filter(item => item.key === 'step-away') : [];
  // Return uses the Step away action's existing handler and visibility.
  const you = compactMenu({
    key: 'you', label: `You: ${youStatus}`, tooltip: `You: ${youStatus}`, Icon: youIcon,
    color: away ? 'warning.main' : 'primary.main', active: true,
    activeTone: away ? 'warning' : 'primary', priority: 3,
    menuHeading: roles.length ? 'Acting as' : undefined,
  }, [
    roles,
    statusActions.filter(item => item !== returnAction).map(item => ({
      ...item,
      label: item.key === 'edit-check-in' ? 'Edit my check-in' : item.key === 'just-listening' ? 'Just listening' : item.label,
      checked: item.key === 'just-listening' && item.active,
    })),
    inSlot('you-exit').map(item => ({ ...item, emphasis: true })),
  ]);

  const right = inSlot('right');
  return {
    left: [...inSlot('left'), ...panels, net, ...inSlot('reports')],
    right: [
      ...right.filter(item => item.key !== 'close-net'),
      ...you,
      ...(returnAction ? [{ ...returnAction, priority: 4 as const, color: 'warning.main' }] : []),
      ...right.filter(item => item.key === 'close-net'),
    ],
  };
}


export type ItemMode = 'label' | 'icon' | 'overflow';

export function computeToolbarLayout(
  items: ToolbarItem[],
  widths: Record<string, { label: number; icon: number }>,
  available: number,
  moreWidth: number,
  alwaysMore: boolean,
  preferMore: boolean,
  gap = 1,
): Map<string, ItemMode> {
  const modes = new Map<string, ItemMode>(items.map(item => [item.key, 'label']));
  const total = () => {
    let width = 0;
    let slots = 0;
    let hasMore = alwaysMore;
    for (const item of items) {
      const mode = modes.get(item.key);
      if (mode === 'overflow') {
        hasMore = true;
      } else {
        width += widths[item.key]?.[mode === 'icon' ? 'icon' : 'label'] ?? 0;
        slots += 1;
      }
    }
    if (hasMore) {
      width += moreWidth;
      slots += 1;
    }
    return width + Math.max(0, slots - 1) * gap;
  };
  const collapsible = items.filter(i => i.priority < 4).sort((a, b) => a.priority - b.priority);

  // Phones keep the remaining labels and open More sooner.
  if (!preferMore) {
    for (const item of collapsible) {
      if (total() <= available) return modes;
      modes.set(item.key, 'icon');
    }
  }
  for (const item of collapsible) {
    if (total() <= available) break;
    modes.set(item.key, 'overflow');
  }
  return modes;
}
