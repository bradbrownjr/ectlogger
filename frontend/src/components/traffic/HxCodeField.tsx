import React from 'react';
import { Box, MenuItem, TextField, Typography } from '@mui/material';

// ========== HxCodeField ==========
// NTS handling instructions are a fixed set of ten codes (ARRL and RRI, "NTS
// Handling Instructions", revised 16 Nov 2025, nts2.arrl.org), so this is a
// dropdown, never free text (see docs/DESIGN.md "Form fields with a fixed set
// of valid answers"). HXB, HXF and HXT take a parameter; the rest don't. The
// same wording is in definitions/radiogram.json's help text.
//
// Built on TextField's `select` mode (matching FormRenderer.tsx's choice/
// yesno fields) rather than a raw <Select>+<InputLabel> -- TextField wires
// the label's shrink state to the outline's notch internally, which a
// hand-composed Select does not do automatically when displayEmpty is set,
// and that mismatch is what caused the label to overlap the "None" text.

interface HxCode {
  code: string;
  label: string;
  description: string;
  hasParam: boolean;
  paramLabel: string;
}

const HX_CODES: HxCode[] = [
  { code: 'HXA', label: 'HXA — Email or text preferred', description: 'Delivery by email or text message preferred', hasParam: false, paramLabel: '' },
  { code: 'HXB', label: 'HXB — Cancel if not delivered in time', description: 'Cancel if not delivered within n hours of filing; notify origin', hasParam: true, paramLabel: 'n hours' },
  { code: 'HXC', label: 'HXC — Report delivery date/time', description: 'Report delivery date and time to originating station', hasParam: false, paramLabel: '' },
  { code: 'HXD', label: 'HXD — Report relay and delivery chain', description: 'Every station report relay or delivery to originating station; avoid during disasters', hasParam: false, paramLabel: '' },
  { code: 'HXE', label: 'HXE — Get reply from addressee', description: 'Get reply from addressee; originate message back', hasParam: false, paramLabel: '' },
  { code: 'HXF', label: 'HXF — Hold delivery until date', description: 'Hold delivery until date n', hasParam: true, paramLabel: 'date n' },
  { code: 'HXG', label: 'HXG — May cancel if it costs', description: 'If postage or other expense is involved, may cancel and notify origin', hasParam: false, paramLabel: '' },
  { code: 'HXI', label: 'HXI — Radiogram-ICS213', description: 'Deliver as a radiogram-ICS213 message', hasParam: false, paramLabel: '' },
  { code: 'HXR', label: 'HXR — Confirm it was read', description: 'Confirm the addressee read it and reply to originator; Emergency, Priority and Certified only', hasParam: false, paramLabel: '' },
  { code: 'HXT', label: 'HXT — Traffic test', description: 'Traffic test message, ID n', hasParam: true, paramLabel: 'test ID' },
];

// Canonical stored form is bare "HXB48" (see models.py's Form.handling
// comment) -- the reminder service's parser also accepts "HXB(48)"/"HXB 48",
// but this control only ever writes the bare form.
function parseValue(value: string): { code: string; param: string } {
  const match = /^(HX[A-GIRT])(\d*)$/i.exec((value ?? '').trim());
  if (!match) return { code: '', param: '' };
  return { code: match[1].toUpperCase(), param: match[2] || '' };
}

interface HxCodeFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  required?: boolean;
  error?: string;
}

const HxCodeField: React.FC<HxCodeFieldProps> = ({ label, value, onChange, disabled, required, error }) => {
  const { code, param } = parseValue(value);
  const selected = HX_CODES.find((h) => h.code === code);

  const handleCodeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    onChange(e.target.value || '');
  };

  const handleParamChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const digits = e.target.value.replace(/[^0-9]/g, '');
    onChange(code ? `${code}${digits}` : '');
  };

  return (
    <Box>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5 }}>
        <TextField
          select
          label={label}
          value={code}
          onChange={handleCodeChange}
          disabled={disabled}
          required={required}
          error={Boolean(error)}
          helperText={error || undefined}
          sx={{ minWidth: 240, flex: '1 1 240px' }}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value=""><em>None</em></MenuItem>
          {HX_CODES.map((h) => (
            <MenuItem key={h.code} value={h.code}>{h.label}</MenuItem>
          ))}
        </TextField>
        {selected?.hasParam && (
          <TextField
            label={selected.paramLabel}
            value={param}
            onChange={handleParamChange}
            disabled={disabled}
            sx={{ width: 140 }}
            slotProps={{
              htmlInput: { inputMode: 'numeric', pattern: '[0-9]*', 'aria-label': `${selected.code} parameter` }
            }}
          />
        )}
      </Box>
      {selected && (
        <Typography
          variant="caption"
          sx={{
            color: "text.secondary",
            display: 'block',
            mt: 0.5
          }}>
          {selected.description}
        </Typography>
      )}
    </Box>
  );
};

export default HxCodeField;
