import { Link as RouterLink } from 'react-router-dom';
import { Link, Typography } from '@mui/material';
import type { TeamAssetRef } from '../../../services/api';

// Only the library detail response can disclose the linked kits.
export default function GuideKits({ team, kits }: { team: number; kits?: TeamAssetRef[] | null }) {
  if (!kits?.length) return null;
  return (
    <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>
      Guide for{' '}
      {kits.map((kit, i) => (
        <span key={kit.id}>
          {i > 0 && ', '}
          <Link component={RouterLink} to={'/teams/' + team + '/equipment/' + kit.id}>
            {kit.name}
          </Link>
        </span>
      ))}
    </Typography>
  );
}
