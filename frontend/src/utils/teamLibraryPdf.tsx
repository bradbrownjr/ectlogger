import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import LibraryPagePrintView from '../components/teams/library/LibraryPagePrintView';
import { pdfFileStem } from './markdownDocsPdf';
import { exportElementToPdf } from './pdfExport';
import { hasPrintableBody, pageAddress, printedDetails } from './teamLibrary';
import type { TeamLibraryItemDetail } from '../services/api';

const PRINT_VIEW_ID = 'team-library-print-view';

/**
 * Save one of a team's library pages as a PDF.
 *
 * Follows markdownDocsPdf.tsx::exportNetDocPdf: the print view is rendered into a throwaway
 * off-screen node, captured, and removed, so the PDF is the same wherever the button is pressed.
 * An empty page saves nothing.
 */
export async function exportLibraryPagePdf(opts: {
  team: { id: number; name: string };
  item: Pick<TeamLibraryItemDetail, 'id' | 'title' | 'body' | 'edition' | 'effective_on' | 'review_on'>;
  preferUtc: boolean;
}): Promise<void> {
  const { team, item, preferUtc } = opts;
  if (!hasPrintableBody(item.body)) return;

  const host = document.createElement('div');
  Object.assign(host.style, { position: 'fixed', top: '0', left: '-9999px', width: '0', height: '0', overflow: 'hidden' });
  document.body.appendChild(host);
  const root = createRoot(host);
  try {
    flushSync(() => {
      root.render(
        <LibraryPagePrintView
          id={PRINT_VIEW_ID}
          teamName={team.name}
          title={item.title}
          details={printedDetails(item)}
          body={item.body ?? ''}
          address={pageAddress(window.location.origin, team.id, item.id)}
          preferUtc={preferUtc}
        />,
      );
    });
    await exportElementToPdf(PRINT_VIEW_ID, {
      filename: `${pdfFileStem(team.name)}_${pdfFileStem(item.title)}`,
      orientation: 'portrait',
      // Every page names the team and the page, with "Page X of Y".
      pageFooter: `${team.name} · ${item.title}`,
    });
  } finally {
    root.unmount();
    host.remove();
  }
}
