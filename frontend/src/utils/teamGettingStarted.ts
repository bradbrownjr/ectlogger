import type { TeamGettingStartedStep } from '../services/api';

// ========== GETTING STARTED ==========
// The server says which steps are done (backend app/teams/getting_started.py); the words and
// the places to do each step are here.
export interface StartLink { label: string; to: string }
export interface StartStepInfo { title: string; hint: string; links: StartLink[] }

export function stepInfo(key: TeamGettingStartedStep['key'], teamId: number): StartStepInfo {
  const base = `/teams/${teamId}`;
  switch (key) {
    case 'add_members':
      return { title: 'Add your members', hint: 'Import a roster file, or add people one at a time.', links: [
        { label: 'Import a roster', to: `${base}/roster/import` }, { label: 'Add a member', to: `${base}/roster` }] };
    case 'invite_members':
      return { title: 'Invite members to sign in', hint: 'Open a member on the roster and send an invite, so they can see their own record.', links: [
        { label: 'Open the roster', to: `${base}/roster` }] };
    case 'name_manager':
      return { title: 'Name a roster manager or second administrator', hint: 'Someone besides you who can keep the roster current.', links: [
        { label: 'Permissions', to: `${base}/manage?tab=permissions` }] };
    case 'link_section':
      return { title: 'Link your section', hint: 'Ask your section team to accept your team, so its leaders can see your team\'s summary.', links: [
        { label: 'Section', to: `${base}/manage?tab=section` }] };
    case 'add_agency':
      return { title: 'Add the agency you serve', hint: 'Your county EMA or another agency the team works for, and the people there members may need to call.', links: [
        { label: 'Agencies', to: `${base}/agencies` }] };
    case 'choose_training':
      return { title: 'Choose your training courses', hint: 'Start from the ARES Task Book, CERT or a NIMS baseline, or start blank, then untick what your team does not ask for.', links: [
        { label: 'Training', to: `${base}/manage?tab=training` }] };
    default:
      return { title: 'Add your team\'s manuals and checklists', hint: 'Put the documents your members use in one place.', links: [
        { label: 'Open the library', to: `${base}/library` }] };
  }
}

/** Shown first while Setup is unfinished (TeamDetail.setup_unfinished). */
export const SETUP_STEP = (teamId: number): StartStepInfo => ({
  title: 'Answer the setup questions', hint: 'Your time zone, who may start an activity and a backup leader. Skip any of them.',
  links: [{ label: 'Open Setup', to: `/teams/${teamId}/setup` }],
});

export function stepsRemaining(steps: TeamGettingStartedStep[]): number {
  return steps.filter((step) => !step.done).length;
}

export const stepsToDo = (steps: TeamGettingStartedStep[]) => steps.filter((step) => !step.done);

/** The panel shows while a step is left and this administrator has not hidden it. */
export function showGettingStarted(steps: TeamGettingStartedStep[], hidden: boolean): boolean {
  return steps.length > 0 && stepsRemaining(steps) > 0 && !hidden;
}

// Hiding is remembered in this browser, per team and per account. The app has no per-account
// preference store for a one-off panel like this one, so localStorage holds it; a new browser
// shows the panel again, which is harmless.
export function hideKey(teamId: number, userId: number | undefined): string {
  return `teams.gettingStarted.hidden.${teamId}.${userId ?? 'anon'}`;
}

type Store = Pick<Storage, 'getItem' | 'setItem'>;
const browserStore = (): Store => window.localStorage;

export function isHidden(teamId: number, userId: number | undefined, store: () => Store = browserStore): boolean {
  try { return store().getItem(hideKey(teamId, userId)) === '1'; } catch { return false; }
}

export function hide(teamId: number, userId: number | undefined, store: () => Store = browserStore): void {
  try { store().setItem(hideKey(teamId, userId), '1'); } catch { /* the panel hides for this visit only */ }
}
