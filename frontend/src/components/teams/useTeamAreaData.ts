import { useCallback, useEffect, useRef, useState } from 'react';
import { countySheetApi, teamAgencyApi, teamApi, teamAssetApi, teamCoverageApi, teamLibraryApi, teamLocationApi, type TeamDetail, type TeamIdentity } from '../../services/api';
import { teamCalloutApi } from '../../services/teamCallouts';
import { teamOpenActionApi } from '../../services/teamOpenActions';
import { teamRadioPlanApi } from '../../services/teamRadioPlans';
import { tagBoards, type Header } from '../../services/teamTagBoards';
import { plannedApi, type Planned } from '../../services/teamPlanned';
import { countiesTileText } from '../../utils/countySheets';
import { radioPlansTileText } from '../../utils/radioPlan';
import { coverageTileText } from '../../utils/teamCoverage';
import { agenciesTileText, equipmentTileText, libraryTileText, locationsTileText, openActionsTileText } from '../../utils/teamHome';
import { openTeamSocket } from '../../utils/teamSocket';
import type { AreaSummaries } from './teamAreas';

// ========== WHAT THE BAR SAYS ABOUT EACH AREA ==========
// Read once in the route layout, then again as people move: leaving an area reads that area's own line, since it
// may have changed there, and arriving at the overview reads them all. What is shown stays up until the answer comes.
// `segment` is the first part of the address under the team ('' on the overview); `live` is off on deeper pages,
// which have their own sockets and no bar to keep current.
export function useTeamAreaData(team: TeamDetail | undefined, authenticated: boolean, adminModeOpen: boolean, segment: string, live: boolean) {
  const id = team?.id;
  const members = team?.actions.see_members_view;
  const counties = team?.actions.see_counties;
  const allowed = team?.actions.see_tag_boards;
  const [summaries, setSummaries] = useState<AreaSummaries>({});
  const [boards, setBoards] = useState<Header[]>();
  const [locations, setLocations] = useState<TeamIdentity[]>([]);
  const [plans, setPlans] = useState<Planned[]>();
  const [plansError, setPlansError] = useState<unknown>();
  const [callouts, setCallouts] = useState<AreaSummaries['callouts']>();
  const [calloutRevision, setCalloutRevision] = useState(0);
  const reloadCallouts = useCallback(() => setCalloutRevision((value) => value + 1), []);
  const [revision, setRevision] = useState(0);
  const reloadActivities = useCallback(() => setRevision((value) => value + 1), []);

  const readAreas = useCallback((only?: string) => {
    if (!id) return;
    const keep = (part: AreaSummaries) => setSummaries((current) => ({ ...current, ...part }));
    const reads: Record<string, false | undefined | (() => Promise<void>)> = {
      library: () => teamLibraryApi.list(id).then(({ data }) => keep({ library: libraryTileText(data.items) })),
      counties: counties && (() => countySheetApi.counties(id).then(({ data }) => keep({ counties: countiesTileText(data.counties) }))),
      equipment: members && (() => teamAssetApi.list(id).then(({ data }) => keep({ equipment: equipmentTileText(data.items) }))),
      agencies: members && (() => teamAgencyApi.list(id).then(({ data }) => keep({ agencies: agenciesTileText(data.agencies) }))),
      'open-actions': members && (() => teamOpenActionApi.list(id).then(({ data }) => keep({ openActions: openActionsTileText(data.open) }))),
      'radio-plans': members && (() => teamRadioPlanApi.list(id).then(({ data }) => keep({ radioPlans: radioPlansTileText(data.plans) }))),
      locations: members && (() => teamLocationApi.list(id).then(({ data }) => {
        setLocations(data.locations);
        keep({ locations: locationsTileText(data) });
      })),
      coverage: members && (() => teamCoverageApi.get(id).then(({ data }) => keep({ coverage: coverageTileText(data) }))),
      // Support mode has no record of its own.
      members: members && authenticated && !adminModeOpen && (() => teamApi.me(id).then(({ data }) => keep({ myRecord: data.membership_id ?? undefined }))),
    };
    // An unavailable summary falls back to the area's plain description.
    for (const [area, read] of Object.entries(reads)) if (read && (only === undefined || only === area)) void read().catch(() => undefined);
  }, [id, members, counties, authenticated, adminModeOpen]);
  useEffect(() => {
    if (!id || !members) return;
    let active = true;
    void teamCalloutApi(id).list().then(({ data }) => { if (active) setCallouts(data); }).catch(() => {
      if (active) setCallouts(undefined);
    });
    return () => { active = false; };
  }, [id, members, calloutRevision]);

  useEffect(() => {
    if (!id || !allowed) return;
    let active = true;
    void tagBoards(id).list(revision > 0).then(({ data }) => { if (active) setBoards(data.boards); }).catch(() => undefined);
    void plannedApi(id).list(revision > 0).then(({ data }) => {
      if (active) { setPlans(data.planned); setPlansError(undefined); }
    }).catch((error: unknown) => { if (active) setPlansError(error); });
    return () => { active = false; };
  }, [id, allowed, revision]);

  useEffect(() => {
    if (!id || !allowed || !live) return;
    let timer = 0;
    const soon = () => { timer ||= window.setTimeout(() => { timer = 0; reloadActivities(); }, 1000); };
    const close = openTeamSocket(`tag-boards/team/${id}`, {
      opened: soon,
      received: (event) => { if (JSON.parse(event.data).type === 'tag_boards_changed') soon(); },
      dropped: () => undefined,
    });
    return () => { window.clearTimeout(timer); close(); };
  }, [id, allowed, live, reloadActivities]);

  // After the reads above, so what is open and coming up isn't kept waiting by the bar's own lines.
  useEffect(() => readAreas(), [readAreas]);

  // ---------- Moving between areas ----------
  const last = useRef(segment);
  useEffect(() => {
    const left = last.current;
    last.current = segment;
    if (left === segment) return;
    readAreas(segment ? left : undefined);
    if (!segment || left === 'deployments') reloadCallouts();
  }, [segment, readAreas, reloadCallouts]);

  return { summaries: { ...summaries, callouts: members ? callouts : undefined }, reloadCallouts, locations: members ? locations : [], boards: allowed ? boards : undefined, plans: allowed ? plans : undefined, plansError: allowed ? plansError : undefined, reloadActivities };
}
