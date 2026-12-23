import { useEffect, useState } from 'react';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import { Box, Link } from '@mui/material';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import { useAuth } from '../../contexts/AuthContext';
import { teamApi } from '../../services/api';
import { teamTrail } from '../../utils/teamTrail';

// Names already read, so the trail doesn't blink from page to page. Kept per account: some teams are hidden.
const names = new Map<string, string>();

// ========== THE TEAM AND THE AREA, ABOVE A PAGE'S TITLE ==========
// First thing in the Container of every page two or more levels under a team. It works out where it is
// from the address and draws nothing anywhere else. See docs/DESIGN.md "Back Links".
export default function TeamTrail() {
  const { pathname, search } = useLocation();
  const { user } = useAuth();
  const place = teamTrail(pathname, search);
  const teamId = place?.teamId;
  const key = `${user?.id}-${teamId}`;
  const [found, setFound] = useState<{ key: string; name?: string }>();

  useEffect(() => {
    if (!teamId) return undefined;
    let active = true;
    teamApi.get(teamId)
      .then(({ data }) => { names.set(key, data.name); if (active) setFound({ key, name: data.name }); })
      // The page itself says what is wrong.
      .catch(() => { names.delete(key); if (active) setFound({ key }); });
    return () => { active = false; };
  }, [teamId, key]);

  if (!place) return null;
  const read = found?.key === key;
  const name = read ? found.name : names.get(key);
  // A team this viewer can't open.
  if (read && !name) return null;
  const link = { component: RouterLink, underline: 'hover', variant: 'body2' } as const;
  const target = { minHeight: 44, display: 'flex', alignItems: 'center' };
  // Holds its height while the name loads, so the page doesn't jump.
  return <Box component="nav" aria-label="Breadcrumb" sx={{ minHeight: 44, mt: -1, displayPrint: 'none' }}>
    {name && <Box component="ol" sx={{ listStyle: 'none', p: 0, m: 0, display: 'flex', alignItems: 'center', gap: 0.5 }}>
      {/* On a phone a long team name is cut short, so the trail stays on one line. */}
      <Box component="li" sx={{ minWidth: 0 }}>
        <Link {...link} to={`/teams/${place.teamId}`} sx={{ ...target, minWidth: 0 }}>
          <Box component="span" sx={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{name}</Box>
        </Link>
      </Box>
      {place.area && <Box component="li" sx={{ display: 'flex', alignItems: 'center', gap: 0.5, flexShrink: 0 }}>
        <ChevronRightIcon fontSize="small" color="action" aria-hidden />
        <Link {...link} to={place.area.path} sx={target}>{place.area.label}</Link>
      </Box>}
    </Box>}
  </Box>;
}
