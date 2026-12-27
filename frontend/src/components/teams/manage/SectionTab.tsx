import { useState } from 'react';
import { Alert, Autocomplete, Box, Divider, Stack, TextField, Typography } from '@mui/material';
import { teamApi, type TeamDetail, type TeamSectionLinkResponse, type TeamSettingResponse } from '../../../services/api';
import { representativeLabel } from '../../../services/sectionMeetings';
import { recordDate } from '../../../utils/dateUtils';
import { exerciseSummary } from '../../../utils/exercises';
import { memberDetail } from '../../../utils/sectionCapabilities';
import { settingsForTab, sortTeams } from '../../../utils/teams';
import MemberDialog from '../MemberDialog';
import TitleLink from '../../shared/TitleLink';
import TeamError from '../TeamError';
import SectionSummary from '../SectionSummary';
import TeamSheetPanel from '../counties/TeamSheetPanel';
import { ManagementButton, ManagementFeedback, ManagementList, managementRow } from './ManagementControls';
import { useManagementData, useManagementMutation } from './managementRequests';
import { loadSettings, SettingSwitch } from './SettingsTab';

// ========== SECTION SHARE SETTINGS AND PREVIEW ==========
async function loadShare(id: number) {
  return (await teamApi.sectionShare(id)).data;
}

function SharePreview({ teamId }: { teamId: number }) {
  const { data, error } = useManagementData(teamId, loadShare, 'Could not load the section preview.');
  return (
    <Stack spacing={1.5} component="section" aria-label="Section preview">
      <Typography variant="subtitle1" component="h3">Preview</Typography>
      {!data && <ManagementFeedback error={error} label="Loading section preview" />}
      {/* The preview shows the parts this team shares. */}
      {data && (data.leadership || data.member_list
        ? <SectionSummary share={data} />
        : <Typography sx={{
        color: "text.secondary"
      }}>No leadership or member list is shared.</Typography>)}
      {data?.meeting_attendance && <Box component="section" sx={{ overflowWrap: 'anywhere' }}>
        <Typography variant="subtitle2" component="h4">Meeting attendance</Typography>
        {data.meeting_attendance.length === 0
          ? <Typography sx={{
          color: "text.secondary"
        }}>No meeting attendance to share.</Typography>
          : <Stack component="ul" spacing={1} sx={{ pl: 2.5 }}>
            {data.meeting_attendance.map((meeting, index) => <Box component="li" key={index}>
              <Typography>{recordDate(meeting.date)} · {meeting.name}</Typography>
              <Typography variant="body2">{meeting.who.map(representativeLabel).join(' · ')}</Typography>
            </Box>)}
          </Stack>}
      </Box>}
      {/* Omitted when switched off, null while the team has no active share. */}
      {data?.capabilities !== undefined && <Box component="section">
        <Typography variant="subtitle2" component="h4">Capability counts</Typography>
        {data.capabilities ? <>
          <Typography variant="body2">{data.capabilities.active_members} active members</Typography>
          <Stack component="ul" spacing={0.5} sx={{ pl: 2.5 }}>
            {data.capabilities.headings.map(({ label, definition }, index) => <Typography component="li" variant="body2" key={label} title={definition}>
              <strong>{label}</strong> · {memberDetail(data.capabilities?.counts[index] ?? null, 'shared')}
            </Typography>)}
          </Stack>
        </> : <Typography sx={{
          color: "text.secondary"
        }}>Not shared</Typography>}
      </Box>}
      {data?.exercises !== undefined && <Box component="section" sx={{ overflowWrap: 'anywhere' }}>
        <Typography variant="subtitle2" component="h4">Exercises this year</Typography>
        {/* Null with no active link to a section. */}
        {!data.exercises ? <Typography sx={{
          color: "text.secondary"
        }}>Not shared</Typography>
          : !data.exercises.exercises.length ? <Typography variant="body2">None</Typography>
            : <Stack component="ul" spacing={0.5} sx={{ pl: 2.5 }}>
              {data.exercises.exercises.map((line, index) => <Typography component="li" variant="body2" key={index}>
                <strong>{line.name}</strong>, {recordDate(line.date)} · {exerciseSummary(line)}
              </Typography>)}
            </Stack>}
      </Box>}
    </Stack>
  );
}

function ShareSettings({ team }: { team: TeamDetail }) {
  const { data, error: loadError, reload: reloadSettings } = useManagementData(team.id, loadSettings, 'Could not load sharing settings.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [saved, setSaved] = useState<Record<string, TeamSettingResponse>>({});
  const [revision, setRevision] = useState(0);

  function toggle(setting: TeamSettingResponse, value: boolean) {
    if (!setting.may_change) return;
    void run(setting.key, 'Could not change sharing.', async () => {
      const { data: updated } = await teamApi.setSetting(team.id, setting.key, { value, version: setting.version });
      setSaved((current) => ({ ...current, [setting.key]: updated }));
      setRevision((current) => current + 1);
    });
  }

  return <Stack spacing={1.5} component="section">
    <Typography variant="h6" component="h2">What the section sees</Typography>
    {!data && <ManagementFeedback error={loadError} label="Loading sharing settings" />}
    {error && <TeamError message={error} onReload={() => { setSaved({}); clearError(); reloadSettings(); }} />}
    {/* The settings register controls whether each switch can be changed. */}
    {data && settingsForTab(data, 'section').map((original) => {
      const setting = saved[original.key] ?? original;
      return <SettingSwitch key={setting.key} setting={setting} checked={setting.value === true}
        disabled={Boolean(busy)} pending={busy === setting.key} onChange={(value) => toggle(setting, value)} />;
    })}
    {/* Only the server's share-read permission permits the preview. */}
    {team.actions.see_section_share && <SharePreview key={revision} teamId={team.id} />}
  </Stack>;
}

// ========== TEAM SIDE ==========
// Sections this team may ask to join: listed ones and ones the viewer belongs to.
async function loadSectionChoices() {
  const { data } = await teamApi.list();
  return sortTeams([...data.my_teams, ...data.other_teams].filter((team) =>
    team.kind === 'section' && !team.archived && (team.discoverable
      || ('stage' in team && (team.stage === 'trainee' || team.stage === 'active' || team.stage === 'reserve')))), 'name');
}

function OwnSectionLink({ team, refreshTeam }: { team: TeamDetail; refreshTeam: () => void }) {
  const { data: candidates, error: loadError, reload } = useManagementData(team.id, loadSectionChoices, 'Could not load section teams.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [dialog, setDialog] = useState<'request' | 'end'>();
  const [target, setTarget] = useState<number>();
  // Team detail carries the team's own pending or active link for link managers.
  const link = team.section_link;

  const close = () => { setDialog(undefined); clearError(); };
  const submit = () => {
    if (dialog === 'request') {
      if (target == null) return;
      void run('request', 'Could not request a link.', async () => {
        await teamApi.requestSectionLink(team.id, { section_team_id: target });
        close();
        refreshTeam();
      });
    } else if (dialog === 'end' && link) {
      void run('end', 'Could not end the link.', async () => {
        await teamApi.endOwnSectionLink(team.id, link.id, link.version);
        close();
        refreshTeam();
      });
    }
  };

  return (
    <Stack spacing={1.5} component="section">
      <Typography variant="h6" component="h2">Section link</Typography>
      {link
        ? <Typography sx={{ overflowWrap: 'anywhere' }}>{link.name} · {link.status === 'pending' ? 'Waiting for the section to accept' : 'Linked'}</Typography>
        : <Typography sx={{
        color: "text.secondary"
      }}>Not linked to a section.</Typography>}
      {/* Says what linking shares, in the tense that fits the link's state. */}
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{link?.status === 'active'
        ? 'The section\u2019s leaders can see what you share below.'
        : 'Once a section accepts, its leaders can see what you share below.'}</Typography>
      {loadError && <Box><Alert severity="error">{loadError}</Alert><ManagementButton onClick={reload}>Retry</ManagementButton></Box>}
      {link
        ? <Box><ManagementButton variant="outlined" color="error" onClick={() => setDialog('end')}>{link.status === 'pending' ? 'Withdraw request' : 'End link'}</ManagementButton></Box>
        : candidates && <Box><ManagementButton variant="contained" onClick={() => { setTarget(undefined); setDialog('request'); }}>Request a link</ManagementButton></Box>}

      {/* ========== REQUEST OR END THE LINK ========== */}
      {dialog === 'request' && <MemberDialog title="Request a link" action="Request"
        busy={Boolean(busy)} disabled={target == null} error={error} onReload={() => { close(); refreshTeam(); }} onClose={close} onSubmit={submit}>
        <Autocomplete options={candidates ?? []} value={candidates?.find(({ id }) => id === target) ?? null}
          getOptionLabel={(section) => [section.name, section.region].filter(Boolean).join(' · ')}
          isOptionEqualToValue={(option, value) => option.id === value.id}
          noOptionsText="No section teams found." disabled={Boolean(busy)}
          onChange={(_, section) => setTarget(section?.id)}
          renderInput={(params) => <TextField {...params} label="Section" required autoFocus />} />
      </MemberDialog>}
      {dialog === 'end' && <MemberDialog title={link?.status === 'pending' ? 'Withdraw request' : 'End link'}
        action={link?.status === 'pending' ? 'Withdraw request' : 'End link'} color="error"
        busy={Boolean(busy)} error={error} onReload={() => { close(); refreshTeam(); }} onClose={close} onSubmit={submit}>
        <Typography>{link?.status === 'pending' ? 'Withdraw the request to link to ' + link.name + '?' : 'End the link to ' + (link?.name ?? 'the section') + '? Its leaders will no longer see your team\u2019s share.'}</Typography>
      </MemberDialog>}
    </Stack>
  );
}

// ========== SECTION TEAM SIDE ==========
async function loadSectionLinks(id: number) {
  return (await teamApi.sectionLinks(id)).data;
}

function SectionRequests({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadSectionLinks, 'Could not load section links.');
  const { busy, error, run, clearError } = useManagementMutation();
  const [end, setEnd] = useState<TeamSectionLinkResponse>();
  if (!data) return <ManagementFeedback error={loadError} label="Loading section links" />;

  const busyId = (link: TeamSectionLinkResponse, action: string) => `${link.id}-${action}`;
  const close = () => { setEnd(undefined); clearError(); };
  function change(link: TeamSectionLinkResponse, action: 'accept' | 'decline' | 'end') {
    void run(busyId(link, action), 'Could not change the link.', async () => {
      const update = { accept: teamApi.acceptSectionLink, decline: teamApi.declineSectionLink, end: teamApi.endSectionLink }[action];
      await update(teamId, link.id, link.version);
      close();
      reload();
    });
  }

  function linkRow(link: TeamSectionLinkResponse) {
    return (
      <Box key={link.id} component="li" sx={managementRow}>
        <Box sx={{ flex: '1 1 150px', minWidth: 0 }}>
          {/* The server says whether this viewer may open the other team. */}
          <Typography><TitleLink to={link.may_open ? `/teams/${link.team_id}` : undefined}>{link.name}</TitleLink></Typography>
          {link.region && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{link.region}</Typography>}
        </Box>
        {/* Pending requests need an answer. Active links can be ended. */}
        {link.status === 'pending'
          ? <Stack direction="row" spacing={1} useFlexGap sx={{
          flexWrap: "wrap"
        }}>
            <ManagementButton variant="outlined" busy={busy === busyId(link, 'decline')} disabled={Boolean(busy)}
              onClick={() => change(link, 'decline')}>Decline</ManagementButton>
            <ManagementButton variant="contained" busy={busy === busyId(link, 'accept')} disabled={Boolean(busy)}
              onClick={() => change(link, 'accept')}>Accept</ManagementButton>
          </Stack>
          : <ManagementButton variant="outlined" color="error" disabled={Boolean(busy)} onClick={() => { clearError(); setEnd(link); }}>End link</ManagementButton>}
      </Box>
    );
  }

  const match = (link: TeamSectionLinkResponse, query: string) => `${link.name} ${link.region ?? ''}`.toLocaleLowerCase().includes(query);
  return <Stack spacing={2} divider={<Divider />}>
    <Stack spacing={1} component="section">
      <Typography variant="h6" component="h2">Requests</Typography>
      {!end && error && <TeamError message={error} onReload={() => { clearError(); reload(); }} />}
      <ManagementList items={data.filter(({ status }) => status === 'pending')} label="requests"
        empty="No requests waiting." matches={match} render={linkRow} />
    </Stack>
    <Stack spacing={1} component="section">
      <Typography variant="h6" component="h2">Linked teams</Typography>
      <ManagementList items={data.filter(({ status }) => status === 'active')} label="linked teams"
        empty="No linked teams." matches={match} render={linkRow} />
      {/* Ending access requires confirmation by the section team. */}
      {end && <MemberDialog title="End link" action="End link" color="error" busy={Boolean(busy)}
        error={error} onReload={() => { close(); reload(); }} onClose={close} onSubmit={() => change(end, 'end')}>
        <Typography>End the link to {end.name}? The section will lose access to the team’s share.</Typography>
      </MemberDialog>}
    </Stack>
  </Stack>;
}

export default function SectionTab({ team, refreshTeam }: { team: TeamDetail; refreshTeam: () => void }) {
  // Section team administrators answer requests. Team administrators manage their own link and share.
  if (team.kind === 'section' && team.actions.answer_section_link) return <SectionRequests teamId={team.id} />;
  if (!team.actions.link_section) return null;
  return <Stack spacing={3} divider={<Divider />}>
    <OwnSectionLink team={team} refreshTeam={refreshTeam} />
    {team.actions.change_settings && <ShareSettings team={team} />}
    {team.actions.see_county_sheet && <TeamSheetPanel teamId={team.id} />}
  </Stack>;
}
