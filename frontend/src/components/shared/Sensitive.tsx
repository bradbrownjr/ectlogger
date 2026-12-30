import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Box, TextField, Tooltip, type TextFieldProps } from '@mui/material';
import { contactMatches, type SensitiveKind } from '../../utils/sensitiveFields';
import { createRevealTimer } from '../../utils/revealTimer';
import { usePublicMode } from '../../contexts/PublicModeContext';

export const PUBLIC_REVEAL_MS = 10_000;

const labels = {
  email: 'Email address hidden',
  phone: 'Phone number hidden',
  address: 'Address hidden',
  ip: 'IP address hidden',
};

function useReveal() {
  const [revealed, setRevealed] = useState(false);
  const timer = useRef<ReturnType<typeof createRevealTimer> | undefined>(undefined);
  if (!timer.current) timer.current = createRevealTimer(setRevealed, PUBLIC_REVEAL_MS);
  useEffect(() => () => timer.current?.dispose(), []);
  return { revealed, reveal: timer.current.reveal, hide: timer.current.hide };
}

function RevealBar({ kind, onClick }: { kind: SensitiveKind; onClick: () => void }) {
  return (
    <Tooltip title="Public mode is on. Click to show for 10 seconds." describeChild>
      <Box
        component="button"
        type="button"
        aria-label={labels[kind]}
        onKeyDown={(event) => {
          // Keep Enter and Space available inside menus and editable rows.
          if (event.key === 'Enter' || event.key === ' ') event.stopPropagation();
        }}
        onClick={(event) => {
          event.stopPropagation();
          onClick();
        }}
        sx={{
          display: 'inline-block', verticalAlign: 'text-bottom', width: '14ch', maxWidth: '100%',
          height: '1em', p: 0, border: 0, borderRadius: 1, font: 'inherit',
          bgcolor: 'text.disabled', cursor: 'pointer',
          '&:hover': { bgcolor: 'text.secondary' },
          '&:focus-visible': { outline: '2px solid', outlineColor: 'primary.main', outlineOffset: 2 },
        }}
      />
    </Tooltip>
  );
}

interface SensitiveProps {
  kind: SensitiveKind;
  value?: string | null;
  children?: ReactNode;
}

function RevealValue({ kind, value, children }: SensitiveProps) {
  const { revealed, reveal } = useReveal();
  // A revealed value shows at its full width: a fixed-width box cut it off,
  // which defeated the reveal. The bar alone keeps a fixed width.
  if (revealed) return <Box component="span" tabIndex={0}>{children ?? value}</Box>;
  return (
    <Box component="span" sx={{
      display: 'inline-grid', verticalAlign: 'baseline', width: '14ch', maxWidth: '100%',
      height: '1lh', alignItems: 'center',
    }}>
      <RevealBar kind={kind} onClick={reveal} />
    </Box>
  );
}

export default function Sensitive({ kind, value, children }: SensitiveProps) {
  const { enabled } = usePublicMode();
  if (value == null || value === '') return null;
  if (!enabled) return <>{children ?? value}</>;
  // Reusing a row for a different record must close its reveal.
  return <RevealValue key={value} kind={kind} value={value}>{children}</RevealValue>;
}

type SensitiveTextFieldProps = TextFieldProps & {
  kind: SensitiveKind;
  value?: string | null;
  mask?: boolean;
};

function PublicTextField({ kind, mask = true, value, onChange, onBlur, slotProps, ...props }: SensitiveTextFieldProps) {
  const { revealed, reveal, hide } = useReveal();
  const input = useRef<HTMLInputElement>(null);
  const focusOnReveal = useRef(false);
  const hidden = mask && !!value && !revealed;
  // Every caller gives the slot as an object, never as a function.
  const readOnly = Boolean((slotProps?.input as { readOnly?: boolean } | undefined)?.readOnly);
  useEffect(() => {
    if (revealed && focusOnReveal.current) {
      focusOnReveal.current = false;
      input.current?.focus();
    }
  }, [revealed]);
  return (
    <TextField
      {...props}
      disabled={hidden ? false : props.disabled}
      autoFocus={hidden ? false : props.autoFocus}
      inputRef={input}
      value={hidden ? '' : value ?? ''}
      onChange={(event) => {
        if (!value && event.target.value) reveal();
        onChange?.(event);
      }}
      onBlur={(event) => {
        hide();
        onBlur?.(event);
      }}
      slotProps={hidden ? {
        ...slotProps,
        input: {
          ...slotProps?.input,
          readOnly: true,
          startAdornment: <RevealBar kind={kind} onClick={() => {
            focusOnReveal.current = !props.disabled && !readOnly;
            reveal();
          }} />,
        },
        htmlInput: { ...slotProps?.htmlInput, tabIndex: -1, 'aria-hidden': true, autoComplete: 'off' },
        inputLabel: { ...slotProps?.inputLabel, shrink: true },
      } : slotProps} />
  );
}

export function SensitiveTextField({ kind, mask, ...props }: SensitiveTextFieldProps) {
  const { enabled } = usePublicMode();
  if (!enabled) return <TextField {...props} />;
  return <PublicTextField {...props} kind={kind} mask={mask} />;
}

/** Displays mixed system text with a separate reveal for each contact value. */
export function SensitiveText({ text, render }: {
  text?: string | null;
  render?: (text: ReactNode) => ReactNode;
}) {
  const { enabled } = usePublicMode();
  if (!text) return null;
  const matches = enabled ? contactMatches(text) : [];
  if (!matches.length) return <>{render ? render(text) : text}</>;
  let end = 0;
  return <>
    {matches.map(({ value, index, kind }) => {
      const prefix = text.slice(end, index);
      end = index + value.length;
      return <span key={index}>
        {prefix && (render ? render(prefix) : prefix)}
        <Sensitive kind={kind} value={value}>{render?.(value)}</Sensitive>
      </span>;
    })}
    {end < text.length && (render ? render(text.slice(end)) : text.slice(end))}
  </>;
}
