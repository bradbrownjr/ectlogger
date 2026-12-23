import { conditions, type Guide, type PrintGuide } from '../services/teamGuides';
import { libraryDate } from './teamLibrary';

export function runtimeLine({ runtime }: Pick<Guide, 'runtime'>) {
  return [
    runtime.label,
    libraryDate(runtime.measured_on),
    ...(Object.keys(conditions) as (keyof typeof conditions)[]).map(
      (key) => runtime[key] && conditions[key] + ': ' + runtime[key],
    ),
  ]
    .filter(Boolean)
    .join(' · ');
}
export function reviewed({ reviewed_on, reviewer_callsign }: Pick<Guide, 'reviewed_on' | 'reviewer_callsign'>) {
  return reviewed_on
    ? ['Reviewed for this kit ' + libraryDate(reviewed_on), reviewer_callsign].filter(Boolean).join(' · ')
    : 'Not reviewed for this kit';
}
export function revision(guide: PrintGuide) {
  // Once a change has been adopted, the print names the same version as the library.
  if (guide.adopted_version) return 'Version ' + guide.adopted_version + ' · Adopted ' + libraryDate(guide.adopted_at);
  return guide.kind === 'page'
    ? 'Version ' + guide.page_version + ' · Saved ' + libraryDate(guide.saved_at)
    : 'Uploaded ' + libraryDate(guide.uploaded_at);
}
export function problemCount(count: number) {
  return count === 1 ? '1 open problem' : count + ' open problems';
}
