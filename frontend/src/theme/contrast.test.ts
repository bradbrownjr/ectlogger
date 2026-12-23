import { getContrastRatio } from '@mui/material/styles';
import { describe, expect, it } from 'vitest';
import { LIGHT_INFO, LIGHT_WARNING, THEMES, DEFAULT_THEME_KEY } from './themes';

// WCAG 2.2 SC 1.4.3, Contrast (Minimum), level AA: 4.5 to 1 for text.
describe('status colors on the default light theme', () => {
  const { paper } = THEMES[DEFAULT_THEME_KEY].light;
  it.each([['warning', LIGHT_WARNING], ['info', LIGHT_INFO]])('%s reads on white, on a tinted row, and under white text', (_, color) => {
    expect(getContrastRatio(color, paper)).toBeGreaterThanOrEqual(4.5);
    expect(getContrastRatio(color, '#f5f5f5')).toBeGreaterThanOrEqual(4.5);
    expect(getContrastRatio('#fff', color)).toBeGreaterThanOrEqual(4.5);
  });
});
