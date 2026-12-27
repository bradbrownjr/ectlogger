import { useEffect, useState } from 'react';
import { Alert, Checkbox, FormControlLabel, MenuItem, Stack, TextField, Typography } from '@mui/material';
import {
  teamLibraryApi,
  type TeamAssetCategory,
  type TeamAssetList,
  type TeamLibraryItem,
} from '../../../services/api';
import {
  impacts,
  maintenanceApi,
  results,
  triggers,
  type Definition,
  type Task,
  type TaskInput,
  type Result,
  type Template,
  type WorkRecord,
} from '../../../services/teamMaintenance';
import { CATEGORIES, CATEGORY_LABELS } from '../../../utils/teamEquipment';
import { getErrorMessage } from '../../../utils/apiErrors';
import { useManagementMutation } from '../manage/managementRequests';
import MemberDialog from '../MemberDialog';

type Common = { team: number; register: TeamAssetList; onClose: () => void; onSaved: () => void };
const empty: Definition = {
  name: '',
  procedure: '',
  acceptance: '',
  interval_count: null,
  interval_unit: null,
  mode: 'fixed',
  impact: 'advisory',
  reminder_days: 14,
  triggers: [],
};
const dateProps = { type: 'date', slotProps: { inputLabel: { shrink: true } } } as const;

// ========== MEMBER PICKER ==========
function MemberChoice({
  label,
  value,
  selectedName,
  register,
  onChange,
}: {
  label: string;
  value: number | null;
  selectedName?: string | null;
  register: TeamAssetList;
  onChange: (id: number | null) => void;
}) {
  const choices = register.holder_choices ?? [];
  return (
    <TextField
      select
      fullWidth
      label={label}
      value={value ?? ''}
      onChange={(event) => onChange(Number(event.target.value) || null)}
    >
      <MenuItem value="">None</MenuItem>
      {/* Keeps a selected member visible after they leave the roster. */}
      {value && !choices.some((member) => member.membership_id === value) && (
        <MenuItem value={value}>{selectedName}</MenuItem>
      )}
      {choices.map((member) => (
        <MenuItem key={member.membership_id} value={member.membership_id}>
          {member.callsign || member.name}
        </MenuItem>
      ))}
    </TextField>
  );
}

// ========== TASK AND TEMPLATE FORM ==========
// Tasks and templates use the same instructions and cadence. Member assignments and the
// first date belong to an individual item and are never copied back into a template.
export function DefinitionDialog({
  team,
  asset,
  current,
  register,
  onClose,
  onSaved,
}: Common & {
  asset?: number;
  current?: Task | Template;
}) {
  const task = current && 'task_id' in current ? current : undefined;
  const template = current && 'category' in current ? current : undefined;
  const [definition, setDefinition] = useState<Definition>(() =>
    current
      ? {
          name: current.name,
          procedure: current.procedure,
          acceptance: current.acceptance,
          impact: current.impact,
          interval_count: current.interval_count,
          interval_unit: current.interval_unit,
          mode: current.mode,
          reminder_days: current.reminder_days,
          triggers: current.triggers,
        }
      : empty,
  );
  const [category, setCategory] = useState<TeamAssetCategory>(template?.category ?? 'radio');
  const [first, setFirst] = useState(task?.first_due_on ?? '');
  const [responsible, setResponsible] = useState(task?.responsible_id ?? null);
  const [backup, setBackup] = useState(task?.backup_id ?? null);
  const [doc, setDoc] = useState(task?.library_item_id ?? null);
  const [library, setLibrary] = useState<TeamLibraryItem[]>([]);
  const [libraryError, setLibraryError] = useState('');
  const { busy, error, run } = useManagementMutation();
  useEffect(() => {
    if (asset)
      teamLibraryApi
        .list(team)
        .then(({ data }) =>
          setLibrary(data.items.filter((item) => item.status === 'adopted' && item.visibility !== 'staff')),
        )
        .catch((error) => setLibraryError(getErrorMessage(error, 'Could not load library documents.')));
  }, [team, asset]);
  const set = <K extends keyof Definition>(key: K, value: Definition[K]) =>
    setDefinition((draft) => ({ ...draft, [key]: value }));
  const submit = () =>
    run('save', 'Could not save the change.', async () => {
      if (asset) {
        const payload: TaskInput = {
          ...definition,
          first_due_on: first || null,
          responsible_id: responsible,
          backup_id: backup,
          library_item_id: doc,
        };
        if (task) await maintenanceApi.updateTask(team, asset, task, payload);
        else await maintenanceApi.createTask(team, asset, payload);
      } else {
        const payload = { ...definition, category };
        if (template) await maintenanceApi.updateTemplate(team, template, payload);
        else await maintenanceApi.createTemplate(team, payload);
      }
      onSaved();
    });
  return (
    <MemberDialog
      title={asset ? (task ? 'Edit task' : 'Add task') : template ? 'Edit template' : 'Add template'}
      action="Save"
      busy={Boolean(busy)}
      error={error}
      onSubmit={submit}
      onClose={onClose}
      maxWidth="sm"
    >
      <TextField
        label="Name"
        required
        value={definition.name}
        onChange={(event) => set('name', event.target.value)}
        slotProps={{
          htmlInput: { maxLength: 200 }
        }}
      />
      {/* Templates have a category. An item supplies its own category. */}
      {!asset && (
        <TextField
          select
          label="Category"
          value={category}
          onChange={(event) => setCategory(event.target.value as TeamAssetCategory)}
        >
          {CATEGORIES.map((key) => (
            <MenuItem value={key} key={key}>
              {CATEGORY_LABELS[key]}
            </MenuItem>
          ))}
        </TextField>
      )}
      <TextField
        label="Procedure"
        multiline
        value={definition.procedure}
        onChange={(event) => set('procedure', event.target.value)}
      />
      {/* Item plans can have their own document, assignments and first date. */}
      {asset && (
        <TextField
          select
          label="Library document"
          value={doc ?? ''}
          helperText={libraryError}
          onChange={(event) => setDoc(Number(event.target.value) || null)}
        >
          <MenuItem value="">None</MenuItem>
          {library.map((item) => (
            <MenuItem key={item.id} value={item.id}>
              {item.title}
            </MenuItem>
          ))}
        </TextField>
      )}
      <TextField
        label="Acceptance criteria"
        multiline
        value={definition.acceptance}
        onChange={(event) => set('acceptance', event.target.value)}
      />
      <TextField
        select
        label="Readiness impact"
        value={definition.impact}
        onChange={(event) => set('impact', event.target.value as Definition['impact'])}
      >
        {Object.entries(impacts).map(([key, label]) => (
          <MenuItem key={key} value={key}>
            {label}
          </MenuItem>
        ))}
      </TextField>
      {/* Item plans can have their own document, assignments and first date. */}
      {asset && (
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
          <MemberChoice label="Responsible member" value={responsible} selectedName={task?.responsible_name} register={register} onChange={setResponsible} />
          <MemberChoice label="Backup" value={backup} selectedName={task?.backup_name} register={register} onChange={setBackup} />
        </Stack>
      )}
      <Stack direction="row" spacing={1}>
        <TextField
          select
          fullWidth
          label="Interval"
          value={definition.interval_unit ?? ''}
          onChange={(event) => {
            const unit = event.target.value as Definition['interval_unit'];
            setDefinition((draft) => ({
              ...draft,
              interval_unit: unit || null,
              interval_count: unit ? draft.interval_count || 1 : null,
            }));
          }}
        >
          <MenuItem value="">No interval</MenuItem>
          {['days', 'weeks', 'months', 'years'].map((unit) => (
            <MenuItem key={unit} value={unit}>
              {unit}
            </MenuItem>
          ))}
        </TextField>
        {/* Shows when the task repeats on a calendar interval. */}
        {definition.interval_unit && (
          <TextField
            label="Every"
            type="number"
            required
            value={definition.interval_count ?? ''}
            onChange={(event) => set('interval_count', Number(event.target.value) || null)}
            slotProps={{
              htmlInput: { min: 1, max: 3650 }
            }}
          />
        )}
      </Stack>
      {/* Shows when the task repeats on a calendar interval. */}
      {definition.interval_unit && (
        <TextField
          select
          label="Count the interval from"
          value={definition.mode}
          onChange={(event) => set('mode', event.target.value as Definition['mode'])}
        >
          <MenuItem value="fixed">Scheduled due date</MenuItem>
          <MenuItem value="after_completion">Completion date</MenuItem>
        </TextField>
      )}
      {/* Item plans can have their own document, assignments and first date. */}
      {asset && (
        <TextField
          label="First due date"
          {...dateProps}
          required={!!definition.interval_unit}
          value={first}
          onChange={(event) => setFirst(event.target.value)}
        />
      )}
      <TextField
        label="Reminder days"
        type="number"
        value={definition.reminder_days}
        onChange={(event) => set('reminder_days', Number(event.target.value))}
        slotProps={{
          htmlInput: { min: 0, max: 3650 }
        }}
      />
      <Stack>
        {Object.entries(triggers).map(([key, label]) => {
          const triggerKey = key as keyof typeof triggers;
          return (
            <FormControlLabel
              key={triggerKey}
              label={label}
              control={
                <Checkbox
                  checked={definition.triggers.includes(triggerKey)}
                  onChange={(_, checked) =>
                    set(
                      'triggers',
                      checked
                        ? [...definition.triggers, triggerKey]
                        : definition.triggers.filter((trigger) => trigger !== triggerKey),
                    )
                  }
                />
              }
            />
          );
        })}
      </Stack>
    </MemberDialog>
  );
}

// ========== WORK AND CORRECTIONS ==========
export function WorkDialog({
  team,
  asset,
  task,
  record,
  register,
  onClose,
  onSaved,
}: Common & {
  asset: number;
  task?: Task;
  record?: WorkRecord;
}) {
  const [day, setDay] = useState(record?.done_on || '');
  const [performer, setPerformer] = useState(record?.performer_id ?? null);
  const [name, setName] = useState(record?.performer_name ?? '');
  const [work, setWork] = useState(record?.work ?? '');
  const [findings, setFindings] = useState(record?.findings ?? '');
  const [parts, setParts] = useState(record?.parts ?? '');
  const [next, setNext] = useState(record?.next_action ?? '');
  const [result, setResult] = useState<Result | ''>(record?.result ?? '');
  const [past, setPast] = useState(record?.past_record ?? false);
  const [source, setSource] = useState(record?.source ?? '');
  const [due, setDue] = useState((record ? record.due_on : task?.due_on) ?? '');
  const [files, setFiles] = useState<File[]>([]);
  // A file upload may fail after the work has committed. Retry only the remaining files.
  const [savedId, setSavedId] = useState<number>();
  const { busy, error, run } = useManagementMutation();
  const submit = () =>
    run('save', 'Could not save the change.', async () => {
      let id = savedId;
      if (!id) {
        if (!result) return;
        const body = {
          task_id: record?.task_id ?? task?.task_id ?? null,
          version_id: record?.version_id ?? task?.version_id ?? null,
          due_on: due || null,
          done_on: day,
          performer_id: performer,
          performer_name: performer ? null : name,
          work,
          findings,
          parts,
          next_action: next,
          result,
          past_record: past,
          source: past ? source : null,
        };
        const response = record
          ? await maintenanceApi.correctRecord(team, asset, record.id, body)
          : await maintenanceApi.createRecord(team, asset, body);
        id = response.data.record_id;
        setSavedId(id);
      }
      for (const file of files) {
        await maintenanceApi.uploadDocument(team, asset, id, file);
        setFiles((rest) => rest.filter((pendingFile) => pendingFile !== file));
      }
      onSaved();
    });
  return (
    <MemberDialog
      title={record ? 'Correct work record' : 'Record work'}
      action={savedId ? 'Save documents' : 'Save'}
      busy={Boolean(busy)}
      error={error}
      onClose={savedId ? onSaved : onClose}
      onSubmit={submit}
      maxWidth="sm"
    >
      {/* After a partial upload, the saved work needs only its remaining documents. */}
      {savedId ? (
        <Alert severity="info">Work saved. Attach the remaining documents.</Alert>
      ) : (
        <>
          <Typography>{record?.task_name ?? task?.name ?? (record?.task_id ? 'Scheduled work' : 'Unscheduled work or repair')}</Typography>
          <TextField
            {...dateProps}
            required
            label="Date done"
            value={day}
            onChange={(event) => setDay(event.target.value)}
          />
          {/* Shows the performer picker when roster choices are available. */}
          {!!register.holder_choices?.length && (
            <MemberChoice label="Performed by" value={performer} selectedName={record?.performer_label} onChange={setPerformer} register={register} />
          )}
          {/* Shows the recorded member to an assignee without a roster picker. */}
          {!register.holder_choices?.length && performer && <Typography>Performed by: {record?.performer_label}</Typography>}
          {/* A typed name records work done by someone outside the roster. */}
          {!performer && (
            <TextField label="Performer name" required value={name} onChange={(event) => setName(event.target.value)} />
          )}
          <TextField
            label="Work performed"
            required
            multiline
            value={work}
            onChange={(event) => setWork(event.target.value)}
          />
          <TextField
            label="Findings and measurements"
            helperText="Include the units."
            multiline
            value={findings}
            onChange={(event) => setFindings(event.target.value)}
          />
          <TextField label="Parts replaced" value={parts} onChange={(event) => setParts(event.target.value)} />
          <TextField
            select
            label="Result"
            required
            value={result}
            onChange={(event) => setResult(event.target.value as Result)}
          >
            {Object.entries(results).map(([key, checked]) => (
              <MenuItem key={key} value={key}>
                {checked}
              </MenuItem>
            ))}
          </TextField>
          <TextField label="Next action" multiline value={next} onChange={(event) => setNext(event.target.value)} />
          <FormControlLabel
            label="Entered from a past record"
            control={<Checkbox checked={past} onChange={(_, checked) => setPast(checked)} />}
          />
          {/* Imported work names its source. */}
          {past && (
            <TextField label="Source" required value={source} onChange={(event) => setSource(event.target.value)} />
          )}
          {/* An imported attempt may satisfy an earlier due date. */}
          {past && task && !record && (
            <TextField
              {...dateProps}
              label="Due date satisfied"
              value={due}
              onChange={(event) => setDue(event.target.value)}
            />
          )}
        </>
      )}
      <TextField
        label="Documents (PDF, JPG or PNG)"
        type="file"
        onChange={(event) => setFiles(Array.from((event.target as HTMLInputElement).files ?? []))}
        slotProps={{
          htmlInput: { multiple: true, accept: '.pdf,.jpg,.jpeg,.png' },
          inputLabel: { shrink: true }
        }} />
    </MemberDialog>
  );
}
