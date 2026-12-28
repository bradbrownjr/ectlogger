import type { AfterActionPage, AfterActionReport, AfterActionSummary, AfterActionText, ReportFile } from '../services/teamIncidents';

// ========== THE AFTER-ACTION REPORT ==========
// The Maine Section ARES/RACES/AUXCOM After Action Report (221225), used for an incident and for an activity
// (backend app/teams/incident_after_actions.py, activity_records.py).

export type ReportTextKey = 'went_well' | 'to_improve' | 'not_met_reason' | 'other';
export type ReportHeaderKey = 'written_on' | 'completed_by' | 'position';
export const REPORT_QUESTIONS: readonly (readonly [ReportTextKey, string])[] = [
  ['went_well', 'What we did right'], ['to_improve', 'What we can do better'],
  ['not_met_reason', "Why objectives weren't met"], ['other', 'Other'],
];
export const OBJECTIVES = { met: 'Met', not_met: 'Not met', none_set: 'No objectives set' } as const;
export const ATTACHED_ONLY = 'See the attached form.';

/** Franklin; Franklin and Knox; Franklin, Knox and Waldo. */
export const listed = (names: readonly string[]) =>
  names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;

export const hasText = (report: AfterActionText) =>
  Boolean(report.objectives) || REPORT_QUESTIONS.some(([key]) => report[key]?.trim());

const DAY = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
/** 28 Dec 2026, from the date itself. */
export const reportDate = (day: string | null | undefined) => day ? DAY.format(new Date(`${day}T00:00:00Z`)) : '';

/** The incident page's line about the team's own report. */
export function ownLine(state: AfterActionSummary['own'], section: string, isSections: boolean) {
  if (state === 'none') return 'No report yet.';
  if (state === 'sent') return `Sent to ${section}.`;
  return state === 'draft' && isSections ? `Written, not sent to ${section}.` : 'Written.';
}
export function receivedLine({ received, waiting }: Pick<AfterActionSummary, 'received' | 'waiting'>) {
  if (received === null) return '';
  const got = `${received === 1 ? '1 report' : `${received} reports`} received.`;
  return waiting ? `${got} No report yet from ${waiting === 1 ? '1 county' : `${waiting} counties`}.` : got;
}

export interface QuestionAnswers { key: string; label: string; answers: { report: AfterActionReport; text: string }[] }
/** Each question once, with what every team wrote. A team that left it empty isn't under it. */
export function byQuestion(reports: readonly AfterActionReport[]): { attached: AfterActionReport[]; questions: QuestionAnswers[] } {
  const questions = [
    { key: 'objectives', label: 'Objectives', answers: reports.filter((report) => report.objectives).map((report) => ({ report, text: OBJECTIVES[report.objectives!] })) },
    ...REPORT_QUESTIONS.map(([key, label]) => ({
      key, label, answers: reports.filter((report) => report[key]?.trim()).map((report) => ({ report, text: report[key]! })),
    })),
  ];
  return { attached: reports.filter((report) => !hasText(report) && report.files.length > 0), questions: questions.filter((item) => item.answers.length) };
}

/** Every report on the page, the team's own first. */
export const allReports = (page: AfterActionPage) => [...(page.own ? [page.own] : []), ...page.received];

// ========== FILES ==========
const IMAGE = /^image\/(png|jpeg)$/;
export const isPicture = (file: Pick<ReportFile, 'content_type' | 'file_name'>) =>
  file.content_type ? IMAGE.test(file.content_type) : /\.(png|jpe?g)$/i.test(file.file_name);

// ========== PRINTING: THE FOUR BOXES ==========
// The paper form's own headings.
export const PRINT_BOXES: readonly (readonly [ReportTextKey, string])[] = [
  ['went_well', '1. Things we did right:'], ['to_improve', '2. Things we can do better:'],
  ['not_met_reason', '3. Reason Objectives not met:'], ['other', '4. Other:'],
];

/** What each box prints. followUp: an activity's third question. */
export function printedBoxes(report: AfterActionText, files: readonly string[] = [], followUp?: string | null): string[] {
  const parts = (...texts: (string | null | undefined | false)[]) => texts.map((text) => text && text.trim()).filter(Boolean).join('\n\n');
  return [
    parts(report.went_well), parts(report.to_improve),
    parts(report.objectives === 'none_set' && 'No objectives set.', report.not_met_reason),
    parts(report.other, followUp && `What happens next:\n${followUp.trim()}`, files.length > 0 && `Attached: ${files.join(', ')}`),
  ];
}

/** The most of text that fits in room, cut between lines or words. The rest is returned for the next page. */
export function splitText(text: string, room: number, height: (text: string) => number): [string, string] {
  if (height(text) <= room) return [text, ''];
  // Where a cut may go: after each word's space or line break.
  const cuts = [...text.matchAll(/\s+/g)].map((match) => match.index! + match[0].length).filter((at) => at < text.length);
  const most = (ends: number[]) => {
    let [low, high] = [0, ends.length];
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (height(text.slice(0, ends[middle - 1]).trimEnd()) <= room) low = middle;
      else high = middle - 1;
    }
    return low ? ends[low - 1] : 0;
  };
  // A word longer than the page is cut inside.
  const at = most(cuts) || most(Array.from({ length: text.length - 1 }, (_, index) => index + 1));
  return [text.slice(0, at).trimEnd(), text.slice(at)];
}

export interface BoxPart { box: number; text: string; continued: boolean; height: number }
export interface PageRoom { first: number; later: number; heading: number; line: number }

/** Boxes laid down the pages. One that doesn't fit goes on where it is and continues overleaf, and
 *  each page is filled: the room left over is shared so the shortest boxes grow first. */
export function layBoxes(texts: readonly string[], room: PageRoom, height: (text: string) => number): BoxPart[][] {
  const pages: BoxPart[][] = [[]];
  let left = room.first;
  // A heading with fewer lines than this under it moves to the next page.
  const least = room.heading + 3 * room.line;
  const next = () => { pages.push([]); left = room.later; };
  texts.forEach((whole, box) => {
    let [text, continued] = [whole, false];
    for (;;) {
      const all = room.heading + (text ? height(text) : room.line);
      if (all <= left) {
        pages[pages.length - 1].push({ box, text, continued, height: all });
        left -= all;
        return;
      }
      if (left < least) { next(); continue; }
      const [head, tail] = splitText(text, left - room.heading, height);
      if (!head) { next(); continue; }
      pages[pages.length - 1].push({ box, text: head, continued, height: left });
      [text, continued] = [tail, true];
      next();
    }
  });
  return pages.map((parts, page) => fill(parts, page ? room.later : room.first));
}

function fill(parts: BoxPart[], room: number): BoxPart[] {
  let spare = room;
  let open = parts.map((_, index) => index);
  // Whoever needs more than an even share keeps what it needs; the others split the rest.
  for (;;) {
    const share = spare / open.length;
    const over = open.filter((index) => parts[index].height > share);
    if (!over.length) return parts.map((part, index) => open.includes(index) ? { ...part, height: share } : part);
    over.forEach((index) => { spare -= parts[index].height; });
    open = open.filter((index) => !over.includes(index));
    if (!open.length) return parts;
  }
}
