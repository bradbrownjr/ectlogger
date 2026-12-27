import type { ReactElement } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import { BinderCover, BinderPartView, BlankFormView, LEADER_COPY } from '../components/teams/binder/BinderPages';
import RadioPlanCardView from '../components/teams/radio/RadioPlanCardView';
import { formatShortDateTime } from './dateUtils';
import { pdfFileStem } from './markdownDocsPdf';
import { bookPrintSize, captureBookPart, makeBook, type BookPart } from './pdfExport';
import { changesSince, onPaper, sectionLabel, withPdfFallbacks, type BinderPart } from './teamBinder';
import type { BinderCopyPart, BinderPaperSize, PdfFallback } from '../services/teamBinder';
import type { PdfReader } from './teamBinderUploads';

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
  previous?: BinderCopyPart[];
  paperSize: BinderPaperSize;
  readFile: PdfReader;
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
export async function exportBinder({ team, parts: candidates, previous, paperSize, leaderCopy, madeBy, preferUtc, body, readFile, onPart }: BinderPdf):
Promise<{ parts: BinderPart[]; fallbacks: PdfFallback[] }> {
  const now = new Date();
  const made = formatShortDateTime(now.toISOString(), preferUtc);
  const address = `${window.location.host}/teams/${team.id}/binder`;
  const below = [leaderCopy && LEADER_COPY, `Made ${made}`, `Current copy: ${address}`].filter(Boolean).join(' · ');
  const label = (part: BinderPart) => {
    const section = sectionLabel(part.section);
    return [team.name, section, part.title !== section && part.title].filter(Boolean).join(' · ');
  };
  // Browsing the binder and exporting one without selected uploads never load the PDF library.
  const merge = candidates.some((part) => part.content.type === 'pdf') ? await import('./teamBinderUploads') : undefined;
  const plan = await merge?.planBinderUploads(candidates, readFile, { label, below });
  const fallbacks = plan?.fallbacks ?? [];
  const parts = onPaper(withPdfFallbacks(candidates, fallbacks), paperSize);
  const changes = previous ? changesSince(previous, parts) : undefined;
  const printSize = paperSize === 'a4' ? bookPrintSize(paperSize) : { width: undefined, pageHeight: undefined };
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
      pages = await drawn((ready) => <BlankFormView form={content.form} onReady={ready} {...printSize} />, true,
        (element) => captureBookPart(element.parentElement as HTMLElement, { sheets: true, footer: false, paperSize }));
    } else if (content.type === 'plan') {
      pages = await drawn(() => <RadioPlanCardView id="binder-plan" teamName={team.name} version={content.version} printedAt={now.toISOString()} width={printSize.width} />, false,
        (element) => captureBookPart(element, { sheets: paperSize === 'letter', paperSize }));
    } else if (content.type === 'pdf') {
      pages = await drawn(() => <BinderPartView part={part} width={printSize.width} />, false,
        (element) => captureBookPart(element.parentElement as HTMLElement, { sheets: true, paperSize }));
    } else {
      const text = content.type === 'page' ? await body(content.item.id) : undefined;
      pages = await drawn(() => <BinderPartView part={part} body={text} width={printSize.width} />, false, (element) => captureBookPart(element, { paperSize }));
    }
    const appendedPages = plan?.uploads.get(part.key)?.getPageCount() ?? 0;
    pageCounts[part.key] = pages.length + appendedPages;
    book.push({ pages, appendedPages, label: content.type === 'form' ? null : label(part) });
  }
  const cover = await drawn(() => <BinderCover teamName={team.name} madeAt={made} madeBy={madeBy} leaderCopy={leaderCopy} address={address}
    parts={parts} pageCounts={pageCounts} changes={changes} width={printSize.width} />, false, (element) => captureBookPart(element, { paperSize }));
  const pdf = await makeBook([{ pages: cover, label: `${team.name} · Contents` }, ...book], { below, paperSize });
  const filename = [pdfFileStem(team.name), 'binder', leaderCopy && 'leader', changes && 'changes', now.toISOString().split('T')[0]].filter(Boolean).join('_');
  let after = cover.length;
  const inserts = order.flatMap((part, i) => {
    after += book[i].pages.length;
    const pages = plan?.uploads.get(part.key);
    return pages ? [{ after, pages }] : [];
  });
  if (merge && inserts.length) {
    const bytes = await merge.insertBinderUploads(pdf.output('arraybuffer'), inserts);
    const url = URL.createObjectURL(new Blob([bytes.slice().buffer], { type: 'application/pdf' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${filename}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } else {
    pdf.save(`${filename}.pdf`);
  }
  return { parts, fallbacks };
}
