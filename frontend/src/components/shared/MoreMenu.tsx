import { useId, useState, type ReactNode } from 'react';
import { Button, Divider, ListItemIcon, ListItemText, Menu, MenuItem, type ButtonProps } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';

export interface MoreMenuItem {
  label: string;
  onClick: () => void;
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
export default function MoreMenu({ items, label = 'More', describedAs, disabled, size, button }: {
  items: readonly (MoreMenuItem | false | null | undefined)[];
  label?: string;
  /** What the actions are for, when a page has more than one of these: "More for Go-kit 1". */
  describedAs?: string;
  disabled?: boolean;
  size?: 'small' | 'medium';
  /** The look of the button, for one on a toolbar (PageToolbar). */
  button?: Pick<ButtonProps, 'variant' | 'color' | 'startIcon' | 'sx'>;
}) {
  const id = useId();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const shown = items.filter((item): item is MoreMenuItem => Boolean(item));
  if (!shown.length) return null;
  return <>
    <Button id={`${id}-button`} variant="outlined" size={size} disabled={disabled} endIcon={<ExpandMoreIcon />} sx={{ minHeight: 44 }} {...button}
      aria-label={describedAs} aria-haspopup="menu" aria-expanded={Boolean(anchor)} aria-controls={anchor ? `${id}-menu` : undefined}
      onClick={(event) => setAnchor(event.currentTarget)}>{label}</Button>
    <Menu id={`${id}-menu`} anchorEl={anchor} open={Boolean(anchor)} onClose={() => setAnchor(null)}
      MenuListProps={{ 'aria-labelledby': `${id}-button` }}>
      {shown.flatMap((item, index) => [
        item.divided && index > 0 ? <Divider key={`${item.label}-line`} /> : null,
        <MenuItem key={item.label} disabled={item.disabled} sx={{ minHeight: 44, color: item.danger ? 'error.main' : undefined }}
          onClick={() => { setAnchor(null); item.onClick(); }}>
          {item.icon && <ListItemIcon sx={{ color: item.danger ? 'error.main' : undefined }}>{item.icon}</ListItemIcon>}
          <ListItemText>{item.label}</ListItemText>
        </MenuItem>,
      ])}
    </Menu>
  </>;
}
