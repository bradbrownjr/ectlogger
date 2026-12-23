import { describe, expect, it } from 'vitest';
import { majorToAnnounce } from './changelogRelease';

const entries = [
  { version: '2027.01.02', date: '2027-01-02' },
  { version: '2026.12.31b', date: '2026-12-31', major: 'ECTLogger Version 2' },
  { version: '2026.12.23b', date: '2026-12-23' },
];
const soon = new Date('2027-01-03T12:00:00Z');

describe('majorToAnnounce', () => {
  it('announces a major release the reader has not opened, with later releases on top of it', () => {
    expect(majorToAnnounce(entries, '2026.12.23b', soon)).toBe('ECTLogger Version 2');
    expect(majorToAnnounce(entries, '2026.12.31', soon)).toBe('ECTLogger Version 2');
    expect(majorToAnnounce(entries, null, soon)).toBe('ECTLogger Version 2');
  });
  it('stops once it has been read', () => {
    expect(majorToAnnounce(entries, '2026.12.31b', soon)).toBeNull();
    expect(majorToAnnounce(entries, '2027.01.02', soon)).toBeNull();
  });
  it('leaves ordinary releases and old ones alone', () => {
    expect(majorToAnnounce([entries[0], entries[2]], null, soon)).toBeNull();
    expect(majorToAnnounce(entries, null, new Date('2027-03-15T12:00:00Z'))).toBeNull();
  });
});
