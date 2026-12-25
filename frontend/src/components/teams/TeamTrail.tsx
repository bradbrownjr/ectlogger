import { useEffect } from 'react';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import { Box, Link } from '@mui/material';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import { teamTrail } from '../../utils/teamTrail';
import { useTeamWorkspace } from './teamWorkspaceContext';

// ========== THE TEAM AND THE AREA, ABOVE A PAGE'S TITLE ==========
// The shared team read keeps the trail's name on screen as people move down from an area.
export default function TeamTrail() {
  const { pathname, search } = useLocation();
  const { team, error, readTeam } = useTeamWorkspace();
  const place = teamTrail(pathname, search);

  useEffect(() => {
    if (place?.teamId) void readTeam().catch(() => undefined);
  }, [place?.teamId, readTeam]);

  if (!place || error) return null;
  const link = { component: RouterLink, underline: 'hover', variant: 'body2' } as const;
  const target = { minHeight: 44, display: 'flex', alignItems: 'center' };
  // Holds its height while a direct link loads the name.
  return <Box component="nav" aria-label="Breadcrumb" sx={{ minHeight: 44, mt: -1, displayPrint: 'none' }}>
    {team && <Box component="ol" sx={{ listStyle: 'none', p: 0, m: 0, display: 'flex', alignItems: 'center', gap: 0.5 }}>
      {/* On a phone a long team name is cut short, so the trail stays on one line. */}
      <Box component="li" sx={{ minWidth: 0 }}>
        <Link {...link} to={`/teams/${place.teamId}`} sx={{ ...target, minWidth: 0 }}>
          <Box component="span" sx={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{team.name}</Box>
        </Link>
      </Box>
      {place.area && <Box component="li" sx={{ display: 'flex', alignItems: 'center', gap: 0.5, flexShrink: 0 }}>
        <ChevronRightIcon fontSize="small" color="action" aria-hidden />
        <Link {...link} to={place.area.path} sx={target}>{place.area.label}</Link>
      </Box>}
    </Box>}
  </Box>;
}
