import api, { type TeamLibraryItem, type TeamAssetCategory } from './api';

// ========== KIT GUIDE RESPONSES ==========
export const conditions = {
  battery: 'Battery',
  transmit_share: 'Transmit share',
  power_level: 'Power level',
  temperature: 'Temperature',
};
export type Measurement = { hours?: number; measured_on?: string } & Partial<Record<keyof typeof conditions, string>>;
type Runtime = Measurement & { label: string };
type Review = { reviewed_on: string | null; reviewer_callsign: string | null; needs_review: boolean; runtime: Runtime };
export interface Guide extends Review {
  id: number;
  version: number;
  item: TeamLibraryItem;
  reasons: string[];
  open_report_count: number;
  possible_secrets?: string[];
  actions: Record<'open' | 'print' | 'list_reports' | 'report' | 'review' | 'runtime' | 'unlink' | 'resolve', boolean>;
}
export type GuideList = { items: Guide[]; actions: { write: boolean; link: boolean } };
export type Problem = {
  id: number;
  problem: string;
  reported_at: string;
  resolution: string | null;
  resolved_at: string | null;
  actions: { resolve: boolean };
};
export type PrintGuide = Review & {
  kit_name: string;
  reasons: string[];
  title: string;
  /** Sent from the second adopted version on. */
  adopted_version?: number;
  adopted_at?: string | null;
  contents: {
    name: string;
    category: TeamAssetCategory;
    make: string | null;
    model: string | null;
    asset_tag: string | null;
  }[];
} & (
    | { kind: 'page'; page_version: number; saved_at: string; body: string }
    | { kind: 'file'; uploaded_at: string; file_name: string }
  );

// ========== GUIDE ROUTES ==========
export function guideApi(team: number, kit: number) {
  const root = '/teams/' + team + '/assets/' + kit + '/guides';
  const path = (g: Guide) => root + '/' + g.id;
  return {
    list: () => api.get<GuideList>(root),
    link: (item_id: number) => api.post(root, { item_id }),
    write: (title: string) => api.post<{ item_id: number }>(root + '/write', { title }),
    unlink: (g: Guide) => api.delete(path(g), { data: { version: g.version } }),
    review: (g: Guide) => api.post(path(g) + '/review', { version: g.version }),
    runtime: (g: Guide, data: Measurement) => api.put(path(g) + '/runtime', { version: g.version, ...data }),
    reports: (g: Guide) => api.get<Problem[]>(path(g) + '/reports'),
    report: (g: Guide, problem: string) => api.post(path(g) + '/reports', { problem }),
    resolve: (g: Guide, id: number, resolution: string) =>
      api.post(path(g) + '/reports/' + id + '/resolve', { resolution }),
    print: (g: Guide) => api.get<PrintGuide>(path(g) + '/print'),
  };
}
