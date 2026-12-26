// ========== NTS RADIOGRAM TEXT RULES ==========
// The live preview's copy of backend/app/traffic/nts_text.py, which names the
// sources (RRI's guidelines of 27 Feb 2026, ARRL's MPG chapter 1, ARL v3.0).
// The server's result is the one that is stored. Both run
// backend/tests/fixtures/nts_text_vectors.json, so a change goes in both.

// Punctuation that is a group of its own. X is the period only.
const SPELLED_PUNCTUATION: Array<[string, string]> = [
  ['.', 'X'], ['?', 'QUERY'], ['!', 'EXCLAMATION'], [',', 'COMMA'],
  [':', 'COLON'], [';', 'SEMICOLON'], ['-', 'DASH'], ['&', 'AND'], ['@', 'AT'],
  ['%', 'PERCENT'], ['+', 'PLUS'], ['=', 'EQUALS'], ['$', 'DOLLARSIGN'],
];

// Inside an email address.
const SPELLED_EMAIL: Array<[string, string]> = [
  ['@', 'ATSIGN'], ['.', 'DOT'], ['-', 'DASH'], ['_', 'UNDERSCORE'], ['+', 'PLUS'],
];

const EMAIL = /[A-Z0-9_.+-]+@[A-Z0-9_-]+(?:\.[A-Z0-9_-]+)+/g;
// 207-555-1212, (207) 555-1212, 207.555.1212, +1 207 555 1212
const PHONE = /(?:\+1[-. ]?)?(?<![0-9])\(?([0-9]{3})\)?[-. ] ?([0-9]{3})[-. ]([0-9]{4})(?![0-9])/g;
const LOCAL_PHONE = /(?<![0-9-])([0-9]{3})-([0-9]{4})(?![0-9-])/g;

const ONES = ['', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE',
  'TEN', 'ELEVEN', 'TWELVE', 'THIRTEEN', 'FOURTEEN', 'FIFTEEN', 'SIXTEEN',
  'SEVENTEEN', 'EIGHTEEN', 'NINETEEN'];
const TENS = ['', '', 'TWENTY', 'THIRTY', 'FORTY', 'FIFTY', 'SIXTY', 'SEVENTY', 'EIGHTY', 'NINETY'];

// Capitals with accents off and a phone keyboard's curly quotes and long
// dashes made plain, so no letter is dropped as punctuation.
const plainUpper = (text: string): string => (text || '')
  .replace(/([0-9])(?=[\u00bc-\u00be\u2150-\u215e])/g, '$1 ') // 5½ is 5 1/2, not 51/2
  .normalize('NFKD')
  .replace(/\p{M}/gu, '')
  .replace(/[\u2018\u2019]/g, "'")
  .replace(/[\u201c\u201d]/g, '"')
  .replace(/[\u2010-\u2014\u2212]/g, '-')
  .replace(/\u2044/g, '/')
  .toUpperCase();

const numberWords = (n: number): string => (n < 20 ? ONES[n] : `${TENS[Math.floor(n / 10)]} ${ONES[n % 10]}`.trim());

const spell = (text: string, words: Array<[string, string]>): string =>
  words.reduce((t, [mark, word]) => t.split(mark).join(` ${word} `), text);

const groupsOf = (text: string): string[] => text.split(/\s+/).filter(Boolean);

/** The text as radiogram groups. Text already in this form comes back unchanged. */
export function normalizeNtsText(text: string): string {
  let t = plainUpper(text)
    .replace(EMAIL, (address) => ` ${groupsOf(spell(address, SPELLED_EMAIL)).join(' ')} `)
    .replace(PHONE, ' $1 $2 $3 ')
    .replace(LOCAL_PHONE, '$1 $2')
    .replace(/(^|\s)\.(?=[0-9])/g, (_match, before) => `${before}0R`) // .5 -> 0R5, not X 5
    .replace(/([0-9])\.(?=[0-9])/g, '$1R')
    .replace(/(^|[\s(])"/g, '$1 QUOTE ')
    .replace(/"/g, ' UNQUOTE ')
    .replace(/\(/g, ' PAREN ')
    .replace(/\)/g, ' UNPAREN ')
    .replace(/'/g, '')
    .replace(/#\s*(?=[0-9])/g, ' NR ');
  t = spell(t, SPELLED_PUNCTUATION).replace(/[^A-Z0-9/\s]/g, ' ');

  const groups: string[] = [];
  groupsOf(t).forEach((word, i, words) => {
    if (words[i - 1] === 'ARL' && /^[0-9]{1,2}$/.test(word) && Number(word)) {
      groups.push(...numberWords(Number(word)).split(' '));
    } else if (!(word === 'X' && groups[groups.length - 1] === 'X')) {
      groups.push(word);
    }
  });
  while (groups[groups.length - 1] === 'X') groups.pop();
  return groups.join(' ');
}

/** The number of groups in normalized text, whatever their length. */
export const countNtsCheck = (normalized: string): number => groupsOf(normalized).length;

/** The check as the preamble gives it: "9", or "ARL 9" with an ARL numbered text. */
export const formatNtsCheck = (count: number, normalized: string): string =>
  (groupsOf(normalized).includes('ARL') ? `ARL ${count}` : String(count));

/** Normalize, then count: the check counts what is sent, X and QUERY included. */
export function normalizeAndCount(text: string): [string, number] {
  const normalized = normalizeNtsText(text);
  return [normalized, countNtsCheck(normalized)];
}

/** Five groups to a line, as the plaintext radiogram has them. */
export function formatText5Words(text: string): string {
  const words = groupsOf(text);
  const lines: string[] = [];
  for (let i = 0; i < words.length; i += 5) lines.push(words.slice(i, i + 5).join(' '));
  return lines.join('\n');
}
