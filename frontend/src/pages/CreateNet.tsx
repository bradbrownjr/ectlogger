import { parseUtc } from '../utils/dateUtils';
import React, { useState, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Container,
  Paper,
  Typography,
  Box,
  Button,
  Tab,
  Alert,
  Snackbar,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
} from '@mui/material';
import ScrollableTabs from '../components/shared/ScrollableTabs';
import SaveIcon from '@mui/icons-material/Save';
import { netApi, frequencyApi, userApi, templateApi , coverageSiteApi } from '../services/api';
import api from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import { useAuth } from '../contexts/AuthContext';
import { CreateNetContext, CreateNetContextValue, NetUser } from '../contexts/CreateNetContext';
import { FrequencyItem } from '../components/forms/CommunicationPlanPanel';
import { FieldDefinitionItem, FieldConfigEntry } from '../components/forms/CheckInFieldsPanel';
import { useActivityTeam } from '../hooks/useActivityTeam';
import BasicInfoTab from '../components/create-net/BasicInfoTab';
import NCSStaffTab from '../components/create-net/NCSStaffTab';
import { SiteDraft, draftsToPayload, siteToDraft } from '../utils/siteDrafts';
import CommunicationPlanPanel from '../components/forms/CommunicationPlanPanel';
import NetScriptPanel from '../components/forms/NetScriptPanel';
import AnnouncementsPanel from '../components/forms/AnnouncementsPanel';
import MarkdownRender from '../components/shared/MarkdownRender';
import CheckInFieldsPanel from '../components/forms/CheckInFieldsPanel';
import FormWizardFooter from '../components/forms/FormWizardFooter';
import ReportsPanel from '../components/forms/ReportsPanel';
import type { FeatureSectionExpansion } from '../utils/netFeatureSections';
import { ChannelPlanEntry, channelPlanPayload, syncChannelPlan } from '../utils/channelPlan';

// Tab order. Next walks through every tab, so it is derived from this list
// rather than a literal (until 2026-11-14 Next stopped at Announcements and
// Check-In Fields could only be reached by clicking its tab).
const NET_TABS = ['Basic Info', 'Net Staff', 'Communication Plan', 'Net Script', 'Announcements', 'Check-In Fields', 'Reports'];
const LAST_TAB = NET_TABS.length - 1;

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

function TabPanel({ children, value, index, ...other }: TabPanelProps) {
  return (
    <div
      role="tabpanel"
      hidden={value !== index}
      id={`net-tabpanel-${index}`}
      aria-labelledby={`net-tab-${index}`}
      {...other}
    >
      {value === index && <Box sx={{ py: 3 }}>{children}</Box>}
    </div>
  );
}

const CreateNet: React.FC = () => {
  const { netId } = useParams<{ netId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();

  const isEditMode = !!netId;
  // Edit Net's own use of a frequency doesn't stop whoever added it from fixing it
  const frequencyContext = netId ? { net_id: parseInt(netId) } : undefined;

  // ---- UI state ----
  const [activeTab, setActiveTab] = useState(0);
  const [toastOpen, setToastOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState('');
  const [toastSeverity, setToastSeverity] = useState<'info' | 'success' | 'error' | 'warning'>('info');
  const [saveToScheduleConfirmOpen, setSaveToScheduleConfirmOpen] = useState(false);
  const [savingToSchedule, setSavingToSchedule] = useState(false);
  // The net's own status, fetched alongside its other fields. Used only to
  // show the closed/archived notice below -- nothing here is status-gated.
  const [netStatus, setNetStatus] = useState<string | null>(null);
  // Edit mode: true once the net's own settings have loaded (or failed to),
  // so Basic Info decides which feature sections start open from real data.
  const [netLoaded, setNetLoaded] = useState(false);
  const [featureSectionsExpanded, setFeatureSectionsExpanded] = useState<FeatureSectionExpansion | null>(null);

  // ---- Core form fields ----
  const [name, setName] = useState('');
  const activityTeam = useActivityTeam();
  const [description, setDescription] = useState('');
  const [infoUrl, setInfoUrl] = useState('');
  const [streamUrl, setStreamUrl] = useState('');
  const [logoUrl, setLogoUrl] = useState<string | null>(null);
  const [script, setScript] = useState('');
  const [announcements, setAnnouncements] = useState('');

  // ---- Feature toggles ----
  const [ics309Enabled, setIcs309Enabled] = useState(false);
  const [ics309HideMutedStations, setIcs309HideMutedStations] = useState(true);
  const [propagationLoggingEnabled, setPropagationLoggingEnabled] = useState(false);
  const [selfCanHearEnabled, setSelfCanHearEnabled] = useState(true);
  const [coverageExcludedFrequencyIds, setCoverageExcludedFrequencyIds] = useState<number[]>([]);
  // Coverage drill sites (net only), and the list as loaded, so saving only
  // touches them when they changed.
  const [coverageSites, setCoverageSites] = useState<SiteDraft[]>([]);
  const [loadedCoverageSites, setLoadedCoverageSites] = useState<string>('[]');
  const [authenticated, setAuthenticated] = useState(false);
  // Assisted Traffic Handling. Opt-in like the two above; an empty
  // trafficFormTypes means "offer every form type", not "none".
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
  // Auto-open lobby: inherited from the schedule when the net was created, and
  // overridable here for this net alone. Off by default.
  const [autoLobbyEnabled, setAutoLobbyEnabled] = useState(false);
  const [autoLobbyMinutes, setAutoLobbyMinutes] = useState(15);
  // Auto-close on inactivity: closes this net on its own once it's been
  // quiet (no check-in/recheck/chat) past the chosen threshold. Off by
  // default -- a long SKYWARN/ARES activation can legitimately go hours
  // between check-ins.
  const [autoCloseEnabled, setAutoCloseEnabled] = useState(false);
  const [autoCloseAfterMinutes, setAutoCloseAfterMinutes] = useState(120);

  // ---- Community net features ----
  const [topicOfWeekEnabled, setTopicOfWeekEnabled] = useState(false);
  const [topicOfWeekPrompt, setTopicOfWeekPrompt] = useState('');
  const [topicHistory, setTopicHistory] = useState<string[]>([]);
  const [pollEnabled, setPollEnabled] = useState(false);
  const [pollQuestion, setPollQuestion] = useState('');

  // ---- Scheduled start time (countdown timer) ----
  const [scheduledStartTime, setScheduledStartTime] = useState('');

  // ---- Actual start/end time (staff correction, once the net has run) ----
  const [startedAt, setStartedAt] = useState('');
  const [closedAt, setClosedAt] = useState('');

  // ---- Template reference ----
  const [templateId, setTemplateId] = useState<number | null>(null);
  // The schedule's own standing announcements (NetTemplate.announcements),
  // edited on the Announcements tab alongside this net's Notes. null until
  // loaded, so a failed load never saves a blank over the schedule's text.
  const [scheduleName, setScheduleName] = useState('');
  const [scheduleAnnouncements, setScheduleAnnouncements] = useState<string | null>(null);
  const [savedScheduleAnnouncements, setSavedScheduleAnnouncements] = useState<string | null>(null);
  const [canEditSchedule, setCanEditSchedule] = useState(false);

  // ---- Frequencies ----
  const [frequencies, setFrequencies] = useState<FrequencyItem[]>([]);
  const [selectedFrequencyIds, setSelectedFrequencyIds] = useState<number[]>([]);

  // ---- Build an ICS-205 (Communication Plan tab) ----
  // The plan follows the frequency selection: a selected frequency joins
  // the end, an unselected one drops off (utils/channelPlan.ts).
  const [ics205Enabled, setIcs205Enabled] = useState(false);
  const [channelPlan, setChannelPlan] = useState<ChannelPlanEntry[]>([]);
  const [ics205SpecialInstructions, setIcs205SpecialInstructions] = useState('');
  useEffect(() => {
    setChannelPlan((plan) => syncChannelPlan(plan, selectedFrequencyIds));
  }, [selectedFrequencyIds]);

  // ---- Reports tab ----
  // Closing email and report page sections; null keeps the default sections
  // (utils/reportSections.ts). Stays null on save unless a switch is changed.
  const [reportSections, setReportSections] = useState<string[] | null>(null);

  // ---- Check-in fields ----
  const [fieldDefinitions, setFieldDefinitions] = useState<FieldDefinitionItem[]>([]);
  const [fieldConfig, setFieldConfig] = useState<Record<string, FieldConfigEntry>>({});

  // ---- NCS staff ----
  const [users, setUsers] = useState<NetUser[]>([]);
  const [pendingNCSUsers, setPendingNCSUsers] = useState<NetUser[]>([]);

  // ---- Data loading ----
  useEffect(() => {
    fetchFrequencies();
    fetchFieldDefinitions();
    fetchUsers();
  }, []);

  useEffect(() => {
    if (netId && fieldDefinitions.length > 0) {
      fetchNetData();
    }
  }, [netId, fieldDefinitions]);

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
      response.data.forEach((field: FieldDefinitionItem) => {
        defaultConfig[field.name] = { enabled: field.default_enabled, required: field.default_required };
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

  const fetchNetData = async () => {
    if (!netId) return;
    try {
      const response = await netApi.get(parseInt(netId));
      const net = response.data;
      setNetStatus(net.status);
      setName(net.name);
      activityTeam.load(net.team ?? null, net.team_only || false);
      setDescription(net.description || '');
      setInfoUrl(net.info_url || '');
      setStreamUrl(net.stream_url || '');
      setLogoUrl(net.logo_url || null);
      setScript(net.script || '');
      setAnnouncements(net.announcements || '');
      setIcs309Enabled(net.ics309_enabled || false);
      setIcs309HideMutedStations(net.ics309_hide_muted_stations !== false);
      setPropagationLoggingEnabled(net.propagation_logging_enabled || false);
      setAuthenticated(net.authenticated || false);
      setSelfCanHearEnabled(net.self_can_hear_enabled !== false);
      setCoverageExcludedFrequencyIds(net.coverage_excluded_frequency_ids || []);
      try {
        const sitesRes = await coverageSiteApi.listSites(parseInt(netId));
        const drafts = sitesRes.data.map(siteToDraft);
        setCoverageSites(drafts);
        setLoadedCoverageSites(JSON.stringify(draftsToPayload(drafts)));
      } catch (error) {
        console.error('Failed to load coverage sites:', error);
      }
      setTrafficEnabled(net.traffic_enabled || false);
      setTrafficFormTypes(net.traffic_form_types || []);
      setTrafficStripFormType(net.traffic_strip_form_type || '');
      setTrafficStripTemplate(net.traffic_strip_template || '');
      setMobilePrioritySort(net.mobile_priority_sort !== false);
      const grace = net.chat_grace_period_minutes;
      setChatGracePeriodEnabled(!!grace);
      if (grace) setChatGracePeriodMinutes(grace);
      setSelfCheckinEnabled(net.self_checkin_enabled !== false);
      setParticipantsOnly(net.participants_only || false);
      setDistributionList(net.distribution_list || '');
      const autoLobby = net.auto_lobby_minutes;
      setAutoLobbyEnabled(!!autoLobby);
      if (autoLobby) setAutoLobbyMinutes(autoLobby);
      const autoClose = net.auto_close_after_minutes;
      setAutoCloseEnabled(!!autoClose);
      if (autoClose) setAutoCloseAfterMinutes(autoClose);
      setTopicOfWeekEnabled(net.topic_of_week_enabled || false);
      setTopicOfWeekPrompt(net.topic_of_week_prompt || '');
      if (net.template_id) {
        setTemplateId(net.template_id);
        loadTopicHistory(net.template_id);
        loadScheduleAnnouncements(net.template_id);
      }
      setPollEnabled(net.poll_enabled || false);
      setPollQuestion(net.poll_question || '');
      setReportSections(net.report_sections ?? null);
      setIcs205Enabled(!!net.ics205_enabled);
      setChannelPlan(net.channel_plan || []);
      setIcs205SpecialInstructions(net.ics205_special_instructions || '');
      // Convert UTC from server to local datetime-local format.
      if (net.scheduled_start_time) {
        const dt = parseUtc(net.scheduled_start_time);
        const tzOffset = dt.getTimezoneOffset() * 60000;
        const localDt = new Date(dt.getTime() - tzOffset);
        setScheduledStartTime(localDt.toISOString().slice(0, 16));
      }
      // Actual start/end times (only set once the net has gone active).
      // Reuses the same UTC-to-local conversion as scheduled_start_time above.
      const toLocalDateTime = (isoStr?: string) => {
        if (!isoStr) return '';
        const dt = parseUtc(isoStr);
        const tzOffset = dt.getTimezoneOffset() * 60000;
        return new Date(dt.getTime() - tzOffset).toISOString().slice(0, 16);
      };
      setStartedAt(toLocalDateTime(net.started_at));
      setClosedAt(toLocalDateTime(net.closed_at));
      setSelectedFrequencyIds(net.frequencies.map((f: FrequencyItem) => f.id!));
      if (net.field_config) {
        const mergedConfig: Record<string, FieldConfigEntry> = {};
        fieldDefinitions.forEach((field) => {
          mergedConfig[field.name] = net.field_config[field.name] || {
            enabled: field.default_enabled,
            required: field.default_required,
          };
        });
        setFieldConfig(mergedConfig);
      }
    } catch (error) {
      console.error('Failed to fetch net:', error);
      alert('Failed to load net data');
    } finally {
      setNetLoaded(true);
    }
  };

  const loadScheduleAnnouncements = async (templateIdToLoad: number) => {
    try {
      const response = await templateApi.get(templateIdToLoad);
      setScheduleName(response.data.name || '');
      setScheduleAnnouncements(response.data.announcements || '');
      setSavedScheduleAnnouncements(response.data.announcements || '');
      setCanEditSchedule(!!response.data.can_manage);
    } catch (error) {
      console.error('Failed to load schedule announcements:', error);
    }
  };

  const loadTopicHistory = async (templateIdToLoad: number) => {
    try {
      const response = await api.get(`/templates/${templateIdToLoad}/topic-history`);
      setTopicHistory(response.data.map((entry: any) => entry.topic));
    } catch (error) {
      console.error('Error loading topic history:', error);
    }
  };

  // ---- Helpers ----
  const showToast = (message: string, severity: 'info' | 'success' | 'error' | 'warning' = 'info') => {
    setToastMessage(message);
    setToastSeverity(severity);
    setToastOpen(true);
  };

  const canProceedFromTab = (tab: number): boolean => {
    if (tab === 0) return name.trim().length > 0;
    if (tab === 2) return selectedFrequencyIds.length > 0;
    return true;
  };

  // ---- Submit handlers ----
  // Every setting a net shares with its schedule, in one place so "Save for
  // this Net" and "Save to Schedule" can't drift apart. Until 2026-09-27 each
  // built its own list: Save to Schedule sent this net's one-night Notes as
  // the schedule's announcements (wiping them, since Notes start blank) and
  // left out the chat, mobile-sort and self check-in settings.
  const buildSharedSettings = () => ({
    name,
    description,
    info_url: infoUrl || null,
    stream_url: streamUrl || null,
    script,
    frequency_ids: selectedFrequencyIds,
    field_config: fieldConfig,
    ics309_enabled: ics309Enabled,
    ics309_hide_muted_stations: ics309HideMutedStations,
    propagation_logging_enabled: propagationLoggingEnabled,
    self_can_hear_enabled: selfCanHearEnabled,
    // Only exclusions among the frequencies still on the net.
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
    auto_lobby_minutes: autoLobbyEnabled ? autoLobbyMinutes : null,
    auto_close_after_minutes: autoCloseEnabled ? autoCloseAfterMinutes : null,
    topic_of_week_enabled: topicOfWeekEnabled,
    poll_enabled: pollEnabled,
    poll_question: pollQuestion || null,
    report_sections: reportSections,
    ics205_enabled: ics205Enabled,
    ics205_special_instructions: ics205SpecialInstructions.trim() || null,
    channel_plan: channelPlanPayload(syncChannelPlan(channelPlan, selectedFrequencyIds)),
  });

  // Sites save separately from the net (PUT /nets/{id}/coverage-sites),
  // after it, since a new net has no id until it's created. Skipped when
  // nothing changed, so an edit never rewrites them needlessly.
  const saveCoverageSites = async (id: number) => {
    const payload = draftsToPayload(coverageSites, activityTeam.teamId);
    if (JSON.stringify(payload) === loadedCoverageSites) return;
    await coverageSiteApi.saveSites(id, payload);
  };

  // The net's own settings: the shared ones plus its one-night Notes, start
  // time and topic. The topic of the week is this occurrence's question, so
  // Save to Schedule never sends it: until 2026-11-08 it did, the schedule's
  // default became that night's question, and every later net started with
  // last week's topic (ME Dirigo Net, net 157). A schedule's standing
  // default is set in the schedule's own editor. The team and Team only are
  // this net's too: the schedule's team is set on the schedule.
  const buildNetPayload = () => ({
    ...activityTeam.payload,
    ...buildSharedSettings(),
    announcements,
    topic_of_week_prompt: topicOfWeekPrompt || null,
    scheduled_start_time: scheduledStartTime ? new Date(scheduledStartTime).toISOString() : null,
  });

  // Edit mode: save this net (and its sites). Shared by both save buttons.
  const saveThisNet = async (): Promise<number> => {
    const response = await netApi.update(parseInt(netId!), buildNetPayload());
    await saveCoverageSites(response.data.id);
    return response.data.id;
  };

  const handleCreateNet = async () => {
    try {
      const payload = buildNetPayload();

      if (isEditMode) {
        // Save the schedule's announcements first if they were changed here.
        if (templateId && canEditSchedule && scheduleAnnouncements !== null
            && scheduleAnnouncements !== savedScheduleAnnouncements) {
          await templateApi.update(templateId, { announcements: scheduleAnnouncements });
          setSavedScheduleAnnouncements(scheduleAnnouncements);
        }
        navigate(`/nets/${await saveThisNet()}`);
      } else {
        const response = await netApi.create(payload);
        const newNetId = response.data.id;
        await saveCoverageSites(newNetId);
        for (const ncsUser of pendingNCSUsers) {
          try {
            await api.post(`/nets/${newNetId}/roles?user_id=${ncsUser.id}&role=NCS`);
          } catch (error) {
            console.error(`Failed to assign NCS role to ${ncsUser.callsign}:`, error);
          }
        }
        navigate(`/nets/${newNetId}`);
      }
    } catch (error: any) {
      console.error('Failed to save net:', error);
      alert(getErrorMessage(error, 'Failed to save net'));
    }
  };

  // Saves the schedule AND this net. Until 2026-10-22 it saved the schedule
  // only, so a manager who turned on the lobby here and clicked it found the
  // net they were editing unchanged (net 137, a one-time schedule that will
  // never create another net).
  const handleSaveToSchedule = async () => {
    if (!templateId) return;
    setSavingToSchedule(true);
    try {
      await templateApi.update(templateId, {
        ...buildSharedSettings(),
        // The schedule's own announcements, never this net's Notes.
        ...(scheduleAnnouncements !== null ? { announcements: scheduleAnnouncements } : {}),
      });
      if (scheduleAnnouncements !== null) setSavedScheduleAnnouncements(scheduleAnnouncements);
      const savedNetId = await saveThisNet();
      setSaveToScheduleConfirmOpen(false);
      navigate(`/nets/${savedNetId}`);
    } catch (error: any) {
      const status = error?.response?.status;
      if (status === 403) {
        showToast(getErrorMessage(error, "You don't have permission to edit this schedule."), 'error');
      } else {
        console.error('Failed to save to schedule:', error);
        showToast(getErrorMessage(error, 'Failed to save changes to the schedule.'), 'error');
      }
    } finally {
      setSavingToSchedule(false);
    }
  };

  // Correct the actual start/end times (saved on their own, independent of
  // the main form save)
  const handleSaveTimes = async () => {
    if (!netId) return;
    try {
      const updateData: { started_at?: string; closed_at?: string } = {};
      if (startedAt) updateData.started_at = new Date(startedAt).toISOString();
      if (closedAt) updateData.closed_at = new Date(closedAt).toISOString();
      await netApi.update(parseInt(netId), updateData);
      showToast('Net times updated', 'success');
    } catch (error: any) {
      console.error('Failed to update net times:', error);
      showToast(getErrorMessage(error, 'Failed to update net times'), 'error');
    }
  };

  // ---- Context value ----
  const contextValue: CreateNetContextValue = {
    netId,
    isEditMode,
    currentUser: user,
    name, setName,
    description, setDescription,
    infoUrl, setInfoUrl,
    streamUrl, setStreamUrl,
    logoUrl, setLogoUrl,
    script, setScript,
    announcements, setAnnouncements,
    ics309Enabled, setIcs309Enabled,
    ics309HideMutedStations, setIcs309HideMutedStations,
    propagationLoggingEnabled, setPropagationLoggingEnabled,
    selfCanHearEnabled, setSelfCanHearEnabled,
    coverageSites, setCoverageSites,
    authenticated, setAuthenticated,
    trafficEnabled, setTrafficEnabled,
    trafficFormTypes, setTrafficFormTypes,
    trafficStripFormType, setTrafficStripFormType,
    trafficStripTemplate, setTrafficStripTemplate,
    mobilePrioritySort, setMobilePrioritySort,
    chatGracePeriodEnabled, setChatGracePeriodEnabled,
    chatGracePeriodMinutes, setChatGracePeriodMinutes,
    selfCheckinEnabled, setSelfCheckinEnabled,
    participantsOnly, setParticipantsOnly,
    distributionList, setDistributionList,
    autoLobbyEnabled, setAutoLobbyEnabled,
    autoLobbyMinutes, setAutoLobbyMinutes,
    autoCloseEnabled, setAutoCloseEnabled,
    autoCloseAfterMinutes, setAutoCloseAfterMinutes,
    topicOfWeekEnabled, setTopicOfWeekEnabled,
    topicOfWeekPrompt, setTopicOfWeekPrompt,
    pollEnabled, setPollEnabled,
    pollQuestion, setPollQuestion,
    scheduledStartTime, setScheduledStartTime,
    startedAt, setStartedAt,
    closedAt, setClosedAt,
    onSaveTimes: handleSaveTimes,
    frequencies, setFrequencies: setFrequencies as React.Dispatch<React.SetStateAction<FrequencyItem[]>>,
    selectedFrequencyIds, setSelectedFrequencyIds,
    ics205Enabled, setIcs205Enabled,
    channelPlan, setChannelPlan,
    ics205SpecialInstructions, setIcs205SpecialInstructions,
    fieldDefinitions,
    fieldConfig, setFieldConfig,
    users,
    pendingNCSUsers, setPendingNCSUsers,
    topicHistory,
    templateId,
    showToast,
    featureSections: {
      loaded: !isEditMode || netLoaded,
      expanded: featureSectionsExpanded,
      setExpanded: setFeatureSectionsExpanded,
    },
  };

  // ---- Render ----
  return (
    <CreateNetContext.Provider value={contextValue}>
      <Container maxWidth="lg" sx={{ mt: 4, mb: 4, pb: 12 }}>
        <Paper sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography variant="h4" component="h1" gutterBottom>
            {isEditMode ? 'Edit Net' : 'Create New Net'}
          </Typography>

          {/* Shown once, above the tabs, so it's visible no matter which tab an
              editor lands on -- editing a closed/archived net is allowed (a typo
              or a wrong setting still needs fixing), but its log and any
              close-out notifications already went out, so a change here updates
              the record only. */}
          {isEditMode && (netStatus === 'closed' || netStatus === 'archived') && (
            <Alert severity="info" sx={{ mb: 2 }}>
              This net is {netStatus}, and its log has already gone out to anyone subscribed.
              Changes made here update the record for future reference only — they won't be
              re-sent or re-triggered.
            </Alert>
          )}

          <Box sx={{ borderBottom: 1, borderColor: 'divider' }}>
            <ScrollableTabs
              value={activeTab}
              onChange={(_, newValue) => setActiveTab(newValue)}
              aria-label="net configuration tabs"
            >
              {NET_TABS.map((label) => <Tab key={label} label={label} />)}
            </ScrollableTabs>
          </Box>

          {/* ========== TAB 0: BASIC INFO ========== */}
          <TabPanel value={activeTab} index={0}>
            <BasicInfoTab teamField={activityTeam.field} />
          </TabPanel>

          {/* ========== TAB 1: NET STAFF ========== */}
          <TabPanel value={activeTab} index={1}>
            <NCSStaffTab />
          </TabPanel>

          {/* ========== TAB 2: COMMUNICATION PLAN ========== */}
          <TabPanel value={activeTab} index={2}>
            <CommunicationPlanPanel
              teamId={activityTeam.teamId}
              frequencies={frequencies}
              setFrequencies={setFrequencies as React.Dispatch<React.SetStateAction<FrequencyItem[]>>}
              selectedFrequencyIds={selectedFrequencyIds}
              setSelectedFrequencyIds={setSelectedFrequencyIds}
              context={frequencyContext}
              coverageExcludedFrequencyIds={propagationLoggingEnabled ? coverageExcludedFrequencyIds : undefined}
              setCoverageExcludedFrequencyIds={propagationLoggingEnabled ? setCoverageExcludedFrequencyIds : undefined}
              ics205={{
                enabled: ics205Enabled, setEnabled: setIcs205Enabled,
                plan: channelPlan, setPlan: setChannelPlan,
                specialInstructions: ics205SpecialInstructions, setSpecialInstructions: setIcs205SpecialInstructions,
                // Edit Net only: the net's saved ICS-205
                openLink: isEditMode ? `/nets/${netId}/ics205` : undefined,
              }}
            />
          </TabPanel>

          {/* ========== TAB 3: NET SCRIPT ========== */}
          <TabPanel value={activeTab} index={3}>
            <NetScriptPanel script={script} setScript={setScript} />
          </TabPanel>

          {/* ========== TAB 4: ANNOUNCEMENTS ========== */}
          {/* Two different texts, labelled apart: the schedule's standing
              announcements (shown on every net from it, and on the Schedule
              page) and this net's own one-night Notes. */}
          <TabPanel value={activeTab} index={4}>
            {/* Shows for a net from a schedule, once the schedule has loaded */}
            {templateId && scheduleAnnouncements !== null && (
              <Box sx={{ mb: 4 }}>
                <Typography variant="h6" gutterBottom>
                  Announcements{scheduleName ? ` (every net from ${scheduleName})` : ''}
                </Typography>
                <Typography
                  variant="body2"
                  sx={{
                    color: "text.secondary",
                    mb: 2
                  }}>
                  {canEditSchedule
                    ? 'Saved to the schedule, so every net from it and the Schedule page show the same text.'
                    : 'Set on the schedule. Only its managers and staff can change it.'}
                </Typography>
                {canEditSchedule ? (
                  <AnnouncementsPanel
                    announcements={scheduleAnnouncements}
                    setAnnouncements={setScheduleAnnouncements}
                    rows={12}
                    footerCaption={`${scheduleAnnouncements.length} characters • Supports Markdown formatting`}
                  />
                ) : (
                  <MarkdownRender
                    content={scheduleAnnouncements}
                    emptyText="No schedule announcements have been defined."
                    variant="colored"
                  />
                )}
              </Box>
            )}

            <Typography variant="h6" gutterBottom>
              {templateId ? 'Notes for this net only' : 'Notes'}
            </Typography>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mb: 2
              }}>
              Anything specific to this one net. Everyone viewing the net sees them under Notes.
            </Typography>
            <AnnouncementsPanel
              announcements={announcements}
              setAnnouncements={setAnnouncements}
              rows={8}
              footerCaption={`${announcements.length} characters • Supports Markdown formatting`}
            />
          </TabPanel>

          {/* ========== TAB 5: CHECK-IN FIELDS ========== */}
          <TabPanel value={activeTab} index={5}>
            <Typography variant="h6" gutterBottom>Check-In Fields</Typography>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mb: 3
              }}>
              Configure which fields are available during check-in. Callsign is always required.
              Check "Enabled" to show the field, and "Required" to make it mandatory.
            </Typography>
            <CheckInFieldsPanel
              fieldDefinitions={fieldDefinitions}
              fieldConfig={fieldConfig}
              setFieldConfig={setFieldConfig}
              pollEnabled={pollEnabled}
              topicOfWeekEnabled={topicOfWeekEnabled}
              showToast={showToast}
            />
          </TabPanel>

          {/* ========== TAB 6: REPORTS ========== */}
          {/* Closing email sections, shared with the schedule form */}
          <TabPanel value={activeTab} index={6}>
            <ReportsPanel
              reportSections={reportSections}
              setReportSections={setReportSections}
              features={{
                ics309_enabled: ics309Enabled,
                topic_of_week_enabled: topicOfWeekEnabled,
                poll_enabled: pollEnabled,
                propagation_logging_enabled: propagationLoggingEnabled,
                has_sites: draftsToPayload(coverageSites).length > 0,
                traffic_enabled: trafficEnabled,
              }}
              previewTarget={netId ? { kind: 'net', id: parseInt(netId) } : null}
            />
          </TabPanel>

          {/* ========== ACTION BUTTONS ========== */}
          <FormWizardFooter
            cancelLabel="Cancel"
            onCancel={() => navigate(isEditMode ? `/nets/${netId}` : '/dashboard')}
            onPrevious={activeTab > 0 ? () => setActiveTab(activeTab - 1) : undefined}
            onNext={activeTab < LAST_TAB ? () => setActiveTab(activeTab + 1) : undefined}
            nextDisabled={!canProceedFromTab(activeTab)}
            nextHint={
              activeTab === 2 && selectedFrequencyIds.length === 0 ? 'Select at least one frequency to continue'
                : activeTab === 0 && !name.trim() ? 'Enter a net name to continue'
                : null
            }
          >
            {/* Save for this Net: persists changes to the current net only.
                The schedule (template) is left alone so per-session edits
                don't accidentally rewrite the schedule's defaults. */}
            <Button
              variant="contained"
              onClick={handleCreateNet}
              disabled={!name || selectedFrequencyIds.length === 0}
              startIcon={<SaveIcon />}
            >
              {isEditMode ? 'Save for this Net' : 'Create Net'}
            </Button>
            {/* Save to Schedule: only available when editing a net created from a schedule.
                Saves this net and pushes editable fields back to the parent schedule so future nets inherit them.
                Backend enforces permission (owner/admin/staff/rotation). */}
            {isEditMode && templateId && (
              <Button
                variant="contained"
                color="secondary"
                onClick={() => setSaveToScheduleConfirmOpen(true)}
                disabled={!name || selectedFrequencyIds.length === 0 || savingToSchedule}
                startIcon={<SaveIcon />}
              >
                Save to Schedule
              </Button>
            )}
          </FormWizardFooter>
        </Paper>

        {/* ---- Toast notification ---- */}
        <Snackbar
          open={toastOpen}
          autoHideDuration={5000}
          onClose={() => setToastOpen(false)}
          anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
        >
          <Alert onClose={() => setToastOpen(false)} severity={toastSeverity} sx={{ width: '100%' }}>
            {toastMessage}
          </Alert>
        </Snackbar>

        {/* ---- Save to Schedule confirmation dialog ----
            Pushing back to the schedule overwrites that schedule's defaults
            (name, description, frequencies, script, announcements, stream URL,
            field config, ICS-309/topic/poll toggles), so we always confirm. */}
        <Dialog
          open={saveToScheduleConfirmOpen}
          onClose={() => !savingToSchedule && setSaveToScheduleConfirmOpen(false)}
          maxWidth="sm"
          fullWidth
        >
          <DialogTitle>Save this net and its schedule?</DialogTitle>
          <DialogContent>
            <DialogContentText component="div">
              This saves this net, and replaces the schedule's saved defaults
              with the values on this net, including:
              <ul style={{ marginTop: 8, marginBottom: 8 }}>
                <li>Name, description, info URL, stream URL</li>
                <li>Net script and the schedule's announcements (not this net's notes)</li>
                <li>Selected frequencies</li>
                <li>Check-in field configuration</li>
                <li>Check-in, chat, traffic, lobby, and auto-close settings</li>
                <li>ICS-309, Topic of the Week, and Poll settings</li>
                <li>Closing email sections (Reports tab)</li>
              </ul>
              Future nets opened from this schedule will inherit these values.
              This net's topic stays on this net. Net staff/rotation are managed
              separately from the Net Staff dialog and aren't changed here.
            </DialogContentText>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setSaveToScheduleConfirmOpen(false)} disabled={savingToSchedule}>
              Cancel
            </Button>
            <Button
              variant="contained"
              color="secondary"
              onClick={handleSaveToSchedule}
              disabled={savingToSchedule}
              startIcon={<SaveIcon />}
            >
              {savingToSchedule ? 'Saving...' : 'Save to Schedule'}
            </Button>
          </DialogActions>
        </Dialog>
      </Container>
    </CreateNetContext.Provider>
  );
};

export default CreateNet;
