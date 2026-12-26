import { roleMatchesCheckIn, StationRole } from '../../utils/stationRoles';

// NCS color palette for check-in rows and frequency chips: each active NCS
// gets one, in the order they were assigned.
export const NCS_COLORS = [
  { bg: 'rgba(244, 67, 54, 0.15)', border: '#f44336', text: '#f44336' },   // Red
  { bg: 'rgba(33, 150, 243, 0.15)', border: '#2196f3', text: '#2196f3' },  // Blue
  { bg: 'rgba(76, 175, 80, 0.15)', border: '#4caf50', text: '#4caf50' },   // Green
  { bg: 'rgba(156, 39, 176, 0.15)', border: '#9c27b0', text: '#9c27b0' },  // Purple
  { bg: 'rgba(255, 152, 0, 0.15)', border: '#ff9800', text: '#ff9800' },   // Orange
  { bg: 'rgba(0, 188, 212, 0.15)', border: '#00bcd4', text: '#00bcd4' },   // Cyan
];

export type NcsColor = { bg: string; border: string; text: string } | null;

const colorAt = (index: number): NcsColor => (index >= 0 ? NCS_COLORS[index % NCS_COLORS.length] : null);

/** A station's NCS color (account or callsign-only), or null when it isn't NCS. */
export const ncsColorFor = (ncsRoles: StationRole[], station: { user_id?: number | null; callsign?: string | null }): NcsColor =>
  colorAt(ncsRoles.findIndex((r) => roleMatchesCheckIn(r, station)));

/** The color of the NCS who claimed a frequency, or null when nobody has. */
export const ncsColorForFrequency = (ncsRoles: StationRole[], frequencyId: number): NcsColor =>
  colorAt(ncsRoles.findIndex((r: any) => r.active_frequency_id === frequencyId));
