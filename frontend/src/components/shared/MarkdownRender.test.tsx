import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import MarkdownRender from './MarkdownRender';

// A team library checklist is a Markdown page of task items. remark-gfm makes each one a disabled
// checkbox, which is what the page shows; the box is for reading, not saved state.
describe('MarkdownRender task lists', () => {
  const html = renderToStaticMarkup(<MarkdownRender content={'- [ ] Charge batteries\n- [x] Pack the log book\n- plain item'} emptyText="" />);

  it('draws a task item as a checkbox the reader cannot change', () => {
    expect(html.match(/<input type="checkbox" disabled=""/g)).toHaveLength(2);
  });
  it('marks the ticked item as checked, and the other as not', () => {
    expect(html).toMatch(/<input type="checkbox" disabled="" checked=""\/?>\s*Pack the log book/);
    expect(html).toMatch(/<input type="checkbox" disabled=""\/?>\s*Charge batteries/);
  });
  it('gives the list and its items the classes the library styles hang on', () => {
    expect(html).toContain('contains-task-list');
    expect(html).toContain('task-list-item');
  });
});
