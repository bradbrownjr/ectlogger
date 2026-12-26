import React from 'react';
import { Box, Typography, SxProps, Theme } from '@mui/material';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';
import remarkFlexibleMarkers from 'remark-flexible-markers';

// ========== SHARED MARKDOWN RENDER ==========
// Rendered markdown output shared by the net script / notes / announcements
// editors and their floating dialogs, so all consumers stay visually and
// behaviorally identical instead of drifting across copies.

// CommonMark requires no whitespace adjacent to bold/italic delimiters.
// Normalize trailing/leading spaces inside ** and * spans so hand-written
// or pasted content (e.g. "**text **") renders correctly.
export function normalizeMarkdownDelimiters(text: string): string {
  return text
    .replace(/\*\*\s+(.*?)\s+\*\*/g, '**$1**')
    .replace(/\*\*\s+(.*?)\*\*/g, '**$1**')
    .replace(/\*\*(.*?)\s+\*\*/g, '**$1**')
    .replace(/\*(?!\*)\s+(.*?)\s+\*(?!\*)/g, '*$1*')
    .replace(/\*(?!\*)\s+(.*?)\*(?!\*)/g, '*$1*')
    .replace(/\*(?!\*)(.*?)\s+\*(?!\*)/g, '*$1*');
}

// A table has ruled cells the width of the page, so its blanks can be written in on paper. Words stay whole
// inside it, whatever the page around it does; one too wide for a phone scrolls sideways in its own box.
const tableStyles = {
  '& table': { width: '100%', my: 1, borderCollapse: 'collapse', overflowWrap: 'normal', wordBreak: 'normal' },
  '& th, & td': { px: 1, py: 0.5, border: 1, borderColor: 'divider', textAlign: 'left', verticalAlign: 'top' },
};

// "bordered": h1 gets a divider underline, no heading color (NetScript dialog)
// "colored": headings use primary.main, no underline (Announcements / ScheduleAnnouncements dialogs)
const borderedHeadingStyles: SxProps<Theme> = {
  '& h1, & h2, & h3': { mt: 2, mb: 1, '&:first-of-type': { mt: 0 } },
  '& h1': { fontSize: '1.5rem', borderBottom: 1, borderColor: 'divider', pb: 1 },
  '& h2': { fontSize: '1.25rem' },
  '& h3': { fontSize: '1.1rem' },
  '& p': { my: 1 },
  '& ul, & ol': { pl: 3, my: 1 },
  '& li': { my: 0.5 },
  '& hr': { my: 2, border: 'none', borderTop: 1, borderColor: 'divider' },
  '& strong': { fontWeight: 'bold' },
  '& em': { fontStyle: 'italic' },
  '& a': { color: 'primary.main' },
  '& mark': { backgroundColor: '#fff59d', color: 'rgba(0, 0, 0, 0.87)', borderRadius: '2px', px: '2px' },
  ...tableStyles,
};

const coloredHeadingStyles: SxProps<Theme> = {
  '& h1, & h2, & h3': { mt: 2, mb: 1, color: 'primary.main' },
  '& h1:first-of-type, & h2:first-of-type, & h3:first-of-type': { mt: 0 },
  '& ul, & ol': { pl: 3, my: 1 },
  '& li': { my: 0.5 },
  '& hr': { border: 'none', borderTop: '1px solid', borderColor: 'divider', my: 2 },
  '& p': { my: 1 },
  '& strong': { fontWeight: 'bold' },
  '& em': { fontStyle: 'italic' },
  '& a': { color: 'primary.main' },
  '& mark': { backgroundColor: '#fff59d', color: 'rgba(0, 0, 0, 0.87)', borderRadius: '2px', px: '2px' },
  ...tableStyles,
};

interface MarkdownRenderProps {
  content: string;
  emptyText: string;
  variant?: 'bordered' | 'colored';
  sx?: SxProps<Theme>;
  /** Show an image's alt text in its place, so opening the page loads nothing from another site
   * (team library pages, as the printed kit guide does). */
  imagesAsText?: boolean;
}

const MarkdownRender: React.FC<MarkdownRenderProps> = ({ content, emptyText, variant = 'colored', sx, imagesAsText = false }) => (
  <Box sx={{ ...(variant === 'bordered' ? borderedHeadingStyles : coloredHeadingStyles), ...sx }}>
    {content ? (
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkBreaks, remarkFlexibleMarkers]}
        components={{
          a: ({ node: _node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
          table: ({ node: _node, ...props }) => <Box sx={{ overflowX: 'auto' }}><table {...props} /></Box>,
          // A task list's boxes have no label of their own for a screen reader.
          input: ({ node: _node, ...props }) => <input {...props} aria-label={props.checked ? 'Done' : 'Not done'} />,
          ...(imagesAsText ? { img: ({ alt }: { alt?: string }) => <>{alt}</> } : {}),
        }}
      >
        {normalizeMarkdownDelimiters(content)}
      </ReactMarkdown>
    ) : (
      <Typography
        sx={{
          color: "text.secondary",
          fontStyle: 'italic'
        }}>{emptyText}</Typography>
    )}
  </Box>
);

export default MarkdownRender;
