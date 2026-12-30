import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Box,
  Container,
  Typography,
  Paper,
  Grid,
  Skeleton,
  Alert,
  IconButton,
  Tooltip,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  useTheme,
  Button,
  Chip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  MenuItem,
  Snackbar,
  ToggleButton,
  ToggleButtonGroup,
  Tab,
} from '@mui/material';
import ScrollableTabs from '../components/shared/ScrollableTabs';
import {
  ArrowBack,
  Event,
  BarChart as BarChartIconMui,
  Link as LinkIcon,
  OpenInNew as OpenInNewIcon,
  PictureAsPdf as PictureAsPdfIcon,
} from '@mui/icons-material';
import {
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  LineChart,
  Line,
} from 'recharts';
import { statisticsApi, templateApi, netApi } from '../services/api';
import { formatDateTime, formatReportShortDate } from '../utils/dateUtils';
import { getErrorMessage } from '../utils/apiErrors';
import { useAuth } from '../contexts/AuthContext';
import { exportElementToPdf } from '../utils/pdfExport';
import { formatSchedule } from '../components/scheduler/ScheduleCard';
import ReportPaper from '../components/report/ReportPaper';
import ReportPageHeader from '../components/report/ReportPageHeader';
import ReportMasthead from '../components/report/ReportMasthead';
import ReportFigures from '../components/report/ReportFigures';
import ReportSectionTitle from '../components/report/ReportSectionTitle';
import { getScreenReportAccent } from '../components/report/ReportAccent';

interface RegularOperator {
  callsign: string;
  appearances: number;
  percentage: number;
}

interface RoleLeaderEntry {
  user_id: number;
  callsign: string | null;
  name: string | null;
  nets_count: number;
}

interface RelayLeaderEntry {
  callsign: string;
  nets_count: number;
  relays_count: number;
}

interface NetInstance {
  net_id: number;
  name?: string;
  date: string | null;
  closed_at?: string | null;
  check_in_count: number;
  unique_operators: number;
  ncs_callsigns?: string[];
}

interface TemplateStats {
  template_id: number;
  template_name: string;
  template_owner_id?: number;
  filter_days?: number;
  total_instances: number;
  total_check_ins: number;
  avg_check_ins_per_instance: number;
  unique_operators: number;
  regular_operators: RegularOperator[];
  check_in_leaderboard?: RegularOperator[];
  ncs_leaderboard?: RoleLeaderEntry[];
  logger_leaderboard?: RoleLeaderEntry[];
  relay_leaderboard?: RelayLeaderEntry[];
  instances: NetInstance[];
  // Report masthead: the schedule's logo, its accent colors (see
  // components/report/ReportAccent.tsx) and its repeat pattern.
  logo_url?: string | null;
  logo_accent_colors?: string[];
  schedule_type?: string;
  schedule_config?: any;
}

// Time-window filter values that map directly to the backend ?days= param.
// 0 means "all time" on the backend.
type WindowDays = 30 | 90 | 365 | 0;
const WINDOW_OPTIONS: { value: WindowDays; label: string }[] = [
  { value: 30, label: '30d' },
  { value: 90, label: '90d' },
  { value: 365, label: '1y' },
  { value: 0, label: 'All' },
];

// The same windows spelled out for the report masthead.
const WINDOW_REPORT_LABELS: Record<WindowDays, string> = {
  30: 'Last 30 days',
  90: 'Last 90 days',
  365: 'Last year',
  0: 'All time',
};

// ========== LEADERBOARD TABLE ==========
// Small reusable table for the four leaderboards. Adds a medal icon to the
// top three rows so readers can spot the top performers quickly.
interface LeaderboardRow {
  key: string;
  cells: React.ReactNode[];
}
const MEDALS = ['🥇', '🥈', '🥉'];
const LeaderboardTable: React.FC<{
  columns: string[];
  rows: LeaderboardRow[];
  emptyMessage: string;
}> = ({ columns, rows, emptyMessage }) => {
  if (rows.length === 0) {
    return (
      <Typography
        sx={{
          color: "text.secondary",
          py: 2,
          textAlign: 'center'
        }}>
        {emptyMessage}
      </Typography>
    );
  }
  return (
    <TableContainer sx={{ maxHeight: 420, overflowX: 'auto' }}>
      <Table size="small" stickyHeader>
        <TableHead>
          <TableRow>
            {columns.map((c, idx) => (
              <TableCell key={c} align={idx === 0 ? 'left' : 'right'}>{c}</TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((row, idx) => (
            <TableRow key={row.key} hover>
              {row.cells.map((cell, cidx) => (
                <TableCell key={cidx} align={cidx === 0 ? 'left' : 'right'}>
                  {cidx === 0 ? (
                    <Typography component="span" sx={{
                      fontWeight: idx < 3 ? 'bold' : 'normal'
                    }}>
                      {idx < 3 ? MEDALS[idx] + ' ' : ''}{cell}
                    </Typography>
                  ) : (
                    cell
                  )}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
};

interface LinkableNet {
  id: number;
  name: string;
  status: string | null;
  started_at: string | null;
  closed_at: string | null;
  owner_callsign: string | null;
  current_template_id: number | null;
}

// ========== TYPED LEADERBOARD WRAPPERS ==========
// Thin adapters around LeaderboardTable so the per-leaderboard column/row
// shaping lives in one place and can be reused by both the on-screen tabbed
// view and the stacked PDF-export view.
const CheckInLeaderboard: React.FC<{ data: RegularOperator[] }> = ({ data }) => (
  <LeaderboardTable
    emptyMessage="No check-ins recorded in this window."
    columns={['Callsign', 'Nets', 'Participation']}
    rows={data.map((op) => ({
      key: op.callsign,
      cells: [
        op.callsign,
        op.appearances,
        <Chip
          key="pct"
          label={`${op.percentage}%`}
          size="small"
          color={op.percentage >= 80 ? 'success' : op.percentage >= 50 ? 'info' : 'default'}
        />,
      ],
    }))}
  />
);

const RoleLeaderboard: React.FC<{
  data: RoleLeaderEntry[];
  countLabel: string;
  emptyMessage: string;
}> = ({ data, countLabel, emptyMessage }) => (
  <LeaderboardTable
    emptyMessage={emptyMessage}
    columns={['Operator', countLabel]}
    rows={data.map((row) => ({
      key: String(row.user_id),
      cells: [
        row.callsign
          ? `${row.callsign}${row.name ? ' (' + row.name + ')' : ''}`
          : (row.name || `User #${row.user_id}`),
        row.nets_count,
      ],
    }))}
  />
);

const RelayLeaderboard: React.FC<{ data: RelayLeaderEntry[] }> = ({ data }) => (
  <LeaderboardTable
    emptyMessage="No relayed check-ins recorded in this window."
    columns={['Callsign', 'Nets', 'Total Relays']}
    rows={data.map((row) => ({
      key: row.callsign,
      cells: [row.callsign, row.nets_count, row.relays_count],
    }))}
  />
);

const ScheduleStatistics: React.FC = () => {
  const { templateId } = useParams<{ templateId: string }>();
  const navigate = useNavigate();
  const theme = useTheme();
  const { user } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState<TemplateStats | null>(null);

  // Time-window filter for stats. Default 1 year so monthly nets and the
  // occasional SKYWARN net always have meaningful counts; 30 days is too
  // narrow for nets that don't run weekly. Persists across schedules for
  // the lifetime of the page; triggers a refetch when changed.
  const [windowDays, setWindowDays] = useState<WindowDays>(365);

  // Which leaderboard tab is active (on-screen view only).
  const [leaderboardTab, setLeaderboardTab] = useState<0 | 1 | 2 | 3>(0);

  // PDF export state. While true, the page swaps the tabbed leaderboard
  // view for a stacked view that renders ALL four leaderboards so they all
  // appear in the captured PDF. Without this, only the active tab would
  // be in the DOM at capture time.
  const [exporting, setExporting] = useState(false);

  // ========== LINK EXISTING NET DIALOG STATE ==========
  // Lets the schedule owner (or admin) attach an ad-hoc net to this schedule
  // so its check-ins start counting against the schedule's stats.
  const [linkDialogOpen, setLinkDialogOpen] = useState(false);
  const [linkableNets, setLinkableNets] = useState<LinkableNet[]>([]);
  const [linkableLoading, setLinkableLoading] = useState(false);
  const [linkableError, setLinkableError] = useState<string | null>(null);
  const [selectedNetId, setSelectedNetId] = useState<number | ''>('');
  const [linkSubmitting, setLinkSubmitting] = useState(false);
  const [linkSuccess, setLinkSuccess] = useState<string | null>(null);

  // Caller can manage this schedule if they own it or are an admin.
  const canManageSchedule = !!(
    stats &&
    user &&
    (user.role === 'admin' || stats.template_owner_id === user.id)
  );

  const refetchStats = async () => {
    if (!templateId) return;
    const response = await statisticsApi.getTemplateStats(parseInt(templateId), windowDays);
    setStats(response.data);
  };

  const openLinkDialog = async () => {
    if (!templateId) return;
    setLinkDialogOpen(true);
    setSelectedNetId('');
    setLinkableError(null);
    setLinkableLoading(true);
    try {
      const resp = await templateApi.linkableNets(parseInt(templateId));
      setLinkableNets(resp.data);
    } catch (err: any) {
      setLinkableError(getErrorMessage(err, 'Failed to load linkable nets'));
    } finally {
      setLinkableLoading(false);
    }
  };

  const submitLink = async () => {
    if (!templateId || selectedNetId === '') return;
    setLinkSubmitting(true);
    setLinkableError(null);
    try {
      await netApi.linkToTemplate(Number(selectedNetId), parseInt(templateId));
      setLinkDialogOpen(false);
      setLinkSuccess('Net linked to this schedule.');
      await refetchStats();
    } catch (err: any) {
      setLinkableError(getErrorMessage(err, 'Failed to link net'));
    } finally {
      setLinkSubmitting(false);
    }
  };

  useEffect(() => {
    const fetchStats = async () => {
      if (!templateId) return;
      
      try {
        setLoading(true);
        const response = await statisticsApi.getTemplateStats(parseInt(templateId), windowDays);
        setStats(response.data);
        setError(null);
      } catch (err: any) {
        console.error('Failed to fetch schedule statistics:', err);
        setError(getErrorMessage(err, 'Failed to load schedule statistics'));
      } finally {
        setLoading(false);
      }
    };

    fetchStats();
  }, [templateId, windowDays]);

  // Export the stats container to PDF. We export the inner content div so the
  // page header / toolbar buttons aren't included in the report. We also
  // toggle `exporting` so the PDF-only stacked leaderboards are mounted
  // (and the on-screen tabbed view hidden) before html2canvas captures.
  const handleExportPdf = async () => {
    if (!stats) return;
    setExporting(true);
    try {
      // Yield to React so the export-mode DOM (all four leaderboards visible,
      // tabbed view hidden) is committed before html2canvas reads it.
      await new Promise((resolve) => setTimeout(resolve, 50));
      const filename = `${(stats.template_name || 'Schedule').replace(/[^a-zA-Z0-9]/g, '_')}_Statistics`;
      await exportElementToPdf('schedule-stats-content', {
        filename,
        orientation: 'portrait',
        pageFooter: `${stats.template_name} · Schedule Report · ${WINDOW_REPORT_LABELS[windowDays]}`,
      });
    } catch (err) {
      console.error('Failed to export PDF:', err);
    } finally {
      setExporting(false);
    }
  };

  if (loading) {
    return (
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Skeleton variant="text" width={300} height={40} />
        <Grid container spacing={3} sx={{ mt: 2 }}>
          {[1, 2, 3, 4].map((i) => (
            <Grid
              key={i}
              size={{
                xs: 12,
                sm: 6,
                md: 3
              }}>
              <Skeleton variant="rectangular" height={100} sx={{ borderRadius: 1 }} />
            </Grid>
          ))}
        </Grid>
        <Skeleton variant="rectangular" height={300} sx={{ mt: 3, borderRadius: 1 }} />
      </Container>
    );
  }

  if (error) {
    return (
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Alert severity="error">{error}</Alert>
        <Button
          startIcon={<ArrowBack />}
          onClick={() => navigate('/scheduler')}
          sx={{ mt: 2 }}
        >
          Back to Scheduler
        </Button>
      </Container>
    );
  }

  if (!stats) {
    return null;
  }

  // Masthead date range: oldest to newest net in the window. Instances
  // arrive newest first.
  const datedInstances = stats.instances.filter(i => i.date);
  const reportRange = datedInstances.length
    ? `${formatReportShortDate(datedInstances[datedInstances.length - 1].date!, user?.prefer_utc || false)} – ${formatReportShortDate(datedInstances[0].date!, user?.prefer_utc || false)}`
    : 'No nets in this window';
  const accent = getScreenReportAccent(stats.logo_accent_colors, theme).accent;

  // Prepare instances data for trend chart (reverse to show oldest first)
  const instancesChartData = [...stats.instances]
    .reverse()
    .map((instance, index) => ({
      name: instance.date 
        ? new Date(instance.date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
        : `Net ${index + 1}`,
      checkIns: instance.check_in_count,
      operators: instance.unique_operators,
      net_id: instance.net_id,
    }));

  return (
    <Container maxWidth="lg" sx={{ py: 4 }}>
      {/* Header (excluded from PDF export) */}
      <ReportPageHeader
        onBack={() => navigate('/scheduler')}
        title={stats.template_name}
        mb={2}
        subtitle={
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Historical statistics for this scheduled net series
          </Typography>
        }
      >
        {/* ========== TIME WINDOW FILTER ========== */}
        {/* Applies to all stats below: instance count, check-in counts,
            leaderboards, and history log. Default 30 days. 0 = all-time. */}
        <ToggleButtonGroup
          value={windowDays}
          exclusive
          size="small"
          onChange={(_, v) => v !== null && setWindowDays(v as WindowDays)}
          aria-label="Time window"
        >
          {WINDOW_OPTIONS.map((opt) => (
            <ToggleButton key={opt.value} value={opt.value} aria-label={opt.label}>
              {opt.label}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        {/* Schedule owners and admins can pull an existing ad-hoc net into this schedule */}
        {canManageSchedule && (
          <Button
            variant="outlined"
            startIcon={<LinkIcon />}
            onClick={openLinkDialog}
          >
            Link Existing Net
          </Button>
        )}
        <Button
          variant="outlined"
          startIcon={<PictureAsPdfIcon />}
          onClick={handleExportPdf}
          disabled={exporting}
        >
          {exporting ? 'Exporting…' : 'Export PDF'}
        </Button>
        <Button
          variant="outlined"
          startIcon={<Event />}
          onClick={() => navigate('/scheduler')}
        >
          Back to Scheduler
        </Button>
      </ReportPageHeader>

      {/* ========== EXPORTABLE STATS CONTENT ========== */}
      {/* Everything inside #schedule-stats-content is captured by the PDF
          export. The header/toolbar above intentionally sits outside it. */}
      <ReportPaper id="schedule-stats-content" accentColors={stats.logo_accent_colors}>
        {/* ========== REPORT MASTHEAD ========== */}
        <ReportMasthead
          logoUrl={stats.logo_url}
          eyebrow={`Schedule Report · ${WINDOW_REPORT_LABELS[windowDays]}`}
          title={stats.template_name}
          // A one-time schedule has no meeting pattern to show; its date range says it all.
          when={stats.schedule_type && stats.schedule_type !== 'ad_hoc' && stats.schedule_type !== 'demo'
            ? formatSchedule({ schedule_type: stats.schedule_type, schedule_config: stats.schedule_config })
            : undefined}
          whenDetail={reportRange}
        />

        {/* ========== SUMMARY FIGURES ========== */}
        <ReportFigures
          figures={[
            { value: stats.total_instances, label: 'Nets Held' },
            { value: stats.total_check_ins, label: 'Total Check-ins' },
            { value: stats.avg_check_ins_per_instance, label: 'Avg per Net' },
            { value: stats.unique_operators, label: 'Unique Operators' },
          ]}
        />

      <Grid container spacing={3}>
        {/* Check-ins Over Time */}
        {instancesChartData.length > 1 && (
          <Grid size={12}>
            <Paper variant="outlined" sx={{ p: 3 }}>
              <ReportSectionTitle sx={{ mt: 0 }}>Check-ins Over Time</ReportSectionTitle>
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={instancesChartData}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                  <XAxis 
                    dataKey="name" 
                    tick={{ fontSize: 12 }}
                    interval="preserveStartEnd"
                  />
                  <YAxis />
                  <RechartsTooltip
                    contentStyle={{
                      backgroundColor: theme.palette.background.paper,
                      border: `1px solid ${theme.palette.divider}`,
                    }}
                  />
                  <Line isAnimationActive={false} 
                    type="monotone" 
                    dataKey="checkIns" 
                    name="Check-ins"
                    stroke={accent}
                    strokeWidth={2}
                    dot={{ fill: accent }}
                  />
                  <Line isAnimationActive={false} 
                    type="monotone" 
                    dataKey="operators" 
                    name="Unique Operators"
                    stroke="#7b8190"
                    strokeWidth={2}
                    strokeDasharray="5 4"
                    dot={{ fill: '#7b8190' }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </Paper>
          </Grid>
        )}

        {/* ========== LEADERBOARDS ========== */}
        {/* Two layouts share the same data: a compact tabbed view for the
            screen, and a stacked view (all four leaderboards visible) used
            during PDF export so every leaderboard ends up in the report. */}
        <Grid
          size={{
            xs: 12,
            md: exporting ? 12 : 6
          }}>
          <Paper variant="outlined" sx={{ p: 3, height: '100%' }}>
            <ReportSectionTitle sx={{ mt: 0 }}>Leaderboards</ReportSectionTitle>

            {/* ----- TABBED VIEW (on-screen only) ----- */}
            {!exporting && (
              <>
                <ScrollableTabs
                  value={leaderboardTab}
                  onChange={(_, v) => setLeaderboardTab(v)}
                  sx={{ mb: 1 }}
                >
                  <Tab label={`Check-ins (${stats.check_in_leaderboard?.length ?? stats.regular_operators.length})`} />
                  <Tab label={`NCS (${stats.ncs_leaderboard?.length ?? 0})`} />
                  <Tab label={`Logger (${stats.logger_leaderboard?.length ?? 0})`} />
                  <Tab label={`Relay (${stats.relay_leaderboard?.length ?? 0})`} />
                </ScrollableTabs>

                {leaderboardTab === 0 && (
                  <CheckInLeaderboard data={stats.check_in_leaderboard ?? stats.regular_operators} />
                )}
                {leaderboardTab === 1 && (
                  <RoleLeaderboard
                    data={stats.ncs_leaderboard ?? []}
                    countLabel="Nets Run"
                    emptyMessage="No NCS assignments recorded in this window."
                  />
                )}
                {leaderboardTab === 2 && (
                  <RoleLeaderboard
                    data={stats.logger_leaderboard ?? []}
                    countLabel="Nets Logged"
                    emptyMessage="No Logger assignments recorded in this window."
                  />
                )}
                {leaderboardTab === 3 && (
                  <RelayLeaderboard data={stats.relay_leaderboard ?? []} />
                )}
              </>
            )}

            {/* ----- STACKED VIEW (PDF export only) ----- */}
            {/* Renders every leaderboard sequentially so the static PDF
                contains all four — the user can't click tabs in a PDF. */}
            {/* The on-screen tables scroll at 420 px; unbounded here, or the
                PDF would capture only their first rows. */}
            {exporting && (
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3, '& .MuiTableContainer-root': { maxHeight: 'none' } }}>
                <Box>
                  <Typography variant="subtitle1" gutterBottom sx={{
                    fontWeight: "bold"
                  }}>
                    Check-in Leaderboard
                  </Typography>
                  <CheckInLeaderboard data={stats.check_in_leaderboard ?? stats.regular_operators} />
                </Box>
                <Box>
                  <Typography variant="subtitle1" gutterBottom sx={{
                    fontWeight: "bold"
                  }}>
                    NCS Leaderboard
                  </Typography>
                  <RoleLeaderboard
                    data={stats.ncs_leaderboard ?? []}
                    countLabel="Nets Run"
                    emptyMessage="No NCS assignments recorded in this window."
                  />
                </Box>
                <Box>
                  <Typography variant="subtitle1" gutterBottom sx={{
                    fontWeight: "bold"
                  }}>
                    Logger Leaderboard
                  </Typography>
                  <RoleLeaderboard
                    data={stats.logger_leaderboard ?? []}
                    countLabel="Nets Logged"
                    emptyMessage="No Logger assignments recorded in this window."
                  />
                </Box>
                <Box>
                  <Typography variant="subtitle1" gutterBottom sx={{
                    fontWeight: "bold"
                  }}>
                    Relay Leaderboard
                  </Typography>
                  <RelayLeaderboard data={stats.relay_leaderboard ?? []} />
                </Box>
              </Box>
            )}
          </Paper>
        </Grid>

        {/* ========== HISTORY LOG (Recent Net Instances) ========== */}
        <Grid
          size={{
            xs: 12,
            md: exporting ? 12 : 6
          }}>
          <Paper variant="outlined" sx={{ p: 3, height: '100%' }}>
            <ReportSectionTitle sx={{ mt: 0 }}>Net History</ReportSectionTitle>
            {/* Scrolls on screen; unbounded while exporting, or the PDF would
                capture only the first 480 px of a long history. */}
            <TableContainer sx={{ maxHeight: exporting ? 'none' : 480 }}>
              <Table size="small" stickyHeader={!exporting}>
                <TableHead>
                  <TableRow>
                    <TableCell>Date</TableCell>
                    <TableCell>NCS</TableCell>
                    <TableCell align="right">Check-ins</TableCell>
                    <TableCell align="right">Operators</TableCell>
                    {/* Links do nothing in a PDF, so the column is left out of it. */}
                    {!exporting && <TableCell align="right">Actions</TableCell>}
                  </TableRow>
                </TableHead>
                <TableBody>
                  {stats.instances.map((instance) => (
                    <TableRow key={instance.net_id} hover>
                      <TableCell>
                        {instance.date 
                          ? formatDateTime(instance.date, user?.prefer_utc || false)
                          : '—'
                        }
                      </TableCell>
                      <TableCell>
                        {instance.ncs_callsigns && instance.ncs_callsigns.length > 0
                          ? instance.ncs_callsigns.join(', ')
                          : '—'}
                      </TableCell>
                      <TableCell align="right">{instance.check_in_count}</TableCell>
                      <TableCell align="right">{instance.unique_operators}</TableCell>
                      {!exporting && (
                        <TableCell align="right">
                          <Tooltip title="View net">
                            <IconButton
                              size="small"
                              onClick={() => navigate(`/nets/${instance.net_id}`)}
                            >
                              <OpenInNewIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="View net statistics">
                            <IconButton
                              size="small"
                              onClick={() => navigate(`/statistics/nets/${instance.net_id}`)}
                            >
                              <BarChartIconMui fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        </TableCell>
                      )}
                    </TableRow>
                  ))}
                  {stats.instances.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={exporting ? 4 : 5} align="center">
                        <Typography
                          sx={{
                            color: "text.secondary",
                            py: 2
                          }}>
                          No nets in the selected time window.
                        </Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        </Grid>
      </Grid>
      </ReportPaper>{/* end #schedule-stats-content */}

      {/* ========== LINK EXISTING NET DIALOG ========== */}
      {/* Owner/admin selects one of their nets that is not already attached to this
          schedule and links it. After success, the net's check-ins will count toward
          this schedule's stats. */}
      <Dialog
        open={linkDialogOpen}
        onClose={() => !linkSubmitting && setLinkDialogOpen(false)}
        maxWidth="sm"
        fullWidth
        slotProps={{
          paper: { sx: { m: { xs: 1, sm: 4 } } }
        }}
      >
        <DialogTitle>Link Existing Net to {stats.template_name}</DialogTitle>
        <DialogContent>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mb: 2
            }}>
            Attach a net that was started outside this schedule (for example an
            ad-hoc net) so its check-ins count toward this schedule's statistics.
          </Typography>
          {linkableError && (
            <Alert severity="error" sx={{ mb: 2 }}>{linkableError}</Alert>
          )}
          {linkableLoading ? (
            <Skeleton variant="rectangular" height={56} />
          ) : linkableNets.length === 0 ? (
            <Alert severity="info">
              No eligible nets to link. You can only link nets you own that are not
              already attached to this schedule.
            </Alert>
          ) : (
            <TextField
              select
              fullWidth
              label="Net to link"
              value={selectedNetId}
              onChange={(e) => setSelectedNetId(Number(e.target.value))}
              slotProps={{
                select: { MenuProps: { slotProps: { paper: { sx: { maxHeight: 400 } } } } }
              }}
            >
              {linkableNets.map((n) => {
                const dateLabel = n.started_at
                  ? formatDateTime(n.started_at, user?.prefer_utc || false)
                  : 'not started';
                const detached = n.current_template_id == null
                  ? 'unscheduled'
                  : `currently linked to schedule #${n.current_template_id}`;
                return (
                  <MenuItem key={n.id} value={n.id}>
                    <Box>
                      <Typography variant="body2">
                        #{n.id} — {n.name}
                      </Typography>
                      <Typography variant="caption" sx={{
                        color: "text.secondary"
                      }}>
                        {dateLabel} · {n.status || 'unknown'} · {detached}
                      </Typography>
                    </Box>
                  </MenuItem>
                );
              })}
            </TextField>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setLinkDialogOpen(false)} disabled={linkSubmitting}>
            Cancel
          </Button>
          <Button
            variant="contained"
            onClick={submitLink}
            disabled={selectedNetId === '' || linkSubmitting}
          >
            {linkSubmitting ? 'Linking…' : 'Link Net'}
          </Button>
        </DialogActions>
      </Dialog>

      <Snackbar
        open={!!linkSuccess}
        autoHideDuration={4000}
        onClose={() => setLinkSuccess(null)}
        message={linkSuccess || ''}
      />
    </Container>
  );
};

export default ScheduleStatistics;
