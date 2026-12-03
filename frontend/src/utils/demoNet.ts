// ========== DEMO NETS ==========
// A demo schedule makes throwaway nets for trying the app. The server deletes
// each one 24 hours after it closes (Net.delete_after), with its check-ins,
// chat and reports, and keeps it out of statistics and the calendar. This file
// holds the rules the screens share so the chip, banner and cards agree.

export const DEMO_SCHEDULE_TYPE = 'demo';

// Shown to everyone on a net when it is deleted (WebSocket 'net_deleted')
export const DEMO_NET_DELETED_NOTICE = 'This demo net was deleted.';

// A net or schedule name that looks like a test: starts with z, test, demo or dev
const THROWAWAY_NAME = /^(z|test|demo|dev)/i;

export interface DemoNetLike {
  is_demo?: boolean | null;
  delete_after?: string | null;
  status?: string | null;
}

export const isDemoNet = (net: DemoNetLike | null | undefined): boolean => !!net?.is_demo;

export const isDemoScheduleType = (scheduleType: string | null | undefined): boolean =>
  scheduleType === DEMO_SCHEDULE_TYPE;

// Demo is offered when making a schedule, and when editing one that is already
// a demo. A real schedule can't become a demo (the server refuses it, since it
// would delete its nets), so it is never offered there.
export const demoOffered = (isEdit: boolean, originalScheduleType: string | null | undefined): boolean =>
  !isEdit || isDemoScheduleType(originalScheduleType);

// Whether to offer "Use a demo net" for a name being typed
export const looksLikeThrowawayName = (name: string | null | undefined): boolean =>
  THROWAWAY_NAME.test((name || '').trim());

// The backend sends UTC datetimes without a 'Z'
const parseUtc = (value: string): Date =>
  new Date(/(Z|[+-]\d\d:?\d\d)$/.test(value) ? value : `${value}Z`);

const SIX_DAYS_MS = 6 * 24 * 60 * 60 * 1000;

interface FormatOptions {
  now?: Date;
  preferUtc?: boolean;
  // Test hook: format in this zone instead of the viewer's own
  timeZone?: string;
}

// "Thu 8:14 PM" in the viewer's local time (UTC when they prefer it). A time
// more than six days off also carries the date, so it is never ambiguous.
export const formatDeleteTime = (deleteAfter: string, options: FormatOptions = {}): string => {
  const { now = new Date(), preferUtc = false, timeZone } = options;
  const date = parseUtc(deleteAfter);
  const zone = preferUtc ? 'UTC' : timeZone;
  const far = Math.abs(date.getTime() - now.getTime()) > SIX_DAYS_MS;
  const text = date.toLocaleString('en-US', {
    ...(far ? { month: 'short', day: 'numeric' } : { weekday: 'short' }),
    hour: 'numeric',
    minute: '2-digit',
    ...(zone ? { timeZone: zone } : {}),
  }).replace(',', '');
  return preferUtc ? `${text} UTC` : text;
};

// Net is over, so delete_after is a real time rather than "24 hours after it closes"
const isOver = (net: DemoNetLike): boolean => net.status === 'closed' || net.status === 'archived';

// "Deletes Thu 8:14 PM", or null when the net has no deletion time yet.
// A time already passed reads "Deleting soon": the server removes it on its
// next sweep.
export const demoDeleteLine = (net: DemoNetLike | null | undefined, options: FormatOptions = {}): string | null => {
  if (!net || !isDemoNet(net) || !net.delete_after || !isOver(net)) return null;
  const { now = new Date() } = options;
  if (parseUtc(net.delete_after).getTime() <= now.getTime()) return 'Deleting soon';
  return `Deletes ${formatDeleteTime(net.delete_after, options)}`;
};

// What the chip's tooltip says
export const demoChipHint = (net?: DemoNetLike | null, options: FormatOptions = {}): string => {
  const line = demoDeleteLine(net, options);
  if (line) return `Demo net. ${line}.`;
  return 'Demo net. Deleted 24 hours after it closes.';
};

// The net page banner: one sentence, exact once the net has closed
export const demoBannerText = (net: DemoNetLike, options: FormatOptions = {}): string => {
  const line = demoDeleteLine(net, options);
  if (line === 'Deleting soon') {
    return 'This is a demo net. It is about to be deleted, with its check-ins, chat and reports.';
  }
  if (line) {
    return `This is a demo net. It will be deleted ${line.replace(/^Deletes /, '')}, with its check-ins, chat and reports.`;
  }
  return 'This is a demo net. It is deleted 24 hours after it closes, with its check-ins, chat and reports.';
};

// Where to go once a demo net is gone: its schedule's page, else the home page
export const deletedNetDestination = (templateId: number | null | undefined): string =>
  templateId ? `/scheduler/${templateId}` : '/dashboard';
