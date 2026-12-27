import { Box, Button, Checkbox, FormControlLabel, Link, Stack, Typography } from '@mui/material';
import { SensitiveTextField } from '../shared/Sensitive';
import { TEXTING_PAGES } from '../../utils/textNumbers';

// ========== AGREEING TO TEXTS: THE FORM ==========
// One form for the member's record and the public page that shows how people sign up (pages/Texting.tsx),
// so what Twilio reviews is what members see. Its rules (backend teams/texting.py): the box starts empty,
// the words stand beside it, and the terms and privacy policy are linked right below, not in a pop-up.
export default function TextsAgreement({ notice, number, onNumber, agreed, onAgreed, onSubmit, busy, sample }: {
  notice: string;
  number: string;
  onNumber?: (number: string) => void;
  agreed: boolean;
  onAgreed?: (agreed: boolean) => void;
  onSubmit?: () => void;
  busy?: boolean;
  /** The public page's copy, which can't be filled in. */
  sample?: boolean;
}) {
  return <Stack component="form" spacing={1.5} noValidate aria-label="Sign up for texts" sx={{ maxWidth: 640 }}
    onSubmit={(event) => { event.preventDefault(); onSubmit?.(); }}>
    <SensitiveTextField kind="phone" mask={!sample} label="Cell phone for texts" type="tel" autoComplete="tel" value={number} disabled={busy || sample}
      onChange={(event) => onNumber?.(event.target.value)} slotProps={{ htmlInput: { maxLength: 40 } }} sx={{ maxWidth: 320 }} />
    <FormControlLabel sx={{ alignItems: 'flex-start', mr: 0 }} disabled={busy}
      control={<Checkbox checked={agreed} disabled={busy || sample} onChange={(event) => onAgreed?.(event.target.checked)} sx={{ mt: -1 }} />}
      label={<Typography variant="body2">{notice}</Typography>} disableTypography />
    <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap', typography: 'body2' }}>
      <Link href={TEXTING_PAGES.terms} target="_blank" rel="noopener">Terms of Service</Link>
      <Link href={TEXTING_PAGES.privacy} target="_blank" rel="noopener">Privacy Policy</Link>
    </Box>
    <Box><Button type="submit" variant="contained" disabled={busy || sample || !agreed || !number.trim()} sx={{ minHeight: 44 }}>Sign up for texts</Button></Box>
  </Stack>;
}
