import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import Sensitive, { PUBLIC_REVEAL_MS, SensitiveText } from './Sensitive';
import { PublicModeContext } from '../../contexts/PublicModeContext';
import { createRevealTimer } from '../../utils/revealTimer';
import { contactMatches } from '../../utils/sensitiveFields';

const render = (node: ReactNode, enabled: boolean) => renderToStaticMarkup(
  <PublicModeContext.Provider value={{ enabled, setEnabled: () => {} }}>{node}</PublicModeContext.Provider>,
);

afterEach(() => vi.useRealTimers());

describe('Sensitive', () => {
  it('leaves the value as given when Public mode is off', () => {
    expect(render(<Sensitive kind="email" value="ops@example.org" />, false)).toBe('ops@example.org');
  });

  it('keeps a link child intact when off', () => {
    expect(render(<Sensitive kind="email" value="ops@example.org"><a href="mailto:ops@example.org">mail</a></Sensitive>, false))
      .toBe('<a href="mailto:ops@example.org">mail</a>');
  });

  it.each([
    ['email', 'Email address hidden', 'ops@example.org'],
    ['phone', 'Phone number hidden', '207-555-0100'],
    ['address', 'Address hidden', '12 Main Street'],
    ['ip', 'IP address hidden', '192.0.2.10'],
  ] as const)('replaces a %s with a labelled bar that holds no value', (kind, label, value) => {
    const html = render(<Sensitive kind={kind} value={value} />, true);
    expect(html).not.toContain(value);
    expect(html).toContain(`aria-label="${label}"`);
  });

  it('keeps a link child out of the DOM while hidden', () => {
    const html = render(<Sensitive kind="email" value="ops@example.org"><a href="mailto:ops@example.org">ops@example.org</a></Sensitive>, true);
    expect(html).not.toContain('example.org');
  });

  it('renders nothing for an empty value, on or off', () => {
    for (const value of [null, undefined, '']) {
      expect(render(<Sensitive kind="email" value={value} />, true)).toBe('');
      expect(render(<Sensitive kind="email" value={value} />, false)).toBe('');
    }
  });
});

describe('SensitiveText', () => {
  const text = 'Signed in from 192.0.2.10 as ops@example.org';
  it('is unchanged when off', () => {
    expect(render(<SensitiveText text={text} />, false)).toBe(text);
  });
  it('hides each contact value and keeps the words between', () => {
    const html = render(<SensitiveText text={text} />, true);
    expect(html).not.toContain('192.0.2.10');
    expect(html).not.toContain('example.org');
    expect(html).toContain('Signed in from');
    expect(html).toContain('IP address hidden');
    expect(html).toContain('Email address hidden');
  });
});

describe('reveal timer', () => {
  it('shows for PUBLIC_REVEAL_MS, then hides again', () => {
    vi.useFakeTimers();
    const states: boolean[] = [];
    const timer = createRevealTimer((value) => states.push(value), PUBLIC_REVEAL_MS);
    expect(PUBLIC_REVEAL_MS).toBe(10_000);
    timer.reveal();
    expect(states).toEqual([true]);
    vi.advanceTimersByTime(PUBLIC_REVEAL_MS - 1);
    expect(states).toEqual([true]);
    vi.advanceTimersByTime(1);
    expect(states).toEqual([true, false]);
  });

  it('does not extend the time on a second click, and hide cancels it', () => {
    vi.useFakeTimers();
    const states: boolean[] = [];
    const timer = createRevealTimer((value) => states.push(value), PUBLIC_REVEAL_MS);
    timer.reveal();
    vi.advanceTimersByTime(5_000);
    timer.reveal();
    vi.advanceTimersByTime(5_000);
    expect(states).toEqual([true, false]);
    timer.reveal();
    timer.hide();
    vi.advanceTimersByTime(PUBLIC_REVEAL_MS);
    expect(states).toEqual([true, false, true, false]);
  });
});

describe('contactMatches', () => {
  const kinds = (text: string) => contactMatches(text).map((m) => [m.kind, m.value]);
  it('finds an email, a phone number, an IP address and a street address', () => {
    expect(kinds('write ops@example.org')).toEqual([['email', 'ops@example.org']]);
    expect(kinds('call (207) 555-0100 now')).toEqual([['phone', '(207) 555-0100']]);
    expect(kinds('from 192.0.2.10')).toEqual([['ip', '192.0.2.10']]);
    expect(kinds('at 33 Main Street today')).toEqual([['address', '33 Main Street']]);
  });
  it('does not match a town and state', () => {
    expect(contactMatches('Windham, ME')).toEqual([]);
    expect(contactMatches('Waterboro, Maine 04087')).toEqual([]);
  });
});
