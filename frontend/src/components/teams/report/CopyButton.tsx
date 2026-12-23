import { useState } from 'react';
import { IconButton, Tooltip } from '@mui/material';
import CheckIcon from '@mui/icons-material/Check';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';

// ========== COPY A VALUE ==========
// ARRL's site has no import, so each value is copied and pasted by hand. The
// clipboard is only offered over HTTPS (and on localhost), so a failure says so.
export default function CopyButton({ text, label }: { text: string; label: string }) {
  const [said, setSaid] = useState<'copied' | 'failed' | null>(null);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setSaid('copied');
    } catch {
      setSaid('failed');
    }
    window.setTimeout(() => setSaid(null), 2000);
  };
  const title = said === 'copied' ? 'Copied' : said === 'failed' ? "Couldn't copy. Select the text instead." : `Copy ${label}`;
  return <Tooltip title={title} {...(said ? { open: true } : {})}>
    <span>
      <IconButton aria-label={`Copy ${label}`} disabled={!text} onClick={() => void copy()} sx={{ width: 44, height: 44 }}>
        {said === 'copied' ? <CheckIcon fontSize="small" color="success" /> : <ContentCopyIcon fontSize="small" />}
      </IconButton>
    </span>
  </Tooltip>;
}
