// ========== SAMPLE RECORD TYPES ==========

export const programsByCountry = {
  'United States': ['ARES', 'RACES', 'CERT', 'SKYWARN'],
  Canada: ['ACS', 'CANWARN'],
} as const;

export type Country = keyof typeof programsByCountry;
type Program<C extends Country> = (typeof programsByCountry)[C][number];

type TeamIdentity = {
  [C in Country]: { country: C; programs: readonly Program<C>[] };
}[Country];

export type MembershipStage = 'interested' | 'trainee' | 'active' | 'reserve' | 'historical' | 'external';
export type Deployment = 'willing' | 'unable' | 'not willing' | 'conditional' | 'unknown';
export type Participation = 'home' | 'mobile' | 'field' | 'remote';
export type TeamGrant = 'roster' | 'applications' | 'training' | 'equipment' | 'coverage';

export interface TeamMember {
  id: string;
  name: string;
  callsign?: string;
  town: string;
  email: string;
  phone: string;
  stage: MembershipStage;
  deployment: Deployment;
  participation: readonly Participation[];
  grants?: readonly TeamGrant[];
  title?: 'EC' | 'AEC';
  unitNumber?: number;
  independentSupportStation?: boolean;
  historical?: { disposition: 'Left' | 'Transferred' | 'Silent Key'; date: string };
  profileDueInDays?: number;
  lastConfirmed?: string;
  shareWithTeam?: boolean;
  shareWithSection?: boolean;
  okayToCall?: boolean;
  okayToText?: boolean;
  gmrsCallsign?: string;
  skills?: readonly string[];
  otherTeams?: readonly string[];
  appointment?: { appointedBy: string; date: string };
  backgroundCheck?: { done: 'Yes' | 'No' | 'Unknown'; date?: string };
  pendingChange?: { field: string; approved: string; proposed: string };
  attendance?: readonly { name: string; kind: 'Meeting' | 'Net' | 'Training'; date: string; hours: number }[];
  stations?: readonly Station[];
}
export interface Station {
  name: string;
  context: 'Home' | 'Vehicles' | 'Deployable';
  radio: string;
  bandsModes: string;
  power: string;
  antenna: string;
  capabilities: readonly ('HF' | 'Winlink' | 'LoRa mesh' | 'Deployable station')[];
  status?: 'Out of service';

}

export interface TrainingRecord {
  id: string;
  memberId: string;
  course: string;
  completedOn: string;
  status: 'verified' | 'pending' | 'self-reported';
  topic?: string;
  source?: string;
  trainer?: string;
  certificate?: boolean;
  reviewDueInDays?: number;
}

export interface EquipmentRecord {
  id: string;
  name: string;
  personalMemberId?: string;
  custodianId?: string;
  holderId?: string;
  check?: { kind: 'Check' | 'Antenna sweep' | 'Maintenance'; dueInDays: number };
  status?: 'Out of service' | 'Out for repair' | 'Missing';
  statusSinceDays?: number;
  returnDueInDays?: number;
}

export interface Application {
  id: string;
  name: string;
  email: string;
  status: 'pending' | 'draft' | 'approved' | 'declined' | 'withdrawn';
  reviewDueInDays: number;
  sections?: readonly { title: string; answer: string; state: 'answered' | 'skipped' | 'private' }[];
}

interface TeamEvent {
  id: string;
  name: string;
  kind: 'net' | 'training';
  public: boolean;
  daysFromToday: number;
  time: string;
  schedule?: string;
  details: string;
}

type ActivityCategory = 'Nets' | 'Training' | 'Exercises' | 'Public service';

type SectionReport =
  | { submitted: false }
  | { submitted: true; hours: Partial<Record<ActivityCategory, number>>; members: number; nets: number; drills: number; events: number };

export interface SectionShare {
  name: string;
  report: SectionReport;
  shareRoster: boolean;
  representative?: string;
  alternate?: string;
  deputyNamed: boolean;
  netCheckIns: number;
  netParticipants: number;
  capabilities: readonly { label: string; count: number }[];
}

export type Team = TeamIdentity & {
  id: string;
  name: string;
  initials: string;
  description: string;
  region: string;
  discoverable: boolean;
  memberCount?: number;
  members: readonly TeamMember[];
  training: readonly TrainingRecord[];
  equipment: readonly EquipmentRecord[];
  applications: readonly Application[];
  procedures: readonly { id: string; name: string; responsibleMemberId: string; reviewDueInDays: number }[];
  sites: readonly { id: string; name: string; coverageDueInDays: number }[];
  events: readonly TeamEvent[];
  activities: readonly { date: Date; category: ActivityCategory; hours: number }[];
  section?: SectionShare;
};

// ========== SAMPLE PEOPLE AND ACTIVITIES ==========

export const mainTeamId = 'example-county-ares';
export const leadMemberId = 'alex';
export const regularMemberId = 'priya';

const memberProfiles: readonly Omit<TeamMember, 'email' | 'phone'>[] = [
  { id: leadMemberId, name: 'Alex Reed', callsign: 'W1PINE', town: 'Portland', stage: 'active', title: 'EC', unitNumber: 400, deployment: 'willing', participation: ['field', 'home'], grants: ['roster', 'applications', 'training', 'equipment', 'coverage'] },
  { id: 'dana', name: 'Dana Whitfield', callsign: 'K1COVE', town: 'Westbrook', stage: 'active', title: 'AEC', unitNumber: 401, deployment: 'willing', participation: ['field', 'remote'], grants: ['roster', 'training'] },
  { id: 'marcus', name: 'Marcus Ellery', callsign: 'N1LAKE', town: 'Gray', stage: 'active', unitNumber: 402, deployment: 'willing', participation: ['mobile', 'field'] },
  { id: regularMemberId, name: 'Priya Nandan', callsign: 'KC1HILL', town: 'Gorham', stage: 'active', unitNumber: 403, deployment: 'unable', participation: ['home', 'remote'], independentSupportStation: true, profileDueInDays: -5 },
  { id: 'joan', name: 'Joan Alderman', callsign: 'W1PORT', town: 'South Portland', stage: 'active', unitNumber: 404, deployment: 'willing', participation: ['home', 'field'] },
  { id: 'chris', name: 'Chris Baumann', callsign: 'N1ROVE', town: 'Windham', stage: 'active', unitNumber: 405, deployment: 'conditional', participation: ['mobile', 'field'] },
  { id: 'terry', name: 'Terry Osgood', callsign: 'K1CAMP', town: 'Standish', stage: 'active', unitNumber: 406, deployment: 'willing', participation: ['field'], profileDueInDays: -13 },
  { id: 'robin', name: 'Robin Vale', callsign: 'W2FERN', town: 'Falmouth', stage: 'trainee', unitNumber: 407, deployment: 'willing', participation: ['field'] },
  { id: 'quinn', name: 'Quinn Moss', callsign: 'N2OAKS', town: 'Freeport', stage: 'reserve', unitNumber: 408, deployment: 'conditional', participation: ['home'] },
  { id: 'morgan', name: 'Morgan Bell', callsign: 'K3BASE', town: 'Yarmouth', stage: 'reserve', unitNumber: 409, deployment: 'not willing', participation: ['remote'] },
  { id: 'lee', name: 'Lee Hart', callsign: 'W1MILL', town: 'Bridgton', stage: 'historical', unitNumber: 410, deployment: 'unknown', participation: ['home'], historical: { disposition: 'Silent Key', date: '2025-10-16' } },
  { id: 'sam', name: 'Sam Finch', callsign: 'N1BIRD', town: 'Naples', stage: 'interested', deployment: 'unknown', participation: [] },
  { id: 'avery', name: 'Avery Shore', town: 'Casco', stage: 'trainee', deployment: 'conditional', participation: ['remote'] },
  { id: 'jules', name: 'Jules Marsh', town: 'Raymond', stage: 'interested', deployment: 'unknown', participation: [] },
  { id: 'reese', name: 'Reese Morgan', town: 'Sebago', stage: 'external', deployment: 'unknown', participation: [] },
];

const today = new Date();
const members: readonly TeamMember[] = memberProfiles.map((member, index) => ({
  ...member,
  email: `${member.id}@example.com`,
  phone: `207-555-${String(100 + index).padStart(4, '0')}`,
  lastConfirmed: '2026-11-20',
  shareWithTeam: index % 3 !== 0,
  shareWithSection: member.id === 'dana',
  okayToCall: index % 2 === 0,
  okayToText: index % 3 === 0,
  ...(member.title ? { appointment: { appointedBy: member.id === 'alex' ? 'Example Section' : 'Alex Reed', date: '2025-01-15' } } : {}),
  ...(member.id === regularMemberId ? {
    skills: ['Information technology', 'Message handling'],
    otherTeams: ['Example Harbor Radio'],
    backgroundCheck: { done: 'Yes' as const, date: '2025-09-01' },
    pendingChange: { field: 'Deployment', approved: 'Unable', proposed: 'Conditional' },
    attendance: [
      { name: 'County ARES net', kind: 'Net' as const, date: new Date(today.getFullYear(), today.getMonth(), 1).toISOString().slice(0, 10), hours: 1 },
      { name: 'Winlink practice', kind: 'Training' as const, date: new Date(today.getFullYear(), today.getMonth(), 2).toISOString().slice(0, 10), hours: 2 },
      { name: 'Business meeting', kind: 'Meeting' as const, date: new Date(today.getFullYear(), 0, 5).toISOString().slice(0, 10), hours: 2 },
    ],
    stations: [
      { name: 'Home station', context: 'Home' as const, radio: 'HF and VHF radio', bandsModes: 'HF SSB, VHF packet and Winlink', power: 'Mains and battery', antenna: 'Dipole and vertical', capabilities: ['HF', 'Winlink'] as const },
      { name: 'Mesh node', context: 'Home' as const, radio: 'Meshtastic, licensed mode', bandsModes: 'LoRa mesh', power: 'Battery', antenna: 'Vertical', capabilities: ['LoRa mesh'] as const },
      { name: 'Vehicle station', context: 'Vehicles' as const, radio: 'VHF radio', bandsModes: 'VHF FM', power: 'Vehicle', antenna: 'Mobile whip', capabilities: [] },
      { name: 'Portable kit', context: 'Deployable' as const, radio: 'Portable HF radio and Starlink', bandsModes: 'HF SSB and internet', power: 'Battery', antenna: 'Portable dipole', capabilities: ['HF', 'Deployable station'] as const, status: 'Out of service' as const },
    ],
  } : {}),
}));

// Use local calendar days so the mock stays useful when deployed later.
export function dateFromToday(days: number): Date {
  return new Date(today.getFullYear(), today.getMonth(), today.getDate() + days);
}
const mainActivities: Team['activities'] = [
  { date: new Date(today.getFullYear(), today.getMonth(), 1), category: 'Nets', hours: 14 },
  { date: new Date(today.getFullYear(), today.getMonth(), 1), category: 'Training', hours: 32 },
  { date: new Date(today.getFullYear(), 0, 1), category: 'Exercises', hours: 116 },
  { date: new Date(today.getFullYear(), 0, 1), category: 'Public service', hours: 80 },
];

// ========== SAMPLE TEAMS ==========

const emptyRecords = {
  members: [], training: [], equipment: [], applications: [], procedures: [], sites: [], activities: [],
};

export const sampleTeams: readonly Team[] = [
  {
    id: mainTeamId,
    name: 'Example County ARES',
    initials: 'EC',
    description: 'Volunteer radio operators who support the county emergency management agency, shelters, and public events.',
    country: 'United States',
    region: 'Maine',
    programs: ['ARES', 'RACES'],
    discoverable: true,
    members,
    training: [
      { id: 'ics-100', memberId: 'priya', course: 'IS-100: Introduction to ICS', topic: 'IS-100', status: 'verified', completedOn: '2026-03-12', source: 'Added by member', trainer: 'External: FEMA', certificate: true },
      { id: 'winlink', memberId: 'priya', course: 'Winlink message handling', topic: 'Winlink', status: 'verified', completedOn: '2026-05-18', source: 'December business meeting', trainer: 'Dana Whitfield' },
      { id: 'winlink-new', memberId: 'priya', course: 'Winlink practice', topic: 'Winlink', status: 'pending', completedOn: '2026-11-18', source: 'Added by member', trainer: 'External: Example County EMA', reviewDueInDays: 5 },
      { id: 'js8', memberId: 'priya', course: 'JS8Call practice', topic: 'JS8Call', status: 'self-reported', completedOn: '2026-10-20', source: 'Added by member' },
      { id: 'nts', memberId: 'priya', course: 'NTS traffic handling', topic: 'NTS traffic handling', status: 'verified', completedOn: '2026-09-11', source: 'Training net', trainer: 'Alex Reed' },
      { id: 'ics-700', memberId: 'robin', course: 'IS-700: Introduction to NIMS', status: 'pending', completedOn: '2026-11-10', reviewDueInDays: 4 },
    ],
    equipment: [
      { id: 'shelter-kit', name: 'Shelter radio kit', custodianId: 'terry', holderId: 'terry', check: { kind: 'Check', dueInDays: -7 } },
      { id: 'portable-antenna', name: 'Portable antenna', custodianId: 'chris', check: { kind: 'Antenna sweep', dueInDays: 8 } },
      { id: 'battery-bank', name: 'Battery bank', custodianId: 'marcus', check: { kind: 'Maintenance', dueInDays: 16 } },
      { id: 'vhf-radio', name: 'Spare VHF radio', status: 'Out of service', statusSinceDays: -18 },
      { id: 'uhf-radio', name: 'UHF handheld', status: 'Out for repair', statusSinceDays: -11 },
      { id: 'coax', name: 'Coax test kit', status: 'Missing', statusSinceDays: -9 },
      { id: 'loaner', name: 'County loaner radio', holderId: 'joan', returnDueInDays: -3 },
      { id: 'home-radio', name: 'Home VHF radio', personalMemberId: regularMemberId, holderId: regularMemberId, check: { kind: 'Check', dueInDays: 10 } },
      { id: 'home-power', name: 'Home backup power', personalMemberId: regularMemberId, holderId: regularMemberId, status: 'Out of service', statusSinceDays: -2 },
      { id: 'field-power', name: 'Portable power supply', personalMemberId: leadMemberId, custodianId: leadMemberId, check: { kind: 'Maintenance', dueInDays: 45 } },
    ],
    applications: [
      { id: 'payton', name: 'Payton Wells', email: 'payton@example.com', status: 'pending', reviewDueInDays: -1, sections: [
        { title: 'About you', answer: 'Logging and technical support', state: 'answered' },
        { title: 'Contact and preferences', answer: 'payton@example.com', state: 'answered' },
        { title: 'Participation', answer: 'Prefer not to say', state: 'private' },
        { title: 'Training', answer: 'Skipped', state: 'skipped' },
        { title: 'Stations and equipment', answer: 'Skipped', state: 'skipped' },
      ] },
      { id: 'emery', name: 'Emery Snow', email: 'emery@example.com', status: 'pending', reviewDueInDays: 6, sections: [
        { title: 'About you', answer: 'Radio operations', state: 'answered' },
        { title: 'Contact and preferences', answer: 'emery@example.com', state: 'answered' },
        { title: 'Participation', answer: 'Home support', state: 'answered' },
        { title: 'Training', answer: 'Prefer not to say', state: 'private' },
        { title: 'Stations and equipment', answer: 'Skipped', state: 'skipped' },
      ] },
    ],
    procedures: [
      { id: 'callout', name: 'Callout procedure', responsibleMemberId: leadMemberId, reviewDueInDays: 3 },
      { id: 'shelter-mou', name: 'Shelter MOU', responsibleMemberId: leadMemberId, reviewDueInDays: 22 },
      { id: 'message-guide', name: 'Message handling guide', responsibleMemberId: 'dana', reviewDueInDays: 6 },
    ],
    sites: [{ id: 'north-shelter', name: 'North Shelter', coverageDueInDays: -14 }],
    events: [
      { id: 'county-net', name: 'County ARES net', kind: 'net', public: true, daysFromToday: 3, time: '7:00 PM ET', schedule: 'Weekly', details: 'Open to all licensed operators.' },
      { id: 'winlink-practice', name: 'Winlink practice', kind: 'training', public: false, daysFromToday: 9, time: '6:30 PM ET', details: 'Practice sending a shelter status message.' },
      { id: 'shelter-drill', name: 'Shelter radio drill', kind: 'training', public: false, daysFromToday: 17, time: '9:00 AM ET', details: 'Set up a station and check in with net control.' },
    ],
    activities: mainActivities,
    section: {
      name: 'Example Section',
      report: { submitted: true, hours: { Nets: 14, Training: 26, Exercises: 38, 'Public service': 6 }, members: 10, nets: 4, drills: 1, events: 1 },
      shareRoster: true,
      representative: leadMemberId,
      alternate: 'dana',
      deputyNamed: true,
      netCheckIns: 12,
      netParticipants: 7,
      capabilities: [
        { label: 'HF stations', count: 5 }, { label: 'Winlink', count: 6 },
        { label: 'Deployable stations', count: 4 }, { label: 'Go-kits', count: 4 },
        { label: 'Trained NCS', count: 3 },
      ],
    },
  },
  {
    ...emptyRecords,
    id: 'example-county-cert',
    name: 'Example County CERT',
    initials: 'EC',
    description: 'Neighbors who train together to help during local emergencies.',
    country: 'United States',
    region: 'New Hampshire',
    programs: ['CERT'],
    discoverable: true,
    memberCount: 24,
    events: [
      { id: 'cert-net', name: 'CERT radio check', kind: 'net', public: true, daysFromToday: 12, time: '6:00 PM ET', schedule: 'Monthly', details: 'Listen to the team’s monthly radio check.' },
    ],
  },
  {
    ...emptyRecords,
    id: 'example-district-acs',
    name: 'Example District ACS',
    initials: 'ED',
    description: 'Radio Amateurs of Canada Auxiliary Communications Service volunteers who support local emergency communications.',
    country: 'Canada',
    region: 'Ontario',
    programs: ['ACS'],
    discoverable: true,
    memberCount: 18,
    events: [
      { id: 'acs-net', name: 'District ACS net', kind: 'net', public: true, daysFromToday: 6, time: '8:00 PM ET', schedule: 'Weekly', details: 'Listen in or check in with net control.' },
    ],
  },
  {
    ...emptyRecords,
    id: 'example-harbor-radio',
    name: 'Example Harbor Radio',
    initials: 'EH',
    description: 'A local group that practices radio communications for community events.',
    country: 'United States',
    region: 'Maine',
    programs: [],
    discoverable: false,
    members: members.filter(({ id }) => id === regularMemberId)
      .map(({ id, name, callsign, town, email, phone }): TeamMember => ({
        id, name, callsign, town, email, phone, stage: 'active', deployment: 'unable', participation: ['remote'],
      })),
    events: [
      { id: 'harbor-net', name: 'Harbor practice net', kind: 'net', public: false, daysFromToday: 14, time: '7:30 PM ET', details: 'Practice check-ins and message handling.' },
    ],
  },
];

export function getMemberCount(team: Team): number {
  // Interested and outside participants are outside the approved headcount.
  return team.memberCount ?? team.members.filter(({ stage }) => (
    stage === 'trainee' || stage === 'active' || stage === 'reserve'
  )).length;
}
