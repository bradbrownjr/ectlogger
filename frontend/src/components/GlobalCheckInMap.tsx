/**
 * GlobalCheckInMap - Geographic distribution of check-ins for the Statistics page.
 *
 * Shows circle markers on a Leaflet map, one per aggregated region
 * (4-char Maidenhead grid square or US state / Canadian province centroid).
 * Marker radius is proportional to the number of check-ins from that region.
 * Individual locations are never revealed — the backend coarsens all data
 * to ≥ 100 km resolution before returning it.
 */
import React, { useEffect, useState, useMemo } from 'react';
import { createPortal } from 'react-dom';
import {
  Box,
  Paper,
  Typography,
  CircularProgress,
  Alert,
  useTheme,
} from '@mui/material';
import MapIcon from '@mui/icons-material/Map';
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';
import iconRetina from 'leaflet/dist/images/marker-icon-2x.png';
import { statisticsApi } from '../services/api';
import { MAP_TILE_URL, MAP_TILE_ATTRIBUTION, getMapTileClassName } from '../utils/mapTiles';
import { SOCIAL_PAGE_WIDTH_PX } from './report/SocialSummaryImages';

// Fix default marker icons for Vite
const DefaultIcon = L.icon({
  iconUrl: icon,
  iconRetinaUrl: iconRetina,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});
L.Marker.prototype.options.icon = DefaultIcon;

// ========== Types ==========

interface MapDataPoint {
  region: string;
  latitude: number;
  longitude: number;
  count: number;
}

interface MapResponse {
  regions: MapDataPoint[];
  total_locations: number;
}

// ========== Auto-fit bounds helper ==========

const FitBounds: React.FC<{ positions: [number, number][]; onReady?: () => void }> = ({ positions, onReady }) => {
  const map = useMap();

  useEffect(() => {
    if (positions.length === 0) return;

    if (positions.length === 1) {
      map.setView(positions[0], 5, onReady ? { animate: false } : undefined);
    } else {
      const bounds = L.latLngBounds(positions.map(p => L.latLng(p[0], p[1])));
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 7, ...(onReady && { animate: false }) });
    }
    // The PNG capture helper waits for the tiles requested by this fit.
    onReady?.();
  }, [map, positions, onReady]);

  return null;
};

// ========== Main Component ==========

export const STATISTICS_MAP_PNG_ID = 'statistics-map-png';

export interface CheckInMapExport {
  period: string;
  onReady: (hasPoints: boolean) => void;
}

interface GlobalCheckInMapProps {
  // Statistics page window in days; 0 = all time
  days: number;
  pngExport?: CheckInMapExport;
}

const GlobalCheckInMap: React.FC<GlobalCheckInMapProps> = ({ days, pngExport }) => {
  const [data, setData] = useState<MapResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadedDays, setLoadedDays] = useState<number>();
  const [error, setError] = useState<string | null>(null);

  // Fetch check-in map data on mount and whenever the period changes
  useEffect(() => {
    let cancelled = false;
    const fetchData = async () => {
      setLoading(true);
      setError(null);
      try {
        const response = await statisticsApi.getCheckinMap(days);
        if (!cancelled) {
          setData(response.data);
        }
      } catch (err) {
        if (!cancelled) {
          setError('Failed to load check-in map data');
          console.error('Check-in map fetch error:', err);
        }
      } finally {
        if (!cancelled) {
          setLoadedDays(days);
          setLoading(false);
        }
      }
    };
    fetchData();
    return () => { cancelled = true; };
  }, [days]);

  // The screen can show the previous period while loading. Only use the
  // requested period's data for PNG, and skip the image if it has no points.
  const exportDataReady = !loading && loadedDays === days;
  const hasPoints = !error && !!data?.regions.length;
  useEffect(() => {
    if (pngExport && exportDataReady && !hasPoints) pngExport.onReady(false);
  }, [pngExport, exportDataReady, hasPoints]);

  // ========== Render ==========

  // Spinner only on first load; a period change keeps the old map up until
  // the new data arrives instead of collapsing the card.
  if (loading && !data) {
    return (
      <Paper elevation={2} sx={{ p: 3, mt: 3, textAlign: 'center' }}>
        <CircularProgress size={32} />
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 1
          }}>
          Loading check-in map…
        </Typography>
      </Paper>
    );
  }

  if (error) {
    return (
      <Paper elevation={2} sx={{ p: 3, mt: 3 }}>
        <Alert severity="error">{error}</Alert>
      </Paper>
    );
  }

  if (!data || data.regions.length === 0) {
    return (
      <Paper elevation={2} sx={{ p: 3, mt: 3, textAlign: 'center' }}>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          No check-in locations in this period.
        </Typography>
      </Paper>
    );
  }

  return (
    <>
      <CheckInMapCard data={data} />
      {/* The export map has its own bounds and sits outside the PDF wrapper. */}
      {pngExport && exportDataReady && createPortal(
        <Box
          aria-hidden
          ref={(element: HTMLDivElement | null) => { if (element) element.inert = true; }}
          sx={{ position: 'fixed', left: -20000, top: 0 }}
        >
          <CheckInMapCard data={data} pngExport={pngExport} />
        </Box>,
        document.body,
      )}
    </>
  );
};

const CheckInMapCard: React.FC<{ data: MapResponse; pngExport?: CheckInMapExport }> = ({ data, pngExport }) => {
  const theme = useTheme();
  const positions = useMemo(
    () => data.regions.map(r => [r.latitude, r.longitude] as [number, number]),
    [data.regions],
  );
  const notifyReady = React.useCallback(() => pngExport?.onReady(true), [pngExport]);
  const totalCheckIns = data.regions.reduce((sum, r) => sum + r.count, 0);
  // Dark mode uses a CSS filter on the same OSM tiles (see utils/mapTiles.ts).
  const tileClassName = getMapTileClassName(!pngExport && theme.palette.mode === 'dark');

  return (
    <Paper
      id={pngExport ? STATISTICS_MAP_PNG_ID : undefined}
      elevation={pngExport ? 0 : 2}
      sx={{
        p: 3,
        ...(pngExport ? {
          width: SOCIAL_PAGE_WIDTH_PX,
          boxSizing: 'border-box',
          aspectRatio: '4 / 3',
          display: 'flex',
          flexDirection: 'column',
          '& > *': { flexShrink: 0 },
        } : { mt: 3 }),
      }}
    >
      {/* ========== Header ========== */}
      <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
        <MapIcon sx={{ mr: 1, color: theme.palette.primary.main }} />
        <Typography variant="h6">
          {pngExport ? `Check-In Map, ${pngExport.period}` : 'Check-In Map'}
        </Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            ml: 2
          }}>
          {data.regions.length} region{data.regions.length !== 1 ? 's' : ''} · {totalCheckIns.toLocaleString()} check-in{totalCheckIns !== 1 ? 's' : ''}
        </Typography>
      </Box>

      <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mb: 2
        }}>
        Approximate regions where check-ins have originated. Individual locations are not shown.
      </Typography>

      {/* ========== Map ========== */}
      <Box
        sx={{
          ...(pngExport ? { flex: 1, minHeight: 0 } : { height: { xs: 350, sm: 450, md: 500 } }),
          borderRadius: 1,
          overflow: 'hidden',
          border: `1px solid ${theme.palette.divider}`,
          // Ensure leaflet controls are visible in dark mode
          '& .leaflet-control-zoom a': {
            backgroundColor: theme.palette.background.paper,
            color: theme.palette.text.primary,
            borderColor: theme.palette.divider,
          },
        }}
      >
        <MapContainer
          center={[39.8, -98.5]}  // Center of US as default
          zoom={4}
          style={{ height: '100%', width: '100%' }}
          scrollWheelZoom={!pngExport}
          zoomControl={!pngExport}
        >
          <TileLayer url={MAP_TILE_URL} attribution={MAP_TILE_ATTRIBUTION} className={tileClassName} />

          {data.regions.map((region) => (
            <Marker
              key={region.region}
              position={[region.latitude, region.longitude]}
            >
              <Popup>
                <strong>{region.region}</strong>
                <br />
                {region.count.toLocaleString()} check-in{region.count !== 1 ? 's' : ''}
              </Popup>
            </Marker>
          ))}
          <FitBounds positions={positions} onReady={pngExport ? notifyReady : undefined} />
        </MapContainer>
      </Box>
    </Paper>
  );
};

export default GlobalCheckInMap;
