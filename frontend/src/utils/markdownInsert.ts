// ========== MARKDOWN EDITOR INSERTS ==========
// The text edit behind a Markdown editor's toolbar buttons (components/shared/MarkdownEditor.tsx):
// wrap the selection, or prefix its line. The same edit MarkdownDocPanel.tsx makes inline for the
// net's script and notes, kept here as a pure function so it can be tested.

export interface MarkdownInsert {
  text: string;
  /** Where the selection goes after the edit. */
  selectionStart: number;
  selectionEnd: number;
}

/** Wrap the selection in prefix and suffix (a placeholder stands in for an empty selection), or with
 *  `linePrefix` put the prefix at the start of the selection's first line. */
export function insertMarkdown(
  value: string, start: number, end: number,
  prefix: string, suffix = '', placeholder = '', linePrefix = false,
): MarkdownInsert {
  if (linePrefix) {
    const lineStart = value.lastIndexOf('\n', start - 1) + 1;
    const lineEnd = value.indexOf('\n', end);
    const actualEnd = lineEnd === -1 ? value.length : lineEnd;
    const line = value.substring(lineStart, actualEnd);
    const selectionStart = lineStart + prefix.length;
    return {
      text: value.substring(0, lineStart) + prefix + line + value.substring(actualEnd),
      selectionStart,
      selectionEnd: selectionStart + line.length,
    };
  }
  const selected = value.substring(start, end);
  const insert = selected || placeholder;
  const selectionStart = selected ? start + prefix.length : start + prefix.length + insert.length + suffix.length;
  return {
    text: value.substring(0, start) + prefix + insert + suffix + value.substring(end),
    selectionStart,
    selectionEnd: selected ? selectionStart + selected.length : selectionStart,
  };
}

/** Trailing spaces and tabs do nothing once line breaks render as they are typed, so a saved page
 *  drops them (the same clean-up MarkdownDocPanel does on save). */
export const tidyMarkdown = (text: string): string => text.replace(/[ \t]+$/gm, '');
