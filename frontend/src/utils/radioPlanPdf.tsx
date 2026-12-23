import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import RadioPlanCardView from '../components/teams/radio/RadioPlanCardView';
import type { RadioPlanVersion } from '../services/teamRadioPlans';
import { pdfFileStem } from './markdownDocsPdf';
import { exportPagesToPdf } from './pdfExport';

const CARD_ID = 'team-radio-plan-card';

/**
 * Save a radio plan's card as a one-page PDF. As teamLibraryPdf.tsx: the card is drawn in a throwaway
 * off-screen node, captured and removed, so it does not depend on what is open.
 */
export async function exportRadioPlanCard(teamName: string, version: RadioPlanVersion): Promise<void> {
  const host = document.createElement('div');
  Object.assign(host.style, { position: 'fixed', top: '0', left: '-9999px', width: '0', height: '0', overflow: 'hidden' });
  document.body.appendChild(host);
  const root = createRoot(host);
  try {
    flushSync(() => root.render(<RadioPlanCardView id={CARD_ID} teamName={teamName} version={version} printedAt={new Date().toISOString()} />));
    const which = version.state === 'adopted' ? `version_${version.number}` : 'draft';
    await exportPagesToPdf(CARD_ID, { filename: `${pdfFileStem(teamName)}_${pdfFileStem(version.name)}_${which}`, widenTallPages: true });
  } finally {
    root.unmount();
    host.remove();
  }
}
