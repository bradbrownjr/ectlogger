import type { FeatureSectionsState } from '../components/forms/NetFeaturesPanel';
import { createContext, useContext, Dispatch, SetStateAction } from 'react';
import type { ChannelPlanEntry, FrequencyRadioFields } from '../utils/channelPlan';

// ---- Shared domain types (exported for tab components) ----

export interface User {
  id: number;
  callsign: string;
  name: string | null;
  email: string;
}

// user_id is null for an operator added by callsign with no account yet
// (compare with utils/staffPeople.ts, never by user_id alone).
export interface RotationMember {
  id: number;
  user_id: number | null;
  user_callsign: string;
  user_name: string | null;
  position: number;
  is_active: boolean;
}

export interface StaffMember {
  id: number;
  user_id: number | null;
  user_callsign: string;
  user_name: string | null;
  is_active: boolean;
  is_co_manager: boolean;
  has_account?: boolean;
  account_available?: boolean;
  available_account_name?: string | null;
  available_account_email?: string | null;
  invited?: boolean;
}

// A staff member picked on a new schedule: an account, or a callsign with no
// account yet (optionally with an address to invite).
export interface PendingStaff {
  key: string;
  callsign: string;
  name: string | null;
  request: { user_id: number } | { callsign: string; invite_email?: string };
}

export interface TemplateSubscriber {
  id: number;
  user_id: number;
  user_callsign: string | null;
  user_name: string | null;
  user_email: string | null;
  subscribed_at: string;
}

export interface Frequency extends FrequencyRadioFields {
  id: number;
  frequency?: string;
  mode: string;
  network?: string;
  talkgroup?: string;
  description?: string;
}

export interface FieldDefinition {
  id: number;
  name: string;
  label: string;
  field_type: string;
  options?: string[];
  placeholder?: string;
  default_enabled: boolean;
  default_required: boolean;
  is_builtin: boolean;
  is_archived: boolean;
  sort_order: number;
}

export interface ScheduleConfig {
  day_of_week: number;
  week_of_month: number[];
  time: string;
}

export type FieldConfigEntry = { enabled: boolean; required: boolean };

// ---- Context value interface ----

export interface CreateScheduleContextValue {
  // Route / session
  isEdit: boolean;
  scheduleId: string | undefined;
  currentUser: { id: number; role: string; [key: string]: any } | null;
  timezoneAbbr: string;

  // Core form text fields
  name: string; setName: Dispatch<SetStateAction<string>>;
  description: string; setDescription: Dispatch<SetStateAction<string>>;
  infoUrl: string; setInfoUrl: Dispatch<SetStateAction<string>>;
  streamUrl: string; setStreamUrl: Dispatch<SetStateAction<string>>;
  logoUrl: string | null; setLogoUrl: Dispatch<SetStateAction<string | null>>;
  script: string; setScript: Dispatch<SetStateAction<string>>;
  announcements: string; setAnnouncements: Dispatch<SetStateAction<string>>;

  // ARES / EmComm features
  ics309Enabled: boolean; setIcs309Enabled: Dispatch<SetStateAction<boolean>>;
  ics309HideMutedStations: boolean; setIcs309HideMutedStations: Dispatch<SetStateAction<boolean>>;
  propagationLoggingEnabled: boolean; setPropagationLoggingEnabled: Dispatch<SetStateAction<boolean>>;
  selfCanHearEnabled: boolean; setSelfCanHearEnabled: Dispatch<SetStateAction<boolean>>;
  coverageExcludedFrequencyIds: number[]; setCoverageExcludedFrequencyIds: Dispatch<SetStateAction<number[]>>;
  authenticated: boolean; setAuthenticated: Dispatch<SetStateAction<boolean>>;
  // Assisted Traffic Handling settings -- see components/forms/TrafficSettingsPanel.tsx
  trafficEnabled: boolean; setTrafficEnabled: Dispatch<SetStateAction<boolean>>;
  trafficFormTypes: string[]; setTrafficFormTypes: Dispatch<SetStateAction<string[]>>;
  trafficStripFormType: string; setTrafficStripFormType: Dispatch<SetStateAction<string>>;
  trafficStripTemplate: string; setTrafficStripTemplate: Dispatch<SetStateAction<string>>;
  mobilePrioritySort: boolean; setMobilePrioritySort: Dispatch<SetStateAction<boolean>>;
  chatGracePeriodEnabled: boolean; setChatGracePeriodEnabled: Dispatch<SetStateAction<boolean>>;
  chatGracePeriodMinutes: number; setChatGracePeriodMinutes: Dispatch<SetStateAction<number>>;
  selfCheckinEnabled: boolean; setSelfCheckinEnabled: Dispatch<SetStateAction<boolean>>;
  participantsOnly: boolean; setParticipantsOnly: Dispatch<SetStateAction<boolean>>;
  distributionList: string; setDistributionList: Dispatch<SetStateAction<string>>;
  // Auto-open lobby: presentation varies by scheduleType (see ScheduleTab), but all
  // collapse to the same nullable auto_lobby_minutes on the schedule/net (null =
  // disabled; 0 = "enabled, no offset" for ad-hoc and a one-time net with no start time).
  autoLobbyEnabled: boolean; setAutoLobbyEnabled: Dispatch<SetStateAction<boolean>>;
  autoLobbyMinutes: number; setAutoLobbyMinutes: Dispatch<SetStateAction<number>>;
  // Default auto-close-on-inactivity for nets created from this schedule;
  // collapses to nullable auto_close_after_minutes, same null-disabled shape.
  autoCloseEnabled: boolean; setAutoCloseEnabled: Dispatch<SetStateAction<boolean>>;
  autoCloseAfterMinutes: number; setAutoCloseAfterMinutes: Dispatch<SetStateAction<number>>;
  // One-time only: an optional real start time for the net, independent of the lobby
  // toggle. Blank keeps today's "create now" behavior; filled in, it becomes the
  // net's scheduled_start_time and unlocks the offset-style lobby control.
  oneTimeScheduledStartTime: string; setOneTimeScheduledStartTime: Dispatch<SetStateAction<string>>;

  // Community net features
  topicOfWeekEnabled: boolean; setTopicOfWeekEnabled: Dispatch<SetStateAction<boolean>>;
  topicOfWeekPrompt: string; setTopicOfWeekPrompt: Dispatch<SetStateAction<string>>;
  pollEnabled: boolean; setPollEnabled: Dispatch<SetStateAction<boolean>>;
  pollQuestion: string; setPollQuestion: Dispatch<SetStateAction<string>>;

  // Schedule status
  isActive: boolean; setIsActive: Dispatch<SetStateAction<boolean>>;
  ownerId: number | null; setOwnerId: Dispatch<SetStateAction<number | null>>;
  originalOwnerId: number | null; setOriginalOwnerId: Dispatch<SetStateAction<number | null>>;

  // Schedule recurrence config
  scheduleType: string; setScheduleType: Dispatch<SetStateAction<string>>;
  // The type the schedule had when it was loaded (edit mode); null while creating.
  // Decides whether Demo is offered (utils/demoNet.ts::demoOffered).
  originalScheduleType: string | null; setOriginalScheduleType: Dispatch<SetStateAction<string | null>>;
  scheduleConfig: ScheduleConfig; setScheduleConfig: Dispatch<SetStateAction<ScheduleConfig>>;
  fifthWeekUserId: number | null; setFifthWeekUserId: Dispatch<SetStateAction<number | null>>;
  // Set instead of fifthWeekUserId when the 5th-week operator has no account yet.
  fifthWeekCallsign: string | null; setFifthWeekCallsign: Dispatch<SetStateAction<string | null>>;

  // Frequency selection (Communication Plan tab + submit)
  selectedFrequencyIds: number[]; setSelectedFrequencyIds: Dispatch<SetStateAction<number[]>>;

  // Build an ICS-205 (Communication Plan tab). channelPlan follows the
  // frequency selection (utils/channelPlan.ts::syncChannelPlan).
  ics205Enabled: boolean; setIcs205Enabled: Dispatch<SetStateAction<boolean>>;
  channelPlan: ChannelPlanEntry[]; setChannelPlan: Dispatch<SetStateAction<ChannelPlanEntry[]>>;
  ics205SpecialInstructions: string; setIcs205SpecialInstructions: Dispatch<SetStateAction<string>>;

  // Check-in field config
  fieldConfig: Record<string, FieldConfigEntry>;
  setFieldConfig: Dispatch<SetStateAction<Record<string, FieldConfigEntry>>>;

  // Pending NCS staff for new-schedule submit (added before the schedule exists)
  // Staff picked before a new schedule is saved; added once it has an id.
  pendingNCSUsers: PendingStaff[]; setPendingNCSUsers: Dispatch<SetStateAction<PendingStaff[]>>;

  // Reference data fetched once by the parent shell
  frequencies: Frequency[]; setFrequencies: Dispatch<SetStateAction<Frequency[]>>;
  fieldDefinitions: FieldDefinition[];
  users: User[];

  // Staff / rotation — populated by StaffRotationTab, read by ScheduleTab for 5th-week calc
  staff: StaffMember[]; setStaff: Dispatch<SetStateAction<StaffMember[]>>;
  rotationMembers: RotationMember[]; setRotationMembers: Dispatch<SetStateAction<RotationMember[]>>;

  // Toast notification (Snackbar rendered by parent shell)
  showToast: (message: string) => void;

  // Which folding feature sections on Basic Info are open (NetFeaturesPanel)
  featureSections: FeatureSectionsState;
}

export const CreateScheduleContext = createContext<CreateScheduleContextValue | null>(null);

export function useCreateScheduleContext(): CreateScheduleContextValue {
  const ctx = useContext(CreateScheduleContext);
  if (!ctx) {
    throw new Error('useCreateScheduleContext must be used within CreateSchedule');
  }
  return ctx;
}
