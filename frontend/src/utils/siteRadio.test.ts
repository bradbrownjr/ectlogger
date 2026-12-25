import { describe, expect, it } from 'vitest';
import type { SiteRadioLine } from '../services/api';
import { addPicked, emptyRadioDraft, linesToSend, radioDraftFrom, sharesText, siteLineTested, siteLineText, siteRadioProblem } from './siteRadio';

const line = (extra: Partial<SiteRadioLine> = {}): SiteRadioLine =>
  ({ band: '2m', mode: 'FM voice', function: null, path: null, tested_on: null, result: null, ...extra });
const tested = line({ tested_on: '2026-11-04', result: 'worked' });

describe('adding what works from a site', () => {
  it('makes one line for each band, in band order', () => {
    const next = addPicked({ lines: [line()], adding: { mode: 'SSB', bands: ['40m', '20m'], function: null, path: null } });
    expect(next.lines.map(siteLineText)).toEqual(['40m · SSB', '20m · SSB', '2m · FM voice']);
    expect(next.adding).toEqual(emptyRadioDraft().adding);
  });
  it('keeps the test on a line that is already listed', () => {
    expect(addPicked({ lines: [tested], adding: { mode: 'FM voice', bands: ['2m'], function: null, path: null } }).lines).toEqual([tested]);
  });
  it('drops a path when it is no longer Winlink', () => {
    const [added] = addPicked({ lines: [], adding: { mode: 'SSB', bands: ['40m'], function: null, path: 'telnet' } }).lines;
    expect(added.path).toBeNull();
  });
  it('saves what was picked without pressing Add, and ignores half a pick', () => {
    expect(linesToSend({ lines: [], adding: { mode: 'CW', bands: ['80m'], function: null, path: null } })).toHaveLength(1);
    expect(linesToSend({ lines: [tested], adding: { mode: 'CW', bands: [], function: null, path: null } })).toEqual([tested]);
  });
});

describe('what a line says', () => {
  it('needs both parts of a test', () => {
    expect(siteRadioProblem(radioDraftFrom([line({ result: 'worked' })]))).toContain('both a date and a result');
    expect(siteRadioProblem(radioDraftFrom([line({ tested_on: '2026-11-04' })]))).toContain('both a date and a result');
    expect(siteRadioProblem(radioDraftFrom([tested, line({ mode: 'SSB' })]))).toBe('');
  });
  it('writes the test and its day, whatever the time zone', () => {
    expect(siteLineTested(tested)).toBe('Worked Nov 4, 2026');
    expect(siteLineTested(line())).toBe('Not tested');
  });
  it('never reads "not stated" as no', () => {
    expect([sharesText(null), sharesText(false), sharesText(true)]).toEqual(['not stated', 'no', 'yes']);
  });
});
