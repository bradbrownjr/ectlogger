import { describe, expect, it } from 'vitest';
import type { AfterActionReport } from '../services/teamIncidents';
import { byQuestion, hasText, isPicture, layBoxes, listed, ownLine, printedBoxes, receivedLine, reportDate, splitText } from './afterAction';

const report = (values: Partial<AfterActionReport> = {}) => ({
  id: 1, group_name: 'Pine', written_on: null, completed_by: null, position: null, objectives: null, went_well: null, to_improve: null,
  not_met_reason: null, other: null, files: [], ...values,
}) as unknown as AfterActionReport;
const file = { id: 1, file_name: 'form.jpg', content_type: 'image/jpeg', size: 1, added_by: null, added_at: '' };
// Ten characters to a line, 20 high.
const height = (text: string) => text.split('\n').reduce((sum, line) => sum + Math.max(1, Math.ceil(line.length / 10)), 0) * 20;
const room = { first: 400, later: 480, heading: 20, line: 20 };
const total = (parts: { height: number }[]) => parts.reduce((sum, part) => sum + part.height, 0);

describe('what the incident page says', () => {
  it('has a line for each state', () => {
    expect(ownLine('none', 'Maine', true)).toBe('No report yet.');
    expect(ownLine('draft', 'Maine', true)).toBe('Written, not sent to Maine.');
    expect(ownLine('draft', 'County', false)).toBe('Written.');
    expect(ownLine('sent', 'Maine', true)).toBe('Sent to Maine.');
    expect(ownLine('written', 'Maine', true)).toBe('Written.');
    expect(receivedLine({ received: null, waiting: null })).toBe('');
    expect(receivedLine({ received: 0, waiting: 0 })).toBe('0 reports received.');
    expect(receivedLine({ received: 3, waiting: 2 })).toBe('3 reports received. No report yet from 2 counties.');
    expect(receivedLine({ received: 1, waiting: 1 })).toBe('1 report received. No report yet from 1 county.');
  });
  it('lists names and dates', () => {
    expect([listed([]), listed(['A']), listed(['A', 'B']), listed(['A', 'B', 'C'])]).toEqual(['', 'A', 'A and B', 'A, B and C']);
    expect(reportDate('2026-12-28')).toBe('28 Dec 2026');
    expect(reportDate(null)).toBe('');
  });
});

describe('by question', () => {
  it('leaves out who left it empty, and names forms that are only attached', () => {
    const [a, b, c] = [report({ went_well: 'Radios', objectives: 'met' }), report({ id: 2, went_well: ' ', to_improve: 'Fuel' }), report({ id: 3, files: [file] })];
    const { attached, questions } = byQuestion([a, b, c]);
    expect(attached).toEqual([c]);
    expect(questions.map((item) => [item.key, item.answers.map((answer) => answer.report.id)])).toEqual([['objectives', [1]], ['went_well', [1]], ['to_improve', [2]]]);
    expect(hasText(report())).toBe(false);
    expect([isPicture(file), isPicture({ content_type: 'application/pdf', file_name: 'a.jpg' })]).toEqual([true, false]);
  });
});

describe('the printed boxes', () => {
  it('says what the paper has no place for', () => {
    expect(printedBoxes(report())).toEqual(['', '', '', '']);
    expect(printedBoxes(report({ objectives: 'none_set', not_met_reason: 'n/a', other: 'Thanks' }), ['log.pdf'], 'Order cable')).toEqual(
      ['', '', 'No objectives set.\n\nn/a', 'Thanks\n\nWhat happens next:\nOrder cable\n\nAttached: log.pdf']);
  });
  it('shares a page evenly when all is short', () => {
    const [page, ...rest] = layBoxes(['one', 'two', '', 'four'], room, height);
    expect(rest).toEqual([]);
    expect(page.map((part) => part.height)).toEqual([100, 100, 100, 100]);
  });
  it('gives a long box what it needs and the others the rest', () => {
    const [page] = layBoxes(['x\n'.repeat(9).trim(), 'two', '', 'four'], room, height);
    expect(page[0].height).toBe(200);
    expect(page.slice(1).every((part) => Math.abs(part.height - 200 / 3) < 0.01)).toBe(true);
  });
  it('fills a page exactly without a second', () => {
    const exact = Array.from({ length: 4 }, (_, index) => 'x\n'.repeat(index ? 4 : 4).trim());
    const pages = layBoxes(exact, room, height);
    expect(pages).toHaveLength(1);
    expect(total(pages[0])).toBe(400);
  });
  it('loses and repeats nothing over many pages', () => {
    const words = (from: number, count: number) => Array.from({ length: count }, (_, index) => `w${from + index}${index % 17 === 16 ? '\n' : ''}`).join(' ');
    const texts = [words(0, 400), words(1000, 3), words(2000, 250), 'y'.repeat(900)];
    const pages = layBoxes(texts, room, height);
    expect(pages.length).toBeGreaterThan(3);
    texts.forEach((text, box) => {
      const parts = pages.flat().filter((part) => part.box === box);
      expect(parts.map((part) => part.text).join('').replace(/\s/g, '')).toBe(text.replace(/\s/g, ''));
      expect(parts.map((part) => part.continued)).toEqual(parts.map((_, index) => index > 0));
    });
    pages.forEach((page, index) => {
      expect(page.length).toBeGreaterThan(0);
      expect(total(page)).toBeCloseTo(index ? room.later : room.first);
      page.forEach((part) => expect(20 + (part.text ? height(part.text) : 0)).toBeLessThanOrEqual(part.height + 0.01));
    });
  });
  it('cuts between words', () => {
    expect(splitText('alpha beta gamma', 20, height)).toEqual(['alpha beta', 'gamma']);
    expect(splitText('short', 20, height)).toEqual(['short', '']);
  });
});
