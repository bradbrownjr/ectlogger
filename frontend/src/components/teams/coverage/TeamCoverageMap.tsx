import { useEffect, useMemo } from 'react';
import { Box, Stack, Typography, useTheme } from '@mui/material';
import L from 'leaflet';
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import type { CoverageLocation, CoverageStatus } from '../../../services/api';
import {
  COVERAGE_LINE_STYLES, COVERAGE_MARKER_LABELS, coverageChannel, coverageLines, coverageMarkers,
  coverageResultWords, newestCoveragePaths, positionKey, type CoverageLine, type CoverageMarkerGroup, type MapPoint,
} from '../../../utils/coverageMap';
import { MAP_TILE_ATTRIBUTION, MAP_TILE_URL, getMapTileClassName } from '../../../utils/mapTiles';
import { coverageDay, STATUS_COLORS, STATUS_LABELS, STATUS_ORDER } from '../../../utils/teamCoverage';
import { locationTypeLabel } from '../../../utils/teamLocations';

const MAP_HEIGHT = { xs: 320, sm: 420 };
const LINE_COLORS = { two_way: 'success', one_way: 'warning', not_reached: 'error' } as const;

function FitLocations({ points }: { points: MapPoint[] }) {
  const map = useMap();
  useEffect(() => {
    map.fitBounds(L.latLngBounds(points), { padding: [28, 28], maxZoom: 14, animate: false });
  }, [map, points]);
  return null;
}

// ========== MARKERS ==========
// A shared position has one marker, whose popup has every location there.
function LocationMarker({ group, color }: { group: CoverageMarkerGroup; color: (status: CoverageStatus) => string }) {
  const { palette } = useTheme();
  const statuses = STATUS_ORDER.filter((status) => group.locations.some((location) => location.status === status));
  const hub = statuses.includes('hub');
  const label = group.locations.map((location) => location.name).join(', ');
  const icon = useMemo(() => {
    // Only the fixed status marks go inside the icon. Leaflet sets the location names as its title.
    const marker = document.createElement('span');
    const border = hub ? 3 : 2;
    const height = hub ? 29 : 24;
    const width = statuses.reduce((sum, status) => sum + (status === 'hub' ? 32 : 22), border * 2);
    marker.style.cssText = `box-sizing:border-box;display:flex;align-items:stretch;width:100%;height:100%;border:${border}px solid ${palette.common.white};border-radius:6px;overflow:hidden;box-shadow:0 1px 4px ${palette.common.black};font-weight:800`;
    for (const status of statuses) {
      const token = document.createElement('span');
      token.textContent = COVERAGE_MARKER_LABELS[status];
      const fill = color(status);
      token.style.cssText = `display:grid;place-items:center;width:${status === 'hub' ? 32 : 22}px;background:${fill};color:${palette.getContrastText(fill)}`;
      marker.append(token);
    }
    return L.divIcon({ className: 'team-coverage-marker', html: marker, iconSize: [width, height], popupAnchor: [0, -height / 2] });
  }, [color, hub, palette, statuses]);
  return <Marker position={group.point} icon={icon} title={label} zIndexOffset={hub ? 1000 : 0}>
    <Popup maxWidth={280} maxHeight={240}>
      <Stack spacing={1}>
        {group.locations.map((location) => <Box component="section" key={location.id} sx={{ overflowWrap: 'anywhere' }}>
          <strong>{location.name}</strong>
          <div>{locationTypeLabel(location.location_type)} · {STATUS_LABELS[location.status]}</div>
          {location.last_tested && <div>Last tested {coverageDay(location.last_tested)}</div>}
          {location.relays.length > 0 && <div>Can relay: {location.relays.join(', ')}</div>}
          {location.paths.length > 0 && <Box component="ul" sx={{ m: 0, pl: 2 }}>
            {newestCoveragePaths(location.paths).map((path, index) => <li key={index}>
              {[coverageResultWords(location.name, path), coverageChannel(path), coverageDay(path.tested_on)].filter(Boolean).join(' · ')}
            </li>)}
          </Box>}
        </Box>)}
      </Stack>
    </Popup>
  </Marker>;
}

// ========== PATHS ==========
// Overlapping lines share the details of the pairs drawn on that segment.
// A small loop around a shared marker is selectable when both ends coincide.
function PathLayer({ line, coincident, color, print }: {
  line: CoverageLine; coincident: CoverageLine[]; color: string; print: boolean;
}) {
  const pathOptions = { color, weight: 4, dashArray: COVERAGE_LINE_STYLES[line.kind].dashArray, interactive: !print };
  const popup = !print && <Popup maxWidth={280} maxHeight={240}>
    <Box component="ul" sx={{ pl: 2, overflowWrap: 'anywhere' }}>
      {coincident.flatMap((pair) => pair.results.map(({ from, path }, index) => <li key={`${pair.key}-${index}`}>
        {[coverageResultWords(from.name, path), coverageChannel(path), coverageDay(path.tested_on)].filter(Boolean).join(' · ')}
      </li>))}
    </Box>
  </Popup>;
  return positionKey(line.points[0]) === positionKey(line.points[1])
    ? <CircleMarker center={line.points[0]} radius={22} pathOptions={{ ...pathOptions, fill: false }}>{popup}</CircleMarker>
    : <Polyline positions={line.points} pathOptions={pathOptions}>{popup}</Polyline>;
}

// ========== TEAM COVERAGE MAP ==========
export default function TeamCoverageMap({ locations, showNotReached, approximate, print = false }: {
  locations: CoverageLocation[]; showNotReached: boolean; approximate: boolean; print?: boolean;
}) {
  const { palette } = useTheme();
  const markers = useMemo(() => coverageMarkers(locations), [locations]);
  const points = useMemo(() => markers.map(({ point }) => point), [markers]);
  const lines = useMemo(() => coverageLines(markers, showNotReached), [markers, showNotReached]);
  const segment = (line: CoverageLine) => line.points.map(positionKey).sort().join('/');
  const coincident = new Map<string, CoverageLine[]>();
  for (const line of lines) {
    const key = segment(line);
    const group = coincident.get(key);
    if (group) group.push(line);
    else coincident.set(key, [line]);
  }
  const statuses = STATUS_ORDER.filter((status) => markers.some(({ locations: at }) => at.some((location) => location.status === status)));
  const kinds = (Object.keys(COVERAGE_LINE_STYLES) as CoverageLine['kind'][]).filter((kind) => lines.some((line) => line.kind === kind));
  const markerColor = (status: CoverageStatus) => {
    const color = STATUS_COLORS[status];
    return color === 'default' ? palette.grey[700] : palette[color].dark;
  };
  const lineColor = (kind: CoverageLine['kind']) => palette[LINE_COLORS[kind]][palette.mode === 'dark' ? 'light' : 'dark'];

  return <Stack spacing={1} sx={{ minWidth: 0 }}>
    {approximate && <Typography variant="body2">Places are approximate.</Typography>}
    <Box sx={{
      height: print ? 350 : MAP_HEIGHT, overflow: 'hidden', borderRadius: 1, isolation: 'isolate',
      '& .leaflet-container': { bgcolor: 'action.hover' },
      '& .leaflet-popup-content-wrapper, & .leaflet-popup-tip': { bgcolor: 'background.paper', color: 'text.primary' },
    }}>
      <MapContainer center={points[0]} zoom={11} style={{ height: '100%', width: '100%' }}
        scrollWheelZoom={false} dragging={!print} zoomControl={!print} doubleClickZoom={!print} touchZoom={!print}
        boxZoom={!print} keyboard={!print} fadeAnimation={!print}>
        <FitLocations points={points} />
        <TileLayer url={MAP_TILE_URL} attribution={MAP_TILE_ATTRIBUTION} crossOrigin="anonymous"
          className={getMapTileClassName(palette.mode === 'dark', print)} />
        {lines.map((line) => <PathLayer key={line.key} line={line} coincident={coincident.get(segment(line)) ?? [line]}
          color={lineColor(line.kind)} print={print} />)}
        {markers.map((group) => <LocationMarker key={group.key} group={group} color={markerColor} />)}
      </MapContainer>
    </Box>
    {/* The legend follows the marks and lines drawn in this copy. */}
    <Stack component="ul" direction="row" aria-label="Map legend" sx={{ listStyle: 'none', m: 0, p: 0, flexWrap: 'wrap', gap: '4px 14px' }}>
      {statuses.map((status) => <Box component="li" key={status} sx={{ display: 'flex', alignItems: 'center', gap: 0.5, fontSize: 12 }}>
        <Box component="span" aria-hidden sx={{ px: 0.5, minWidth: 16, textAlign: 'center', borderRadius: 0.5,
          bgcolor: markerColor(status), color: palette.getContrastText(markerColor(status)), fontWeight: 800 }}>
          {COVERAGE_MARKER_LABELS[status]}
        </Box>
        {STATUS_LABELS[status]}
      </Box>)}
      {kinds.map((kind) => <Box component="li" key={kind} sx={{ display: 'flex', alignItems: 'center', gap: 0.75, fontSize: 12 }}>
        <Box component="span" aria-hidden sx={{ width: 22, borderTop: `3px ${COVERAGE_LINE_STYLES[kind].borderStyle} ${lineColor(kind)}` }} />
        {COVERAGE_LINE_STYLES[kind].label}
      </Box>)}
    </Stack>
  </Stack>;
}
