import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import CallListPrint from '../components/teams/callouts/CallListPrint';
import type { Callout } from '../services/teamCallouts';
import { pdfFileStem } from './markdownDocsPdf';
import { exportPagesToPdf } from './pdfExport';

const LIST_ID = 'team-call-list';

/** Save the call list as a PDF. As radioPlanPdf.tsx: drawn in a throwaway off-screen node, captured and removed. */
export async function exportCallList(teamName: string, callout: Callout): Promise<void> {
  const host = document.createElement('div');
  Object.assign(host.style, { position: 'fixed', top: '0', left: '-9999px', width: '0', height: '0', overflow: 'hidden' });
  document.body.appendChild(host);
  const root = createRoot(host);
  try {
    flushSync(() => root.render(<CallListPrint id={LIST_ID} teamName={teamName} callout={callout} printedAt={new Date().toISOString()} />));
    await exportPagesToPdf(LIST_ID, { filename: `${pdfFileStem(teamName)}_${callout.exercise ? 'EXERCISE_' : ''}call_list_${pdfFileStem(callout.revision.title)}`, widenTallPages: true });
  } finally {
    root.unmount();
    host.remove();
  }
}
