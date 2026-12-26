import React, { useState } from 'react';
import { IconButton, InputAdornment, TextField, Tooltip } from '@mui/material';
import CheckIcon from '@mui/icons-material/Check';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';

// ========== A VALUE TO COPY ==========
// Read-only, with a Copy button: an address an administrator pastes into another site.
const CopyField: React.FC<{ label: string; value: string; helperText?: string }> = ({ label, value, helperText }) => {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard blocked: the field can still be selected and copied by hand.
    }
  };
  return (
    <TextField
      fullWidth
      label={label}
      value={value}
      helperText={helperText}
      slotProps={{
        input: {
          readOnly: true,
          endAdornment: (
            <InputAdornment position="end">
              <Tooltip title={copied ? 'Copied' : 'Copy'}>
                <IconButton aria-label="Copy" onClick={copy} edge="end">
                  {copied ? <CheckIcon color="success" /> : <ContentCopyIcon />}
                </IconButton>
              </Tooltip>
            </InputAdornment>
          ),
        }
      }}
    />
  );
};

export default CopyField;
