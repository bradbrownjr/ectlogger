import { Stack, Typography } from '@mui/material';
import type { TeamAnswerSection } from '../../services/api';
import {
  APPLICATION_STATE_LABELS, DEPLOYMENT_LABELS, memberLabel, PARTICIPATION_LABELS, STATION_CHOICES,
  TRAINING_CHOICES, type ApplicationSectionId,
} from '../../utils/teams';
import Sensitive from '../shared/Sensitive';

// ========== SECTION PREVIEW AND REVIEW ==========
export default function ApplicationAnswer({ id, section }: { id: ApplicationSectionId; section?: TeamAnswerSection }) {
  const empty = <Typography variant="body2" sx={{
    color: "text.secondary"
  }}>Nothing entered yet.</Typography>;
  // A skipped or private section never displays its values.
  if (!section) return empty;
  if (section.state !== 'answered') {
    return (
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{APPLICATION_STATE_LABELS[section.state]}</Typography>
    );
  }

  const values = section.values ?? {};
  const text = (key: string) => {
    const value = values[key];
    return typeof value === 'string' ? value : '';
  };
  const preference = (key: string) => typeof values[key] === 'boolean' ? (values[key] ? 'Yes' : 'No') : '';
  const choices = (labels: Record<string, string>, key: string) => text(key) ? memberLabel(labels, text(key)) : '';
  const places = Array.isArray(values.participation)
    ? values.participation.map((place) => memberLabel(PARTICIPATION_LABELS, place)).join(', ') : '';
  const rowsBySection: Record<ApplicationSectionId, { label: string; value: string; kind?: 'email' | 'phone' }[]> = {
    about: [
      { label: 'Name', value: [text('first_name'), text('last_name')].filter(Boolean).join(' ') },
      { label: 'Callsign', value: text('callsign') }, { label: 'Interests', value: text('interests') },
    ],
    contact: [
      { label: 'Email', value: text('email'), kind: 'email' },
      { label: 'Cell phone', value: text('phone'), kind: 'phone' },
      { label: 'OK to text', value: preference('ok_to_text') }, { label: 'OK to call', value: preference('ok_to_call') },
    ],
    participation: [{ label: 'Deployment', value: choices(DEPLOYMENT_LABELS, 'deployment') }, { label: 'Participation places', value: places }],
    training: [{ label: 'Training', value: choices(TRAINING_CHOICES, 'training') }],
    stations: [{ label: 'Stations and equipment', value: choices(STATION_CHOICES, 'equipment') }],
  };
  const rows = rowsBySection[id].filter((row) => row.value);
  if (!rows.length) return empty;

  return <Stack spacing={0.5}>
    {rows.map(({ label, value, kind }) => <Typography key={label} variant="body2" sx={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}>
      {label}: {/* Contact fields use the same public-mode controls in both views. */}
      {kind ? <Sensitive kind={kind} value={value} /> : value}
    </Typography>)}
  </Stack>;
}
