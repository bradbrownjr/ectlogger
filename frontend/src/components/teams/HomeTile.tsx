import type { ReactNode } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Card, CardActionArea, Typography, Box } from '@mui/material';

// ========== TEAM HOME TILE ==========
// One clickable card on the team home: an icon, a title and a one-line status. The cards are the only way
// into a team's areas from its page, so no tab or button repeats one (DESIGN.md "One Way In"). Two sit side
// by side on a phone, with the icon above the words.
export default function HomeTile({ icon, title, status, to }: { icon: ReactNode; title: string; status: string; to: string }) {
  return <Card variant="outlined" sx={{ display: 'flex' }}>
    <CardActionArea component={RouterLink} to={to} sx={{ p: { xs: 1.5, sm: 2 }, minHeight: 44, display: 'flex', flexDirection: { xs: 'column', sm: 'row' }, alignItems: 'flex-start', gap: { xs: 0.5, sm: 1.5 }, justifyContent: 'flex-start' }}>
      <Box sx={{ color: 'primary.main', display: 'flex', mt: 0.25 }} aria-hidden>{icon}</Box>
      <Box sx={{ minWidth: 0 }}>
        <Typography variant="subtitle1" component="h2" sx={{ fontWeight: 'bold' }}>{title}</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>{status}</Typography>
      </Box>
    </CardActionArea>
  </Card>;
}
