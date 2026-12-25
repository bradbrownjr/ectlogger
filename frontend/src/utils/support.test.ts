import { describe, expect, it } from 'vitest';
import { kofiAddress, money, monthName, recentMonths, totalYearCents, yearCents, yearSoFar } from './support';
import type { SupportCost } from '../services/api';

const COSTS: SupportCost[] = [
  { name: 'Server', amount_cents: 1200, per: 'month' },
  { name: 'Domain name', amount_cents: 1999, per: 'year' },
  { name: 'Backups', amount_cents: 1000, per: 'year' },
];

describe('support page figures', () => {
  it('shows each currency as its own', () => {
    expect(money(123450, 'USD')).toBe('$1,234.50');
    expect(money(500, 'CAD')).toBe('CA$5.00');
    expect(money(0, 'EUR')).toBe('€0.00');
  });

  it('adds monthly and yearly costs exactly, and rounds only what is shown', () => {
    expect(COSTS.map(yearCents)).toEqual([14400, 1999, 1000]);
    expect(totalYearCents(COSTS)).toBe(17399);
    expect(money(totalYearCents(COSTS) / 12, 'USD')).toBe('$14.50');
    expect(totalYearCents([])).toBe(0);
  });

  it('adds up this year only, and says nothing when none of it is entered', () => {
    const now = new Date(2027, 0, 15);
    expect(yearSoFar([{ month: '2026-12', amount_cents: 900 }], now)).toBeNull();
    expect(yearSoFar([{ month: '2027-01', amount_cents: 0 }, { month: '2026-12', amount_cents: 900 }], now)).toBe(0);
    expect(yearSoFar([{ month: '2026-12', amount_cents: 900 }, { month: '2026-11', amount_cents: 100 }], new Date(2026, 11, 25))).toBe(1000);
  });

  it('names months, and lists them back across a new year', () => {
    expect(monthName('2026-01')).toBe('January 2026');
    expect(monthName('2026-12')).toBe('December 2026');
    expect(recentMonths(new Date(2027, 1, 28), 4)).toEqual(['2027-02', '2027-01', '2026-12', '2026-11']);
  });

  it('links only to Ko-fi', () => {
    expect(kofiAddress('example_ect')).toBe('https://ko-fi.com/example_ect');
  });
});
