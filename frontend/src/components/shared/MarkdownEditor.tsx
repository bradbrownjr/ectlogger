import { useId, useRef, useState } from 'react';
import { Box, Divider, IconButton, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography } from '@mui/material';
import FormatBoldIcon from '@mui/icons-material/FormatBold';
import FormatItalicIcon from '@mui/icons-material/FormatItalic';
import FormatListBulletedIcon from '@mui/icons-material/FormatListBulleted';
import FormatListNumberedIcon from '@mui/icons-material/FormatListNumbered';
import ChecklistIcon from '@mui/icons-material/Checklist';
import HorizontalRuleIcon from '@mui/icons-material/HorizontalRule';
import LinkIcon from '@mui/icons-material/Link';
import MarkdownRender from './MarkdownRender';
import { insertMarkdown } from '../../utils/markdownInsert';

// ========== MARKDOWN EDITOR (write / preview) ==========
// A Markdown text box with the formatting toolbar and the Write / Preview toggle the net's script,
// notes and announcements editors have (docs/DESIGN.md "Markdown Write/Preview Toggle"), for a form
// that has room for it: text-labelled toggle buttons, top right. Rendering goes through the shared
// MarkdownRender, so the preview matches what a reader sees. Used by the team library's pages, which show an image's alt text.
// MarkdownDocPanel.tsx keeps its own copy of the toolbar edit for the floating net panels.

export default function MarkdownEditor({ label, value, onChange, disabled, error, helperText, renderSx, minRows = 10 }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  error?: boolean;
  helperText?: string;
  /** Extra styling for the preview, so it matches the page it will become. */
  renderSx?: object;
  minRows?: number;
}) {
  const [previewing, setPreviewing] = useState(false);
  const textId = useId();
  const textArea = useRef<HTMLTextAreaElement>(null);

  // Wrap the selection, or prefix its line, then put the cursor back where the edit left it.
  const insert = (prefix: string, suffix = '', placeholder = '', linePrefix = false) => {
    const box = textArea.current;
    if (!box) return;
    const scroll = box.scrollTop;
    const next = insertMarkdown(value, box.selectionStart, box.selectionEnd, prefix, suffix, placeholder, linePrefix);
    onChange(next.text);
    setTimeout(() => {
      box.focus({ preventScroll: true });
      box.setSelectionRange(next.selectionStart, next.selectionEnd);
      box.scrollTop = scroll;
    }, 0);
  };

  const addLink = () => {
    const url = window.prompt('Link URL:', 'https://');
    if (url) insert('[', `](${url})`, 'link text');
  };

  return (
    <Box>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1, flexWrap: 'wrap', mb: 0.5 }}>
        <Typography variant="body2" component="label" htmlFor={textId} sx={{
          color: "text.secondary"
        }}>{label}</Typography>
        {/* Preview shows the text as it stands, not the last save. */}
        <ToggleButtonGroup size="small" exclusive value={previewing ? 'preview' : 'write'} aria-label="Write or preview"
          onChange={(_, next: string | null) => { if (next) setPreviewing(next === 'preview'); }}>
          <ToggleButton value="write" sx={{ px: 1.5, minHeight: 36 }}>Write</ToggleButton>
          <ToggleButton value="preview" sx={{ px: 1.5, minHeight: 36 }}>Preview</ToggleButton>
        </ToggleButtonGroup>
      </Box>
      {previewing
        ? <Box sx={{ border: 1, borderColor: error ? 'error.main' : 'divider', borderRadius: 1, p: 2, minHeight: 200, overflowWrap: 'anywhere' }}>
          <MarkdownRender content={value} emptyText="Nothing to preview yet." variant="colored" sx={renderSx} imagesAsText />
        </Box>
        : <>
          {/* ---------- Formatting toolbar ---------- */}
          <Box sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 0.5, mb: 0.5 }}>
            <Tooltip title="Heading"><span><IconButton size="small" disabled={disabled} aria-label="Heading" onClick={() => insert('## ', '', 'Heading', true)} sx={{ fontWeight: 'bold', fontSize: '0.85rem' }}>H</IconButton></span></Tooltip>
            <Tooltip title="Bold"><span><IconButton size="small" disabled={disabled} aria-label="Bold" onClick={() => insert('**', '**', 'bold text')}><FormatBoldIcon fontSize="small" /></IconButton></span></Tooltip>
            <Tooltip title="Italic"><span><IconButton size="small" disabled={disabled} aria-label="Italic" onClick={() => insert('*', '*', 'italic text')}><FormatItalicIcon fontSize="small" /></IconButton></span></Tooltip>
            <Tooltip title="Link"><span><IconButton size="small" disabled={disabled} aria-label="Link" onClick={addLink}><LinkIcon sx={{
              fontSize: "small"
            }} /></IconButton></span></Tooltip>
            <Divider orientation="vertical" flexItem sx={{ mx: 0.5 }} />
            <Tooltip title="Bullet list"><span><IconButton size="small" disabled={disabled} aria-label="Bullet list" onClick={() => insert('- ', '', 'List item', true)}><FormatListBulletedIcon fontSize="small" /></IconButton></span></Tooltip>
            <Tooltip title="Numbered list"><span><IconButton size="small" disabled={disabled} aria-label="Numbered list" onClick={() => insert('1. ', '', 'List item', true)}><FormatListNumberedIcon fontSize="small" /></IconButton></span></Tooltip>
            {/* A checklist item shows as a box; the boxes are for reading and printing, and are not saved ticked. */}
            <Tooltip title="Checklist item"><span><IconButton size="small" disabled={disabled} aria-label="Checklist item" onClick={() => insert('- [ ] ', '', 'Checklist item', true)}><ChecklistIcon fontSize="small" /></IconButton></span></Tooltip>
            <Tooltip title="Divider"><span><IconButton size="small" disabled={disabled} aria-label="Divider" onClick={() => insert('\n---\n')}><HorizontalRuleIcon fontSize="small" /></IconButton></span></Tooltip>
          </Box>
          <TextField id={textId} multiline minRows={minRows} maxRows={24} fullWidth value={value} disabled={disabled}
            error={error} helperText={helperText} inputRef={textArea} onChange={(event) => onChange(event.target.value)}
            sx={{ '& textarea': { fontFamily: 'monospace', fontSize: '0.85rem' } }} />
        </>}
    </Box>
  );
}
