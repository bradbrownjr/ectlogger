import { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Chip,
  Link,
  MenuItem,
  Pagination,
  Paper,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import { teamLibraryApi, type TeamLibraryItem, type TeamAssetDetail, type TeamAssetList } from '../../../services/api';
import {
  impacts,
  maintenanceApi,
  results,
  statuses,
  triggers,
  type Plan,
  type Readiness,
  type Status,
  type Task,
  type Template,
  type WorkRecord,
} from '../../../services/teamMaintenance';
import { getErrorMessage } from '../../../utils/apiErrors';
import { saveBlob } from '../../../utils/teamExport';
import { libraryDate } from '../../../utils/teamLibrary';
import { useManagementMutation } from '../manage/managementRequests';
import { stripedRows } from '../manage/ManagementControls';
import AdminFilterBar from '../../admin/AdminFilterBar';
import MoreMenu from '../../shared/MoreMenu';
import TitleLink from '../../shared/TitleLink';
import useLibraryDownload from '../library/useLibraryDownload';
import MemberDialog from '../MemberDialog';
import { DefinitionDialog, WorkDialog } from './MaintenanceForms';

// ========== TASK STATUS ==========
export function StatusChip({ status }: { status: Status }) {
  return (
    <Chip
      size="small"
      label={statuses[status]}
      variant={status === 'not_scheduled' ? 'outlined' : 'filled'}
      color={
        status === 'overdue'
          ? 'error'
          : status === 'due_soon'
            ? 'warning'
            : status === 'before_checkout'
              ? 'info'
              : 'default'
      }
    />
  );
}

// ========== CUSTODY REMINDERS ==========
export function ServiceReminder({
  team,
  asset,
  checkout = false,
}: {
  team: number;
  asset: number;
  checkout?: boolean;
}) {
  const [lines, setLines] = useState<string[]>([]);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    const request = checkout
      ? maintenanceApi
          .readiness(team, asset)
          .then(({ data }) => [
            ...data.before_checkout,
            ...data.components.flatMap((component) =>
              component.before_checkout.map((name) => component.name + ': ' + name),
            ),
          ])
      : maintenanceApi
          .plan(team, asset)
          .then(({ data }) =>
            data.tasks
              .filter((task) => task.impact === 'blocking' || task.last_result === 'fail')
              .map((task) =>
                [task.name, impacts[task.impact], task.last_result ? results[task.last_result] : 'No result yet'].join(
                  ' · ',
                ),
              ),
          );
    request
      .then((items) => {
        if (active) setLines(items);
      })
      .catch((error) => {
        if (active) setError(getErrorMessage(error, 'Could not load maintenance checks.'));
      });
    return () => {
      active = false;
    };
  }, [team, asset, checkout]);
  if (error) return <Alert severity="warning">{error}</Alert>;
  return lines.length ? (
    <Alert severity="info">
      <strong>{checkout ? 'Due before checkout' : 'Return to service'}</strong>
      <Box component="ul" sx={{ m: 0, pl: 2 }}>
        {lines.map((line, index) => (
          <li key={index}>{line}</li>
        ))}
      </Box>
    </Alert>
  ) : null;
}

type Action = { kind: 'task' | 'work' | 'defer' | 'archive' | 'plan' | 'apply'; task?: Task; record?: WorkRecord };
const buttons = { display: 'flex', flexWrap: 'wrap', gap: 1, '& button': { minHeight: 44 } };

// ========== PLAN CHANGES ==========
function PlanDialog({
  action,
  team,
  asset,
  plan,
  close,
  saved,
}: {
  action: Action;
  team: number;
  asset: TeamAssetDetail;
  plan: Plan;
  close: () => void;
  saved: () => void;
}) {
  const [reason, setReason] = useState(action.kind === 'plan' ? (plan.reason ?? '') : '');
  const [day, setDay] = useState(action.kind === 'plan' ? (plan.review_on ?? '') : '');
  const [templates, setTemplates] = useState<Template[]>([]);
  const [id, setId] = useState('');
  const [loadError, setLoadError] = useState('');
  const { busy, error, run } = useManagementMutation();
  useEffect(() => {
    if (action.kind === 'apply')
      maintenanceApi
        .templates(team)
        .then(({ data }) => setTemplates(data.filter((template) => template.category === asset.category)))
        .catch((error) => setLoadError(getErrorMessage(error, 'Could not load templates.')));
  }, [team, asset.category, action.kind]);
  const title = {
    apply: 'Apply a template',
    defer: 'Defer task',
    plan: 'No scheduled maintenance',
    archive: 'Archive task',
    task: '',
    work: '',
  }[action.kind];
  const submit = () =>
    run('save', 'Could not save the change.', async () => {
      if (action.kind === 'plan') await maintenanceApi.exempt(team, asset.id, reason, day);
      if (action.kind === 'apply') await maintenanceApi.applyTemplate(team, asset.id, Number(id), day || null);
      if (action.kind === 'archive' && action.task) await maintenanceApi.archiveTask(team, asset.id, action.task);
      if (action.kind === 'defer' && action.task?.due_on) {
        await maintenanceApi.deferTask(team, asset.id, action.task.task_id, {
          due_on: action.task.due_on,
          reason,
          target_on: day,
        });
      }
      saved();
    });
  return (
    <MemberDialog
      title={title}
      action={action.kind === 'archive' ? 'Archive' : 'Save'}
      busy={Boolean(busy)}
      error={error || loadError}
      onClose={close}
      onSubmit={submit}
    >
      {/* Names the task affected by this change. */}
      {action.task && <Typography>{action.task.name}</Typography>}
      {/* Archiving keeps earlier work. Other changes need a date. */}
      {action.kind === 'archive' ? (
        <Typography>Earlier work stays in the item's history.</Typography>
      ) : (
        <>
          {/* A template supplies the instructions. Deferrals and exemptions need a reason. */}
          {action.kind === 'apply' ? (
            <TextField select required label="Template" value={id} onChange={(event) => setId(event.target.value)}>
              {templates.map((template) => (
                <MenuItem key={template.id} value={String(template.id)}>
                  {template.name}
                </MenuItem>
              ))}
            </TextField>
          ) : (
            <TextField label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} />
          )}
          <TextField
            type="date"
            label={
              action.kind === 'plan' ? 'Review date' : action.kind === 'defer' ? 'Revised target' : 'First due date'
            }
            required={
              action.kind !== 'apply' || !!templates.find((template) => template.id === Number(id))?.interval_count
            }
            value={day}
            onChange={(event) => setDay(event.target.value)}
            slotProps={{
              inputLabel: { shrink: true }
            }}
          />
        </>
      )}
    </MemberDialog>
  );
}

// ========== ITEM PLAN AND WORK HISTORY ==========
export default function MaintenanceSection({
  team,
  asset,
  register,
}: {
  team: number;
  asset: TeamAssetDetail;
  register: TeamAssetList;
}) {
  const [plan, setPlan] = useState<Plan>();
  const [ready, setReady] = useState<Readiness>();
  const [records, setRecords] = useState<WorkRecord[]>([]);
  const [error, setError] = useState('');
  const [action, setAction] = useState<Action>();
  const [refresh, setRefresh] = useState(0);
  const [library, setLibrary] = useState<TeamLibraryItem[]>([]);
  const libraryFile = useLibraryDownload(team);
  const [historyQuery, setHistoryQuery] = useState('');
  const [historyPage, setHistoryPage] = useState(1);
  const edit = asset.actions.manage_maintenance;
  useEffect(() => {
    let active = true;
    const load = async () => {
      const [readiness, planResponse, historyResponse] = await Promise.all([
        maintenanceApi.readiness(team, asset.id),
        asset.actions.see_maintenance ? maintenanceApi.plan(team, asset.id) : null,
        asset.actions.see_maintenance_history ? maintenanceApi.records(team, asset.id) : null,
      ]);
      if (!active) return;
      setReady(readiness.data);
      setPlan(planResponse?.data);
      setRecords(historyResponse?.data ?? []);
      if (planResponse?.data.tasks.some((task) => task.library_item_id)) {
        const response = await teamLibraryApi.list(team);
        if (active) setLibrary(response.data.items);
      }
    };
    setError('');
    load().catch((error) => {
      if (active) setError(getErrorMessage(error, 'Could not load maintenance.'));
    });
    return () => {
      active = false;
    };
  }, [team, asset, refresh]);
  const saved = () => {
    setAction(undefined);
    setRefresh((revision) => revision + 1);
  };
  const download = async (record: WorkRecord, document: WorkRecord['documents'][number]) => {
    try {
      const response = await maintenanceApi.downloadDocument(team, asset.id, record.id, document.id);
      saveBlob(response.data, document.file_name);
    } catch (error) {
      setError(getErrorMessage(error, 'Could not download the document.'));
    }
  };
  function documentLink(id: number | null) {
    const document = library.find((item) => item.id === id);
    if (!document) return null;
    if (document.kind === 'page')
      return (
        <Link component={RouterLink} to={`/teams/${team}/library/${id}`}>
          {document.title}
        </Link>
      );
    if (document.file)
      return <Button onClick={() => libraryFile.download(document.id, document.file!)}>{document.title}</Button>;
    const url = document.reference?.url || document.url;
    return (
      url && (
        <Link href={url} target="_blank" rel="noreferrer">
          {document.title}
        </Link>
      )
    );
  }
  const history = records.filter((record) =>
    [
      record.task_name,
      record.work,
      record.findings,
      record.next_action,
      record.parts,
      record.performer_label,
      results[record.result],
    ]
      .join(' ')
      .toLowerCase()
      .includes(historyQuery.toLowerCase()),
  );
  const pages = Math.ceil(history.length / 15);
  const page = Math.min(historyPage, pages || 1);
  const needs = ready?.components.filter((component) => component.needs_attention);
  const readinessLines = (
    <>
      {/* Shows review or blocking tasks needing attention on this item, named for whoever may read them. */}
      {ready?.needs_attention && (
        <Alert severity="warning">{['Needs attention', ready.tasks.join(', ')].filter(Boolean).join(': ')}</Alert>
      )}
      {/* Shows affected kit components with links to their own records. */}
      {!!needs?.length && (
        <Box component="ul" sx={stripedRows}>
          {needs.map((component) => (
            <li key={component.asset_id}>
              <TitleLink to={`/teams/${team}/equipment/${component.asset_id}#maintenance`}>{component.name}</TitleLink>
              : {component.tasks.join(', ') || 'needs attention'}
            </li>
          ))}
        </Box>
      )}
    </>
  );
  // Members without plan access see only the equipment readiness lines.
  if (!asset.actions.see_maintenance && !asset.actions.see_maintenance_history) {
    return (
      <>
        {/* Reports a failed readiness read. */}
        {error && <Alert severity="error">{error}</Alert>}
        {readinessLines}
      </>
    );
  }
  if (!error && !asset.actions.see_maintenance && !records.length && !ready?.needs_attention && !needs?.length)
    return null;
  return (
    <Paper id="maintenance" component="section" sx={{ p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere' }}>
      <Stack spacing={1.5}>
        <Typography variant="h6" component="h2">
          Maintenance
        </Typography>
        {/* Reports a failed maintenance read or document download. */}
        {(error || libraryFile.error) && <Alert severity="error">{error || libraryFile.error}</Alert>}
        {readinessLines}
        {/* Shows until the team chooses a plan. */}
        {plan?.state === 'not_reviewed' && <Typography sx={{
          color: "text.secondary"
        }}>Not reviewed</Typography>}
        {/* An exemption keeps its reason and review date. */}
        {plan?.state === 'no_scheduled_maintenance' && (
          <Typography>
            No scheduled maintenance: {plan.reason}. Review {libraryDate(plan.review_on)}.
          </Typography>
        )}
        {/* ========== TASKS AND STATUS ========== */}
        {!!plan?.tasks.length && (
          <Box component="ul" sx={stripedRows}>
            {plan.tasks.map((task) => (
              <Box component="li" key={task.task_id}>
                <Stack
                  direction="row"
                  useFlexGap
                  sx={{
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: 1
                  }}>
                  {/* The name opens the task for someone who may change the plan. */}
                  <Typography sx={{
                    fontWeight: "medium"
                  }}>
                    <TitleLink onClick={edit ? () => setAction({ kind: 'task', task }) : undefined}>{task.name}</TitleLink>
                  </Typography>
                  <StatusChip status={task.status} />
                </Stack>
                <Typography variant="body2">
                  {[
                    impacts[task.impact],
                    task.due_on && 'Due ' + libraryDate(task.due_on),
                    task.target_on && 'Revised target ' + libraryDate(task.target_on),
                    task.deferral_reason,
                    task.responsible_name && 'Responsible: ' + task.responsible_name,
                    task.backup_name && 'Backup: ' + task.backup_name,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </Typography>
                {/* Shows the cadence for a calendar task. */}
                {task.interval_count && (
                  <Typography variant="body2">
                    Every {task.interval_count}{' '}
                    {task.interval_count === 1 ? task.interval_unit?.slice(0, -1) : task.interval_unit}, from the{' '}
                    {task.mode === 'fixed' ? 'scheduled due date' : 'completion date'}.
                  </Typography>
                )}
                {/* Lists the handoffs that open this check. */}
                {!!task.triggers.length && (
                  <Typography variant="body2">
                    {task.triggers.map((trigger) => triggers[trigger]).join(' · ')}
                  </Typography>
                )}
                {/* Shows instructions when supplied. */}
                {task.procedure && <Typography variant="body2">{task.procedure}</Typography>}
                {/* Shows what the team considers a pass. */}
                {task.acceptance && <Typography variant="body2">Acceptance criteria: {task.acceptance}</Typography>}
                {documentLink(task.library_item_id)}
                {/* A qualifying completion supplies this date. */}
                {task.last_passed && (
                  <Typography variant="body2">Last passed: {libraryDate(task.last_passed)}</Typography>
                )}
                {/* Shows a later attempt that did not pass. */}
                {task.last_tried && (
                  <Typography variant="body2">
                    Last tried: {libraryDate(task.last_tried)} ({task.last_result && results[task.last_result]})
                  </Typography>
                )}
                <Box sx={buttons}>
                  {/* The server permits recording work on this task. */}
                  {task.may_record && (
                    <Button onClick={() => setAction({ kind: 'work', task })}>Record work</Button>
                  )}
                  {/* Shows plan controls to viewers who may manage this item. */}
                  {edit && plan && (
                    <>
                      {/* Only a dated task can be deferred. */}
                      <MoreMenu describedAs={`More for ${task.name}`} items={[
                        Boolean(task.due_on) && { label: 'Defer', onClick: () => setAction({ kind: 'defer', task }) },
                        { label: 'Edit task', onClick: () => setAction({ kind: 'task', task }) },
                        { label: 'Archive task', danger: true, onClick: () => setAction({ kind: 'archive', task }) },
                      ]} />
                    </>
                  )}
                </Box>
              </Box>
            ))}
          </Box>
        )}
        {/* Shows plan controls to viewers who may manage this item. */}
        {edit && plan && (
          <Box sx={buttons}>
            <Button variant="outlined" onClick={() => setAction({ kind: 'task' })}>
              Add task
            </Button>
            {/* An exemption is available on an empty plan. */}
            <MoreMenu describedAs="More for maintenance" items={[
              { label: 'Apply a template', onClick: () => setAction({ kind: 'apply' }) },
              { label: 'Record unscheduled work', onClick: () => setAction({ kind: 'work' }) },
              !plan.tasks.length && { label: 'No scheduled maintenance', onClick: () => setAction({ kind: 'plan' }) },
            ]} />
          </Box>
        )}
        {/* ========== WORK HISTORY: includes corrections ========== */}
        {!!records.length && (
          <>
            <Typography variant="subtitle1" component="h3">
              Work history
            </Typography>
            {/* Shows search when history spans several pages. */}
            {records.length > 15 && (
              <AdminFilterBar
                value={historyQuery}
                onChange={(query) => {
                  setHistoryQuery(query);
                  setHistoryPage(1);
                }}
                placeholder="Search work history…"
              />
            )}
            <Box component="ul" sx={stripedRows}>
              {history.slice((page - 1) * 15, page * 15).map((record) => {
                const task = plan?.tasks.find((candidate) => candidate.task_id === record.task_id);
                const corrected = records.some((candidate) => candidate.corrects_id === record.id);
                return (
                  <Box component="li" key={record.id}>
                    <Typography sx={{
                      fontWeight: "medium"
                    }}>
                      {libraryDate(record.done_on)} · {record.task_name ?? 'Unscheduled work or repair'} ·{' '}
                      {results[record.result]}
                    </Typography>
                    <Typography variant="body2">
                      {record.performer_label}: {record.work}
                    </Typography>
                    {[
                      record.findings,
                      record.parts && 'Parts replaced: ' + record.parts,
                      record.next_action && 'Next action: ' + record.next_action,
                      record.past_record && 'Source: ' + record.source,
                      record.corrects_id && 'Corrects an earlier entry',
                      corrected && 'Corrected later',
                    ]
                      .filter(Boolean)
                      .map((line, index) => (
                        <Typography variant="body2" key={index}>
                          {line}
                        </Typography>
                      ))}
                    <Box sx={buttons}>
                      {record.documents.map((document) => (
                        <Button key={document.id} onClick={() => download(record, document)}>
                          {document.file_name}
                        </Button>
                      ))}
                      {/* The server permits correcting this entry. */}
                      {record.may_correct && (
                        <Button onClick={() => setAction({ kind: 'work', task, record })}>
                          Correct record
                        </Button>
                      )}
                    </Box>
                  </Box>
                );
              })}
            </Box>
            {/* Shows navigation for longer histories. */}
            {pages > 1 && <Pagination count={pages} page={page} onChange={(_, nextPage) => setHistoryPage(nextPage)} />}
          </>
        )}
      </Stack>
      {/* Shows while adding or editing a task. */}
      {action?.kind === 'task' && (
        <DefinitionDialog
          team={team}
          asset={asset.id}
          current={action.task}
          register={register}
          onClose={() => setAction(undefined)}
          onSaved={saved}
        />
      )}
      {/* Shows while recording or correcting work. */}
      {action?.kind === 'work' && (
        <WorkDialog
          team={team}
          asset={asset.id}
          task={action.task}
          record={action.record}
          register={register}
          onClose={() => setAction(undefined)}
          onSaved={saved}
        />
      )}
      {/* Shows the selected plan change after the plan loads. */}
      {action && !['task', 'work'].includes(action.kind) && plan && (
        <PlanDialog
          action={action}
          team={team}
          asset={asset}
          plan={plan}
          close={() => setAction(undefined)}
          saved={saved}
        />
      )}
    </Paper>
  );
}
