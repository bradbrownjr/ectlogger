import type { SupportCost, SupportCurrency, SupportMonth } from '../services/api';

// ========== THE SUPPORT PAGE ==========
// What the site costs and what came in (backend routers/support.py). Amounts are whole cents.

export const SUPPORT_PAGE = '/support';
/** The only address the app links to for giving. The server lets nothing but a page name through. */
export const kofiAddress = (name: string) => `https://ko-fi.com/${name}`;

export const CURRENCIES: Record<SupportCurrency, string> = {
  USD: 'US dollars', CAD: 'Canadian dollars', GBP: 'British pounds', EUR: 'Euros', AUD: 'Australian dollars',
};

export const money = (cents: number, currency: SupportCurrency) =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(cents / 100);

/** Twelve months of it, exact. A month is a twelfth of this, rounded only when it is shown. */
export const yearCents = (cost: Pick<SupportCost, 'amount_cents' | 'per'>) => cost.amount_cents * (cost.per === 'month' ? 12 : 1);
export const totalYearCents = (costs: readonly SupportCost[]) => costs.reduce((sum, cost) => sum + yearCents(cost), 0);

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
/** "2026-12" as "December 2026". */
export const monthName = (month: string) => `${MONTHS[Number(month.slice(5)) - 1]} ${month.slice(0, 4)}`;

/** What came in this calendar year, or null when no month of it has been entered. */
export function yearSoFar(donations: readonly SupportMonth[], now = new Date()): number | null {
  const months = donations.filter(({ month }) => month.startsWith(`${now.getFullYear()}-`));
  return months.length ? months.reduce((sum, { amount_cents }) => sum + amount_cents, 0) : null;
}

/** This month and the 35 before it, newest first, to choose from. */
export function recentMonths(now = new Date(), count = 36): string[] {
  const latest = now.getFullYear() * 12 + now.getMonth();
  return Array.from({ length: count }, (_, back) => latest - back)
    .map((n) => `${Math.floor(n / 12)}-${String((n % 12) + 1).padStart(2, '0')}`);
}
