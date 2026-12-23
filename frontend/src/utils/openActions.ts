import type { MemberHoldings, OpenAction, OpenActionFields, OpenActionLink } from '../services/teamOpenActions';
import { libraryDate, libraryPersonLabel } from './teamLibrary';

// ========== OPEN ACTIONS AND HANDING OVER ==========
// Pure helpers for pages/teams/TeamOpenActions.tsx and components/teams/HandOverDialog.tsx.

export const LINK_KIND_LABELS: Record<OpenActionLink['kind'], string> = {
  library: 'Library', activity: 'Activity', callout: 'Deployment', kit: 'Kit', radio_plan: 'Radio plan',
};

/** Where the linked thing opens. A link or pinned reference has no page of its own. */
export function linkPath(teamId: number, link: OpenActionLink): string {
  const team = `/teams/${teamId}`;
  switch (link.kind) {
    case 'library': return link.item_kind === 'page' || link.item_kind === 'file' ? `${team}/library/${link.id}` : `${team}/library`;
    case 'activity': return `${team}?tab=activities&activity=${link.id}`;
    case 'callout': return `${team}/deployments/${link.id}`;
    case 'kit': return `${team}/equipment/${link.id}`;
    default: return `${team}/radio-plans/${link.id}`;
  }
}

/** "Pat Smith · N1PAT", "Nobody yet", or that someone has it when the names are not the viewer's to see. */
export function holderText(action: Pick<OpenAction, 'holder' | 'holder_hidden'>): string {
  if (action.holder_hidden) return 'Assigned';
  if (!action.holder) return 'Nobody yet';
  const name = libraryPersonLabel(action.holder) || 'Unnamed member';
  return action.holder.on_team ? name : `${name} (not on the team now)`;
}

/** The retest line, or '' when none is planned or recorded. */
export function retestText(action: Pick<OpenAction, 'retest_on' | 'retest_result'>): string {
  return [action.retest_on && `Retest ${libraryDate(action.retest_on)}`, action.retest_result].filter(Boolean).join(': ');
}

// ---------- The form ----------
export interface ActionDraft { what: string; holder: number | null; due_on: string; source: string; link: OpenActionLink | null; retest_on: string }

export const actionDraft = (action?: OpenAction): ActionDraft => ({
  what: action?.what ?? '', holder: action?.holder?.membership_id ?? null, due_on: action?.due_on ?? '', source: action?.source ?? '',
  link: action?.link ?? null, retest_on: action?.retest_on ?? '',
});

export const actionFields = (draft: ActionDraft): OpenActionFields => ({
  what: draft.what.trim(), holder_membership_id: draft.holder, due_on: draft.due_on || null, source: draft.source.trim() || null,
  link: draft.link && { kind: draft.link.kind, id: draft.link.id }, retest_on: draft.retest_on || null,
});

/** Only what changed. A holder or link the viewer was not shown is therefore never sent, so it is kept. */
export function actionPatch(action: OpenAction, draft: ActionDraft): Partial<OpenActionFields> {
  const before = actionFields(actionDraft(action));
  const after = actionFields(draft);
  return Object.fromEntries((Object.keys(after) as (keyof OpenActionFields)[])
    .filter((key) => JSON.stringify(before[key]) !== JSON.stringify(after[key])).map((key) => [key, after[key]]));
}

// ---------- Handing over ----------
/** "2 library items and 1 open action", or '' when there is nothing that can be handed over. */
export function movable(held: Pick<MemberHoldings, 'library' | 'actions'>): string {
  const items = new Set(held.library.map((item) => item.item_id)).size;
  return [items > 0 && `${items} library ${items === 1 ? 'item' : 'items'}`,
    held.actions.length > 0 && `${held.actions.length} open ${held.actions.length === 1 ? 'action' : 'actions'}`].filter(Boolean).join(' and ');
}

export const holdsAnything = (held: MemberHoldings): boolean =>
  [held.library, held.actions, held.activities, held.equipment, held.permissions].some((list) => list.length > 0);
