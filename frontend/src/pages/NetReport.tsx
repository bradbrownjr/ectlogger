import RevisionProjected from '../components/netview/RevisionProjected';
import { usePageName } from '../utils/pageTitle';
import EarlierCorrections from '../components/netview/EarlierCorrections';
import RevisionOriginal from '../components/netview/RevisionOriginal';
import { formDate } from '../utils/ics214';
import { liveCount, liveRowNumbers, removedChannels } from '../utils/logRevision';
import { parseRevision, revisionDateInput, revisionFooter } from '../utils/logRevision';
import type { LogRevision } from '../services/api';
import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Box,
  Container,
  Typography,
  Paper,
  Grid,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Chip,
  Button,
  IconButton,
  CircularProgress,
  Alert,
  useTheme,
  Tooltip,
  Dialog,
  AppBar,
  Toolbar,
  Switch,
  FormControlLabel,
} from '@mui/material';
import {
  ArrowBack,
  PictureAsPdf,
  Radio,
  Fullscreen as FullscreenIcon,
  Close as CloseIcon,
  Download as DownloadIcon,
  Image as ImageIcon,
} from '@mui/icons-material';
import { MapContainer, TileLayer, Marker, Popup, Polyline, Tooltip as LeafletTooltip, useMap } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useMappedCheckIns } from '../hooks/useMappedCheckIns';
import { getCheckInMarkerColor, getMarkerRoleIds, buildMarkerLegend } from '../utils/checkInMarkers';
import { createStationMarkerIcon } from '../utils/checkInMarkerIcon';
import { getStatusLabel } from '../components/netview/checkInStatusHelpers';
import { computeDualMapData } from '../utils/dualMap';

// Fix for default marker icons in webpack/vite
import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';
import iconRetina from 'leaflet/dist/images/marker-icon-2x.png';

const DefaultIcon = L.icon({
  iconUrl: icon,
  iconRetinaUrl: iconRetina,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41]
});

L.Marker.prototype.options.icon = DefaultIcon;

// Component to fit map bounds to markers
//
// resizeToken: bump this whenever the map's *container* changes shape (the PNG
// export reshapes the map panes -- see PNG_EXPORT_* below). Leaflet only
// watches window resize, never its own container, so a container that changes
// size leaves the tile layer positioned for the old dimensions: grey gutters
// down the side and clipped edges in the capture. invalidateSize() re-lays the
// tiles, and re-fitting afterwards re-centres the markers for the new aspect.
const FitBounds: React.FC<{ positions: [number, number][]; resizeToken?: number }> = ({ positions, resizeToken }) => {
  const map = useMap();

  useEffect(() => {
    if (positions.length > 0) {
      map.invalidateSize({ animate: false });
      const bounds = L.latLngBounds(positions.map(p => L.latLng(p[0], p[1])));
      // animate: false -- these are static report maps (scroll/zoom already
      // disabled), and an animated pan risks the PDF export's html2canvas
      // snapshot landing mid-transition, where marker/polyline layers can be
      // captured at different points in the animation and appear misaligned.
      map.fitBounds(bounds, { padding: [50, 50], maxZoom: 10, animate: false });
    }
  }, [map, positions, resizeToken]);

  return null;
};

// ========== PNG EXPORT LAYOUT (social-media friendly aspect ratios) ==========
// The graphs and check-in list post as SocialSummaryImages
// (components/report/), a layout of its own rendered off-screen. The map is
// captured from the report itself: on screen it spans the full content width,
// which captured as-is is a roughly 2.5:1 letterbox that feed thumbnails crop,
// so for the PNG only the map block is pinned to a fixed width and aspect
// ratio. None of this affects the on-screen layout or the PDF export.
const PNG_EXPORT_WIDTH_PX = SOCIAL_PAGE_WIDTH_PX;
// Applies to the whole map block (heading + map + legend), not just the map
// pane -- the block is what gets posted, so it's the block that has to be 4:3.
// Achieved with flex rather than pixel maths: the heading and legend take their
// natural height and the map pane absorbs whatever is left, so the ratio holds
// regardless of how tall the text wraps.
const PNG_EXPORT_MAP_ASPECT = '4 / 3';
// Dual-map nets stack their two panes, and are sized by giving each pane a
// fixed height rather than by pinning the block's aspect ratio. The flex
// approach above cannot reach through the panes: they are MUI Grid items, which
// size themselves and don't grow, and that collapsed both panes to 16px. The panes are
// sized so the whole image stays within 4:5 like the summary images: with the
// compact masthead, headings and legend, 600px panes came out at 1:1.56
// (net 15, 2026-09-26); 420px panes land near 1:1.2.
const PNG_EXPORT_DUAL_PANE_HEIGHT_PX = 420;

// Coverage line colors - matches the live overlay in CheckInMap.tsx (kept as
// a local copy rather than a cross-import; this file already duplicates the
// rest of its Leaflet marker/popup setup independently of CheckInMap.tsx).
const COVERAGE_TWO_WAY_COLOR = '#ffab00'; // amber - confirmed both directions
const COVERAGE_ONE_WAY_COLOR = '#616161'; // neutral gray - reported one direction only

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
  AreaChart,
  Area,
} from 'recharts';
import api, { netApi, statisticsApi, checkInApi, channelMarkApi, netRoleApi, canHearApi, coverageSiteApi, templateApi } from '../services/api';
import { ChannelMark, groupStationRows } from '../utils/stationRows';
import { placeChoice, placeChoiceLabel } from '../utils/stationPlace';
import { DETAIL_FIELDS, logColumnValue, logColumns } from '../utils/checkInFields';
import { ncsCreditLine } from '../utils/netLog';
import { chatApi, ChatMessage, formatChatMessageText } from '../api/chat';
import { formatDateTime, formatTimeWithDate, formatReportSpan, formatReportShortDate } from '../utils/dateUtils';
import { getErrorMessage } from '../utils/apiErrors';
import { useAuth } from '../contexts/AuthContext';
import { exportElementToPdf, exportElementToPng, exportToPng } from '../utils/pdfExport';
import { computeCheckInTimeline } from '../utils/checkInTimeline';
import CardActionButton from '../components/CardActionButton';
import ReportPaper, { REPORT_PAPER_PADDING_PX } from '../components/report/ReportPaper';
import { PRINT_PAGE_HEIGHT_WITH_FOOTER, PRINT_PAGE_WIDTH } from '../components/traffic/print/printStyles';
import ReportPageHeader from '../components/report/ReportPageHeader';
import { getScreenReportAccent } from '../components/report/ReportAccent';
import { MAP_TILE_URL, MAP_TILE_ATTRIBUTION, getMapTileClassName } from '../utils/mapTiles';
import ReportMasthead from '../components/report/ReportMasthead';
import ReportFigures from '../components/report/ReportFigures';
import ReportSectionTitle from '../components/report/ReportSectionTitle';
import ReportFooter from '../components/report/ReportFooter';
import SocialSummaryImages, { SocialRosterRow, SOCIAL_PAGE_WIDTH_PX } from '../components/report/SocialSummaryImages';
import CoverageReport, { CanHearReportEntry } from '../components/netview/CoverageReport';
import SiteCoverageView from '../components/netview/SiteCoverageView';
import { CoverageSite, EMPTY_SITE_COVERAGE, SiteCoverageSummary } from '../utils/coverageSites';
import { buildSiteBoard } from '../utils/stationPlace';
import { SiteGroups } from '../components/netview/SitesBoard';
import { netHasSites } from '../components/netview/SiteField';
import { representsText } from '../utils/sectionNet';
import ICS309PrintView, { Ics309LogData } from '../components/traffic/print/ICS309PrintView';
import { checkInTimeText, DRAFT_LOG_NOTICE, isLogHeld } from '../utils/netLog';
import { REPORT_PAGE_SECTIONS, ReportPageSectionId, reportPageAllows } from '../utils/reportSections';
import ExportSectionsDialog from '../components/report/ExportSectionsDialog';
import MarkdownRender from '../components/shared/MarkdownRender';

// ========== INTERFACES ==========

interface Net {
  id: number;
  name: string;
  description: string;
  status: string;
  // Which check-in fields the net turned on (utils/checkInFields.ts)
  field_config?: Record<string, { enabled?: boolean; required?: boolean }>;
  log_held_since?: string | null;
  log_revision?: number | null;
  log_revision_at?: string | null;
  /** Reopened after closing: when the log this one replaces was sent. */
  log_replaces_sent_at?: string | null;
  // Credited NCS callsigns, comma-joined (services/ncs_attribution.py)
  ncs_callsign?: string | null;
  owner_id: number;
  ics309_enabled?: boolean;
  propagation_logging_enabled?: boolean;
  topic_of_week_enabled?: boolean;
  topic_of_week_prompt?: string;
  poll_enabled?: boolean;
  poll_question?: string;
  logo_url?: string | null;
  logo_accent_colors?: string[];
  // The schedule it came from, for the Announcements section
  template_id?: number | null;
  // Net Notes (this net only)
  announcements?: string | null;
  // Closing email / report sections from the Reports tab; null shows all
  // (utils/reportSections.ts)
  report_sections?: string[] | null;
  frequencies: Frequency[];
  started_at?: string;
  closed_at?: string;
  created_at: string;
}

interface TopicResponse {
  callsign: string;
  name: string | null;
  response: string;
}

interface PollResult {
  response: string;
  count: number;
}

interface Frequency {
  id: number;
  frequency?: string;
  mode: string;
  network?: string;
  talkgroup?: string;
  description?: string;
}

interface CheckIn {
  id: number;
  callsign: string;
  name: string;
  location: string;
  status: string;
  is_recheck: boolean;
  checked_in_at: string;
  time_not_recorded?: boolean;
  frequency_id?: number;
  notes?: string;
  relayed_by?: string;
  custom_fields?: Record<string, string>;
  [field: string]: any;
}

interface TimeSeriesDataPoint {
  label: string;
  value: number;
  date: string;
}

interface NetStats {
  net_id: number;
  net_name: string;
  status: string;
  total_check_ins: number;
  unique_callsigns: number;
  rechecks: number;
  duration_minutes: number | null;
  started_at: string | null;
  closed_at: string | null;
  status_counts: Record<string, number>;
  check_ins_by_frequency: Record<string, number>;
  check_ins_timeline: TimeSeriesDataPoint[];
  top_operators: { callsign: string; check_in_count: number; first_check_in: string }[];
}

interface NetRole {
  id: number;
  user_id: number;
  email: string;
  name?: string;
  callsign?: string;
  role: string;
}

// ========== COMPONENT ==========

const NetReport: React.FC = () => {
  const { netId } = useParams<{ netId: string }>();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const revisionParam = searchParams.get('revision');
  const [selectedRevision, setSelectedRevision] = useState<LogRevision | null>(null);
  const theme = useTheme();
  const { user } = useAuth();
  const [net, setNet] = useState<Net | null>(null);
  usePageName(net?.name);
  const [stats, setStats] = useState<NetStats | null>(null);
  const [checkIns, setCheckIns] = useState<CheckIn[]>([]);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [netRoles, setNetRoles] = useState<NetRole[]>([]);
  const [topicPrompt, setTopicPrompt] = useState<string | null>(null);
  const [topicResponses, setTopicResponses] = useState<TopicResponse[]>([]);
  const [pollQuestion, setPollQuestion] = useState<string | null>(null);
  const [pollResults, setPollResults] = useState<PollResult[]>([]);
  const [canHearReports, setCanHearReports] = useState<CanHearReportEntry[]>([]);
  const [siteCoverage, setSiteCoverage] = useState<SiteCoverageSummary>(EMPTY_SITE_COVERAGE);
  // Channels net control marked offline, for the check-in log's channels.
  const [channelMarks, setChannelMarks] = useState<ChannelMark[]>([]);
  // The net's sites, for the Sites section (any net may have them).
  const [sites, setSites] = useState<CoverageSite[]>([]);
  // The admin's field list, for the check-in log's labels and the net's own
  // fields (utils/checkInFields.ts::logColumns).
  const [fieldDefinitions, setFieldDefinitions] = useState<any[]>([]);
  const [ics309LogData, setIcs309LogData] = useState<Ics309LogData | null>(null);
  // The schedule's standing announcements, for the Announcements section
  const [scheduleAnnouncements, setScheduleAnnouncements] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  // Which report section is currently being captured to PNG, keyed by its
  // element id -- lets each section's download button show its own spinner
  // independently instead of one shared "exporting" flag for all three.
  const [pngExportingId, setPngExportingId] = useState<string | null>(null);
  // Separate from pngExportingId, which tracks the one section mid-capture:
  // this stays true across the whole "Export PNG" run so the header button can
  // show progress and stay disabled between individual captures.
  const [exportingAllPngs, setExportingAllPngs] = useState(false);
  // Mounts SocialSummaryImages off-screen for the length of an Export PNG run.
  const [socialExporting, setSocialExporting] = useState(false);
  // The sections picked for that run (null = all)
  const [socialSections, setSocialSections] = useState<ReportPageSectionId[] | null>(null);
  const [expandedCard, setExpandedCard] = useState<string | null>(null);
  // Opt-in, view-time only (not persisted) - per-station coverage maps make
  // an already-long report substantially longer, so they're off by default.
  const [includeCoverageMaps, setIncludeCoverageMaps] = useState(false);
  // Export PDF / Export PNG first ask which sections to include
  // (ExportSectionsDialog). exportPick holds that choice only while a PDF is
  // being captured, then goes back to null so the page shows what it did.
  const [exportPicker, setExportPicker] = useState<'pdf' | 'png' | null>(null);
  const [exportPick, setExportPick] = useState<ReportPageSectionId[] | null>(null);

  // The report's maps follow the app theme on screen like the rest of the
  // report; the PDF and PNG exports strip the dark tile class from their
  // copy, so paper always gets plain tiles (utils/pdfExport.ts).
  const tileUrl = MAP_TILE_URL;
  const tileAttribution = MAP_TILE_ATTRIBUTION;
  const tileClassName = getMapTileClassName(theme.palette.mode === 'dark');

  // State for mapped locations. Parsing/geocoding lives in the shared hook so
  // this map always plots exactly what the statistics page's map does --
  // including checked-out stations, which took part in the net and belong in
  // its record. Stations the hook couldn't place (no location on file, an
  // unparseable location, or an empty geocode) come back as unmappedCheckIns
  // and are named explicitly rather than silently dropped, see Section 3 below.
  const { mapped: mappedCheckIns, unmapped: unmappedCheckIns, loading: mapLoading } =
    useMappedCheckIns(checkIns);
  const [mapTilesReady, setMapTilesReady] = useState(false);

  // A new set of markers means the tiles behind them have to redraw, so the
  // "map still rendering" overlay goes back up until a TileLayer reports load.
  useEffect(() => {
    setMapTilesReady(false);
  }, [mappedCheckIns]);

  // Colors for pie chart
  const COLORS = [
    theme.palette.success.main,
    theme.palette.info.main,
    theme.palette.warning.main,
    theme.palette.error.main,
    theme.palette.primary.main,
    theme.palette.secondary.main,
  ];

  // ========== DATA FETCHING ==========

  useEffect(() => {
    let active = true;
    const fetchAllData = async () => {
      if (!netId) return;

      try {
        setLoading(true);
        setError(null);
        setSelectedRevision(null);
        const revision = parseRevision(revisionParam);

        // Fetch all data in parallel
        const [netRes, statsRes, checkInsRes, chatRes, rolesRes, topicRes, pollRes, canHearRes, ics309Res, revisionsRes] = await Promise.all([
          netApi.get(parseInt(netId)),
          statisticsApi.getNetStats(parseInt(netId)),
          checkInApi.list(parseInt(netId), false, revision ?? undefined),
          chatApi.list(parseInt(netId)),
          netRoleApi.list(parseInt(netId)),
          netApi.getTopicResponses(parseInt(netId)),
          netApi.getPollResults(parseInt(netId)),
          canHearApi.list(parseInt(netId)),
          netApi.getIcs309Log(parseInt(netId), revision ?? undefined),
          revision === null ? Promise.resolve(null) : netApi.getLogRevisions(parseInt(netId)),
        ]);
        if (!active) return;
        // The field list only adds columns to the check-in log. Never fatal to the report.
        api.get('/settings/fields')
          .then((res) => setFieldDefinitions(res.data))
          .catch((e) => console.error('Failed to fetch field definitions:', e));
        // Channels marked offline. Never fatal to the report.
        channelMarkApi.list(parseInt(netId))
          .then((res) => setChannelMarks(res.data))
          .catch((e) => console.error('Failed to fetch channel marks:', e));
        // Sites on any net; coverage by site only on a coverage net. Never fatal to the report.
        coverageSiteApi.listSites(parseInt(netId))
          .then((res) => setSites(res.data))
          .catch((e) => console.error('Failed to fetch sites:', e));
        // The schedule's announcements (public, like the report). Never fatal to the report.
        if (netRes.data.template_id) {
          templateApi.get(netRes.data.template_id)
            .then((res) => setScheduleAnnouncements(res.data.announcements || ''))
            .catch((e) => console.error('Failed to fetch schedule announcements:', e));
        }
        if (netRes.data.propagation_logging_enabled) {
          coverageSiteApi.summary(parseInt(netId))
            .then((res) => setSiteCoverage(res.data))
            .catch((e) => console.error('Failed to fetch coverage by site:', e));
        }

        const selected = revision === null ? null : revisionsRes?.data.find((item) => item.number === revision);
        if (revision !== null && !selected) throw new Error('Revision does not exist');
        setSelectedRevision(selected ?? null);
        setNet(netRes.data);
        setStats(statsRes.data);
        setCheckIns(checkInsRes.data);
        setChatMessages(chatRes.data);
        setNetRoles(rolesRes.data);
        setTopicPrompt(topicRes.data.prompt || null);
        setTopicResponses(topicRes.data.responses || []);
        setPollQuestion(pollRes.data.question || null);
        setPollResults(pollRes.data.results || []);
        setCanHearReports(canHearRes.data || []);
        setIcs309LogData(ics309Res.data);
      } catch (err: any) {
        if (active) {
          console.error('Failed to fetch net report data:', err);
          setError(getErrorMessage(err, 'Failed to load net report'));
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    void fetchAllData();
    return () => { active = false; };
  }, [netId, revisionParam]);

  // The check-in log's field columns (Section 7).
  const logFields = useMemo(
    () => logColumns(net?.field_config, fieldDefinitions, checkIns.flatMap((row) => row.original_values ? [row, row.original_values] : [row]), [...DETAIL_FIELDS, 'relayed_by']),
    [net?.field_config, fieldDefinitions, checkIns],
  );

  // Role lookup for the map's markers and legend, so a station is the same
  // color here as on the live map (see utils/checkInMarkers.ts).
  const markerRoles = getMarkerRoleIds(netRoles);
  const mapLegend = buildMarkerLegend(
    mappedCheckIns.map(m => m.checkIn),
    markerRoles,
    getStatusLabel
  );

  // PDF-friendly status badge (html2canvas doesn't render MUI Chip text properly)
  const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
    const color = getCheckInMarkerColor({ status });
    const label = getStatusLabel(status);
    return (
      <span
        style={{
          display: 'inline-block',
          padding: '2px 8px',
          borderRadius: '12px',
          backgroundColor: color,
          color: '#ffffff',
          fontSize: '0.7rem',
          fontWeight: 500,
          textTransform: 'capitalize',
          whiteSpace: 'nowrap',
        }}
      >
        {label}
      </span>
    );
  };

  // ========== HELPERS ==========

  const formatDuration = (minutes: number) => {
    const hours = Math.floor(minutes / 60);
    const mins = minutes % 60;
    if (hours > 0) {
      return `${hours}h ${mins}m`;
    }
    return `${mins}m`;
  };

  const getFrequencyLabel = (freq: Frequency): string => {
    if (freq.frequency) {
      return `${freq.frequency} ${freq.mode}`;
    }
    if (freq.network && freq.talkgroup) {
      return `${freq.network} TG ${freq.talkgroup}`;
    }
    return freq.description || 'Unknown';
  };

  const getFrequencyById = (freqId?: number): string => {
    if (!freqId || !net?.frequencies) return '—';
    const freq = net.frequencies.find(f => f.id === freqId);
    return freq ? getFrequencyLabel(freq) : '—';
  };

  // ========== PDF EXPORT ==========

  // settleMs: how long to let React re-render first. 60 ms hides the expand
  // buttons; a section the export adds back (a chart among them) needs longer
  // to lay out and finish its entry animation.
  const handleExportPdf = async (settleMs = 60) => {
    setExporting(true);
    // Let React re-render (hides expand buttons) before html2canvas captures
    await new Promise(resolve => setTimeout(resolve, settleMs));
    try {
      const filename = net?.name
        ? `${net.name.replace(/[^a-zA-Z0-9]/g, '_')}_Net_Report`
        : 'Net_Report';

      await exportElementToPdf('net-report-content', {
        filename,
        orientation: 'portrait',
        scale: 1.2, // JPEG compression handles quality; lower scale = smaller file
        margin: 10,
        revisionFooter: revisionFooter(selectedRevision?.number ?? net?.log_revision, selectedRevision?.time ?? net?.log_revision_at, (date) => formatReportShortDate(revisionDateInput(date), user?.prefer_utc || false), net?.log_replaces_sent_at),
        pageFooter: net && stats?.started_at
          ? `${net.name} · ${formatReportShortDate(stats.started_at, user?.prefer_utc || false)}`
          : net?.name,
      });
    } catch (err) {
      console.error('Failed to export PDF:', err);
    } finally {
      setExporting(false);
    }
  };

  // ========== PNG EXPORT (the map, for social media posts) ==========

  const handleExportPng = async (elementId: string, label: string) => {
    setPngExportingId(elementId);
    // Let React re-render before html2canvas reads the DOM. This does more
    // than hide the section's own Expand/Download buttons: the charts restack
    // to full width and the map block changes shape, and both Recharts'
    // ResponsiveContainer and Leaflet re-measure asynchronously. 60ms is
    // enough for a visibility toggle but not for a reflow -- too short and the
    // charts capture at their old width. The map's new tiles are waited for
    // by the capture itself (pdfExport.ts::waitForMapTiles), not by a pause:
    // a fixed 900ms here left grey squares on any slower connection.
    await new Promise(resolve => setTimeout(resolve, 350));
    try {
      const netLabel = net?.name ? net.name.replace(/[^a-zA-Z0-9]/g, '_') : 'Net';
      await exportElementToPng(elementId, {
        filename: `${netLabel}_${label}`,
        scale: 2,
        trim: true,
      });
    } catch (err) {
      console.error(`Failed to export ${label} PNG:`, err);
    } finally {
      setPngExportingId(null);
    }
  };

  // Compute dual-map data (memoized) - must be before any early returns to satisfy React hooks rules
  // The Sites section: on a net with sites, once somebody was placed.
  // A section's net: whom each station checked in for
  const showFor = checkIns.some((row: any) => row.represents_as);
  const siteBoard = useMemo(() => {
    if (!netHasSites(sites)) return [];
    const groups = buildSiteBoard(checkIns as any[], sites, false);
    return groups.some((g) => g.kind !== 'none') ? groups : [];
  }, [checkIns, sites]);

  const dualMapData = useMemo(() => {
    if (mappedCheckIns.length < 3) return null;
    const pts = mappedCheckIns.map(m => ({ lat: m.parsedLocation.lat, lon: m.parsedLocation.lon }));
    return computeDualMapData(pts);
  }, [mappedCheckIns]);

  // One entry per station that filed at least one "can hear" report as
  // reporter, with the list of stations it heard. Stations that were only
  // ever heard (never reported hearing anyone themselves) don't get their
  // own map - there's nothing to plot from their side.
  const stationCoverageMaps = useMemo(() => {
    if (canHearReports.length === 0) return [];

    const positionByCheckInId = new Map<number, [number, number]>();
    for (const m of mappedCheckIns) {
      if (m.parsedLocation.lat !== 0 || m.parsedLocation.lon !== 0) {
        positionByCheckInId.set(m.checkIn.id, [m.parsedLocation.lat, m.parsedLocation.lon]);
      }
    }

    // Two-way detection mirrors CheckInMap.tsx's coverageLines logic: a pair
    // is two-way when both directions were independently reported.
    const allEdgeKeys = new Set(
      canHearReports.map((r) => `${r.reporter_check_in_id}-${r.heard_check_in_id}-${r.frequency_id ?? 'none'}`)
    );

    const byReporter = new Map<number, { callsign: string; reports: CanHearReportEntry[] }>();
    for (const r of canHearReports) {
      const entry = byReporter.get(r.reporter_check_in_id);
      if (entry) entry.reports.push(r);
      else byReporter.set(r.reporter_check_in_id, { callsign: r.reporter_callsign, reports: [r] });
    }

    const result = Array.from(byReporter.entries()).map(([reporterCheckInId, { callsign, reports }]) => ({
      reporterCheckInId,
      reporterCallsign: callsign,
      reporterPosition: positionByCheckInId.get(reporterCheckInId) ?? null,
      heard: reports.map((r) => ({
        reportId: r.id,
        checkInId: r.heard_check_in_id,
        callsign: r.heard_callsign,
        position: positionByCheckInId.get(r.heard_check_in_id) ?? null,
        twoWay: allEdgeKeys.has(`${r.heard_check_in_id}-${r.reporter_check_in_id}-${r.frequency_id ?? 'none'}`),
      })),
    }));

    result.sort((a, b) => a.reporterCallsign.localeCompare(b.reporterCallsign));
    return result;
  }, [canHearReports, mappedCheckIns]);

  // Binned check-in activity: counts per adaptive time window, capped at last check-in.
  // See utils/checkInTimeline.ts -- this was an exact duplicate of
  // NetStatistics.tsx's own copy, including the negative-minutes bug that
  // crashed this page ("RangeError: Invalid array length") on production
  // net 56 after the same fix had already landed in NetStatistics.tsx.
  const { timelineData, binSize } = useMemo(
    () => computeCheckInTimeline(stats?.check_ins_timeline),
    [stats]
  );

  // The check-in log: one row per station per place (utils/stationRows.ts),
  // with every channel it had there. Every single check-in is still on the
  // ICS-309.
  const stationLog = groupStationRows(checkIns as any[], channelMarks);
  // Deleted check-ins in a corrected log are shown struck but not counted
  const stationLogNumbers = liveRowNumbers(stationLog);
  const stationCount = liveCount(stationLog.map((group) => group.row));
  const checkInCount = liveCount(checkIns as any[]);

  // ========== SOCIAL-MEDIA IMAGES (Export PNG) ==========
  // One row per station, first check-in first: the summary image lists who
  // took part, not every recheck event.
  const socialRows: SocialRosterRow[] = [];
  const seenCallsigns = new Set<string>();
  [...checkIns]
    .sort((a, b) => a.checked_in_at.localeCompare(b.checked_in_at))
    .forEach((c) => {
      const key = c.callsign.toUpperCase();
      if (seenCallsigns.has(key)) return;
      seenCallsigns.add(key);
      socialRows.push({ callsign: c.callsign, name: c.name, location: c.location });
    });

  // Export PNG downloads the summary image(s) -- header, figures, graphs and
  // check-in list, split so no image is taller than 4:5 -- and then the map,
  // if the net has one. Sequential with a gap between files: browsers
  // throttle rapid programmatic downloads and silently drop the later ones.
  // picked: the sections chosen in ExportSectionsDialog; the summary image
  // leaves out the headline numbers or graphs, and the map image is skipped,
  // when unticked. Undefined exports everything.
  const handleExportAllPngs = async (picked?: ReportPageSectionId[]) => {
    setSocialSections(picked ?? null);
    setExportingAllPngs(true);
    const netLabel = net?.name ? net.name.replace(/[^a-zA-Z0-9]/g, '_') : 'Net';
    try {
      setSocialExporting(true);
      // SocialSummaryImages measures, paginates and renders its pages.
      let pages: HTMLElement[] = [];
      for (let tries = 0; tries < 30 && pages.length === 0; tries++) {
        await new Promise(resolve => setTimeout(resolve, 100));
        pages = Array.from(document.querySelectorAll<HTMLElement>('[data-social-page]'));
      }
      for (const [k, page] of pages.entries()) {
        await exportToPng(page, {
          filename: pages.length > 1 ? `${netLabel}_Summary_${k + 1}_of_${pages.length}` : `${netLabel}_Summary`,
          scale: 2,
          trim: true,
        });
        await new Promise(resolve => setTimeout(resolve, 400));
      }
      setSocialExporting(false);
      if (mappedCheckIns.length > 0 && (!picked || picked.includes('map'))) {
        await handleExportPng('net-report-map', 'Map');
      }
    } catch (err) {
      console.error('Failed to export PNG images:', err);
    } finally {
      setSocialExporting(false);
      setExportingAllPngs(false);
    }
  };

  // ========== AUTO EXPORT (?export=pdf, ?export=png) ==========
  // The per-net statistics page's Export PDF and Export PNG open this report
  // with ?export=pdf / ?export=png rather than keeping layouts of their own.
  // Once the data and the map's locations are in, it opens the same Choose
  // sections step as this page's own buttons. The capture itself waits for
  // the map tiles (pdfExport.ts::waitForMapTiles).
  const autoExportFormat = searchParams.get('export');
  const autoExportRequested = autoExportFormat === 'pdf' || autoExportFormat === 'png';
  const autoExportStarted = useRef(false);
  useEffect(() => {
    if (!autoExportRequested || autoExportStarted.current || loading || !net || !stats || mapLoading) return;
    autoExportStarted.current = true;
    setSearchParams((params) => {
      params.delete('export');
      return params;
    }, { replace: true });
    setExportPicker(autoExportFormat === 'png' ? 'png' : 'pdf');
    // setSearchParams is stable enough here; the effect runs once per request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoExportRequested, loading, net, stats, mapLoading]);

  // ========== LOADING & ERROR STATES ==========

  if (loading) {
    return (
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 400 }}>
          <CircularProgress size={48} />
          <Typography variant="h6" sx={{ ml: 2 }}>
            Generating Net Report...
          </Typography>
        </Box>
      </Container>
    );
  }

  if (error) {
    return (
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Alert severity="error">{error}</Alert>
        <Button
          startIcon={<ArrowBack />}
          onClick={() => navigate(-1)}
          sx={{ mt: 2 }}
        >
          Go Back
        </Button>
      </Container>
    );
  }

  if (!net || !stats) {
    return (
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Alert severity="warning">Net not found</Alert>
        <Button
          startIcon={<ArrowBack />}
          onClick={() => navigate(-1)}
          sx={{ mt: 2 }}
        >
          Go Back
        </Button>
      </Container>
    );
  }

  // Prepare chart data
  const statusData = Object.entries(stats.status_counts).map(([name, value]) => ({
    name: name.replace('_', ' ').replace(/\b\w/g, l => l.toUpperCase()),
    value,
  }));

  const frequencyData = Object.entries(stats.check_ins_by_frequency).map(([name, value]) => ({
    name,
    count: value,
  }));

  // Compute column width so visible charts always fill the full row
  const showFrequency = net.frequencies.length > 1 && frequencyData.length > 0;
  const chartCount = [statusData.length > 0, timelineData.length >= 2, showFrequency].filter(Boolean).length;
  const chartMd = (chartCount === 3 ? 4 : chartCount === 2 ? 6 : 12) as 4 | 6 | 12;

  // True only while the map is being captured as a PNG, which is when its
  // social-media layout applies (see PNG_EXPORT_* above).
  const isMapPngExport = pngExportingId === 'net-report-map';


  // Who ran the net, as the server credits it (services/ncs_attribution.py):
  // the same line as the ICS-309 and the closing email. This page worked it
  // out from the raw roles until 2026-10-28, so it kept crediting an NCS
  // assigned ahead of time who never took part after the server stopped.
  const ncsLine = ncsCreditLine(net);

  // Masthead date line, e.g. "Monday, September 21, 2026 · 5:52 – 6:23 PM EDT".
  // Single-series graphs (activity, frequencies) take the logo's accent
  // color; the status pie keeps its per-status colors.
  const reportAccent = getScreenReportAccent(net.logo_accent_colors, theme).accent;
  // Shared by the report's figures row and the social summary image.
  const reportFigures = [
    { value: stats.total_check_ins, label: 'Total Check-ins' },
    { value: stats.unique_callsigns, label: 'Unique Operators' },
    { value: stats.rechecks, label: 'Re-checks' },
    { value: stats.duration_minutes ? formatDuration(stats.duration_minutes) : '—', label: 'Duration' },
  ];
  const reportSpan = stats.started_at
    ? formatReportSpan(stats.started_at, stats.closed_at, user?.prefer_utc || false)
    : null;
  // Marks every masthead, so the PDF and images say so too, until the log is sent
  const draftNotice = isLogHeld(net) ? DRAFT_LOG_NOTICE : undefined;

  // Split chat into user messages and system log entries
  const userChatMessages = chatMessages.filter(m => !m.is_system);
  const systemLogMessages = chatMessages.filter(m => m.is_system);

  // ========== WHICH SECTIONS SHOW ==========
  // A section shows when it has something in it and is allowed: by the net's
  // saved Reports tab switches on the page (utils/reportSections.ts), or by
  // the Choose sections pick while a PDF is being captured. Section headings
  // carry no numbers, so a hidden section leaves no gap.
  const allowed = (id: ReportPageSectionId) =>
    exportPick ? exportPick.includes(id) : reportPageAllows(id, net.report_sections);
  const netNotes = net.announcements?.trim() ? net.announcements : '';
  const hasContent: Record<ReportPageSectionId, boolean> = {
    figures: true,
    graphs: chartCount > 0,
    map: mappedCheckIns.length > 0,
    coverage: siteBoard.length > 0 || !!net.propagation_logging_enabled,
    checkins: true,
    announcements: !!scheduleAnnouncements.trim() || !!netNotes,
    topic: !!topicPrompt,
    poll: !!pollQuestion && pollResults.length > 0,
    chat: userChatMessages.length > 0,
    ics309: !!net.ics309_enabled && !!ics309LogData,
    activity: systemLogMessages.length > 0,
  };
  // What Choose sections lists: this net's sections, and for the images only
  // the parts the images carry.
  const pickerSections = REPORT_PAGE_SECTIONS.filter((section) =>
    hasContent[section.id] && (exportPicker !== 'png' || section.inImages));
  const pickerInitial = pickerSections.filter((section) => reportPageAllows(section.id, net.report_sections)).map((section) => section.id);

  // Runs the export the dialog was opened for, with the sections picked.
  const handlePickedExport = async (picked: ReportPageSectionId[]) => {
    const format = exportPicker;
    setExportPicker(null);
    if (format === 'png') {
      await handleExportAllPngs(picked);
      return;
    }
    // A section the page was hiding needs time to render before the capture
    const addsSections = picked.some((id) => !reportPageAllows(id, net.report_sections));
    setExportPick(picked);
    try {
      await handleExportPdf(addsSections ? 1500 : 60);
    } finally {
      setExportPick(null);
    }
  };

  return (
    <Container maxWidth="lg" sx={{ py: 4 }}>
      {/* ========== HEADER (outside PDF content) ========== */}
      <ReportPageHeader
        onBack={() => navigate(-1)}
        title="Net Report"
        subtitle={
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Comprehensive report for {net.name}{selectedRevision && ` - Revision ${selectedRevision.number}`}
          </Typography>
        }
      >
        <Tooltip title="Export to PDF">
          <Button
            variant="contained"
            onClick={() => setExportPicker('pdf')}
            disabled={exporting || exportingAllPngs}
            startIcon={exporting ? <CircularProgress size={16} /> : <PictureAsPdf />}
          >
            {exporting ? 'Exporting...' : 'Export PDF'}
          </Button>
        </Tooltip>
        {/* Downloads the social-media images: the summary (continued on
            more images for a long list) and the map. */}
        <Tooltip title={mappedCheckIns.length > 0 ? "Download images for social media: a summary and the map" : "Download a summary image for social media"}>
          <Button
            variant="contained"
            onClick={() => setExportPicker('png')}
            disabled={exporting || exportingAllPngs}
            startIcon={exportingAllPngs ? <CircularProgress size={16} /> : <ImageIcon />}
          >
            {exportingAllPngs ? 'Exporting...' : 'Export PNG'}
          </Button>
        </Tooltip>
        <Button
          variant="outlined"
          startIcon={<Radio />}
          onClick={() => navigate(`/nets/${net.id}`)}
        >
          View Net
        </Button>
      </ReportPageHeader>

      {/* Report-wide options live at the top, not buried next to the section
          they affect further down the page, so a user scanning the report
          before scrolling can see this choice exists. */}
      {net.propagation_logging_enabled && canHearReports.length > 0 && !exporting && (
        <Box sx={{ display: 'flex', justifyContent: 'flex-end', mb: 2 }}>
          <FormControlLabel
            control={
              <Switch
                size="small"
                checked={includeCoverageMaps}
                onChange={(e) => setIncludeCoverageMaps(e.target.checked)}
              />
            }
            label={<Typography variant="body2">Include per-station coverage maps</Typography>}
          />
        </Box>
      )}

      {/* ========== PDF CONTENT WRAPPER ========== */}
      {/* Follows the app theme on screen; the PDF is recolored for paper.
          Tinted to the net's logo colors (components/report/ReportPaper.tsx). */}
      <ReportPaper id="net-report-content" accentColors={net.logo_accent_colors}>
        
        {/* ========== REPORT MASTHEAD ========== */}
        {/* The net is the subject: its logo and name lead, tinted to the
            logo's colors. ECTLogger is credited in ReportFooter below. */}
        <ReportMasthead
          logoUrl={net.logo_url}
          eyebrow="Net Report"
          title={net.name}
          when={reportSpan?.when}
          whenDetail={reportSpan?.detail}
          draftNotice={draftNotice}
        />

        {/* Earlier revisions reconstruct check-ins, while the other report sections use the current net. */}
        {selectedRevision && selectedRevision.number !== net.log_revision && (
          <Alert severity="info" sx={{ mb: 2 }}>
            Check-ins show revision {selectedRevision.number}. Other entries and some sections, including statistics, show the current net.
          </Alert>
        )}

        {/* ========== SECTION 1: NET DETAILS ========== */}
        {/* No status/ICS-309 badge row here. Reports are read after the net
            has closed or been archived, so the status adds nothing, and the
            ICS-309 log gets its own section below plus a download button for
            net managers. Start/close times are in the masthead. */}
        {net.description && (
          <Typography
            variant="body1"
            sx={{
              color: "text.secondary",
              whiteSpace: 'pre-line',
              marginBottom: "16px"
            }}>
            {net.description}
          </Typography>
        )}

        {/* NCS Operators */}
        {ncsLine && (
          <Box sx={{ mb: 2 }}>
            <Typography variant="subtitle2" gutterBottom sx={{
              color: "text.secondary"
            }}>
              Net Control Station(s):
            </Typography>
            <Typography variant="body2">{ncsLine}</Typography>
          </Box>
        )}

        {/* Frequencies */}
        {net.frequencies.length > 0 && (
          <Box sx={{ mb: 3 }}>
            <Typography variant="subtitle2" gutterBottom sx={{
              color: "text.secondary"
            }}>
              Frequencies:
            </Typography>
            <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
              {net.frequencies.map((freq) => (
                <Chip key={freq.id} label={getFrequencyLabel(freq)} size="small" variant="outlined" />
              ))}
            </Box>
          </Box>
        )}

        {/* ========== SECTION 2: STATISTICS SUMMARY ========== */}
        {/* Reports tab switch "figures" */}
        {allowed('figures') && (
          <ReportFigures
            figures={reportFigures}
          />
        )}

        {/* ========== SECTION 3: GRAPHS ========== */}
        {/* Always on the page; an export can leave them out */}
        {allowed('graphs') && (<>
        <ReportSectionTitle>Graphs</ReportSectionTitle>

        {/* Charts Row — all three charts fit one row */}
        <Box sx={{ mb: 3, display: 'flex' }}>
        <Grid container spacing={3} sx={{ flex: 1, minWidth: 0 }}>
          {/* Status Breakdown Pie Chart */}
          {statusData.length > 0 && (
            <Grid
              size={{
                xs: 12,
                md: chartMd
              }}>
              <Paper variant="outlined" sx={{ p: 2, height: '100%' }}>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                  <Typography variant="subtitle1" sx={{
                    fontWeight: "medium"
                  }}>Check-in Status</Typography>
                  {!exporting && !pngExportingId && (
                    <Tooltip title="Expand">
                      <IconButton size="small" onClick={() => setExpandedCard('status')} sx={{ ml: 'auto' }}>
                        <FullscreenIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  )}
                </Box>
                <ResponsiveContainer width="100%" height={200}>
                  <PieChart>
                    <Pie isAnimationActive={false}
                      data={statusData}
                      cx="50%"
                      cy="45%"
                      outerRadius={60}
                      fill="#8884d8"
                      dataKey="value"
                      label={({ percent = 0 }) => percent > 0.04 ? `${(percent * 100).toFixed(0)}%` : ''}
                      labelLine={{ stroke: '#666', strokeWidth: 1 }}
                    >
                      {statusData.map((_, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Pie>
                    <Legend verticalAlign="bottom" height={36} />
                    <RechartsTooltip
                      formatter={(value, name) => [value, name]}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </Paper>
            </Grid>
          )}

          {/* ========== CHECK-IN ACTIVITY CHART ========== */}
          {/* Binned area chart showing check-in flow over time */}
          {timelineData.length >= 2 && (
            <Grid
              size={{
                xs: 12,
                md: chartMd
              }}>
              <Paper variant="outlined" sx={{ p: 2, height: '100%' }}>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 0.5 }}>
                  <Typography variant="subtitle1" sx={{
                    fontWeight: "medium"
                  }}>Check-in Activity</Typography>
                  {!exporting && !pngExportingId && (
                    <Tooltip title="Expand">
                      <IconButton size="small" onClick={() => setExpandedCard('activity')} sx={{ ml: 'auto' }}>
                        <FullscreenIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  )}
                </Box>
                <Typography
                  variant="caption"
                  sx={{
                    color: "text.secondary",
                    display: "block",
                    mb: 1
                  }}>
                  Check-ins per {binSize}-min window
                </Typography>
                <ResponsiveContainer width="100%" height={170}>
                  <AreaChart data={timelineData} margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
                    <defs>
                      <linearGradient id="reportActivityGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor={reportAccent} stopOpacity={0.4} />
                        <stop offset="95%" stopColor={reportAccent} stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 10 }}
                      interval={Math.max(0, Math.floor(timelineData.length / 5) - 1)}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 10 }}
                      label={{ value: 'Check-ins', angle: -90, position: 'insideLeft', offset: 12, style: { fontSize: 10 } }}
                    />
                    <RechartsTooltip
                      formatter={(value) => [value, `check-ins in ${binSize}m`]}
                    />
                    <Area isAnimationActive={false}
                      type="basis"
                      dataKey="count"
                      stroke={reportAccent}
                      strokeWidth={2}
                      fill="url(#reportActivityGradient)"
                      dot={false}
                      activeDot={{ r: 4 }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </Paper>
            </Grid>
          )}

          {/* Frequency Bar Chart — only shown when net has multiple frequencies */}
          {showFrequency && (
            <Grid
              size={{
                xs: 12,
                md: chartMd
              }}>
              <Paper variant="outlined" sx={{ p: 2, height: '100%' }}>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                  <Typography variant="subtitle1" sx={{
                    fontWeight: "medium"
                  }}>Check-ins by Frequency</Typography>
                  {!exporting && !pngExportingId && (
                    <Tooltip title="Expand">
                      <IconButton size="small" onClick={() => setExpandedCard('frequency')} sx={{ ml: 'auto' }}>
                        <FullscreenIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  )}
                </Box>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={frequencyData} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                    <XAxis type="number" />
                    <YAxis dataKey="name" type="category" width={100} tick={{ fontSize: 11 }} />
                    <RechartsTooltip />
                    <Bar isAnimationActive={false} dataKey="count" fill={reportAccent} radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Paper>
            </Grid>
          )}
        </Grid>
        </Box>
        </>)}

        {/* ========== SECTION 4: CHECK-IN MAP (if locations available) ========== */}
        {/* Always on the page; an export can leave it out */}
        {allowed('map') && mappedCheckIns.length > 0 && (
          <Box sx={{ position: 'relative' }}>
          {/* Progress sits OUTSIDE #net-report-map: the map's heading row is
              inside the captured element, so a spinner in that row lands in the
              exported PNG. The chart and log sections keep theirs inline
              because their heading rows are siblings of the captured element,
              not part of it. */}
          {isMapPngExport && (
            <CircularProgress size={18} sx={{ position: 'absolute', top: 30, right: 0, zIndex: 2 }} />
          )}
          <Box
            id="net-report-map"
            // Pinned to a fixed width and aspect ratio only while being
            // captured (see PNG_EXPORT_* above). Flex column so the heading and
            // legend keep their natural height and the map pane takes the rest.
            sx={isMapPngExport ? {
              width: PNG_EXPORT_WIDTH_PX,
              // Single map only: flex column + a pinned ratio lets the map pane
              // absorb whatever the heading and legend don't use, so the block
              // is exactly 4:3 however the text wraps. The dual layout can't do
              // this (see PNG_EXPORT_DUAL_PANE_HEIGHT_PX) and sizes its panes
              // directly instead.
              ...(dualMapData ? {} : {
                aspectRatio: PNG_EXPORT_MAP_ASPECT,
                display: 'flex',
                flexDirection: 'column',
              }),
            } : undefined}
          >
            {/* The posted map image says whose net it is, like the summary image. */}
            {isMapPngExport && (
              <Box sx={{ flexShrink: 0 }}>
                <ReportMasthead
                  compact
                  logoUrl={net.logo_url}
                  eyebrow="Check-in Map"
                  title={net.name}
                  when={reportSpan?.when}
                  whenDetail={reportSpan?.detail}
                  draftNotice={draftNotice}
                />
              </Box>
            )}
            <ReportSectionTitle
              sx={{ mb: 2, ...(isMapPngExport && { mt: 0, flexShrink: 0 }) }}
              action={<>
              {dualMapData && (
                <Typography variant="caption" sx={{
                  color: "text.secondary"
                }}>
                  {/* The panes stack for the PNG export, so "left/right" would
                      be wrong in the exported image. */}
                  {isMapPngExport
                    ? '— split view: cluster detail (top) and full overview (bottom)'
                    : '— split view: cluster detail (left) and full overview (right)'}
                </Typography>
              )}
              {!exporting && !pngExportingId && (
                <Box sx={{ ml: 'auto' }}>
                  <CardActionButton
                    icon={<DownloadIcon fontSize="small" />}
                    label="PNG"
                    tooltip="Download the map as a PNG image"
                    onClick={() => handleExportPng('net-report-map', 'Map')}
                  />
                </Box>
              )}
              {!exporting && !pngExportingId && (
                <Tooltip title="Expand">
                  <IconButton size="small" onClick={() => setExpandedCard('map')}>
                    <FullscreenIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              )}
              </>}
            >
              Check-in Map ({mappedCheckIns.length} locations)
            </ReportSectionTitle>

            {/* ---- Helper: shared marker list for a given MapContainer ---- */}
            {/* Rendered inline inside each MapContainer below */}

            {dualMapData ? (
              // ---- DUAL MAP: cluster detail + full overview side-by-side ----
              <Grid container spacing={2} sx={{ mb: 3, ...(isMapPngExport && { mb: 0 }) }}>
                {/* Left: cluster zoom (stacked on top during a PNG export) */}
                <Grid
                  size={{
                    xs: 12,
                    md: isMapPngExport ? 12 : 6
                  }}>
                  <Paper variant="outlined" sx={{ overflow: 'hidden' }}>
                    <Box sx={{ p: 1, borderBottom: `1px solid ${theme.palette.divider}` }}>
                      <Typography variant="caption" sx={{
                        fontWeight: "medium"
                      }}>
                        📍 Cluster Detail ({dualMapData.clusterPositions.length} stations)
                      </Typography>
                    </Box>
                    <Box sx={{ position: 'relative', width: '100%', height: isMapPngExport ? PNG_EXPORT_DUAL_PANE_HEIGHT_PX : 320 }}>
                      {!mapTilesReady && (
                        <Box sx={{ position: 'absolute', inset: 0, zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 1, backgroundColor: 'background.paper' }}>
                          <CircularProgress size={16} />
                          <Typography variant="body2" sx={{
                            color: "text.secondary"
                          }}>Loading map...</Typography>
                        </Box>
                      )}
                      <MapContainer
                        center={[39.8283, -98.5795]}
                        zoom={4}
                        style={{ height: '100%', width: '100%' }}
                        scrollWheelZoom={false}
                      >
                        <TileLayer
                          attribution={tileAttribution}
                          url={tileUrl} className={tileClassName}
                          eventHandlers={{ load: () => setMapTilesReady(true) }}
                        />
                        <FitBounds positions={dualMapData.clusterPositions} resizeToken={isMapPngExport ? 1 : 0} />
                        {mappedCheckIns.map((mapped) => (
                          <Marker
                            key={`cluster-${mapped.checkIn.id}`}
                            position={[mapped.parsedLocation.lat, mapped.parsedLocation.lon]}
                            icon={createStationMarkerIcon(getCheckInMarkerColor(mapped.checkIn, markerRoles))}
                          >
                            <Popup>
                              <Box sx={{ minWidth: 150 }}>
                                <Typography variant="subtitle2" sx={{
                                  fontWeight: "bold"
                                }}>{mapped.checkIn.callsign}</Typography>
                                {mapped.checkIn.name && <Typography variant="body2">{mapped.checkIn.name}</Typography>}
                                <Typography variant="body2" sx={{
                                  color: "text.secondary"
                                }}>{mapped.checkIn.location}</Typography>
                                <Box sx={{ mt: 0.5 }}><StatusBadge status={mapped.checkIn.status} /></Box>
                              </Box>
                            </Popup>
                          </Marker>
                        ))}
                      </MapContainer>
                    </Box>
                  </Paper>
                </Grid>

                {/* Right: full overview (stacked underneath during a PNG export) */}
                <Grid
                  size={{
                    xs: 12,
                    md: isMapPngExport ? 12 : 6
                  }}>
                  <Paper variant="outlined" sx={{ overflow: 'hidden' }}>
                    <Box sx={{ p: 1, borderBottom: `1px solid ${theme.palette.divider}` }}>
                      <Typography variant="caption" sx={{
                        fontWeight: "medium"
                      }}>
                        🌐 Full Overview ({dualMapData.allPositions.length} stations)
                      </Typography>
                    </Box>
                    <Box sx={{ position: 'relative', width: '100%', height: isMapPngExport ? PNG_EXPORT_DUAL_PANE_HEIGHT_PX : 320 }}>
                      {!mapTilesReady && (
                        <Box sx={{ position: 'absolute', inset: 0, zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 1, backgroundColor: 'background.paper' }}>
                          <CircularProgress size={16} />
                          <Typography variant="body2" sx={{
                            color: "text.secondary"
                          }}>Loading map...</Typography>
                        </Box>
                      )}
                      <MapContainer
                        center={[39.8283, -98.5795]}
                        zoom={4}
                        style={{ height: '100%', width: '100%' }}
                        scrollWheelZoom={false}
                      >
                        <TileLayer
                          attribution={tileAttribution}
                          url={tileUrl} className={tileClassName}
                          eventHandlers={{ load: () => setMapTilesReady(true) }}
                        />
                        <FitBounds positions={dualMapData.allPositions} resizeToken={isMapPngExport ? 1 : 0} />
                        {mappedCheckIns.map((mapped) => (
                          <Marker
                            key={`overview-${mapped.checkIn.id}`}
                            position={[mapped.parsedLocation.lat, mapped.parsedLocation.lon]}
                            icon={createStationMarkerIcon(getCheckInMarkerColor(mapped.checkIn, markerRoles))}
                          >
                            <Popup>
                              <Box sx={{ minWidth: 150 }}>
                                <Typography variant="subtitle2" sx={{
                                  fontWeight: "bold"
                                }}>{mapped.checkIn.callsign}</Typography>
                                {mapped.checkIn.name && <Typography variant="body2">{mapped.checkIn.name}</Typography>}
                                <Typography variant="body2" sx={{
                                  color: "text.secondary"
                                }}>{mapped.checkIn.location}</Typography>
                                <Box sx={{ mt: 0.5 }}><StatusBadge status={mapped.checkIn.status} /></Box>
                              </Box>
                            </Popup>
                          </Marker>
                        ))}
                      </MapContainer>
                    </Box>
                  </Paper>
                </Grid>

                {/* Shared legend below both maps -- built from the same palette
                    the markers draw from, so it lists exactly the colors on
                    this net's map and nothing else */}
                <Grid size={12}>
                  <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap' }}>
                    {mapLegend.map((item) => (
                      <Box key={item.label} sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                        <Box sx={{ width: 12, height: 12, borderRadius: '50%', bgcolor: item.color }} />
                        <Typography variant="caption">{item.label}</Typography>
                      </Box>
                    ))}
                  </Box>
                </Grid>
              </Grid>
            ) : (
              // ---- SINGLE MAP: all stations in one view ----
              <Paper variant="outlined" sx={{ mb: 3, overflow: 'hidden', ...(isMapPngExport && { mb: 0, flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }) }}>
                <Box sx={{ position: 'relative', width: '100%', ...(isMapPngExport ? { flex: 1, minHeight: 0 } : { height: 400 }) }}>
                  {!mapTilesReady && (
                    <Box sx={{ position: 'absolute', inset: 0, zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 1, backgroundColor: 'background.paper' }}>
                      <CircularProgress size={16} />
                      <Typography variant="body2" sx={{
                        color: "text.secondary"
                      }}>Loading map...</Typography>
                    </Box>
                  )}
                  <MapContainer
                    center={[39.8283, -98.5795]}
                    zoom={4}
                    style={{ height: '100%', width: '100%' }}
                    scrollWheelZoom={false}
                  >
                    <TileLayer
                      attribution={tileAttribution}
                      url={tileUrl} className={tileClassName}
                      eventHandlers={{ load: () => setMapTilesReady(true) }}
                    />
                    <FitBounds
                      positions={mappedCheckIns.map(m => [m.parsedLocation.lat, m.parsedLocation.lon] as [number, number])}
                      resizeToken={isMapPngExport ? 1 : 0}
                    />
                    {mappedCheckIns.map((mapped) => (
                      <Marker
                        key={mapped.checkIn.id}
                        position={[mapped.parsedLocation.lat, mapped.parsedLocation.lon]}
                        icon={createStationMarkerIcon(getCheckInMarkerColor(mapped.checkIn, markerRoles))}
                      >
                        <Popup>
                          <Box sx={{ minWidth: 150 }}>
                            <Typography variant="subtitle2" sx={{
                              fontWeight: "bold"
                            }}>{mapped.checkIn.callsign}</Typography>
                            {mapped.checkIn.name && <Typography variant="body2">{mapped.checkIn.name}</Typography>}
                            <Typography variant="body2" sx={{
                              color: "text.secondary"
                            }}>{mapped.checkIn.location}</Typography>
                            <Box sx={{ mt: 0.5 }}><StatusBadge status={mapped.checkIn.status} /></Box>
                          </Box>
                        </Popup>
                      </Marker>
                    ))}
                  </MapContainer>
                </Box>
                {/* Map Legend -- same source as the dual-map legend above */}
                <Box sx={{ p: 1, display: 'flex', gap: 2, flexWrap: 'wrap', borderTop: `1px solid ${theme.palette.divider}`, ...(isMapPngExport && { flexShrink: 0 }) }}>
                  {mapLegend.map((item) => (
                    <Box key={item.label} sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                      <Box sx={{ width: 12, height: 12, borderRadius: '50%', bgcolor: item.color }} />
                      <Typography variant="caption">{item.label}</Typography>
                    </Box>
                  ))}
                </Box>
              </Paper>
            )}
          </Box>
          </Box>
        )}
        {allowed('map') && mapLoading && (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
            <CircularProgress size={16} />
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>Loading map locations...</Typography>
          </Box>
        )}

        {/* ---- Stations the primary check-in map couldn't place ---- */}
        {/* No location on file, an unparseable location, or a geocode that
            came back empty -- listed explicitly rather than just vanishing
            from the map with no explanation. */}
        {allowed('map') && !mapLoading && unmappedCheckIns.length > 0 && (
          <Box sx={{ mb: 3 }}>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                fontStyle: 'italic'
              }}>
              Not mapped due to insufficient location information: {unmappedCheckIns.map((c) => c.callsign).join(', ')}
            </Typography>
          </Box>
        )}

        {/* Section order (Brad, 2026-10-24): what the net achieved first (sites and
            coverage), then the check-in log and responses, then chat, with the
            ICS-309 second to last and the Activity Log last. */}
        {/* Sections 5 to 7 (sites and coverage) follow the Reports tab switch "coverage" */}
        {/* ========== SECTION 5: SITES (nets with sites) ========== */}
        {/* Who was at each site, home or deployed over the whole net: every
            check-in row, so a station that moved shows at each place. */}
        {allowed('coverage') && siteBoard.length > 0 && (
          <>
            <ReportSectionTitle sx={{ mb: 1 }}>Sites</ReportSectionTitle>
            <Paper variant="outlined" sx={{ p: 2, mb: 3 }}>
              <SiteGroups groups={siteBoard} dense />
            </Paper>
          </>
        )}

        {/* ========== SECTION 6: COVERAGE BY SITE (drills with sites) ========== */}
        {/* The place-to-place results a drill's after-action report needs:
            reach to the primary sites, between sites, repeaters and nodes,
            counties reached. Ahead of the station-by-station list. */}
        {allowed('coverage') && net.propagation_logging_enabled && (
          siteCoverage.nodes.some((n) => n.kind === 'site') || siteCoverage.targets.length > 0 || siteCoverage.contacts.length > 0
        ) && (
          <>
            <ReportSectionTitle sx={{ mb: 1 }}>Coverage by Site</ReportSectionTitle>
            <Box sx={{ mb: 3 }}>
              <SiteCoverageView
                summary={siteCoverage}
                frequencyLabels={Object.fromEntries(net.frequencies.map(f => [f.id, getFrequencyLabel(f)]))}
                exporting={exporting}
              />
            </Box>
          </>
        )}

        {/* ========== SECTION 7: STATION COVERAGE (if propagation logging enabled) ========== */}
        {/* Deliberately a separate section from the ICS-309 below, not merged into
            it - coverage reports are not radio traffic, so they don't belong
            in a communications log format (see docs/ROADMAP.md Phase 3). */}
        {allowed('coverage') && net.propagation_logging_enabled && (
          <>
            <ReportSectionTitle
              sx={{ mb: 2 }}
              action={canHearReports.length > 0 && !exporting && (
                <FormControlLabel
                  sx={{ mr: 0 }}
                  control={
                    <Switch
                      size="small"
                      checked={includeCoverageMaps}
                      onChange={(e) => setIncludeCoverageMaps(e.target.checked)}
                    />
                  }
                  label={<Typography variant="body2">Include per-station maps</Typography>}
                />
              )}
            >
              Station Coverage ({canHearReports.length} report{canHearReports.length !== 1 ? 's' : ''})
            </ReportSectionTitle>

            <Box sx={{ mb: 3 }}>
              <CoverageReport
                netId={net.id}
                reports={canHearReports}
                frequencyLabels={Object.fromEntries(net.frequencies.map(f => [f.id, getFrequencyLabel(f)]))}
                showFrequencyColumn={net.frequencies.length > 1}
              />
            </Box>

            {/* ---- Per-station coverage maps (opt-in) ----
                One small map per reporting station, showing that station's
                pin plus every station it reported hearing, connected by
                lines (amber = confirmed two-way, gray dashed = one-way).
                Pin labels are permanent Leaflet tooltips, not click popups,
                so they survive the html2canvas PDF snapshot. */}
            {includeCoverageMaps && stationCoverageMaps.length > 0 && (
              <Box sx={{ mb: 3 }}>
                <Typography
                  variant="subtitle1"
                  sx={{
                    fontWeight: "medium",
                    mb: 1
                  }}>
                  Per-Station Coverage Maps
                </Typography>
                <Grid container spacing={2}>
                  {stationCoverageMaps.map((station) => {
                    const mappableHeard = station.heard.filter((h) => h.position !== null);
                    const positions: [number, number][] = station.reporterPosition
                      ? [station.reporterPosition, ...mappableHeard.map((h) => h.position as [number, number])]
                      : [];

                    return (
                      <Grid
                        key={station.reporterCheckInId}
                        size={{
                          xs: 12,
                          md: 6
                        }}>
                        {/* data-pdf-avoid-break: utils/pdfExport.ts keeps a page
                            cut from ever landing inside this card, which would
                            otherwise print as two useless half-map images. */}
                        <Paper variant="outlined" sx={{ overflow: 'hidden' }} data-pdf-avoid-break="true">
                          <Box sx={{ p: 1, borderBottom: `1px solid ${theme.palette.divider}` }}>
                            <Typography variant="caption" sx={{
                              fontWeight: "medium"
                            }}>
                              {station.reporterCallsign} heard {station.heard.length} station{station.heard.length !== 1 ? 's' : ''}
                            </Typography>
                          </Box>
                          {!station.reporterPosition || positions.length < 2 ? (
                            <Box sx={{ p: 2 }}>
                              <Typography variant="body2" sx={{
                                color: "text.secondary"
                              }}>
                                Not enough location data to plot this station's coverage.
                              </Typography>
                            </Box>
                          ) : (
                            <Box sx={{ height: 280, width: '100%' }}>
                              <MapContainer
                                center={station.reporterPosition}
                                zoom={6}
                                style={{ height: '100%', width: '100%' }}
                                scrollWheelZoom={false}
                                preferCanvas
                              >
                                <TileLayer attribution={tileAttribution} url={tileUrl} className={tileClassName} />
                                <FitBounds positions={positions} />
                                {mappableHeard.map((h) => (
                                  <Polyline
                                    key={h.reportId}
                                    positions={[station.reporterPosition as [number, number], h.position as [number, number]]}
                                    pathOptions={
                                      h.twoWay
                                        ? { color: COVERAGE_TWO_WAY_COLOR, weight: 3, opacity: 0.85 }
                                        : { color: COVERAGE_ONE_WAY_COLOR, weight: 2, opacity: 0.75, dashArray: '6 6' }
                                    }
                                  />
                                ))}
                                <Marker position={station.reporterPosition} icon={createStationMarkerIcon(theme.palette.primary.main)}>
                                  <LeafletTooltip permanent direction="top" offset={[0, -28]} opacity={1}>
                                    {station.reporterCallsign}
                                  </LeafletTooltip>
                                </Marker>
                                {mappableHeard.map((h) => (
                                  <Marker key={h.checkInId} position={h.position as [number, number]} icon={createStationMarkerIcon(theme.palette.grey[600])}>
                                    <LeafletTooltip permanent direction="top" offset={[0, -28]} opacity={1}>
                                      {h.callsign}
                                    </LeafletTooltip>
                                  </Marker>
                                ))}
                              </MapContainer>
                            </Box>
                          )}
                        </Paper>
                      </Grid>
                    );
                  })}
                </Grid>
              </Box>
            )}
          </>
        )}

        {/* ========== SECTION 8: CHECK-IN LOG ========== */}
        {/* Always shown, and in every export */}
        {/* Details: the net's fields that it turned on and somebody filled
            in, Spotter # through Relayed By then its own fields such as
            FLDIGI (utils/checkInFields.ts::logColumns), one "Label: value"
            line each. One column rather than one per field, so the log stays
            the page's width however many fields a net uses, and the PDF
            never clips one off the right edge. */}
        <Box>
        <ReportSectionTitle
          sx={{ mb: 2 }}
        >
          Check-in Log ({stationCount} station{stationCount !== 1 ? 's' : ''}{stationCount !== checkInCount ? `, ${checkInCount} check-ins` : ''})
        </ReportSectionTitle>

        <TableContainer component={Paper} variant="outlined" sx={{ mb: 3, overflowX: 'auto' }}>
          <Table size="small">
            <TableHead>
              <TableRow sx={{ backgroundColor: theme.palette.action.hover }}>
                <TableCell sx={{ fontWeight: 'bold' }}>#</TableCell>
                <TableCell sx={{ fontWeight: 'bold' }}>Time</TableCell>
                <TableCell sx={{ fontWeight: 'bold' }}>Callsign</TableCell>
                <TableCell sx={{ fontWeight: 'bold' }}>Name</TableCell>
                {showFor && <TableCell sx={{ fontWeight: 'bold' }}>For</TableCell>}
                <TableCell sx={{ fontWeight: 'bold' }}>{netHasSites(sites) ? 'Site / Location' : 'Location'}</TableCell>
                <TableCell sx={{ fontWeight: 'bold' }}>Status</TableCell>
                <TableCell sx={{ fontWeight: 'bold' }}>Channels</TableCell>
                {logFields.length > 0 && <TableCell sx={{ fontWeight: 'bold' }}>Details</TableCell>}
              </TableRow>
            </TableHead>
            <TableBody>
              {stationLog.map((group, index) => {
                const checkIn = group.row;
                const first = group.rows[0];
                const place = placeChoice(checkIn);
                return (
                  <TableRow key={group.key} sx={{ '&:nth-of-type(odd)': { backgroundColor: theme.palette.action.hover }, ...(checkIn.deleted ? { '& td, & td *': { textDecoration: 'line-through' } } : {}), pageBreakInside: 'avoid', breakInside: 'avoid' }}>
                    <TableCell>{stationLogNumbers[index] ?? ''}</TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap', fontSize: '0.75rem' }}>
                      <RevisionProjected row={first} enabled project={(row) => checkInTimeText(row as any, (at) => formatTimeWithDate(at, user?.prefer_utc || false))} />{checkInTimeText(first, (at) => formatTimeWithDate(at, user?.prefer_utc || false))}
                      {/* More than one check-in here: how many, and the last */}
                      {group.rows.length > 1 && (
                        <Typography component="div" variant="caption" sx={{
                          color: "text.secondary"
                        }}>
                          {group.rows.length} check-ins, last {checkInTimeText(checkIn, (at) => formatTimeWithDate(at, user?.prefer_utc || false))}
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2" sx={{
                        fontWeight: "medium"
                      }}><RevisionOriginal row={checkIn} path={['callsign']} enabled />{checkIn.callsign}</Typography><EarlierCorrections group={group} preferUtc={user?.prefer_utc || false} enabled site={(id) => placeChoiceLabel(`site:${id}`, sites)} frequency={getFrequencyById} />
                    </TableCell>
                    <TableCell><RevisionOriginal row={checkIn} path={['name']} enabled />{checkIn.name || '—'}</TableCell>
                    {showFor && <TableCell><RevisionProjected row={checkIn} enabled project={(row) => representsText(row as any)} />{representsText(checkIn)}</TableCell>}
                    <TableCell sx={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      <RevisionProjected row={checkIn} enabled project={(row) => { const choice = placeChoice(row as any); return choice?.startsWith('site:') ? placeChoiceLabel(choice, sites) : (row.location || (choice ? placeChoiceLabel(choice, sites) : '—')); }} />{place && place.startsWith('site:') ? placeChoiceLabel(place, sites) : (checkIn.location || (place ? placeChoiceLabel(place, sites) : '—'))}
                    </TableCell>
                    <TableCell>
                      <RevisionOriginal row={checkIn} path={['status']} enabled /><StatusBadge status={checkIn.status} />
                    </TableCell>
                    {/* Checked in on: plain. Listed, not worked: in brackets. Offline: struck through. */}
                    <TableCell sx={{ fontSize: '0.75rem' }}>
                      {!checkIn.deleted && removedChannels(group.rows).map((id) => <div key={`old-${id}`}><del>{getFrequencyById(id)}</del></div>)}
                      {group.worked.length + group.listed.length === 0 ? '—' : (
                        [...group.worked.map((fid) => ({ fid, worked: true })), ...group.listed.map((fid) => ({ fid, worked: false }))].map(({ fid, worked }) => (
                          <div key={fid} style={group.offline[fid] ? { textDecoration: 'line-through', opacity: 0.6 } : undefined}>
                            {worked ? getFrequencyById(fid) : `(${getFrequencyById(fid)})`}
                          </div>
                        ))
                      )}
                    </TableCell>
                    {logFields.length > 0 && (
                      <TableCell sx={{ minWidth: 180, maxWidth: 320, fontSize: '0.75rem', overflowWrap: 'anywhere' }}>
                        {logFields.map((column) => { const row = [...group.rows].reverse().find((r) => logColumnValue(r, column) || (r.original_values && logColumnValue(r.original_values, column))); return { column, row, value: row ? logColumnValue(row, column) : '' }; })
                          .filter(({ row }) => row)
                          .map(({ column, row, value }) => (
                            <div key={column.name}>
                              <strong>{column.label}:</strong> <RevisionOriginal row={row} path={column.custom ? ['custom_fields', column.name] : [column.name]} enabled format={(v) => column.checkbox ? (String(v).toLowerCase() === 'true' ? 'Yes' : '') : String(v)} />{value}
                            </div>
                          ))}
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}
              {checkIns.length === 0 && (
                <TableRow>
                  <TableCell colSpan={(logFields.length > 0 ? 8 : 7) + (showFor ? 1 : 0)} align="center">
                    <Typography sx={{
                      color: "text.secondary"
                    }}>No check-ins recorded</Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
        {/* What the brackets and strikes in Channels mean, when any appear */}
        {stationLog.some((g) => g.listed.length > 0 || Object.keys(g.offline).length > 0) && (
          <Typography
            variant="caption"
            component="p"
            sx={{
              color: "text.secondary",
              mt: -2,
              mb: 3
            }}>
            Channels in brackets were listed as reachable but not checked in on. Struck-through channels were marked offline.
          </Typography>
        )}
        </Box>

        {/* ========== SECTION 9: ANNOUNCEMENTS (schedule announcements and net notes) ========== */}
        {/* Reports tab switch "announcements". The schedule's standing
            announcements, then this net's own Notes, in the app's Markdown.
            The bordered style keeps headings in the text color: report text
            never takes the theme's primary color (docs/DESIGN.md "Reports"). */}
        {allowed('announcements') && hasContent.announcements && (
          <>
            <ReportSectionTitle sx={{ mb: 2 }}>Announcements</ReportSectionTitle>
            <Paper variant="outlined" sx={{ p: 2, mb: 3 }}>
              {/* Shows when the schedule has announcements */}
              {scheduleAnnouncements.trim() && (
                <Box sx={{ mb: netNotes ? 3 : 0 }}>
                  <Typography variant="subtitle1" gutterBottom sx={{
                    fontWeight: "medium"
                  }}>Schedule announcements</Typography>
                  <MarkdownRender content={scheduleAnnouncements} emptyText="" variant="bordered" />
                </Box>
              )}
              {/* Shows when this net has notes of its own */}
              {netNotes && (
                <Box>
                  <Typography variant="subtitle1" gutterBottom sx={{
                    fontWeight: "medium"
                  }}>Notes</Typography>
                  <MarkdownRender content={netNotes} emptyText="" variant="bordered" />
                </Box>
              )}
            </Paper>
          </>
        )}

        {/* ========== SECTION 10: TOPIC OF THE WEEK (if enabled and responses exist) ========== */}
        {/* Reports tab switch "topic" */}
        {allowed('topic') && topicPrompt && (
          <>
            <ReportSectionTitle sx={{ mb: 2 }}>
              Topic of the Week ({topicResponses.length} response{topicResponses.length !== 1 ? 's' : ''})
            </ReportSectionTitle>

            <Paper variant="outlined" sx={{ p: 2, mb: 3 }}>
              <Typography variant="subtitle1" gutterBottom sx={{
                fontWeight: "medium"
              }}>
                {topicPrompt}
              </Typography>
              {topicResponses.length > 0 ? (
                <TableContainer sx={{ overflowX: 'auto' }}>
                  <Table size="small">
                    <TableHead>
                      <TableRow sx={{ backgroundColor: theme.palette.action.hover }}>
                        <TableCell sx={{ fontWeight: 'bold', width: 100 }}>Callsign</TableCell>
                        <TableCell sx={{ fontWeight: 'bold', width: 150 }}>Name</TableCell>
                        <TableCell sx={{ fontWeight: 'bold' }}>Answer</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {topicResponses.map((r: TopicResponse, i: number) => (
                        <TableRow key={i} sx={{ '&:nth-of-type(odd)': { backgroundColor: theme.palette.action.hover } }}>
                          <TableCell><Typography variant="body2" sx={{
                            fontWeight: "medium"
                          }}>{r.callsign}</Typography></TableCell>
                          <TableCell>{r.name || '—'}</TableCell>
                          <TableCell>{r.response}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              ) : (
                <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>No responses recorded.</Typography>
              )}
            </Paper>
          </>
        )}

        {/* ========== SECTION 11: POLL RESULTS (if poll enabled and responses exist) ========== */}
        {/* Reports tab switch "poll" */}
        {allowed('poll') && pollQuestion && pollResults.length > 0 && (
          <>
            <ReportSectionTitle sx={{ mb: 2 }}>
              Poll Results ({pollResults.reduce((s, r) => s + r.count, 0)} response{pollResults.reduce((s, r) => s + r.count, 0) !== 1 ? 's' : ''})
            </ReportSectionTitle>

            <Paper variant="outlined" sx={{ p: 2, mb: 3 }}>
              <Typography variant="subtitle1" gutterBottom sx={{
                fontWeight: "medium"
              }}>
                {pollQuestion}
              </Typography>
              <ResponsiveContainer width="100%" height={Math.max(160, pollResults.length * 48)}>
                <BarChart
                  data={pollResults.map(r => ({ name: r.response, count: r.count }))}
                  layout="vertical"
                  margin={{ top: 4, right: 40, left: 8, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis dataKey="name" type="category" width={180} tick={{ fontSize: 12 }} />
                  <RechartsTooltip formatter={(v) => [`${v} vote${v !== 1 ? 's' : ''}`, 'Votes']} />
                  <Bar isAnimationActive={false} dataKey="count" fill={theme.palette.primary.main} radius={[0, 4, 4, 0]}>
                    {pollResults.map((_, index) => (
                      <Cell key={`poll-cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              {/* Tabular fallback for PDF export */}
              <TableContainer sx={{ mt: 2, overflowX: 'auto' }}>
                <Table size="small">
                  <TableHead>
                    <TableRow sx={{ backgroundColor: theme.palette.action.hover }}>
                      <TableCell sx={{ fontWeight: 'bold' }}>Response</TableCell>
                      <TableCell sx={{ fontWeight: 'bold', width: 80 }} align="right">Votes</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {pollResults.map((r: PollResult, i: number) => (
                      <TableRow key={i} sx={{ '&:nth-of-type(odd)': { backgroundColor: theme.palette.action.hover } }}>
                        <TableCell>{r.response}</TableCell>
                        <TableCell align="right">{r.count}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Paper>
          </>
        )}

        {/* ========== SECTION 12: CHAT MESSAGES (operator messages only) ========== */}
        {/* Reports tab switch "chat_log" */}
        {allowed('chat') && userChatMessages.length > 0 && (
          <>
            <ReportSectionTitle sx={{ mb: 2 }}>
              Chat Messages ({userChatMessages.length} message{userChatMessages.length !== 1 ? 's' : ''})
            </ReportSectionTitle>
            
            <TableContainer component={Paper} variant="outlined" sx={{ mb: 3, overflowX: 'auto' }}>
              <Table size="small">
                <TableHead>
                  <TableRow sx={{ backgroundColor: theme.palette.action.hover }}>
                    <TableCell sx={{ fontWeight: 'bold', width: 140 }}>Time</TableCell>
                    <TableCell sx={{ fontWeight: 'bold', width: 100 }}>From</TableCell>
                    <TableCell sx={{ fontWeight: 'bold' }}>Message</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {userChatMessages.map((msg: ChatMessage) => (
                    <TableRow key={msg.id}>
                      <TableCell sx={{ whiteSpace: 'nowrap', fontSize: '0.75rem' }}>
                        {formatTimeWithDate(msg.created_at, user?.prefer_utc || false)}
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2" sx={{
                          fontWeight: "medium"
                        }}>
                          {msg.callsign || 'Unknown'}
                        </Typography>
                      </TableCell>
                      <TableCell>{formatChatMessageText(msg.message)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          </>
        )}

        {/* ========== SECTION 13: ICS-309 FORMAT (if enabled) ========== */}
        {/* Reports tab switch "ics309_log" */}
        {/* Same ICS309PrintView used by NetView's standalone "ICS-309 PDF"
            button, fed by the same GET .../export/ics309?format=json data --
            one accurate rendering of this form, not a second approximation
            built from checkIns/net directly. See TRAFFIC-HANDLING-DESIGN.md
            section 4.5. */}
        {/* In the PDF the form starts on a page of its own and every page of
            it repeats blocks 1-4, the column headings and blocks 6-7: the
            view draws page-sized sheets (data-pdf-page) at the PDF's content
            width and page height, which utils/pdfExport.ts::exportToPdf puts
            on pages of their own (GitHub #23). The section title stays on
            screen only; the form carries its own, and in the PDF this title
            would be left at the foot of the page before. */}
        {allowed('ics309') && net.ics309_enabled && ics309LogData && (
          <>
            <Box data-export-hide>
              <ReportSectionTitle sx={{ mb: 2 }}>
                ICS-309 Communications Log
              </ReportSectionTitle>
            </Box>

            <Box sx={{ mb: 3, overflowX: 'auto' }}>
              <ICS309PrintView
                id="net-report-ics309-view"
                data={ics309LogData}
                revisionNote={selectedRevision && selectedRevision.number !== net.log_revision ? "Other entries show the current log." : undefined}
                revision={revisionFooter(selectedRevision?.number ?? net.log_revision, selectedRevision?.time ?? net.log_revision_at, (date) => formDate(date, !!user?.prefer_utc), net.log_replaces_sent_at)}
                width={PRINT_PAGE_WIDTH - 2 * REPORT_PAPER_PADDING_PX}
                pageHeight={PRINT_PAGE_HEIGHT_WITH_FOOTER}
              />
            </Box>
          </>
        )}

        {/* ========== SECTION 14: ACTIVITY LOG (automated event entries only) ========== */}
        {/* Always on the page; an export can leave it out */}
        {allowed('activity') && systemLogMessages.length > 0 && (
          <>
            <ReportSectionTitle sx={{ mb: 2 }}>
              Activity Log ({systemLogMessages.length} event{systemLogMessages.length !== 1 ? 's' : ''})
            </ReportSectionTitle>
            
            <TableContainer component={Paper} variant="outlined" sx={{ mb: 3, overflowX: 'auto' }}>
              <Table size="small">
                <TableHead>
                  <TableRow sx={{ backgroundColor: theme.palette.action.hover }}>
                    <TableCell sx={{ fontWeight: 'bold', width: 140 }}>Time</TableCell>
                    <TableCell sx={{ fontWeight: 'bold' }}>Event</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {systemLogMessages.map((msg: ChatMessage) => (
                    <TableRow key={msg.id} sx={{ backgroundColor: theme.palette.action.hover }}>
                      <TableCell sx={{ whiteSpace: 'nowrap', fontSize: '0.75rem' }}>
                        {formatTimeWithDate(msg.created_at, user?.prefer_utc || false)}
                      </TableCell>
                      <TableCell sx={{ fontStyle: 'italic', color: 'text.secondary', fontSize: '0.85rem' }}>
                        {msg.message}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          </>
        )}

        {/* ========== FOOTER ========== */}
        <ReportFooter generatedAt={formatDateTime(new Date().toISOString(), user?.prefer_utc || false)} />
      </ReportPaper>

      {/* ========== SOCIAL-MEDIA SUMMARY IMAGES (off-screen) ========== */}
      {/* Mounted only for the length of an Export PNG run; see handleExportAllPngs. */}
      {socialExporting && (
        <SocialSummaryImages
          accentColors={net.logo_accent_colors}
          logoUrl={net.logo_url}
          title={net.name}
          when={reportSpan?.when}
          whenDetail={reportSpan?.detail}
          figures={reportFigures}
          timeline={timelineData}
          binSize={binSize}
          statusCounts={stats.status_counts}
          frequencyCounts={stats.check_ins_by_frequency}
          rows={socialRows}
          draftNotice={draftNotice}
          showFigures={!socialSections || socialSections.includes('figures')}
          showGraphs={!socialSections || socialSections.includes('graphs')}
        />
      )}

      {/* ========== EXPORT: CHOOSE SECTIONS ========== */}
      {/* Opens from Export PDF / Export PNG, and from ?export= (statistics page) */}
      <ExportSectionsDialog
        open={exportPicker !== null}
        format={exportPicker ?? 'pdf'}
        sections={pickerSections}
        initial={pickerInitial}
        onCancel={() => setExportPicker(null)}
        onExport={handlePickedExport}
      />

      {/* ========== FULLSCREEN EXPAND DIALOG ========== */}
      <Dialog fullScreen open={expandedCard !== null} onClose={() => setExpandedCard(null)}>
        <AppBar sx={{ position: 'relative' }} elevation={1}>
          <Toolbar>
            <Typography variant="h6" sx={{ flex: 1 }}>
              {expandedCard === 'status' && 'Check-in Status'}
              {expandedCard === 'activity' && `Check-in Activity — ${binSize}-min windows`}
              {expandedCard === 'frequency' && 'Check-ins by Frequency'}
              {expandedCard === 'map' && `Check-in Map (${mappedCheckIns.length} locations)`}
            </Typography>
            <IconButton color="inherit" edge="end" onClick={() => setExpandedCard(null)}>
              <CloseIcon />
            </IconButton>
          </Toolbar>
        </AppBar>

        <Box sx={{ p: 3, height: 'calc(100vh - 64px)', display: 'flex', flexDirection: 'column' }}>

          {/* ---- Expanded: Status Pie ---- */}
          {expandedCard === 'status' && statusData.length > 0 && (
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie isAnimationActive={false} data={statusData} cx="50%" cy="45%" outerRadius="35%" dataKey="value"
                  label={({ percent = 0 }) => percent > 0.04 ? `${(percent * 100).toFixed(0)}%` : ''}
                  labelLine={{ stroke: '#666', strokeWidth: 1 }}
                >
                  {statusData.map((_, index) => (
                    <Cell key={`exp-cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Legend />
                <RechartsTooltip formatter={(value, name) => [value, name]} />
              </PieChart>
            </ResponsiveContainer>
          )}

          {/* ---- Expanded: Activity Area Chart ---- */}
          {expandedCard === 'activity' && timelineData.length >= 2 && (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={timelineData} margin={{ top: 10, right: 30, left: 0, bottom: 10 }}>
                <defs>
                  <linearGradient id="reportExpandedGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={reportAccent} stopOpacity={0.4} />
                    <stop offset="95%" stopColor={reportAccent} stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                <XAxis dataKey="label" tick={{ fontSize: 13 }}
                  interval={Math.max(0, Math.floor(timelineData.length / 12) - 1)} />
                <YAxis allowDecimals={false} tick={{ fontSize: 13 }}
                  label={{ value: 'Check-ins', angle: -90, position: 'insideLeft', offset: 12, style: { fontSize: 13 } }} />
                <RechartsTooltip formatter={(value) => [value, `check-ins in ${binSize}m`]} />
                <Area isAnimationActive={false} type="basis" dataKey="count" stroke={reportAccent} strokeWidth={2.5}
                  fill="url(#reportExpandedGradient)" dot={false} activeDot={{ r: 6 }} />
              </AreaChart>
            </ResponsiveContainer>
          )}

          {/* ---- Expanded: Frequency Bar Chart ---- */}
          {expandedCard === 'frequency' && showFrequency && (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={frequencyData} layout="vertical" margin={{ top: 10, right: 40, left: 10, bottom: 10 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                <XAxis type="number" tick={{ fontSize: 13 }} />
                <YAxis dataKey="name" type="category" width={160} tick={{ fontSize: 13 }} />
                <RechartsTooltip />
                <Bar isAnimationActive={false} dataKey="count" fill={reportAccent} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}

          {/* ---- Expanded: Map ---- */}
          {expandedCard === 'map' && mappedCheckIns.length > 0 && (
            dualMapData ? (
              <Grid container spacing={2}>
                <Grid
                  size={{
                    xs: 12,
                    md: 6
                  }}>
                  <Box sx={{ height: 'calc(100vh - 130px)', borderRadius: 1, overflow: 'hidden' }}>
                    <MapContainer key="rep-exp-cluster" center={[39.8283, -98.5795]} zoom={4}
                      style={{ height: '100%', width: '100%' }} scrollWheelZoom>
                      <TileLayer attribution={tileAttribution} url={tileUrl} className={tileClassName} />
                      <FitBounds positions={dualMapData.clusterPositions} />
                      {mappedCheckIns.map(mapped => (
                        <Marker key={`rep-exp-c-${mapped.checkIn.id}`}
                          position={[mapped.parsedLocation.lat, mapped.parsedLocation.lon]}
                          icon={createStationMarkerIcon(getCheckInMarkerColor(mapped.checkIn, markerRoles))}>
                          <Popup>
                            <Box sx={{ minWidth: 150 }}>
                              <Typography variant="subtitle2" sx={{
                                fontWeight: "bold"
                              }}>{mapped.checkIn.callsign}</Typography>
                              {mapped.checkIn.name && <Typography variant="body2">{mapped.checkIn.name}</Typography>}
                              <Typography variant="body2" sx={{
                                color: "text.secondary"
                              }}>{mapped.checkIn.location}</Typography>
                              <Box sx={{ mt: 0.5 }}><StatusBadge status={mapped.checkIn.status} /></Box>
                            </Box>
                          </Popup>
                        </Marker>
                      ))}
                    </MapContainer>
                  </Box>
                </Grid>
                <Grid
                  size={{
                    xs: 12,
                    md: 6
                  }}>
                  <Box sx={{ height: 'calc(100vh - 130px)', borderRadius: 1, overflow: 'hidden' }}>
                    <MapContainer key="rep-exp-overview" center={[39.8283, -98.5795]} zoom={4}
                      style={{ height: '100%', width: '100%' }} scrollWheelZoom>
                      <TileLayer attribution={tileAttribution} url={tileUrl} className={tileClassName} />
                      <FitBounds positions={dualMapData.allPositions} />
                      {mappedCheckIns.map(mapped => (
                        <Marker key={`rep-exp-o-${mapped.checkIn.id}`}
                          position={[mapped.parsedLocation.lat, mapped.parsedLocation.lon]}
                          icon={createStationMarkerIcon(getCheckInMarkerColor(mapped.checkIn, markerRoles))}>
                          <Popup>
                            <Box sx={{ minWidth: 150 }}>
                              <Typography variant="subtitle2" sx={{
                                fontWeight: "bold"
                              }}>{mapped.checkIn.callsign}</Typography>
                              {mapped.checkIn.name && <Typography variant="body2">{mapped.checkIn.name}</Typography>}
                              <Typography variant="body2" sx={{
                                color: "text.secondary"
                              }}>{mapped.checkIn.location}</Typography>
                              <Box sx={{ mt: 0.5 }}><StatusBadge status={mapped.checkIn.status} /></Box>
                            </Box>
                          </Popup>
                        </Marker>
                      ))}
                    </MapContainer>
                  </Box>
                </Grid>
              </Grid>
            ) : (
              <Box sx={{ flex: 1, borderRadius: 1, overflow: 'hidden' }}>
                <MapContainer key="rep-exp-single" center={[39.8283, -98.5795]} zoom={4}
                  style={{ height: '100%', width: '100%' }} scrollWheelZoom>
                  <TileLayer attribution={tileAttribution} url={tileUrl} className={tileClassName} />
                  <FitBounds positions={mappedCheckIns.map(m => [m.parsedLocation.lat, m.parsedLocation.lon] as [number, number])} />
                  {mappedCheckIns.map(mapped => (
                    <Marker key={`rep-exp-${mapped.checkIn.id}`}
                      position={[mapped.parsedLocation.lat, mapped.parsedLocation.lon]}
                      icon={createStationMarkerIcon(getCheckInMarkerColor(mapped.checkIn, markerRoles))}>
                      <Popup>
                        <Box sx={{ minWidth: 150 }}>
                          <Typography variant="subtitle2" sx={{
                            fontWeight: "bold"
                          }}>{mapped.checkIn.callsign}</Typography>
                          {mapped.checkIn.name && <Typography variant="body2">{mapped.checkIn.name}</Typography>}
                          <Typography variant="body2" sx={{
                            color: "text.secondary"
                          }}>{mapped.checkIn.location}</Typography>
                          <Box sx={{ mt: 0.5 }}><StatusBadge status={mapped.checkIn.status} /></Box>
                        </Box>
                      </Popup>
                    </Marker>
                  ))}
                </MapContainer>
              </Box>
            )
          )}

        </Box>
      </Dialog>
    </Container>
  );
};

export default NetReport;
