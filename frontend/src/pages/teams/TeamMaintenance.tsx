import { useEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { useParams, useSearchParams } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Container,
  Fab,
  MenuItem,
  Pagination,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import PrintIcon from '@mui/icons-material/Print';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import TeamTabs from '../../components/teams/TeamTabs';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import TitleLink from '../../components/shared/TitleLink';
import MemberDialog from '../../components/teams/MemberDialog';
import { useManagementMutation } from '../../components/teams/manage/managementRequests';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { DefinitionDialog } from '../../components/teams/maintenance/MaintenanceForms';
import { StatusChip } from '../../components/teams/maintenance/MaintenanceSection';
import ReportPaper from '../../components/report/ReportPaper';
import ReportSectionTitle from '../../components/report/ReportSectionTitle';
import { teamApi, teamAssetApi, type TeamAssetList } from '../../services/api';
import { maintenanceApi, results, statuses, type QueueRow, type Template } from '../../services/teamMaintenance';
import { CATEGORY_LABELS } from '../../utils/teamEquipment';
import { libraryDate } from '../../utils/teamLibrary';
import { getErrorMessage } from '../../utils/apiErrors';
import { exportToPdf } from '../../utils/pdfExport';
import { useAuth } from '../../contexts/AuthContext';

// ========== QUEUE FILTERS ==========
const quick = {
  all: 'All',
  overdue: statuses.overdue,
  due_soon: statuses.due_soon,
  before_checkout: statuses.before_checkout,
  deferred: statuses.deferred,
  failed_blocking: 'Failed blocking',
};
function matches(row: QueueRow, status: string) {
  return (
    status === 'all' ||
    (status === 'failed_blocking' ? row.impact === 'blocking' && row.last_result === 'fail' : row.status === status)
  );
}
// ========== MAINTENANCE QUEUE AND TEMPLATES ==========
function Queue({ team }: { team: number }) {
  const [params] = useSearchParams();
  const [status, setStatus] = useState(params.get('status') || 'all');
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [tab, setTab] = useState('queue');
  const [register, setRegister] = useState<TeamAssetList>();
  const [rows, setRows] = useState<QueueRow[]>([]);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [name, setName] = useState('');
  const [loading, setLoading] = useState(true);
  const [printing, setPrinting] = useState(false);
  const [printRows, setPrintRows] = useState<QueueRow[]>([]);
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState<'new' | Template>();
  const [archive, setArchive] = useState<Template>();
  const [revision, setRevision] = useState(0);
  const report = useRef<HTMLDivElement>(null);
  const [page, setPage] = useState(1);
  const [templateQuery, setTemplateQuery] = useState('');
  const pageSize = 15;
  const closeEdit = () => {
    setDialog(undefined);
    setArchive(undefined);
    setRevision((revision) => revision + 1);
  };
  const remove = useManagementMutation();
  useEffect(() => {
    let active = true;
    Promise.all([teamAssetApi.list(team), teamApi.get(team)])
      .then(([registerResponse, teamResponse]) => {
        if (active) {
          setRegister(registerResponse.data);
          setName(teamResponse.data.name);
        }
      })
      .catch((error) => {
        if (active) setError(getErrorMessage(error, 'Could not load the equipment.'));
      });
    return () => {
      active = false;
    };
  }, [team]);
  const mayRead = register?.may_see_maintenance;
  useEffect(() => {
    if (!mayRead) return;
    let active = true;
    setLoading(true);
    setError('');
    const load = async () => {
      if (tab === 'templates') {
        const response = await maintenanceApi.templates(team);
        if (active) setTemplates(response.data);
      } else {
        const response = await maintenanceApi.queue(team, filters);
        if (active) setRows(response.data);
      }
    };
    load()
      .catch((error) => {
        if (active) setError(getErrorMessage(error, 'Could not load maintenance.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [team, filters, tab, revision, mayRead]);
  const filter = (key: string, value: string) => {
    setPage(1);
    setFilters((previous) => {
      const next = { ...previous };
      if (value) next[key] = value;
      else delete next[key];
      return next;
    });
  };
  const people =
    register?.holder_choices?.filter((member) => member.callsign || member.name).map((member) => ({
      id: String(member.membership_id),
      name: member.callsign || member.name || '',
    })) ?? [];
  const picker = (key: string, label: string, options: { id: number | string; name: string }[]) => (
    <TextField
      size="small"
      select
      label={label}
      sx={{ flex: '1 1 145px', minWidth: 0 }}
      value={filters[key] ?? ''}
      onChange={(event) => filter(key, event.target.value)}
    >
      <MenuItem value="">All</MenuItem>
      {options.map((option) => (
        <MenuItem key={option.id} value={String(option.id)}>
          {option.name}
        </MenuItem>
      ))}
    </TextField>
  );
  const print = async () => {
    setPrinting(true);
    try {
      const { data } = await maintenanceApi.queue(team, filters, true);
      flushSync(() => setPrintRows(data.filter((row) => matches(row, status))));
      const element = report.current?.firstElementChild;
      if (element instanceof HTMLElement)
        await exportToPdf(element, { filename: 'maintenance-work-list', pageFooter: name });
    } catch (event) {
      setError(getErrorMessage(event, 'Could not print the work list.'));
    } finally {
      setPrinting(false);
      setPrintRows([]);
    }
  };
  const shown = rows.filter((row) => matches(row, status));
  const matchingTemplates = templates.filter((template) =>
    [template.name, CATEGORY_LABELS[template.category], template.procedure]
      .join(' ')
      .toLowerCase()
      .includes(templateQuery.toLowerCase()),
  );
  const pages = Math.ceil((tab === 'templates' ? matchingTemplates.length : shown.length) / pageSize);
  const currentPage = Math.min(page, pages || 1);
  const start = (currentPage - 1) * pageSize;
  // A direct link uses the same permission as the register button.
  if (!mayRead) {
    return <Container sx={{ my: 3 }}>
      {error || register
        ? <Alert severity="info">{error || 'Maintenance unavailable.'}</Alert>
        : <CircularProgress aria-label="Loading maintenance" />}
    </Container>;
  }
  return (
    <Container maxWidth="lg" sx={{ my: { xs: 2, sm: 4 }, pb: 10 }}>
      <TeamTrail />
      <Stack spacing={2}>
        <Stack
          direction="row"
          useFlexGap
          sx={{
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: 1
          }}>
          <Typography
            variant="h4"
            component="h1"
            sx={{ display: 'flex', alignItems: 'center', gap: 1, typography: { xs: 'h5', sm: 'h4' } }}
          >
            <BackArrow to={`/teams/${team}/equipment`} label="Back to the equipment" />
            Maintenance
          </Typography>
          {/* Shows on the due queue. */}
          {tab === 'queue' && (
            <Button
              variant="outlined"
              startIcon={<PrintIcon />}
              sx={{ minHeight: 44 }}
              disabled={loading || printing || !shown.length}
              onClick={print}
            >
              Print work list
            </Button>
          )}
        </Stack>
        {/* Reports a failed read or export. */}
        {error && <Alert severity="error">{error}</Alert>}
        {/* ========== QUEUE AND TEMPLATE LISTS ========== */}
        <TeamTabs
          label="Maintenance"
          tabs={[
            { id: 'queue', label: 'Due queue' },
            { id: 'templates', label: 'Templates' },
          ]}
          value={tab}
          onChange={(value) => {
            setTab(value);
            setPage(1);
          }}
        >
          {/* Searches the available category templates. */}
          {tab === 'templates' && (
            <AdminFilterBar
              value={templateQuery}
              onChange={(value) => {
                setTemplateQuery(value);
                setPage(1);
              }}
              placeholder="Search templates…"
            />
          )}
          {/* Shows on the due queue. */}
          {tab === 'queue' && (
            <>
              <AdminFilterBar
                value={filters.name ?? ''}
                onChange={(value) => filter('name', value)}
                placeholder="Search tasks…"
              >
                {picker('asset_id', 'Item', register?.items ?? [])}
                {picker('kit_id', 'Kit', register?.items.filter((asset) => asset.category === 'kit') ?? [])}
                {picker('location_id', 'Location', register?.location_choices ?? [])}
                {picker('holder_id', 'Holder', people)}
                {picker('responsible_id', 'Responsible member', people)}
                {picker(
                  'last_result',
                  'Last result',
                  Object.entries(results).map(([id, label]) => ({ id, name: label })),
                )}
                {['due_from', 'due_to'].map((key, index) => (
                  <TextField
                    size="small"
                    key={key}
                    type="date"
                    label={index ? 'Due through' : 'Due from'}
                    value={filters[key] ?? ''}
                    onChange={(event) => filter(key, event.target.value)}
                    sx={{ flex: '1 1 145px', minWidth: 0 }}
                    slotProps={{
                      inputLabel: { shrink: true }
                    }}
                  />
                ))}
              </AdminFilterBar>
              <Stack
                direction="row"
                sx={{
                  gap: 1,
                  overflowX: 'auto',
                  pb: 1
                }}>
                {Object.entries(quick).map(([key, value]) => (
                  <Chip
                    key={key}
                    size="small"
                    clickable
                    sx={{ flexShrink: 0 }}
                    label={`${value} (${rows.filter((row) => matches(row, key)).length})`}
                    color={key === status ? 'primary' : 'default'}
                    variant={key === status ? 'filled' : 'outlined'}
                    aria-pressed={key === status}
                    onClick={() => {
                      setStatus(key);
                      setPage(1);
                    }}
                  />
                ))}
              </Stack>
            </>
          )}
          {/* Shows the current tab once its request finishes. */}
          {loading ? (
            <CircularProgress aria-label="Loading maintenance" />
          ) : tab === 'queue' ? (
            <>
              {/* Shows when no task meets the selected filters. */}
              {!shown.length && <Typography sx={{
                color: "text.secondary"
              }}>No tasks match.</Typography>}
              <Box component="ul" sx={stripedRows}>
                {shown.slice(start, start + pageSize).map((row) => (
                  <Box component="li" key={row.task_id}>
                    <Stack
                      direction="row"
                      useFlexGap
                      sx={{
                        flexWrap: "wrap",
                        gap: 1,
                        alignItems: "center"
                      }}>
                      <TitleLink to={`/teams/${team}/equipment/${row.asset_id}#maintenance`}>{row.asset_name}</TitleLink>
                      <Typography sx={{
                        fontWeight: "medium"
                      }}>{row.name}</Typography>
                      <StatusChip status={row.status} />
                    </Stack>
                    <Typography variant="body2">
                      {[
                        row.due_on && 'Due ' + libraryDate(row.due_on),
                        row.target_on && 'Revised target ' + libraryDate(row.target_on),
                        row.responsible_name,
                        row.last_result && results[row.last_result],
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </Typography>
                  </Box>
                ))}
              </Box>
            </>
          ) : (
            <Box component="ul" sx={stripedRows}>
              {matchingTemplates.slice(start, start + pageSize).map((template) => (
                <Box component="li" key={template.id}>
                  {/* The team’s own templates open for editing. */}
                  <Typography sx={{
                    fontWeight: "medium"
                  }}>
                    <TitleLink onClick={template.id > 0 && register?.may_edit ? () => setDialog(template) : undefined}>
                      {template.name}
                    </TitleLink>
                  </Typography>
                  <Typography variant="body2">
                    {[
                      CATEGORY_LABELS[template.category],
                      template.interval_count ? `${template.interval_count} ${template.interval_unit}` : 'No interval',
                      template.procedure,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </Typography>
                  {/* Editors can change the team’s own templates. */}
                  {template.id > 0 && register?.may_edit && (
                    <>
                      <Button onClick={() => setDialog(template)}>Edit template</Button>
                      <Button onClick={() => setArchive(template)}>Archive template</Button>
                    </>
                  )}
                </Box>
              ))}
            </Box>
          )}
          {/* Shows when the selected list spans several pages. */}
          {!loading && pages > 1 && (
            <Pagination count={pages} page={currentPage} onChange={(_, nextPage) => setPage(nextPage)} sx={{ mt: 2 }} />
          )}
        </TeamTabs>
        {/* Shows the add action to template editors. */}
        {tab === 'templates' && register?.may_edit && (
          <Fab
            color="primary"
            aria-label="Add template"
            sx={{ position: 'fixed', bottom: 16, right: 16 }}
            onClick={() => setDialog('new')}
          >
            <AddIcon />
          </Fab>
        )}
        {/* Shows the template editor with the register choices. */}
        {dialog && register && (
          <DefinitionDialog
            team={team}
            current={dialog === 'new' ? undefined : dialog}
            register={register}
            onClose={() => setDialog(undefined)}
            onSaved={closeEdit}
          />
        )}
        {/* Confirms that existing item copies keep their instructions. */}
        {archive && (
          <MemberDialog
            title={'Archive ' + archive.name + '?'}
            action="Archive"
            busy={Boolean(remove.busy)}
            error={remove.error}
            onClose={() => setArchive(undefined)}
            onSubmit={() =>
              remove.run('archive', 'Could not save the change.', async () => {
                await maintenanceApi.archiveTemplate(team, archive);
                closeEdit();
              })
            }
          >
            <Typography>Items keep their copies of this template.</Typography>
          </MemberDialog>
        )}
        {/* ========== PRINTED WORK LIST ========== */}
        {/* The export lays out a light copy at Letter width, independent of the screen theme. */}
        {printing && (
          <Box ref={report} aria-hidden sx={{ position: 'absolute', left: '-10000px', width: 800 }}>
            <ReportPaper id="maintenance-work-list">
              <Typography variant="h4">{name}</Typography>
              <ReportSectionTitle>Maintenance work list</ReportSectionTitle>
              {printRows.map((row) => (
                <Box key={row.task_id} sx={{ py: 1, borderBottom: 1, borderColor: 'divider', breakInside: 'avoid' }}>
                  <Typography sx={{
                    fontWeight: "bold"
                  }}>
                    {row.asset_name}: {row.name}
                  </Typography>
                  <Typography variant="body2">
                    {[
                      statuses[row.status],
                      row.due_on && 'Due ' + libraryDate(row.due_on),
                      row.target_on && 'Revised target ' + libraryDate(row.target_on),
                      row.responsible_name,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </Typography>
                  {/* Prints the supplied procedure. */}
                  {row.procedure && <Typography>{row.procedure}</Typography>}
                  {/* Prints the criteria for a pass. */}
                  {row.acceptance && <Typography>Acceptance criteria: {row.acceptance}</Typography>}
                  <Typography variant="body2" sx={{ mt: 1 }}>
                    Date done __________________ Performed by __________________ Result __________
                  </Typography>
                </Box>
              ))}
            </ReportPaper>
          </Box>
        )}
      </Stack>
    </Container>
  );
}

export default function TeamMaintenance() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <Queue key={`${teamId}-${user?.id}-${adminModeOpen}`} team={Number(teamId)} />;
}
