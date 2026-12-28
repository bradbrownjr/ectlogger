import { describe, expect, it } from 'vitest';
import { normalizeMarkdownDelimiters } from './markdownDelimiters';

describe('spaces inside bold and italic marks', () => {
  it.each([
    ['The **7 PM** net is on **3.940 MHz**, tonight.', 'The **7 PM** net is on **3.940 MHz**, tonight.'],
    ['One *a* and *b* here', 'One *a* and *b* here'],
    ['**text **', '**text** '],
    ['say ** this ** now', 'say  **this**  now'],
    ['**Name: **KC1ABC', '**Name:** KC1ABC'],
    ['* first *item*', '* first *item*'],
    ['* a\n* b', '* a\n* b'],
    ['* * *', '* * *'],
    ['***', '***'],
    ['2 * 3 and **bold**', '2 * 3 and **bold**'],
    ['***both***', '***both***'],
    ['**open only', '**open only'],
    ['a \\** b ** c', 'a \\** b ** c'],
  ])('%j', (typed, shown) => expect(normalizeMarkdownDelimiters(typed)).toBe(shown));
});
