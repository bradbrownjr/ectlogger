import { describe, expect, it } from 'vitest';

// These pages are captured into a PDF or an image. The export re-lays the page
// out first, and Recharts 3 restarts a chart's animation when its size changes,
// so an animated chart is captured half drawn or empty.
const EXPORTED = import.meta.glob<string>([
  './NetReport.tsx',
  './ScheduleStatistics.tsx',
  './Statistics.tsx',
  '../components/report/SocialSummaryImages.tsx',
  '../components/statistics/StatisticsSocialImage.tsx',
], { query: '?raw', import: 'default', eager: true });

describe('charts on exported pages', () => {
  it('covers all five', () => expect(Object.keys(EXPORTED)).toHaveLength(5));

  it.each(Object.entries(EXPORTED))('%s draws every chart without animation', (_file, source) => {
    const marks = source.split(/<(?:Pie|Area|Line|Bar)(?=\s)/).slice(1);
    expect(marks.length).toBeGreaterThan(0);
    // Each mark's own props end at its first line-ending or self-closing ">".
    for (const mark of marks) expect(mark.split(/\/>|>\s*\n/)[0]).toContain('isAnimationActive={false}');
  });
});
