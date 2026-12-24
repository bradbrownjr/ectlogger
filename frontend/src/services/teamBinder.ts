import api, {
  type TeamAgencyList, type TeamAssetList, type TeamCoverageData, type TeamLibraryItemDetail, type TeamLibraryList, type TeamLocationList,
  type TeamRosterResponse,
} from './api';
import type { RadioPlanList } from './teamRadioPlans';

// ========== THE TEAM'S PRINTED BINDER (backend app/teams/binder.py) ==========
export type BinderSection = 'roster' | 'radio_plans' | 'library' | 'agencies' | 'locations' | 'equipment' | 'forms';
/** own: what the person making it may read. team: what any teammate may read, to hand out. */
export type BinderKind = 'own' | 'team';
export interface BinderCopyPart { key: string; title: string; digest: string }
export interface BinderCopy { kind: BinderKind; made_at: string; parts: BinderCopyPart[] }
export interface TeamBinder {
  /** 0 until someone saves a choice; sections is null then. */
  version: number;
  sections: BinderSection[] | null;
  /** "library:12", "radio_plan:3". */
  left_out: string[];
  updated_at: string | null;
  updated_by: string | null;
  may_change: boolean;
  may_print: boolean;
  /** This viewer reads more than a teammate, so they choose whose copy to print. */
  leader: boolean;
  copies: BinderCopy[];
}

/** Everything a binder can hold, as the server sent it to this viewer (or to a teammate, for a copy to hand out). */
export interface BinderRecords {
  roster: TeamRosterResponse;
  plans: RadioPlanList;
  library: TeamLibraryList;
  agencies: TeamAgencyList;
  locations: TeamLocationList;
  coverage: TeamCoverageData;
  equipment: TeamAssetList;
}

const root = (teamId: number) => `/teams/${teamId}`;
// The server answers as it would for a teammate with no grants (backend routers/teams_core.py::seen_by_teammate).
const seenBy = (kind: BinderKind) => (kind === 'team' ? { params: { seen_by: 'teammate' } } : {});

export const teamBinderApi = {
  get: (teamId: number) => api.get<TeamBinder>(`${root(teamId)}/binder`),
  save: (teamId: number, version: number, sections: BinderSection[], leftOut: string[]) =>
    api.put<TeamBinder>(`${root(teamId)}/binder`, { version, sections, left_out: leftOut }),
  made: (teamId: number, kind: BinderKind, parts: BinderCopyPart[]) =>
    api.post<TeamBinder>(`${root(teamId)}/binder/copies`, { kind, parts }),
  // A read added here is added to READS in backend/tests/test_teams_binder.py, which holds a copy to hand out to a teammate's view.
  records: async (teamId: number, kind: BinderKind): Promise<BinderRecords> => {
    const read = <T>(path: string) => api.get<T>(`${root(teamId)}/${path}`, seenBy(kind)).then(({ data }) => data);
    const [roster, plans, library, agencies, locations, coverage, equipment] = await Promise.all([
      read<TeamRosterResponse>('roster'), read<RadioPlanList>('radio-plans'), read<TeamLibraryList>('library'), read<TeamAgencyList>('agencies'),
      read<TeamLocationList>('locations'), read<TeamCoverageData>('coverage'), read<TeamAssetList>('assets'),
    ]);
    return { roster, plans, library, agencies, locations, coverage, equipment };
  },
  page: (teamId: number, itemId: number, kind: BinderKind) =>
    api.get<TeamLibraryItemDetail>(`${root(teamId)}/library/${itemId}`, seenBy(kind)).then(({ data }) => data),
};
