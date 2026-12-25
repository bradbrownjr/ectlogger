import { useCallback, useEffect, useState } from 'react';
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

// Use the same reads as the old cards, in the route layout so an area change does not repeat them.
export function useTeamAreaData(team: TeamDetail | undefined, authenticated: boolean, adminModeOpen: boolean) {
  const id = team?.id;
  const members = team?.actions.see_members_view;
  const counties = team?.actions.see_counties;
  const allowed = team?.actions.see_tag_boards;
  const [summaries, setSummaries] = useState<AreaSummaries>({});
  const [boards, setBoards] = useState<Header[]>();
  const [locations, setLocations] = useState<TeamIdentity[]>([]);
  const [plans, setPlans] = useState<Planned[]>();
  const [callouts, setCallouts] = useState<AreaSummaries['callouts']>();
  const [calloutRevision, setCalloutRevision] = useState(0);
  const reloadCallouts = useCallback(() => setCalloutRevision((value) => value + 1), []);
  const [revision, setRevision] = useState(0);
  const reloadActivities = useCallback(() => setRevision((value) => value + 1), []);

  useEffect(() => {
    if (!id) return;
    let active = true;
    setSummaries({});
    setLocations([]);
    const keep = (part: AreaSummaries) => { if (active) setSummaries((current) => ({ ...current, ...part })); };
    // An unavailable summary falls back to the area's plain description.
    const ignore = () => undefined;
    void teamLibraryApi.list(id).then(({ data }) => keep({ library: libraryTileText(data.items) })).catch(ignore);
    if (counties) void countySheetApi.counties(id).then(({ data }) => keep({ counties: countiesTileText(data.counties) })).catch(ignore);
    if (members) {
      void teamAssetApi.list(id).then(({ data }) => keep({ equipment: equipmentTileText(data.items) })).catch(ignore);
      void teamAgencyApi.list(id).then(({ data }) => keep({ agencies: agenciesTileText(data.agencies) })).catch(ignore);
      void teamOpenActionApi.list(id).then(({ data }) => keep({ openActions: openActionsTileText(data.open) })).catch(ignore);
      void teamRadioPlanApi.list(id).then(({ data }) => keep({ radioPlans: radioPlansTileText(data.plans) })).catch(ignore);
      void teamLocationApi.list(id).then(({ data }) => {
        if (active) setLocations(data.locations);
        keep({ locations: locationsTileText(data) });
      }).catch(ignore);
      void teamCoverageApi.get(id).then(({ data }) => keep({ coverage: coverageTileText(data) })).catch(ignore);
      // Support mode has no record of its own.
      if (authenticated && !adminModeOpen) void teamApi.me(id).then(({ data }) => keep({ myRecord: data.membership_id ?? undefined })).catch(ignore);
    }
    return () => { active = false; };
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
    void plannedApi(id).list(revision > 0).then(({ data }) => { if (active) setPlans(data.planned); }).catch(() => undefined);
    return () => { active = false; };
  }, [id, allowed, revision]);

  useEffect(() => {
    if (!id || !allowed) return;
    let timer = 0;
    const soon = () => { timer ||= window.setTimeout(() => { timer = 0; reloadActivities(); }, 1000); };
    const close = openTeamSocket(`tag-boards/team/${id}`, {
      opened: soon,
      received: (event) => { if (JSON.parse(event.data).type === 'tag_boards_changed') soon(); },
      dropped: () => undefined,
    });
    return () => { window.clearTimeout(timer); close(); };
  }, [id, allowed, reloadActivities]);

  return { summaries: { ...summaries, callouts: members ? callouts : undefined }, reloadCallouts, locations: members ? locations : [], boards: allowed ? boards : undefined, plans: allowed ? plans : undefined, reloadActivities };
}
