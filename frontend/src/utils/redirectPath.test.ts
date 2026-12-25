import { describe, expect, it } from 'vitest';
import { safeRedirectPath, signInPath } from './redirectPath';

describe('safeRedirectPath', () => {
  it('keeps a path inside the app', () => {
    expect(safeRedirectPath('/subscribe/12')).toBe('/subscribe/12');
    expect(safeRedirectPath('/nets/5?check_in=1')).toBe('/nets/5?check_in=1');
  });

  it('drops anything that could leave the site', () => {
    for (const value of ['https://evil.example/', '//evil.example/', '/\\evil.example', '/\t/evil.example', '/\n/evil.example', '/nets\x7f', 'subscribe/12', '', null, undefined]) {
      expect(safeRedirectPath(value)).toBeNull();
    }
  });
});

describe('signInPath', () => {
  const landing = (path: string) => safeRedirectPath(new URL(path, 'https://x.test').searchParams.get('redirect'));

  it('comes back to the page the person was opening, query string included', () => {
    for (const page of ['/teams/1/activities/4', '/nets/5?long_stays=1&info=1', '/scheduler/3?subscribe=1']) {
      expect(landing(signInPath(page))).toBe(page);
    }
  });

  it('keeps the destination when sign-in is already showing', () => {
    const page = '/login?redirect=%2Fteams%2F1%2Factivities%2F4';
    expect(signInPath(page)).toBe(page);
  });

  it('is the plain page when there is nowhere to come back to', () => {
    for (const from of ['/', '/auth/verify?token=abc', '/unsubscribe?token=abc', '/unsubscribe/?token=abc', '/Unsubscribe?token=abc', '//evil.example/', `/${'a'.repeat(400)}`]) {
      expect(signInPath(from)).toBe('/login');
    }
  });
});
