import type { ReactNode } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Card, CardActionArea, Typography, Box } from '@mui/material';

// ========== TEAM HOME TILE ==========
// One clickable card on the team home: an icon, a title and a one-line status. `to` opens a page;
// `href` (a "#section") jumps to a section of this page.
export default function HomeTile({ icon, title, status, to, href }: {
  icon: ReactNode; title: string; status: string; to?: string; href?: string;
}) {
  const target = to ? { component: RouterLink, to } : { component: 'a', href };
  return <Card variant="outlined" sx={{ display: 'flex' }}>
    <CardActionArea {...target} sx={{ p: 2, minHeight: 44, display: 'flex', alignItems: 'flex-start', gap: 1.5, justifyContent: 'flex-start' }}>
      <Box sx={{ color: 'primary.main', display: 'flex', mt: 0.25 }} aria-hidden>{icon}</Box>
      <Box sx={{ minWidth: 0 }}>
        <Typography variant="subtitle1" component="h2" sx={{ fontWeight: 'bold' }}>{title}</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>{status}</Typography>
      </Box>
    </CardActionArea>
  </Card>;
}
