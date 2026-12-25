import { createTheme } from '@mui/material';
import { describe, expect, it, vi } from 'vitest';
import { getNetActions } from '../../utils/netActions';
import { getNetToolbarItems } from './netToolbarItems';
import { arrangeNetToolbar, computeToolbarLayout, type ToolbarItem } from './netToolbarLayout';

type Inputs = Parameters<typeof getNetToolbarItems>[0];
const noop = () => {};
const closed = { open: false, onOpen: noop, onClose: noop, onToggle: noop };
const activeCheckIn = { id: 1, status: 'checked_in' };
const staffActions = getNetActions({
  actions: { edit: true, close: true, import_check_ins: true, lifecycle: true, manage_roles: true, run_drill: true },
});

const defaults: Inputs = {
  net: {
    id: 1, status: 'active', script: 'Start here', template_id: 2, propagation_logging_enabled: true,
    info_url: 'https://example.test', stream_url: 'https://example.test/audio', has_drill_plan: true,
  },
  netId: '1', actions: getNetActions(null), canManageCheckIns: false, canStartNet: false,
  isAuthenticated: true, isAssignedNCS: false, isNCS: false, hasNCS: true, otherActiveNCSExists: false,
  userActiveCheckIn: activeCheckIn, checkInsCount: 2, searchQuery: '', startingNet: false,
  highlightStartNet: false, highlightCheckIn: false, hasSites: true, canViewTraffic: false,
  canUseOffNetLog: true, hasReports: true, theme: createTheme(),
  bulkCheckIn: closed, search: closed, map: closed, coverage: closed, traffic: closed,
  offNetLog: closed, sitesBoard: closed, netInfo: closed, script: closed,
  scheduleAnnouncements: closed, announcements: closed, topicHistory: closed, importDialog: closed, closeNetDialog: closed,
  onOpenRoleDialog: noop, onOpenCheckIn: noop, onStartNetClick: noop, onOpenLobbyClick: noop,
  onClaimNCS: noop, onToggleHand: noop, onStatusChange: noop, onToggleNCSRole: noop,
  onCheckOut: noop, onOpenCanHearDialog: noop, onOpenEditCheckIn: noop, onGoLive: noop,
  onReopen: noop, onArchive: noop, onUnarchive: noop, onDelete: noop, onOpenReports: noop,
  onConfirmStepAway: noop, navigate: noop,
};

const scenarios: {
  viewer: string;
  inputs: Partial<Inputs>;
  left: string[];
  right: string[];
  net: string[][];
  you?: string[][];
}[] = [
  {
    viewer: 'NCS',
    inputs: { actions: staffActions, canManageCheckIns: true, isAssignedNCS: true, isNCS: true, canViewTraffic: true },
    left: ['bulk', 'search', 'map', 'sites', 'traffic', 'panels', 'net', 'reports'],
    right: ['can-hear', 'you', 'close-net'],
    net: [['net-info', 'stats', 'website', 'audio', 'topics', 'drill-plan', 'off-net-log'], ['edit-net', 'roles', 'import']],
    you: [['acting-ncs', 'acting-participant'], ['edit-check-in', 'step-away', 'just-listening'], ['check-out']],
  },
  {
    viewer: 'station checked in', inputs: {},
    left: ['search', 'map', 'sites', 'panels', 'net', 'reports'], right: ['raise-hand', 'can-hear', 'you'],
    net: [['net-info', 'stats', 'website', 'audio', 'topics', 'off-net-log']],
    you: [['edit-check-in', 'step-away', 'just-listening'], ['check-out']],
  },
  {
    viewer: 'station away', inputs: { userActiveCheckIn: { ...activeCheckIn, status: 'away' } },
    left: ['search', 'map', 'sites', 'panels', 'net', 'reports'], right: ['raise-hand', 'can-hear', 'you', 'step-away'],
    net: [['net-info', 'stats', 'website', 'audio', 'topics', 'off-net-log']],
    you: [['edit-check-in', 'just-listening'], ['check-out']],
  },
  {
    viewer: 'guest', inputs: { isAuthenticated: false, userActiveCheckIn: null, canUseOffNetLog: false, hasReports: false },
    left: ['search', 'map', 'sites', 'panels', 'net'], right: [],
    net: [['net-info', 'stats', 'website', 'audio', 'topics']],
  },
  {
    viewer: 'closed net manager',
    inputs: { net: { ...defaults.net, status: 'closed', reopen_until: '2099-01-01' }, actions: staffActions },
    left: ['search', 'map', 'sites', 'panels', 'net', 'reports'], right: ['reopen'],
    net: [['net-info', 'stats', 'website', 'audio', 'topics', 'drill-plan', 'off-net-log'], ['edit-net', 'roles', 'import'], ['archive', 'delete']],
  },
  {
    viewer: 'archived net', inputs: { net: { ...defaults.net, status: 'archived' }, actions: staffActions },
    left: ['search', 'map', 'sites', 'panels', 'net', 'reports'], right: [],
    net: [['net-info', 'stats', 'website', 'audio', 'topics', 'drill-plan'], ['edit-net', 'roles', 'import'], ['unarchive', 'delete']],
  },
  {
    viewer: 'scheduled net',
    inputs: {
      net: { status: 'scheduled', auto_lobby_minutes: 10 }, actions: staffActions, canStartNet: true,
      checkInsCount: 0, hasReports: false, canUseOffNetLog: false,
    },
    left: ['open-lobby', 'start-net', 'net'], right: [],
    net: [['net-info'], ['edit-net', 'roles', 'import']],
  },
];

function actionKeys(items: ToolbarItem[]) {
  return new Set(items.flatMap(item => item.menu
    ? item.menu.flat().filter(entry => !entry.switchTo).map(entry => entry.actionKey ?? entry.key)
    : [item.key]));
}

describe('net toolbar arrangements', () => {
  it.each(scenarios)('places the same permitted actions for $viewer', ({ inputs, left, right, net, you }) => {
    const context = { ...defaults, ...inputs };
    const items = getNetToolbarItems(context);
    const grouped = arrangeNetToolbar(items, 'grouped', context.userActiveCheckIn?.status, context.isNCS);
    const earlier = arrangeNetToolbar(items, 'earlier', context.userActiveCheckIn?.status, context.isNCS);

    expect(grouped.left.map(i => i.key)).toEqual(left);
    expect(grouped.right.map(i => i.key)).toEqual(right);
    expect(grouped.left.find(i => i.key === 'net')?.menu?.map(group => group.map(i => i.key)))
      .toEqual([...net, ['switch-toolbar']]);
    expect(grouped.right.find(i => i.key === 'you')?.menu?.map(group => group.map(i => i.key))).toEqual(you);
    expect(earlier.more?.label).toBe('New toolbar');
    expect(earlier.left.map(i => i.key)).toEqual(items.filter(i => i.group === 'info' && i.visible).map(i => i.key));
    expect(earlier.right.map(i => i.key)).toEqual(items.filter(i => i.group === 'management' && i.visible).map(i => i.key));
    expect(actionKeys([...grouped.left, ...grouped.right])).toEqual(actionKeys([...earlier.left, ...earlier.right]));
  });

  it('places every defined action, including ones hidden in the sample nets', () => {
    const items = getNetToolbarItems(defaults).map(item => ({ ...item, visible: true }));
    const grouped = arrangeNetToolbar(items, 'grouped', 'checked_in', false);
    expect(actionKeys([...grouped.left, ...grouped.right])).toEqual(new Set(items.map(item => item.key)));
  });

  it('shows a single panel directly and marks panels that are open', () => {
    const onePanel = getNetToolbarItems({
      ...defaults, checkInsCount: 0, coverage: { ...closed, open: true },
    });
    const grouped = arrangeNetToolbar(onePanel, 'grouped', undefined, false);
    expect(grouped.left.find(i => i.key === 'coverage')).toMatchObject({ checked: true });
    const morePanels = getNetToolbarItems({ ...defaults, script: { ...closed, open: true } });
    expect(arrangeNetToolbar(morePanels, 'grouped', 'checked_in', false).left.find(i => i.key === 'panels')?.menu?.[0])
      .toEqual(expect.arrayContaining([expect.objectContaining({ label: 'Script', checked: true })]));
  });

  it('keeps the sole NCS confirmation and puts Return beside a warning You button', () => {
    const confirm = vi.fn();
    const update = vi.fn();
    const toggle = vi.fn();
    const context = { ...defaults, isNCS: true, isAssignedNCS: true,
      onConfirmStepAway: confirm, onStatusChange: update, onToggleNCSRole: toggle };
    const checkedIn = arrangeNetToolbar(getNetToolbarItems(context), 'grouped', 'checked_in', true);
    const entries = checkedIn.right.find(i => i.key === 'you')?.menu?.flat();
    entries?.find(i => i.key === 'step-away')?.onClick?.();
    expect(confirm).toHaveBeenCalledOnce();
    expect(update).not.toHaveBeenCalled();
    expect(entries?.find(i => i.key === 'acting-ncs')).toMatchObject({ checked: true });
    entries?.find(i => i.key === 'acting-participant')?.onClick?.();
    expect(toggle).toHaveBeenCalledOnce();

    const away = arrangeNetToolbar(getNetToolbarItems({
      ...context, userActiveCheckIn: { ...activeCheckIn, status: 'away' },
    }), 'grouped', 'away', true);
    expect(away.right.slice(-2).map(i => [i.label, i.activeTone])).toEqual([['You: Away', 'warning'], ['Return', 'warning']]);
    const returnButton = away.right[away.right.length - 1];
    expect(returnButton.priority).toBe(4);
    returnButton.onClick?.();
    expect(update).toHaveBeenCalledWith(1, 'checked_in');
  });

  it('moves I hear into More before Raise hand on a phone', () => {
    const { left, right } = arrangeNetToolbar(getNetToolbarItems(defaults), 'grouped', 'checked_in', false);
    const all = [...left, ...right];
    const widths = Object.fromEntries(all.map(item => [item.key, { label: 100, icon: 30 }]));
    const modes = computeToolbarLayout(all, widths, 310, 70, false, true);
    expect(modes.get('raise-hand')).toBe('label');
    expect(modes.get('can-hear')).toBe('overflow');
  });

  it('keeps primary labels and prefers labelled actions in More on a phone', () => {
    const items = getNetToolbarItems({ ...defaults, actions: staffActions }).map(item => ({ ...item, visible: true }));
    const { left, right } = arrangeNetToolbar(items, 'grouped', 'away', true);
    const all = [...left, ...right];
    const widths = Object.fromEntries(all.map(item => [item.key, { label: 70, icon: 24 }]));
    const desktop = computeToolbarLayout(all, widths, 900, 65, false, false);
    const mobile = computeToolbarLayout(all, widths, 580, 65, false, true);
    expect([...desktop.values()]).toContain('icon');
    expect([...mobile.values()]).toContain('overflow');
    expect([...mobile.values()]).not.toContain('icon');
    expect(all.filter(item => item.priority === 4).map(item => mobile.get(item.key))).toEqual(
      Array(all.filter(item => item.priority === 4).length).fill('label'),
    );
  });
});
