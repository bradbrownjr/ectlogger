import React, { useState, useEffect } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  Container,
  Paper,
  Typography,
  Box,
  Button,
  Tab,
  Snackbar,
  Alert,
} from '@mui/material';
import ScrollableTabs from '../components/shared/ScrollableTabs';
import SaveIcon from '@mui/icons-material/Save';
import { templateApi, frequencyApi, userApi, templateStaffApi } from '../services/api';
import api from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import { useAuth } from '../contexts/AuthContext';
import BlockingAlert from '../components/BlockingAlert';
import EarlyAccessRequestDialog from '../components/EarlyAccessRequestDialog';
import {
  CreateScheduleContext,
  CreateScheduleContextValue,
  Frequency,
  FieldDefinition,
  User,
  StaffMember,
  RotationMember,
  ScheduleConfig,
  FieldConfigEntry,
  PendingStaff,
} from '../contexts/CreateScheduleContext';
import { useActivityTeam } from '../hooks/useActivityTeam';
import BasicInfoTab from '../components/create-schedule/BasicInfoTab';
import ScheduleTab from '../components/create-schedule/ScheduleTab';
import StaffRotationTab from '../components/create-schedule/StaffRotationTab';
import CommunicationPlanTab from '../components/create-schedule/CommunicationPlanTab';
import NetScriptTab from '../components/create-schedule/NetScriptTab';
import AnnouncementsTab from '../components/create-schedule/AnnouncementsTab';
import CheckInFieldsTab from '../components/create-schedule/CheckInFieldsTab';
import FormWizardFooter from '../components/forms/FormWizardFooter';
import ReportsPanel from '../components/forms/ReportsPanel';
import type { FeatureSectionExpansion } from '../utils/netFeatureSections';
import { ChannelPlanEntry, channelPlanPayload, syncChannelPlan } from '../utils/channelPlan';

// Tab order. Next and its double-submit guard are derived from this list
// rather than literal indexes, so adding a tab can't strand the last one.
const SCHEDULE_TABS = ['Basic Info', 'Schedule', 'Net Staff', 'Communication Plan', 'Net Script', 'Announcements', 'Check-In Fields', 'Reports'];
const LAST_TAB = SCHEDULE_TABS.length - 1;

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

function TabPanel(props: TabPanelProps) {
  const { children, value, index, ...other } = props;
  return (
    <div role="tabpanel" hidden={value !== index} {...other}>
      {value === index && <Box sx={{ pt: 3 }}>{children}</Box>}
    </div>
  );
}

const getTimezoneAbbr = () => {
  const date = new Date();
  const timeString = date.toLocaleTimeString('en-US', { timeZoneName: 'short' });
  const match = timeString.match(/[A-Z]{2,5}$/);
  return match ? match[0] : Intl.DateTimeFormat().resolvedOptions().timeZone;
};

const CreateSchedule: React.FC = () => {
  const { scheduleId } = useParams<{ scheduleId: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const isEdit = Boolean(scheduleId);
  // The schedule's own use of a frequency doesn't stop whoever added it from fixing it
  const frequencyContext = scheduleId ? { template_id: parseInt(scheduleId) } : undefined;
  const timezoneAbbr = getTimezoneAbbr();
  const { user: currentUser } = useAuth();
  const initialType = searchParams.get('type') || 'ad_hoc';

  // ---- Form text fields ----
  const [name, setName] = useState('');
  const activityTeam = useActivityTeam();
  const [description, setDescription] = useState('');
  const [infoUrl, setInfoUrl] = useState('');
  const [streamUrl, setStreamUrl] = useState('');
  const [logoUrl, setLogoUrl] = useState<string | null>(null);
  const [script, setScript] = useState('');
  const [announcements, setAnnouncements] = useState('');

  // ---- ARES / EmComm features ----
  const [ics309Enabled, setIcs309Enabled] = useState(false);
  const [ics309HideMutedStations, setIcs309HideMutedStations] = useState(true);
  const [propagationLoggingEnabled, setPropagationLoggingEnabled] = useState(false);
  const [selfCanHearEnabled, setSelfCanHearEnabled] = useState(true);
  const [coverageExcludedFrequencyIds, setCoverageExcludedFrequencyIds] = useState<number[]>([]);
  const [authenticated, setAuthenticated] = useState(false);
  // Assisted Traffic Handling. Seeds the same four settings on every net
  // opened from this schedule -- see components/forms/TrafficSettingsPanel.tsx.
  const [trafficEnabled, setTrafficEnabled] = useState(false);
  const [trafficFormTypes, setTrafficFormTypes] = useState<string[]>([]);
  const [trafficStripFormType, setTrafficStripFormType] = useState('');
  const [trafficStripTemplate, setTrafficStripTemplate] = useState('');
  const [mobilePrioritySort, setMobilePrioritySort] = useState(true);
  const [chatGracePeriodEnabled, setChatGracePeriodEnabled] = useState(false);
  const [chatGracePeriodMinutes, setChatGracePeriodMinutes] = useState(15);
  const [selfCheckinEnabled, setSelfCheckinEnabled] = useState(true);
  const [participantsOnly, setParticipantsOnly] = useState(false);
  const [distributionList, setDistributionList] = useState('');
  // Auto-open lobby is off by default; existing schedules keep their current behavior
  const [autoLobbyEnabled, setAutoLobbyEnabled] = useState(false);
  const [autoLobbyMinutes, setAutoLobbyMinutes] = useState(15);
  // Default for nets created from this schedule; each occurrence can still
  // override it (see CreateNet.tsx). Off by default.
  const [autoCloseEnabled, setAutoCloseEnabled] = useState(false);
  const [autoCloseAfterMinutes, setAutoCloseAfterMinutes] = useState(120);
  const [oneTimeScheduledStartTime, setOneTimeScheduledStartTime] = useState('');

  // ---- Community net features ----
  const [topicOfWeekEnabled, setTopicOfWeekEnabled] = useState(false);
  const [topicOfWeekPrompt, setTopicOfWeekPrompt] = useState('');
  const [pollEnabled, setPollEnabled] = useState(false);
  const [pollQuestion, setPollQuestion] = useState('');

  // ---- Reports tab ----
  // Closing email and report page sections; null keeps the default sections
  // (utils/reportSections.ts). Stays null on save unless a switch is changed.
  const [reportSections, setReportSections] = useState<string[] | null>(null);

  // ---- Schedule status ----
  const [isActive, setIsActive] = useState(true);
  const [ownerId, setOwnerId] = useState<number | null>(null);
  const [originalOwnerId, setOriginalOwnerId] = useState<number | null>(null);

  // ---- Recurrence config ----
  const [scheduleType, setScheduleType] = useState(initialType);
  const [originalScheduleType, setOriginalScheduleType] = useState<string | null>(null);
  const [scheduleConfig, setScheduleConfig] = useState<ScheduleConfig>({
    day_of_week: 1,
    week_of_month: [],
    time: '18:00',
  });
  const [fifthWeekUserId, setFifthWeekUserId] = useState<number | null>(null);
  const [fifthWeekCallsign, setFifthWeekCallsign] = useState<string | null>(null);

  // ---- Frequency selection ----
  const [selectedFrequencyIds, setSelectedFrequencyIds] = useState<number[]>([]);

  // ---- Build an ICS-205 (Communication Plan tab) ----
  // The plan follows the frequency selection: a selected frequency joins
  // the end, an unselected one drops off (utils/channelPlan.ts). Nets
  // created from the schedule copy it.
  const [ics205Enabled, setIcs205Enabled] = useState(false);
  const [channelPlan, setChannelPlan] = useState<ChannelPlanEntry[]>([]);
  const [ics205SpecialInstructions, setIcs205SpecialInstructions] = useState('');
  useEffect(() => {
    setChannelPlan((plan) => syncChannelPlan(plan, selectedFrequencyIds));
  }, [selectedFrequencyIds]);

  // ---- Check-in field config ----
  const [fieldConfig, setFieldConfig] = useState<Record<string, FieldConfigEntry>>({});

  // ---- Pending NCS staff (new-schedule flow) ----
  const [pendingNCSUsers, setPendingNCSUsers] = useState<PendingStaff[]>([]);

  // ---- Reference data (fetched once) ----
  const [frequencies, setFrequencies] = useState<Frequency[]>([]);
  const [fieldDefinitions, setFieldDefinitions] = useState<FieldDefinition[]>([]);
  const [users, setUsers] = useState<User[]>([]);

  // ---- Staff / rotation (populated by StaffRotationTab, read by ScheduleTab for 5th-week calc) ----
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [rotationMembers, setRotationMembers] = useState<RotationMember[]>([]);

  // ---- Shell UI state ----
  const [activeTab, setActiveTab] = useState(0);
  // Edit mode: true once the schedule's settings have loaded (or failed to),
  // so Basic Info decides which feature sections start open from real data.
  const [scheduleLoaded, setScheduleLoaded] = useState(false);
  const [featureSectionsExpanded, setFeatureSectionsExpanded] = useState<FeatureSectionExpansion | null>(null);
  const [isTransitioning, setIsTransitioning] = useState(false);
  const [toastMessage, setToastMessage] = useState('');
  const [blockingAlert, setBlockingAlert] = useState<{
    open: boolean;
    message: string;
    title?: string;
    severity?: 'error' | 'warning' | 'info' | 'success';
  }>({ open: false, message: '' });
  // Refusal for account age / nets attended, which an admin can waive (null when closed)
  const [earlyAccessMessage, setEarlyAccessMessage] = useState<string | null>(null);
  // True when the refusal came as the page opened: closing it leaves the
  // page, since the form could not be saved anyway.
  const [refusedOnOpen, setRefusedOnOpen] = useState(false);

  // ---- Can this account create a schedule? ----
  // Asked as the page opens (both + buttons land here), so a refusal comes
  // before the form is filled in rather than on save (KD1OM, 2026-11-13).
  // Save still checks, for a limit reached meanwhile in another tab.
  useEffect(() => {
    if (isEdit) return;
    templateApi.scheduleEligibility()
      .then(({ data }) => {
        if (data.eligible) return;
        setRefusedOnOpen(true);
        if (data.code === 'schedule_requirements_not_met') {
          setEarlyAccessMessage(data.message);
        } else {
          setBlockingAlert({ open: true, message: data.message, title: 'Cannot Create Schedule', severity: 'error' });
        }
      })
      .catch(() => { /* the save makes the same check */ });
  }, [isEdit]);
  const leaveIfRefusedOnOpen = () => { if (refusedOnOpen) navigate(-1); };

  // ---- Reference data fetches ----
  useEffect(() => {
    fetchFrequencies();
    fetchFieldDefinitions();
    fetchUsers();
  }, []);

  useEffect(() => {
    if (isEdit && fieldDefinitions.length > 0) {
      fetchScheduleData();
    }
  }, [scheduleId, fieldDefinitions]);

  const fetchFrequencies = async () => {
    try {
      const response = await frequencyApi.list(frequencyContext);
      setFrequencies(response.data);
    } catch (error) {
      console.error('Failed to fetch frequencies:', error);
    }
  };

  const fetchFieldDefinitions = async () => {
    try {
      const response = await api.get('/settings/fields');
      setFieldDefinitions(response.data);
      const defaultConfig: Record<string, FieldConfigEntry> = {};
      response.data.forEach((field: FieldDefinition) => {
        defaultConfig[field.name] = {
          enabled: field.default_enabled,
          required: field.default_required,
        };
      });
      setFieldConfig(defaultConfig);
    } catch (error) {
      console.error('Failed to fetch field definitions:', error);
    }
  };

  const fetchUsers = async () => {
    try {
      const response = await userApi.listDirectory();
      setUsers(response.data);
    } catch (error) {
      console.error('Failed to fetch users:', error);
    }
  };

  const fetchScheduleData = async () => {
    if (!scheduleId) return;
    try {
      const response = await templateApi.get(Number(scheduleId));
      const schedule = response.data;
      setName(schedule.name);
      activityTeam.load(schedule.team ?? null, schedule.team_only || false);
      setDescription(schedule.description || '');
      setInfoUrl(schedule.info_url || '');
      setStreamUrl(schedule.stream_url || '');
      setLogoUrl(schedule.logo_url || null);
      setScript(schedule.script || '');
      setIcs309Enabled(schedule.ics309_enabled || false);
      setIcs309HideMutedStations(schedule.ics309_hide_muted_stations !== false);
      setAuthenticated(schedule.authenticated || false);
      setPropagationLoggingEnabled(schedule.propagation_logging_enabled || false);
      setSelfCanHearEnabled(schedule.self_can_hear_enabled !== false);
      setCoverageExcludedFrequencyIds(schedule.coverage_excluded_frequency_ids || []);
      setTrafficEnabled(schedule.traffic_enabled || false);
      setTrafficFormTypes(schedule.traffic_form_types || []);
      setTrafficStripFormType(schedule.traffic_strip_form_type || '');
      setTrafficStripTemplate(schedule.traffic_strip_template || '');
      setMobilePrioritySort(schedule.mobile_priority_sort !== false);
      const grace = schedule.chat_grace_period_minutes;
      setChatGracePeriodEnabled(!!grace);
      if (grace) setChatGracePeriodMinutes(grace);
      setSelfCheckinEnabled(schedule.self_checkin_enabled !== false);
      setParticipantsOnly(schedule.participants_only || false);
      setDistributionList(schedule.distribution_list || '');
      const autoLobby = schedule.auto_lobby_minutes;
      setAutoLobbyEnabled(!!autoLobby);
      if (autoLobby) setAutoLobbyMinutes(autoLobby);
      const autoClose = schedule.auto_close_after_minutes;
      setAutoCloseEnabled(!!autoClose);
      if (autoClose) setAutoCloseAfterMinutes(autoClose);
      setTopicOfWeekEnabled(schedule.topic_of_week_enabled || false);
      setTopicOfWeekPrompt(schedule.topic_of_week_prompt || '');
      setPollEnabled(schedule.poll_enabled || false);
      setPollQuestion(schedule.poll_question || '');
      setReportSections(schedule.report_sections ?? null);
      setIcs205Enabled(!!schedule.ics205_enabled);
      setChannelPlan(schedule.channel_plan || []);
      setIcs205SpecialInstructions(schedule.ics205_special_instructions || '');
      setSelectedFrequencyIds(schedule.frequencies.map((f: any) => f.id));
      setOwnerId(schedule.owner_id);
      setOriginalOwnerId(schedule.owner_id);
      if (schedule.field_config) {
        const mergedConfig: Record<string, FieldConfigEntry> = {};
        fieldDefinitions.forEach((field: FieldDefinition) => {
          mergedConfig[field.name] = schedule.field_config[field.name] || {
            enabled: field.default_enabled,
            required: field.default_required,
          };
        });
        setFieldConfig(mergedConfig);
      }
      setIsActive(schedule.is_active);
      setScheduleType(schedule.schedule_type || 'ad_hoc');
      setOriginalScheduleType(schedule.schedule_type || 'ad_hoc');
      setScheduleConfig(schedule.schedule_config || { day_of_week: 1, week_of_month: [], time: '18:00' });
      setFifthWeekUserId(schedule.fifth_week_user_id ?? null);
      setFifthWeekCallsign(schedule.fifth_week_user_id ? null : (schedule.fifth_week_callsign ?? null));
      setAnnouncements(schedule.announcements || '');
    } catch (error) {
      console.error('Failed to fetch schedule:', error);
    } finally {
      setScheduleLoaded(true);
    }
  };

  // ---- Tab navigation ----
  const handleNextTab = () => {
    if (activeTab === LAST_TAB - 1) {
      // Brief disable to prevent accidental double-submit when advancing to the final tab
      setIsTransitioning(true);
      setActiveTab(LAST_TAB);
      setTimeout(() => setIsTransitioning(false), 500);
    } else {
      setActiveTab(activeTab + 1);
    }
  };

  // ---- Form submit ----
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    // auto_lobby_minutes is one nullable number everywhere, but what it means
    // depends on whether there's a scheduled time to count down from: ad-hoc
    // never has one, and neither does a one-time net whose start time was left
    // blank, so 0 just means "enabled, no offset" (see start_net()'s
    // manual-start branch). A one-time net with a start time, and the recurring
    // types, use it as a real minutes-before offset for the background scheduler.
    const oneTimeHasStartTime = scheduleType === 'one_time' && !!oneTimeScheduledStartTime;
    const effectiveAutoLobbyMinutes = !autoLobbyEnabled
      ? null
      : (scheduleType === 'ad_hoc' || scheduleType === 'demo' || (scheduleType === 'one_time' && !oneTimeHasStartTime))
        ? 0
        : autoLobbyMinutes;

    const scheduleData: any = {
      name,
      description,
      ...activityTeam.payload,
      info_url: infoUrl || null,
      stream_url: streamUrl || null,
      script,
      frequency_ids: selectedFrequencyIds,
      field_config: fieldConfig,
      is_active: isActive,
      schedule_type: scheduleType,
      schedule_config: scheduleConfig,
      fifth_week_user_id: fifthWeekUserId,
      fifth_week_callsign: fifthWeekUserId ? null : fifthWeekCallsign,
      ics309_enabled: ics309Enabled,
      ics309_hide_muted_stations: ics309HideMutedStations,
      propagation_logging_enabled: propagationLoggingEnabled,
      self_can_hear_enabled: selfCanHearEnabled,
      // Only exclusions among the frequencies still on the schedule.
      coverage_excluded_frequency_ids: coverageExcludedFrequencyIds.filter((id) => selectedFrequencyIds.includes(id)),
      authenticated,
      traffic_enabled: trafficEnabled,
      traffic_form_types: trafficFormTypes,
      traffic_strip_form_type: trafficStripFormType || null,
      traffic_strip_template: trafficStripTemplate || null,
      mobile_priority_sort: mobilePrioritySort,
      chat_grace_period_minutes: chatGracePeriodEnabled ? chatGracePeriodMinutes : null,
      self_checkin_enabled: selfCheckinEnabled,
      participants_only: participantsOnly,
      distribution_list: distributionList.trim() || null,
      auto_lobby_minutes: effectiveAutoLobbyMinutes,
      auto_close_after_minutes: autoCloseEnabled ? autoCloseAfterMinutes : null,
      topic_of_week_enabled: topicOfWeekEnabled,
      topic_of_week_prompt: topicOfWeekPrompt || null,
      poll_enabled: pollEnabled,
      poll_question: pollQuestion || null,
      announcements: announcements || null,
      report_sections: reportSections,
      ics205_enabled: ics205Enabled,
      ics205_special_instructions: ics205SpecialInstructions.trim() || null,
      channel_plan: channelPlanPayload(syncChannelPlan(channelPlan, selectedFrequencyIds)),
    };

    if (isEdit && ownerId && ownerId !== originalOwnerId) {
      scheduleData.owner_id = ownerId;
    } else if (!isEdit && ownerId && ownerId !== currentUser?.id) {
      scheduleData.owner_id = ownerId;
    }

    try {
      if (isEdit) {
        await templateApi.update(Number(scheduleId), scheduleData);
        navigate('/scheduler');
      } else {
        const response = await templateApi.create(scheduleData);
        const newScheduleId = response.data.id;

        for (const pending of pendingNCSUsers) {
          try {
            await templateStaffApi.add(newScheduleId, pending.request);
          } catch (err) {
            console.error(`Failed to add staff ${pending.callsign}:`, err);
          }
        }

        if (scheduleType === 'one_time') {
          try {
            // The start-time field is independent of the lobby toggle - it's
            // the net's actual scheduled start regardless of whether auto-lobby
            // is on, same as Daily/Weekly/Monthly's time field.
            const overridePayload = oneTimeScheduledStartTime
              ? { scheduled_start_time: new Date(oneTimeScheduledStartTime).toISOString() }
              : undefined;
            const netResponse = await templateApi.createNetFromTemplate(newScheduleId, overridePayload);
            navigate(`/nets/${netResponse.data.id}`);
            return;
          } catch (err) {
            console.error('Failed to auto-create net:', err);
          }
        }
        navigate('/scheduler');
      }
    } catch (error: any) {
      console.error('Failed to save schedule:', error);
      if (error.response?.data?.detail?.code === 'schedule_requirements_not_met') {
        setEarlyAccessMessage(getErrorMessage(error, 'You do not meet the requirements to create schedules yet.'));
        return;
      }
      setBlockingAlert({
        open: true,
        message: getErrorMessage(error, 'Failed to save Schedule'),
        title: 'Cannot Create Schedule',
        severity: 'error',
      });
    }
  };

  // ---- Context value ----
  const contextValue: CreateScheduleContextValue = {
    isEdit, scheduleId, currentUser, timezoneAbbr,
    name, setName, description, setDescription, infoUrl, setInfoUrl, streamUrl, setStreamUrl, logoUrl, setLogoUrl,
    script, setScript, announcements, setAnnouncements,
    ics309Enabled, setIcs309Enabled,
    ics309HideMutedStations, setIcs309HideMutedStations,
    mobilePrioritySort, setMobilePrioritySort,
    propagationLoggingEnabled, setPropagationLoggingEnabled,
    selfCanHearEnabled, setSelfCanHearEnabled,
    coverageExcludedFrequencyIds, setCoverageExcludedFrequencyIds,
    authenticated, setAuthenticated,
    trafficEnabled, setTrafficEnabled,
    trafficFormTypes, setTrafficFormTypes,
    trafficStripFormType, setTrafficStripFormType,
    trafficStripTemplate, setTrafficStripTemplate,
    chatGracePeriodEnabled, setChatGracePeriodEnabled,
    chatGracePeriodMinutes, setChatGracePeriodMinutes,
    selfCheckinEnabled, setSelfCheckinEnabled,
    participantsOnly, setParticipantsOnly,
    distributionList, setDistributionList,
    autoLobbyEnabled, setAutoLobbyEnabled,
    autoLobbyMinutes, setAutoLobbyMinutes,
    autoCloseEnabled, setAutoCloseEnabled,
    autoCloseAfterMinutes, setAutoCloseAfterMinutes,
    oneTimeScheduledStartTime, setOneTimeScheduledStartTime,
    topicOfWeekEnabled, setTopicOfWeekEnabled, topicOfWeekPrompt, setTopicOfWeekPrompt,
    pollEnabled, setPollEnabled, pollQuestion, setPollQuestion,
    isActive, setIsActive,
    ownerId, setOwnerId, originalOwnerId, setOriginalOwnerId,
    scheduleType, setScheduleType, originalScheduleType, setOriginalScheduleType,
    scheduleConfig, setScheduleConfig,
    fifthWeekUserId, setFifthWeekUserId,
    fifthWeekCallsign, setFifthWeekCallsign,
    selectedFrequencyIds, setSelectedFrequencyIds,
    ics205Enabled, setIcs205Enabled,
    channelPlan, setChannelPlan,
    ics205SpecialInstructions, setIcs205SpecialInstructions,
    fieldConfig, setFieldConfig,
    pendingNCSUsers, setPendingNCSUsers,
    frequencies, setFrequencies,
    fieldDefinitions,
    users,
    staff, setStaff,
    rotationMembers, setRotationMembers,
    showToast: (message: string) => setToastMessage(message),
    featureSections: {
      loaded: !isEdit || scheduleLoaded,
      expanded: featureSectionsExpanded,
      setExpanded: setFeatureSectionsExpanded,
    },
  };

  // Types with no recurrence read as a net, not a schedule, in titles and buttons
  const isNetType = scheduleType === 'ad_hoc' || scheduleType === 'one_time' || scheduleType === 'demo';

  return (
    <CreateScheduleContext.Provider value={contextValue}>
      <Container maxWidth="md" sx={{ mt: 4, mb: 4, pb: 12 }}>
        <Paper sx={{ p: { xs: 2, sm: 3 } }}>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', mb: 1 }}>
            <Typography variant="h4" component="h1">
              {isEdit
                ? (isNetType ? 'Edit Net' : 'Edit Schedule')
                : (isNetType ? 'Create Net' : 'Create Schedule')}
            </Typography>
            <Typography variant="caption" sx={{
              color: "text.secondary"
            }}>
              Times in {Intl.DateTimeFormat().resolvedOptions().timeZone}
            </Typography>
          </Box>

          <Box sx={{ borderBottom: 1, borderColor: 'divider', mt: 2 }}>
            <ScrollableTabs
              value={activeTab}
              onChange={(_, newValue) => setActiveTab(newValue)}
            >
              {SCHEDULE_TABS.map((label) => <Tab key={label} label={label} />)}
            </ScrollableTabs>
          </Box>

          <Box component="form" onSubmit={handleSubmit}>
            {/* ========== TAB 0: BASIC INFO ========== */}
            <TabPanel value={activeTab} index={0}>
              <BasicInfoTab teamField={activityTeam.field} />
            </TabPanel>

            {/* ========== TAB 1: SCHEDULE CONFIGURATION ========== */}
            <TabPanel value={activeTab} index={1}>
              <ScheduleTab />
            </TabPanel>

            {/* ========== TAB 2: NET STAFF ========== */}
            <TabPanel value={activeTab} index={2}>
              <StaffRotationTab />
            </TabPanel>

            {/* ========== TAB 3: COMMUNICATION PLAN (FREQUENCIES) ========== */}
            <TabPanel value={activeTab} index={3}>
              <CommunicationPlanTab teamId={activityTeam.teamId} />
            </TabPanel>

            {/* ========== TAB 4: NET SCRIPT ========== */}
            <TabPanel value={activeTab} index={4}>
              <NetScriptTab />
            </TabPanel>

            {/* ========== TAB 5: ANNOUNCEMENTS ========== */}
            <TabPanel value={activeTab} index={5}>
              <AnnouncementsTab />
            </TabPanel>

            {/* ========== TAB 6: CHECK-IN FIELDS ========== */}
            <TabPanel value={activeTab} index={6}>
              <CheckInFieldsTab />
            </TabPanel>

            {/* ========== TAB 7: REPORTS ========== */}
            {/* Closing email sections, shared with the net form. A schedule
                has no sites of its own, so has_sites is always false. */}
            <TabPanel value={activeTab} index={7}>
              <ReportsPanel
                reportSections={reportSections}
                setReportSections={setReportSections}
                features={{
                  ics309_enabled: ics309Enabled,
                  topic_of_week_enabled: topicOfWeekEnabled,
                  poll_enabled: pollEnabled,
                  propagation_logging_enabled: propagationLoggingEnabled,
                  has_sites: false,
                  traffic_enabled: trafficEnabled,
                }}
                previewTarget={scheduleId ? { kind: 'schedule', id: Number(scheduleId) } : null}
              />
            </TabPanel>

            {/* ========== NAVIGATION BUTTONS ========== */}
            <FormWizardFooter
              onCancel={() => navigate('/scheduler')}
              onPrevious={activeTab > 0 ? () => setActiveTab(activeTab - 1) : undefined}
              onNext={activeTab < LAST_TAB ? handleNextTab : undefined}
            >
              <Button
                type="submit"
                variant="contained"
                color="primary"
                disabled={isTransitioning || !name || selectedFrequencyIds.length === 0}
                startIcon={<SaveIcon />}
              >
                {isEdit ? 'Save Changes' : (isNetType ? 'Create Net' : 'Create Schedule')}
              </Button>
            </FormWizardFooter>
          </Box>
        </Paper>

        {/* ========== BLOCKING ALERT FOR ERRORS ========== */}
        <BlockingAlert
          open={blockingAlert.open}
          onClose={() => { setBlockingAlert({ ...blockingAlert, open: false }); leaveIfRefusedOnOpen(); }}
          message={blockingAlert.message}
          title={blockingAlert.title}
          severity={blockingAlert.severity}
        />

        {/* ========== EARLY ACCESS REQUEST ========== */}
        {/* Shows when creating is refused for account age or nets attended,
            as the page opens or on save */}
        <EarlyAccessRequestDialog
          open={earlyAccessMessage !== null}
          onClose={() => { setEarlyAccessMessage(null); leaveIfRefusedOnOpen(); }}
          message={earlyAccessMessage ?? ''}
        />

        {/* Toast for locked check-in field clicks */}
        <Snackbar
          open={!!toastMessage}
          autoHideDuration={4000}
          onClose={() => setToastMessage('')}
          anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
        >
          <Alert onClose={() => setToastMessage('')} severity="info" sx={{ width: '100%' }}>
            {toastMessage}
          </Alert>
        </Snackbar>
      </Container>
    </CreateScheduleContext.Provider>
  );
};

export default CreateSchedule;
