import api, { type TeamAssetRef, type TeamAssetCategory } from './api';
import type { Result } from './teamMaintenance';

export const purposes = {
  baseline: 'Baseline',
  periodic: 'Periodic',
  after_repair: 'After repair',
  changed_setup: 'Changed setup',
};
export interface Setup {
  components: (TeamAssetRef & { make: string | null; model: string | null; category: TeamAssetCategory })[];
  location_id: number | null;
  location_name: string | null;
  place: string | null;
  installation: string;
}
export interface SetupInput extends Pick<Setup, 'location_id' | 'place' | 'installation'> {
  name: string;
  kit_id: number | null;
  component_ids: number[];
  notes: string;
}
export interface Antenna extends Partial<Setup> {
  id: number;
  name: string;
  version?: number;
  setup_version?: number;
  kit_id?: number | null;
  kit_name?: string | null;
  notes?: string;
  latest_sweep_date: string | null;
  latest_result: Result | null;
  sweep_needed: boolean;
  reasons?: string[];
  tasks?: { task_id: number; asset_id: number; name: string }[];
  actions: Record<
    'read_setup' | 'edit' | 'archive' | 'versions' | 'list_sweeps' | 'record_sweep' | 'record_without_task',
    boolean
  >;
}
export type Edition = Setup & { id: number; number: number; changed_at: string };
export type Directory = { items: Antenna[]; actions: { create: boolean } };
export interface Reading {
  frequency_mhz: number;
  swr: number;
  upper_limit: number | null;
  above_limit?: boolean;
}
export interface SweepInput {
  tested_on: string;
  operator_id: number | null;
  operator_name: string | null;
  purpose: keyof typeof purposes;
  instrument: string;
  calibration: string;
  measurement_point: string;
  start_mhz: number;
  end_mhz: number;
  sample_spacing_khz: number | null;
  antenna_position_height: string;
  feed_line_arrangement: string;
  tuner_state: string;
  weather_surroundings: string;
  readings: Reading[];
  limit_from: string | null;
  limit_library_item_id: number | null;
  result: Result;
  summary: string;
  past_record: boolean;
  source: string | null;
  task_id: number | null;
}
export interface Sweep extends SweepInput {
  id: number;
  version: number;
  operator_label: string;
  review: 'reviewed' | 'reported';
  outcome_note: string | null;
  corrects_id: number | null;
  superseded: boolean;
  record_id: number | null;
  limit_library_title: string | null;
  attachments: { id: number; file_name: string }[];
  actions: Record<'read' | 'review' | 'correct' | 'compare' | 'upload' | 'download', boolean>;
}
export interface Comparison {
  left: Sweep;
  right: Sweep;
  differences: string[];
  readings: { frequency_mhz: number; left: Reading | null; right: Reading | null }[];
}

export function antennaApi(team: number) {
  const root = `/teams/${team}`;
  const systems = root + '/antenna-systems';
  const history = (id: number) => `${systems}/${id}/sweeps`;
  const sweep = (id: number, row: number) => `${history(id)}/${row}`;
  return {
    list: (kit?: number) => api.get<Directory>(kit ? `${root}/assets/${kit}/antenna-systems` : systems),
    get: (id: number) => api.get<Antenna>(`${systems}/${id}`),
    versions: (id: number) => api.get<Edition[]>(`${systems}/${id}/versions`),
    create: (data: SetupInput) => api.post<{ id: number }>(systems, data),
    edit: (item: Antenna, data: SetupInput) =>
      api.put<{ id: number }>(`${systems}/${item.id}`, data, { params: { version: item.version } }),
    archive: (item: Antenna) => api.post(`${systems}/${item.id}/archive`, { version: item.version }),
    sweeps: (id: number) => api.get<{ items: Sweep[] }>(history(id)),
    read: (id: number, row: number) => api.get<Sweep>(sweep(id, row)),
    record: (id: number, data: SweepInput, original?: number) =>
      api.post<{ id: number }>(original ? sweep(id, original) + '/corrections' : history(id), data),
    review: (id: number, row: number, outcome_note: string) => api.post(sweep(id, row) + '/review', { outcome_note }),
    compare: (id: number, row: number, partner_id?: number) =>
      api.get<Comparison>(sweep(id, row) + '/compare', { params: { partner_id } }),
    upload: (id: number, row: number, file: File) => {
      const data = new FormData();
      data.append('file', file);
      return api.post(sweep(id, row) + '/attachments', data);
    },
    download: (id: number, row: number, file: number) =>
      api.get<Blob>(sweep(id, row) + '/attachments/' + file, { responseType: 'blob' }),
  };
}
