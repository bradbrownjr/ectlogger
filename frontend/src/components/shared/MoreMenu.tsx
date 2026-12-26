import { useId, useState, type ReactNode } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Button, Divider, ListItemIcon, ListItemText, Menu, MenuItem, type ButtonProps } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';

export interface MoreMenuItem {
  label: string;
  onClick?: () => void;
  to?: string;
  status?: string;
  current?: boolean;
  icon?: ReactNode;
  disabled?: boolean;
  /** Red text, for an action that removes or voids something. Put it last. */
  danger?: boolean;
  /** Draws a line above, to start a new group. */
  divided?: boolean;
}

// ========== MORE MENU ==========
// The actions a page needs less often, behind one labelled button (DESIGN.md "Few Buttons, Then More").
// Every item has its name in words. Falsy items are left out, and with nothing to show there is no button.
export default function MoreMenu({ items, label = 'More', describedAs, disabled, size, button, areaMenu }: {
  items: readonly (MoreMenuItem | false | null | undefined)[];
  label?: string;
  /** What the actions are for, when a page has more than one of these: "More for Go-kit 1". */
  describedAs?: string;
  disabled?: boolean;
  size?: 'small' | 'medium';
  /** The look of the button, for one on a toolbar (PageToolbar). */
  button?: Pick<ButtonProps, 'variant' | 'color' | 'startIcon' | 'sx'>;
  areaMenu?: boolean;
}) {
  const id = useId();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const shown = items.filter((item): item is MoreMenuItem => Boolean(item));
  if (!shown.length) return null;
  return (
    <>
      <Button id={`${id}-button`} variant="outlined" size={size} disabled={disabled} endIcon={<ExpandMoreIcon />} sx={{ minHeight: 44 }} {...button}
        aria-label={describedAs} aria-haspopup="menu" aria-expanded={Boolean(anchor)} aria-controls={anchor ? `${id}-menu` : undefined}
        onClick={(event) => setAnchor(event.currentTarget)}>{label}</Button>
      <Menu id={`${id}-menu`} anchorEl={anchor} open={Boolean(anchor)} onClose={() => setAnchor(null)}
        sx={areaMenu ? { displayPrint: 'none' } : undefined}
        slotProps={{
          list: { 'aria-labelledby': `${id}-button` }
        }}>
        {moreMenuRows(shown, () => setAnchor(null), areaMenu)}
      </Menu>
    </>
  );
}

// Both the dropdown and the expanded team bar use these rows.
export function moreMenuRows(items: readonly MoreMenuItem[], close: () => void, areaMenu?: boolean, columns?: boolean) {
  return items.flatMap((item, index) => [
    item.divided && index > 0 ? <Divider key={`${item.label}-line`} /> : null,
    <MenuItem key={item.label} disabled={item.disabled} selected={item.current} aria-current={item.current ? 'page' : undefined}
      {...(item.to ? { component: RouterLink, to: item.to } : {})}
      sx={{ minHeight: 44, color: item.danger ? 'error.main' : undefined,
        ...(areaMenu && { px: 1.25, py: columns ? 0 : undefined, gap: 0.75, whiteSpace: 'normal' }) }}
      onClick={() => { close(); item.onClick?.(); }}>
      {item.icon && <ListItemIcon sx={areaMenu ? { color: 'primary.main', '&&': { minWidth: 24 } } : { color: item.danger ? 'error.main' : undefined }}>{item.icon}</ListItemIcon>}
      <ListItemText
        secondary={item.status}
        sx={areaMenu ? (columns ? { my: 0, minWidth: 0 } : { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 2 }) : undefined}
        slotProps={{
          primary: areaMenu ? { variant: 'body2' } : undefined,
          secondary: areaMenu ? { variant: 'body2', noWrap: columns, title: columns ? item.status : undefined } : undefined
        }}>
        {item.label}
      </ListItemText>
    </MenuItem>,
  ]);
}
