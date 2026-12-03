import { describe, expect, it } from 'vitest';
import {
  deletedNetDestination, demoOffered, demoBannerText, demoChipHint, demoDeleteLine, formatDeleteTime,
  isDemoNet, isDemoScheduleType, looksLikeThrowawayName,
} from './demoNet';

// 2026-12-03 is a Thursday; 20:14 UTC is 3:14 PM in New York (EST)
const NOW = new Date('2026-12-03T12:00:00Z');
const closedDemo = { is_demo: true, status: 'closed', delete_after: '2026-12-03T20:14:00' };

describe('demoNet', () => {
  it('recognises demo nets and schedules', () => {
    expect(isDemoNet({ is_demo: true })).toBe(true);
    expect(isDemoNet({ is_demo: false })).toBe(false);
    expect(isDemoNet(null)).toBe(false);
    expect(isDemoScheduleType('demo')).toBe(true);
    expect(isDemoScheduleType('ad_hoc')).toBe(false);
  });

  it('offers Demo when creating, or editing a demo, never on a real schedule', () => {
    expect(demoOffered(false, null)).toBe(true);
    expect(demoOffered(true, 'demo')).toBe(true);
    expect(demoOffered(true, 'weekly')).toBe(false);
    expect(demoOffered(true, 'ad_hoc')).toBe(false);
  });

  it('flags names that look like a test', () => {
    for (const name of ['zTest', 'Z net', 'test net', 'Demo', 'dev run']) {
      expect(looksLikeThrowawayName(name)).toBe(true);
    }
    for (const name of ['', 'ME Dirigo Net', 'SKYWARN', 'My test net']) {
      expect(looksLikeThrowawayName(name)).toBe(false);
    }
    expect(looksLikeThrowawayName('  zTest')).toBe(true);
    expect(looksLikeThrowawayName(null)).toBe(false);
  });

  it('formats the deletion time in the viewer zone, or UTC', () => {
    const opts = { now: NOW, timeZone: 'America/New_York' };
    expect(formatDeleteTime('2026-12-03T20:14:00', opts)).toBe('Thu 3:14 PM');
    expect(formatDeleteTime('2026-12-03T20:14:00Z', opts)).toBe('Thu 3:14 PM');
    expect(formatDeleteTime('2026-12-03T20:14:00', { now: NOW, preferUtc: true })).toBe('Thu 8:14 PM UTC');
  });

  it('adds the date to a time more than six days away', () => {
    expect(formatDeleteTime('2026-12-20T20:14:00', { now: NOW, preferUtc: true })).toBe('Dec 20 8:14 PM UTC');
  });

  it('gives a delete line only for an ended net with a time', () => {
    const opts = { now: NOW, preferUtc: true };
    expect(demoDeleteLine(closedDemo, opts)).toBe('Deletes Thu 8:14 PM UTC');
    expect(demoDeleteLine({ ...closedDemo, status: 'archived' }, opts)).toBe('Deletes Thu 8:14 PM UTC');
    expect(demoDeleteLine({ ...closedDemo, status: 'active' }, opts)).toBeNull();
    expect(demoDeleteLine({ ...closedDemo, delete_after: null }, opts)).toBeNull();
    expect(demoDeleteLine({ ...closedDemo, is_demo: false }, opts)).toBeNull();
    expect(demoDeleteLine(null, opts)).toBeNull();
  });

  it('says Deleting soon once the time has passed', () => {
    const later = new Date('2026-12-03T21:00:00Z');
    expect(demoDeleteLine(closedDemo, { now: later })).toBe('Deleting soon');
    expect(demoBannerText(closedDemo, { now: later })).toContain('about to be deleted');
  });

  it('words the banner and chip hint for an open and a closed net', () => {
    const opts = { now: NOW, preferUtc: true };
    expect(demoBannerText({ is_demo: true, status: 'active' }, opts)).toBe(
      'This is a demo net. It is deleted 24 hours after it closes, with its check-ins, chat and reports.',
    );
    expect(demoBannerText(closedDemo, opts)).toBe(
      'This is a demo net. It will be deleted Thu 8:14 PM UTC, with its check-ins, chat and reports.',
    );
    expect(demoChipHint({ is_demo: true, status: 'active' }, opts)).toBe('Demo net. Deleted 24 hours after it closes.');
    expect(demoChipHint(closedDemo, opts)).toBe('Demo net. Deletes Thu 8:14 PM UTC.');
  });

  it('leaves a deleted net for its schedule page, else the home page', () => {
    expect(deletedNetDestination(42)).toBe('/scheduler/42');
    expect(deletedNetDestination(null)).toBe('/dashboard');
    expect(deletedNetDestination(undefined)).toBe('/dashboard');
  });
});
