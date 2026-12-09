// ========== LIBRARY PAGE STYLES ==========
// A library page may hold a checklist: Markdown task items ("- [ ] item"). remark-gfm (already in
// MarkdownRender) turns them into a disabled checkbox inside a list item, and the browser would
// still draw the list's bullet beside it. These rules drop the bullet and set the box in the
// bullet's place. The boxes are for reading and printing; ticking one saves nothing.

// On screen, and inside the editor's preview.
export const taskListSx = {
  '& ul.contains-task-list': { listStyle: 'none', pl: 0 },
  '& ul.contains-task-list ul.contains-task-list': { pl: 3 },
  '& li.task-list-item': { listStyle: 'none' },
  '& li.task-list-item input[type="checkbox"]': { mr: 1, verticalAlign: 'middle' },
};

// In the PDF, where NetDocPrintView draws its own bullets (its printListSx): a task item gets none.
export const printTaskListSx = {
  ...taskListSx,
  '& ul.contains-task-list > li::before': { content: 'none' },
  '& li.task-list-item input[type="checkbox"]': { mr: 1, verticalAlign: 'middle', width: '0.9em', height: '0.9em' },
};
