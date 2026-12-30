import { describe, expect, it } from 'vitest';

// Keeps Public mode honest: an email, phone number, street address or IP address
// rendered straight into JSX is never hidden. Show it through <Sensitive> (or
// <SensitiveText>, <SensitiveTextField>) from components/shared/Sensitive.tsx.

// Every component and page source, read as text.
const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;

// Files that may render the raw value, each with its reason.
export const ALLOWED: Record<string, string> = {
  'components/shared/Sensitive.tsx': 'the component that does the hiding',
  'components/drill/DrillPlanPrintView.tsx': 'laid out off screen only to build the PDF, which must stay complete',
  'components/traffic/print/RadiogramPrintView.tsx': 'laid out off screen only to build the radiogram PDF, which must stay complete',
};

// A packet address is only callsigns and an area, so it is shown.
const FIELD = '(?:email|emails|phone|phone_[a-z_]+|[a-z_]+_phone|address|(?!packet_address\\b)[a-z_]+_address|street|street_[a-z_]+|ip|ip_address|distribution_list|[a-z_]+_email)';
// A JSX child that is only a member access of one of those fields, such as
// {user.email} or {site.address || ''}. Attributes (value={x.email}) and
// template pieces do not match.
const RAW_FIELD = new RegExp(String.raw`(?<![=$\w])\{\s*[\w$]+(?:\??\.[\w$]+)*\??\.${FIELD}\s*(?:(?:\|\||\?\?)\s*(?:''|""))?\s*\}`, 'g');

export function rawContactFields(source: string): string[] {
  return source.match(RAW_FIELD) ?? [];
}

describe('Public mode coverage', () => {
  it('catches a raw field in JSX', () => {
    expect(rawContactFields('<td>{user.email}</td>')).toEqual(['{user.email}']);
    expect(rawContactFields('<div>{site.address || \'\'}</div>')).toHaveLength(1);
    expect(rawContactFields('<td>{row?.ip_address}</td>')).toHaveLength(1);
    expect(rawContactFields('<p>{x.phone_cell}</p>')).toHaveLength(1);
  });

  it('ignores attributes, calls and fields shown through Sensitive', () => {
    expect(rawContactFields('<input value={user.email} />')).toEqual([]);
    expect(rawContactFields('<Sensitive kind="email" value={user.email} />')).toEqual([]);
    expect(rawContactFields('<a onClick={() => setIp(event.ip)} />')).toEqual([]);
    expect(rawContactFields('<p>{person.packet_address}</p>')).toEqual([]);
    expect(rawContactFields('<p>{person.winlink_address}</p>')).not.toEqual([]);
  });

  it('shows no email, phone, address or IP outside <Sensitive>', () => {
    const problems: string[] = [];
    for (const [path, source] of Object.entries(sources)) {
      const name = path.replace('../', '');
      if (name in ALLOWED) continue;
      const found = rawContactFields(source);
      if (found.length) problems.push(`${name} renders ${found.join(', ')} directly. Use <Sensitive> so Public mode can hide it.`);
    }
    expect(Object.keys(sources).length).toBeGreaterThan(100);
    expect(problems).toEqual([]);
  });
});
