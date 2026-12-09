import { describe, expect, it } from 'vitest';
import { insertMarkdown, tidyMarkdown } from './markdownInsert';

describe('insertMarkdown', () => {
  it('wraps the selection and keeps it selected', () => {
    expect(insertMarkdown('make it loud', 8, 12, '**', '**')).toEqual({ text: 'make it **loud**', selectionStart: 10, selectionEnd: 14 });
  });
  it('puts a placeholder in when nothing is selected, with the cursor after it', () => {
    expect(insertMarkdown('', 0, 0, '**', '**', 'bold text')).toEqual({ text: '**bold text**', selectionStart: 13, selectionEnd: 13 });
  });
  it('prefixes the line the selection starts on', () => {
    const result = insertMarkdown('one\ntwo\nthree', 5, 5, '- [ ] ', '', '', true);
    expect(result.text).toBe('one\n- [ ] two\nthree');
    expect(result.selectionStart).toBe(10);
    expect(result.selectionEnd).toBe(13);
  });
  it('prefixes the first line of a text with one line', () => {
    expect(insertMarkdown('only', 2, 2, '## ', '', '', true).text).toBe('## only');
  });
  it('starts a checklist item as Markdown task syntax', () => {
    expect(insertMarkdown('', 0, 0, '- [ ] ', '', 'Checklist item', true).text).toBe('- [ ] ');
  });
});

describe('tidyMarkdown', () => {
  it('drops trailing spaces and tabs on every line', () => {
    expect(tidyMarkdown('a  \nb\t\n\nc ')).toBe('a\nb\n\nc');
  });
  it('keeps leading spaces', () => {
    expect(tidyMarkdown('  - item')).toBe('  - item');
  });
});
