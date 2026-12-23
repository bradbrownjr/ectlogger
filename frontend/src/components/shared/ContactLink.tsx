import { Box, IconButton, Link, Tooltip } from '@mui/material';
import PhoneOutlinedIcon from '@mui/icons-material/PhoneOutlined';
import EmailOutlinedIcon from '@mui/icons-material/EmailOutlined';
import Sensitive from './Sensitive';
import { telHref } from '../../utils/teamAgencies';

// ========== ONE PHONE NUMBER OR EMAIL ADDRESS ==========
// A tap link (tel: or mailto:) with its icon button. Both sit inside Sensitive, so in Public mode
// neither the value nor a link holding it is in the page until the viewer reveals it.
export default function ContactLink({ kind, value, person }: {
  kind: 'phone' | 'email';
  value: string;
  /** Whose number it is, for a page with many: the button then reads "Call Dana, cell". */
  person?: string;
}) {
  const href = kind === 'phone' ? telHref(value) : `mailto:${value}`;
  const Icon = kind === 'phone' ? PhoneOutlinedIcon : EmailOutlinedIcon;
  return <Sensitive kind={kind} value={value}>
    <Box component="span" sx={{ display: 'inline-flex', alignItems: 'center', minWidth: 0, maxWidth: '100%' }}>
      <Tooltip title={kind === 'phone' ? 'Call' : 'Send an email'}>
        <IconButton href={href} size="small" aria-label={`${kind === 'phone' ? 'Call' : 'Email'} ${person ?? value}`} sx={{ ml: -0.75 }}>
          <Icon fontSize="small" />
        </IconButton>
      </Tooltip>
      <Link href={href} variant="body2" sx={{ overflowWrap: 'anywhere', minWidth: 0 }}>{value}</Link>
    </Box>
  </Sensitive>;
}
