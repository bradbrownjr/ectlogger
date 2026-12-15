import { describe, expect, it } from 'vitest';
import { docsLink } from './docsLinks';

describe('docsLink', () => {
  it('keeps production links when no other site is set', () => {
    expect(docsLink('https://ectlogger.us/docs/team-leads/', 'https://ectlogger.us')).toBe('https://ectlogger.us/docs/team-leads/');
  });
  it('moves a docs link to another site', () => {
    expect(docsLink('https://ectlogger.us/docs/PRIVACY/', 'https://ectteams.lynwood.us')).toBe('https://ectteams.lynwood.us/docs/PRIVACY/');
  });
  it('leaves other addresses alone', () => {
    expect(docsLink('https://ectlogger.usx/docs/', 'https://example.org')).toBe('https://ectlogger.usx/docs/');
    expect(docsLink('https://github.com/bradbrownjr/ectlogger', 'https://example.org')).toBe('https://github.com/bradbrownjr/ectlogger');
  });
});
