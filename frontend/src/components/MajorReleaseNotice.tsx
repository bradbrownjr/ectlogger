import { ButtonBase, Typography, keyframes } from '@mui/material';

// ========== MAJOR RELEASE NOTICE ==========
// A banner whose left end is an arrow pointing at the What's New button. It
// stays until What's New is opened, and only for a release marked major
// (utils/changelogRelease.ts). The light that crosses it, and the button,
// stops for anyone who asks their device for less motion.
const sweep = keyframes`
  0%, 60% { transform: translateX(-120%) skewX(-20deg); }
  100% { transform: translateX(320%) skewX(-20deg); }
`;

export const shimmer = {
  position: 'relative',
  overflow: 'hidden',
  '&::after': {
    content: '""', position: 'absolute', inset: 0, width: '40%', pointerEvents: 'none',
    background: 'linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.55), transparent)',
    transform: 'translateX(-120%)',
    animation: `${sweep} 3.5s ease-in-out infinite`,
    '@media (prefers-reduced-motion: reduce)': { animation: 'none' },
  },
} as const;

export default function MajorReleaseNotice({ title, onOpen }: { title: string; onOpen: () => void }) {
  return <ButtonBase onClick={onOpen} sx={{
    ...shimmer,
    // The What's New button is 56px wide at 16px from the corner; this sits just right of it, centered on it.
    position: 'fixed', bottom: 20, left: 80, zIndex: 1000, minHeight: 48, pl: 3.5, pr: 2, textAlign: 'left',
    // Leaves the bottom-right button its corner on a phone.
    maxWidth: 'calc(100vw - 168px)',
    bgcolor: 'primary.main', color: 'primary.contrastText',
    clipPath: 'polygon(18px 0, 100% 0, 100% 100%, 18px 100%, 0 50%)',
    '&:focus-visible': { textDecoration: 'underline' },
  }}>
    <Typography component="span" variant="body2" fontWeight="bold">{title} is here. See what&apos;s new.</Typography>
  </ButtonBase>;
}
