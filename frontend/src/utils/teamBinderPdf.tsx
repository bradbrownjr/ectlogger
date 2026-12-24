import type { ReactElement } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import { BinderCover, BinderPartView, BlankFormView, LEADER_COPY } from '../components/teams/binder/BinderPages';
import RadioPlanCardView from '../components/teams/radio/RadioPlanCardView';
import { formatShortDateTime } from './dateUtils';
import { pdfFileStem } from './markdownDocsPdf';
import { captureBookPart, saveBook, type BookPart } from './pdfExport';
import { sectionLabel, type BinderChanges, type BinderPart } from './teamBinder';

// A form measures itself before it draws its pages; this is how long it may take.
const DRAW_LIMIT_MS = 10_000;

/** Draw one view off screen, hand it to `capture`, and take it down. As teamLibraryPdf.tsx. */
async function drawn<T>(view: (ready: () => void) => ReactElement, waits: boolean, capture: (element: HTMLElement) => Promise<T>): Promise<T> {
  const host = document.createElement('div');
  Object.assign(host.style, { position: 'fixed', top: '0', left: '-9999px', width: '0', height: '0', overflow: 'hidden' });
  document.body.appendChild(host);
  const root = createRoot(host);
  try {
    await new Promise<void>((resolve, reject) => {
      const late = setTimeout(() => reject(new Error('A page of the binder could not be drawn.')), DRAW_LIMIT_MS);
      const ready = () => { clearTimeout(late); resolve(); };
      flushSync(() => root.render(view(ready)));
      if (!waits) ready();
    });
    return await capture(host.firstElementChild as HTMLElement);
  } finally {
    root.unmount();
    host.remove();
  }
}

export interface BinderPdf {
  team: { id: number; name: string };
  /** Everything in the binder, in order. */
  parts: BinderPart[];
  /** Set to print only what changed. */
  changes?: BinderChanges;
  leaderCopy: boolean;
  madeBy: string;
  preferUtc: boolean;
  /** A library page's text, read as the copy's reader. */
  body: (itemId: number) => Promise<string>;
  onPart: (done: number, of: number) => void;
}

/**
 * Save a team's binder as one PDF. Each part is captured by itself and counts its own pages, so a part that changes
 * can be printed again and put in the place of the old one.
 */
export async function exportBinder({ team, parts, changes, leaderCopy, madeBy, preferUtc, body, onPart }: BinderPdf): Promise<void> {
  const now = new Date();
  const made = formatShortDateTime(now.toISOString(), preferUtc);
  const address = `${window.location.host}/teams/${team.id}/binder`;
  const printed = changes ? [...changes.replace, ...changes.add] : parts;
  const keys = new Set(printed.map(({ key }) => key));
  const order = parts.filter(({ key }) => keys.has(key));

  const book: BookPart[] = [];
  const pageCounts: Record<string, number> = {};
  for (const [index, part] of order.entries()) {
    onPart(index + 1, order.length);
    const { content } = part;
    let pages;
    if (content.type === 'form') {
      pages = await drawn((ready) => <BlankFormView form={content.form} onReady={ready} />, true,
        (element) => captureBookPart(element.parentElement as HTMLElement, { sheets: true, footer: false }));
    } else if (content.type === 'plan') {
      pages = await drawn(() => <RadioPlanCardView id="binder-plan" teamName={team.name} version={content.version} printedAt={now.toISOString()} />, false,
        (element) => captureBookPart(element, { sheets: true }));
    } else {
      const text = content.type === 'page' ? await body(content.item.id) : undefined;
      pages = await drawn(() => <BinderPartView part={part} body={text} />, false, (element) => captureBookPart(element));
    }
    pageCounts[part.key] = pages.length;
    const section = sectionLabel(part.section);
    const label = [team.name, section, part.title !== section && part.title].filter(Boolean).join(' · ');
    book.push({ pages, label: content.type === 'form' ? null : label });
  }
  const cover = await drawn(() => <BinderCover teamName={team.name} madeAt={made} madeBy={madeBy} leaderCopy={leaderCopy} address={address}
    parts={parts} pageCounts={pageCounts} changes={changes} />, false, (element) => captureBookPart(element));
  saveBook([{ pages: cover, label: `${team.name} · Contents` }, ...book], {
    filename: [pdfFileStem(team.name), 'binder', leaderCopy && 'leader', changes && 'changes', now.toISOString().split('T')[0]].filter(Boolean).join('_'),
    below: [leaderCopy && LEADER_COPY, `Made ${made}`, `Current copy: ${address}`].filter(Boolean).join(' · '),
  });
}
