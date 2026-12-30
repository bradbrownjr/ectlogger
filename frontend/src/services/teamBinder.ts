import api, {
  type TeamAgencyList, type TeamAssetList, type TeamCoverageData, type TeamLibraryItemDetail, type TeamLibraryList, type TeamLocationList,
  teamApi, type TeamMemberTraining, type TeamRosterResponse, type TeamStationResponse,
} from './api';
import type { PostOffice, TeamOwnStation, TeamPostOfficeList } from './teamPostOffices';
import type { RadioPlanList } from './teamRadioPlans';
import { antennaApi, type Antenna } from './teamSweeps';

// ========== THE TEAM'S PRINTED BINDER (backend app/teams/binder.py) ==========
export type BinderSection = 'roster' | 'radio_plans' | 'library' | 'agencies' | 'locations' | 'equipment' | 'forms' | 'my_pages' | 'for_leaders';
export type BinderPaperSize = 'letter' | 'a4';
/** own: what the person making it may read. team: what any teammate may read, to hand out. */
export type BinderKind = 'own' | 'team';
export type PdfFallbackReason = 'unavailable' | 'encrypted' | 'damaged' | 'filled_in' | 'page_limit' | 'size_limit';
export interface PdfFallback { key: string; digest: string; reason: PdfFallbackReason }
export interface BinderCopyPart { key: string; title: string; digest: string; pdf_fallbacks?: PdfFallback[] }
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
  paper_size: BinderPaperSize;
  own_member_id: number | null;
  may_read_own_stations: boolean;
  may_read_own_training: boolean;
  may_read_antenna_systems: boolean;
  may_read_training_status: boolean;
}

/** Everything a binder can hold, as the server sent it to this viewer (or to a teammate, for a copy to hand out). */
export interface BinderRecords {
  roster: TeamRosterResponse;
  plans: RadioPlanList;
  postOffices: PostOffice[];
  ownStations: TeamOwnStation[];
  library: TeamLibraryList;
  agencies: TeamAgencyList;
  locations: TeamLocationList;
  coverage: TeamCoverageData;
  equipment: TeamAssetList;
  stations?: TeamStationResponse[];
  training?: TeamMemberTraining;
  antennas?: Antenna[];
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
  records: async (teamId: number, kind: BinderKind, binder: TeamBinder): Promise<BinderRecords> => {
    const read = <T>(path: string) => api.get<T>(`${root(teamId)}/${path}`, seenBy(kind)).then(({ data }) => data);
    const own = kind === 'own' && binder.may_print;
    const memberId = own ? binder.own_member_id : null;
    const [roster, plans, library, agencies, locations, coverage, equipment, stations, training, antennas, mail] = await Promise.all([
      own && binder.may_read_training_status
        ? api.get<TeamRosterResponse>(`${root(teamId)}/roster`, { params: { training_needs: true } }).then(({ data }) => data)
        : read<TeamRosterResponse>('roster'), read<RadioPlanList>('radio-plans'), read<TeamLibraryList>('library'), read<TeamAgencyList>('agencies'),
      read<TeamLocationList>('locations'), read<TeamCoverageData>('coverage'), read<TeamAssetList>('assets'),
      memberId !== null && binder.may_read_own_stations
        ? teamApi.member(teamId, memberId).then(({ data }) => data.stations ?? []) : undefined,
      memberId !== null && binder.may_read_own_training
        ? teamApi.memberTraining(teamId, memberId).then(({ data }) => data) : undefined,
      own && binder.may_read_antenna_systems
        ? antennaApi(teamId).list().then(({ data }) => data.items.filter((item) => item.actions.read_setup)) : undefined,
      read<TeamPostOfficeList>('post-offices'),
    ]);
    return { roster, plans, library, agencies, locations, coverage, equipment, stations, training, antennas, postOffices: mail.nodes, ownStations: mail.stations };
  },
  plans: (teamId: number) => api.get<RadioPlanList>(`${root(teamId)}/radio-plans`, seenBy('team')).then(({ data }) => data.plans),
  file: async (teamId: number, itemId: number, fileId: number, kind: BinderKind, remaining: number) => {
    const controller = new AbortController();
    try {
      const { data } = await api.get<ArrayBuffer>(`${root(teamId)}/library/${itemId}/files/${fileId}`, {
        ...seenBy(kind), responseType: 'arraybuffer', signal: controller.signal,
        // Bound the browser download even if the file is larger than its summary.
        onDownloadProgress: ({ loaded, total }) => {
          if (loaded > remaining || (total ?? 0) > remaining) controller.abort();
        },
      });
      return data;
    } catch (error) {
      if (!controller.signal.aborted) throw error;
      return undefined;
    }
  },
  page: (teamId: number, itemId: number, kind: BinderKind) =>
    api.get<TeamLibraryItemDetail>(`${root(teamId)}/library/${itemId}`, seenBy(kind)).then(({ data }) => data),
};
