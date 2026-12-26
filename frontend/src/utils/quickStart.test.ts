import { describe, expect, it } from 'vitest';
import type { TeamAgency, TeamLocation } from '../services/api';
import type { RadioPlanEntry, RadioPlanVersion } from '../services/teamRadioPlans';
import { plain, quickStartBody, quickStartPage } from './quickStart';

const contact = (name: string, extra: object = {}) => ({ id: 1, name, title: null, contact_role: null, may_activate: false,
  phone: '207-555-0101', phone_alt: null, email: 'eoc@example.org', notes: 'Private note', sort_order: 0, version: 1, ...extra });
const agency = (name: string, extra: object = {}) => ({ id: 1, name, kind: 'ema', agreement: 'MOU 7', agreement_review_on: null, notes: 'Staff only',
  activation_by: null, mission_scope: null, reporting_chain: null, acceptors: null, archived: false, contacts: [], ...extra }) as unknown as TeamAgency;
const entry = (role: string, extra: object = {}) => ({ id: 1, role, kind: 'radio', channel: null, detail: null, switch_when: null, depends_on: [], ...extra }) as unknown as RadioPlanEntry;
const plan = (extra: object = {}) => ({ id: 4, number: 2, name: 'Storm', timezone: 'America/New_York', purpose: null, start_when: null,
  windows: [], if_unheard: null, switch_authority: null, entries: [], ...extra }) as unknown as RadioPlanVersion;
const place = (name: string) => ({ id: 1, name, location_type: 'shelter' }) as unknown as TeamLocation;
const channel = { frequency: '146.940', mode: 'FM', network: null, talkgroup: null, description: 'Club repeater', offset: null, tx_tone: null, rx_tone: null, bandwidth: null };

describe('plain', () => {
  it('keeps typed text on one line and out of the table and the formatting', () => {
    expect(plain(' Shelter | A\n*main* ')).toBe('Shelter \\| A \\*main\\*');
    expect(plain(null)).toBe('');
  });
});

describe('quickStartBody', () => {
  it('has a heading for each thing the ARES Plan asks for, with nothing on record', () => {
    const body = quickStartBody({ agencies: [], plan: null, stations: [] });
    expect(body.match(/^## .+$/gm)).toEqual(['## When to use this plan', '## Agencies we serve', '## Frequencies and how each is used',
      '## Liaisons', '## Stations, in the order to staff them']);
    expect(body).not.toMatch(/undefined|null|NaN/);
  });
  it('fills in each agency, and leaves out contact details and staff notes', () => {
    const body = quickStartBody({ plan: null, stations: [place('High School')], agencies: [agency('Example County EMA', {
      mission_scope: 'Staff the EOC radio room', activation_by: 'The duty officer', reporting_chain: 'EOC manager',
      acceptors: [{ membership_id: 3, name: 'Morgan Lee', callsign: 'N1ABC' }, { membership_id: 4, name: null, callsign: 'N1XYZ' }],
      contacts: [contact('Pat Doe', { title: 'Director', may_activate: true }), contact('Sam Roe')] })] });
    expect(body).toContain('- **Who may activate us:** Pat Doe (Director). The duty officer');
    expect(body).toContain('- **Who may accept for the team:** Morgan Lee (N1ABC), N1XYZ');
    expect(body).toContain('| Example County EMA | \\_');
    expect(body).toContain('High School (Shelter)');
    expect(body).not.toMatch(/555|example\.org|Private note|Staff only|MOU 7|Sam Roe/);
  });
  it('lists the radio plan in its order, and never a phone number', () => {
    const body = quickStartBody({ agencies: [], stations: [], plan: plan({
      start_when: 'Phones are out at 18:00', switch_authority: 'Net control', windows: [{ when: null, start: '18:00', end: null }],
      entries: [entry('emergency', { kind: 'telephone', detail: '207-555-0199' }), entry('primary', { channel, switch_when: 'Start here' })] }) });
    expect(body).toContain('| Primary | 146.940 FM, Club repeater | \\_\\_\\_\\_\\_\\_ | Start here |');
    expect(body.indexOf('| Primary |')).toBeLessThan(body.indexOf('| Emergency | Telephone |'));
    expect(body).toContain('Phones are out at 18:00 (ET)');
    expect(body).toContain('- **When to listen:** from 18:00 ET');
    expect(body).not.toContain('555');
  });
});

describe('quickStartPage', () => {
  it('starts as a draft procedure named for the scenario', () => {
    expect(quickStartPage({ scenario: ' Winter storm ', agencies: [], plan: null, stations: [] }))
      .toMatchObject({ kind: 'page', title: 'Quick-start plan: Winter storm', category: 'procedure', status: 'draft', visibility: 'members' });
  });
});
