import React from 'react';
import { TextField } from '@mui/material';
import { useCreateScheduleContext } from '../../contexts/CreateScheduleContext';
import NetFeaturesPanel from '../forms/NetFeaturesPanel';
import ActivityTeamSelect, { type ActivityTeamField } from '../forms/ActivityTeamSelect';
import NetLogoSection from '../NetLogoSection';
import DemoNudge from '../forms/DemoNudge';
import { demoOffered } from '../../utils/demoNet';

// ========== TAB 0: BASIC INFO ==========
// Name, description, info URL, logo, then the feature switches
// (components/forms/NetFeaturesPanel.tsx)

const BasicInfoTab: React.FC<{ teamField: ActivityTeamField }> = ({ teamField }) => {
  const ctx = useCreateScheduleContext();
  const {
    isEdit,
    scheduleId,
    name, setName,
    description, setDescription,
    infoUrl, setInfoUrl,
    streamUrl, setStreamUrl,
    logoUrl, setLogoUrl,
    featureSections,
    scheduleType, setScheduleType, setScheduleConfig, originalScheduleType,
  } = ctx;

  return (
    <>
      <TextField
        fullWidth
        label="Schedule Name"
        value={name}
        onChange={(e) => setName(e.target.value)}
        margin="normal"
        required
        helperText="e.g., 'Weekly SKYWARN Net', 'Monthly Emergency Preparedness Net'"
      />

      {/* Shows when the name looks like a test and Demo can still be chosen */}
      {scheduleType !== 'demo' && demoOffered(isEdit, originalScheduleType) && (
        <DemoNudge
          name={name}
          onUseDemo={() => {
            setScheduleType('demo');
            setScheduleConfig({ day_of_week: 1, week_of_month: [], time: '18:00' });
          }}
        />
      )}

      <TextField
        fullWidth
        label="Description"
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        margin="normal"
        multiline
        rows={4}
        helperText="Optional description of the net schedule"
      />

      <ActivityTeamSelect kind="schedule" current={teamField.current} choice={teamField.choice} onChange={teamField.onChange} />

      <TextField
        fullWidth
        label="Info URL"
        value={infoUrl}
        onChange={(e) => setInfoUrl(e.target.value)}
        margin="normal"
        type="url"
        placeholder="https://example.com/net-info"
        helperText="Optional URL for net, club or organization info"
      />

      {/* Copied to every net created from this schedule; drives the net's Audio button */}
      <TextField
        fullWidth
        label="Audio Stream URL"
        value={streamUrl}
        onChange={(e) => setStreamUrl(e.target.value)}
        margin="normal"
        type="url"
        placeholder="https://broadcastify.com/listen/... or Shoutcast URL"
        helperText="Optional. A link where people can listen to the net: a Broadcastify feed, an Icecast or Shoutcast stream, or a WebSDR"
      />

      {/* Logo — only once the schedule exists (upload needs an id). Seeds the
          logo for nets created from this schedule and shows on the schedule card. */}
      {isEdit && scheduleId && (
        <NetLogoSection
          entityType="template"
          entityId={Number(scheduleId)}
          logoUrl={logoUrl}
          onLogoChange={setLogoUrl}
        />
      )}

      {/* ========== FEATURES ========== */}
      {/* Shared with the net form. Lobby, auto-close and chat grace are on
          the Schedule tab, where they depend on the schedule type. */}
      <NetFeaturesPanel scope="schedule" fields={ctx} teamField={teamField} sections={featureSections} />

      {/* Owner selector is in the Net Staff tab alongside the rotation. */}
    </>
  );
};

export default BasicInfoTab;
