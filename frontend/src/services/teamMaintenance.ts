import api, { type TeamAssetCategory } from './api';

export const statuses = {
  before_checkout: 'Due before checkout',
  overdue: 'Overdue',
  due_soon: 'Due soon',
  deferred: 'Deferred',
  ok: 'On schedule',
  not_scheduled: 'Not scheduled',
} as const;
export const results = { pass: 'Passed', fail: 'Failed', inconclusive: 'Inconclusive' } as const;
export const impacts = { advisory: 'Advisory', review: 'Review', blocking: 'Blocking' } as const;
export const triggers = {
  before_checkout: 'Before checkout',
  after_return: 'After return',
  after_repair: 'After repair',
} as const;
export type Status = keyof typeof statuses;
export type Result = keyof typeof results;
export interface Definition {
  name: string;
  procedure: string;
  acceptance: string;
  impact: keyof typeof impacts;
  interval_count: number | null;
  interval_unit: 'days' | 'weeks' | 'months' | 'years' | null;
  mode: 'fixed' | 'after_completion';
  triggers: (keyof typeof triggers)[];
  reminder_days: number;
}
export interface TaskInput extends Definition {
  first_due_on: string | null;
  responsible_id: number | null;
  backup_id: number | null;
  library_item_id: number | null;
}
export interface Summary {
  responsible_name: string | null;
  backup_name: string | null;
  task_id: number;
  asset_id: number;
  version: number;
  name: string;
  impact: Definition['impact'];
  status: Status;
  due_on: string | null;
  target_on: string | null;
  last_result: Result | null;
  last_passed: string | null;
  last_tried: string | null;
}
export type Task = TaskInput & Summary & { may_record: boolean; deferral_reason: string | null; version_id: number };
export type QueueRow = Summary &
  Pick<TaskInput, 'procedure' | 'acceptance' | 'responsible_id' | 'backup_id'> & {
    asset_name: string;
    holder_id: number | null;
    location_id: number | null;
  };
export interface Template extends Definition {
  id: number;
  version: number;
  category: TeamAssetCategory;
}
export interface Plan {
  state: 'tasks' | 'not_reviewed' | 'no_scheduled_maintenance';
  tasks: Task[];
  reason: string | null;
  review_on: string | null;
}
// The two lists are empty for a teammate who may not read the plan; the flags still say something needs attention.
export interface Checks {
  needs_attention: boolean;
  due_before_checkout: boolean;
  tasks: string[];
  before_checkout: string[];
}
export interface Readiness extends Checks {
  components: (Checks & { asset_id: number; name: string })[];
}
export interface Work {
  task_id: number | null;
  version_id: number | null;
  due_on: string | null;
  done_on: string;
  performer_id: number | null;
  performer_name: string | null;
  work: string;
  findings: string;
  parts: string;
  next_action: string;
  result: Result;
  past_record: boolean;
  source: string | null;
}
export interface WorkRecord extends Work {
  task_name: string | null;
  performer_label: string | null;
  may_correct: boolean;
  id: number;
  corrects_id: number | null;
  recorded_at: string;
  documents: { id: number; file_name: string }[];
}

type TaskSaved = { task_id: number; version: number };
type WorkSaved = { record_id: number; version_id: number | null };
type Deferral = { due_on: string; target_on: string; reason: string };
type TemplateInput = Definition & { category: TeamAssetCategory };

// ========== MAINTENANCE ROUTES ==========
const maintenancePath = (team: number, asset?: number) =>
  asset == null ? `/teams/${team}/maintenance` : `/teams/${team}/assets/${asset}/maintenance`;
export const maintenanceApi = {
  exempt: (team: number, asset: number, reason: string, review_on: string) =>
    api.put<{ state: 'no_scheduled_maintenance' }>(maintenancePath(team, asset), {
      state: 'no_scheduled_maintenance',
      reason,
      review_on,
    }),
  applyTemplate: (team: number, asset: number, template_id: number, first_due_on: string | null) =>
    api.post<TaskSaved>(maintenancePath(team, asset) + '/apply-template', { template_id, first_due_on }),
  createTask: (team: number, asset: number, input: TaskInput) =>
    api.post<TaskSaved>(maintenancePath(team, asset) + '/tasks', input),
  updateTask: (team: number, asset: number, task: Task, input: TaskInput) =>
    api.put<TaskSaved>(maintenancePath(team, asset) + '/tasks/' + task.task_id, input, {
      params: { version: task.version },
    }),
  archiveTask: (team: number, asset: number, task: Task) =>
    api.post<{ archived: boolean }>(maintenancePath(team, asset) + '/tasks/' + task.task_id + '/archive', {
      version: task.version,
    }),
  deferTask: (team: number, asset: number, task: number, input: Deferral) =>
    api.post<Deferral>(maintenancePath(team, asset) + '/tasks/' + task + '/deferrals', input),
  createTemplate: (team: number, input: TemplateInput) =>
    api.post<Template>(maintenancePath(team) + '/templates', input),
  updateTemplate: (team: number, template: Template, input: TemplateInput) =>
    api.put<Template>(maintenancePath(team) + '/templates/' + template.id, input, {
      params: { version: template.version },
    }),
  archiveTemplate: (team: number, template: Template) =>
    api.post<{ archived: boolean }>(maintenancePath(team) + '/templates/' + template.id + '/archive', {
      version: template.version,
    }),
  createRecord: (team: number, asset: number, input: Work) =>
    api.post<WorkSaved>(maintenancePath(team, asset) + '/records', input),
  correctRecord: (team: number, asset: number, record: number, input: Work) =>
    api.post<WorkSaved>(maintenancePath(team, asset) + '/records/' + record + '/corrections', input),
  uploadDocument: (team: number, asset: number, record: number, file: File) => {
    const form = new FormData();
    form.append('file', file);
    return api.post<{ id: number }>(maintenancePath(team, asset) + '/records/' + record + '/documents', form);
  },
  downloadDocument: (team: number, asset: number, record: number, document: number) =>
    api.get<Blob>(maintenancePath(team, asset) + '/records/' + record + '/documents/' + document, {
      responseType: 'blob',
    }),
  plan: (team: number, asset: number) => api.get<Plan>(maintenancePath(team, asset)),
  readiness: (team: number, asset: number) => api.get<Readiness>(maintenancePath(team, asset) + '/readiness'),
  records: (team: number, asset: number) => api.get<WorkRecord[]>(maintenancePath(team, asset) + '/records'),
  templates: (team: number) => api.get<Template[]>(maintenancePath(team) + '/templates'),
  queue: (team: number, params: Record<string, string> = {}, print = false) =>
    api.get<QueueRow[]>(maintenancePath(team) + (print ? '/work-list' : '/queue'), { params }),
};
