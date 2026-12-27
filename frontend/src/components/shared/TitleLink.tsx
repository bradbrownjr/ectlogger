import type { ReactNode } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Link, type LinkProps } from '@mui/material';

// ========== THE NAME OF A THING, AS ITS WAY IN ==========
// Every list, card and table names a thing with this, so a title looks and works the same everywhere
// (docs/DESIGN.md "Clickable Titles"): the text keeps its colour and underlines on hover, like a
// schedule card's name. Give it the one way in this viewer has:
//   to      a page in the app (a real link: middle click and Copy link work)
//   href    a document somewhere else, opened in a new tab
//   onClick a dialog or a download, which has no address
// With none of the three (the viewer may not open it) the name is shown as plain text.

type TitleLinkProps = Pick<LinkProps, 'variant' | 'sx'> & {
  fontWeight?: 'normal' | 'medium' | 'bold' | number;
  to?: string;
  href?: string;
  onClick?: () => void;
  children: ReactNode;
};

// A button does not inherit its font or alignment from the text around it.
const asText = { font: 'inherit', letterSpacing: 'inherit', textAlign: 'left', verticalAlign: 'baseline' } as const;

export default function TitleLink({ to, href, onClick, sx, children, fontWeight, ...typography }: TitleLinkProps) {
  if (!to && !href && !onClick) return <>{children}</>;
  const look = { color: 'inherit', underline: 'hover', ...typography } as const;
  const styles = [{ overflowWrap: 'anywhere' }, ...(fontWeight === undefined ? [] : [{ fontWeight }]), ...(Array.isArray(sx) ? sx : [sx])];
  if (to) return <Link component={RouterLink} to={to} {...look} sx={styles}>{children}</Link>;
  if (href) return <Link href={href} target="_blank" rel="noopener noreferrer" {...look} sx={styles}>{children}</Link>;
  // The caller's sx comes after the button reset, so its size and weight win.
  return <Link component="button" type="button" onClick={onClick} {...look} sx={[asText, ...styles]}>{children}</Link>;
}
