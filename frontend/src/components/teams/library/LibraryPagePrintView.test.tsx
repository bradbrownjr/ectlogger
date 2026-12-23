import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import LibraryPagePrintView from './LibraryPagePrintView';

// The PDF of a library page loads nothing from another site either (security finding C11).
describe('LibraryPagePrintView', () => {
  beforeAll(() => { vi.stubGlobal('window', { location: { host: 'logger.example.org' } }); });
  afterAll(() => { vi.unstubAllGlobals(); });

  it('prints the alt text of an image and the rest of the page', () => {
    const html = renderToStaticMarkup(<LibraryPagePrintView id="page" teamName="County ARES" title="Go kit" draft={false} details={[]}
      body={'# Kit\n\n![the kit laid out](https://example.org/kit.png)'} address="logger.example.org/teams/1" preferUtc />);
    expect(html).not.toContain('example.org/kit.png');
    expect(html).toContain('the kit laid out');
    expect(html).toContain('Kit</h1>');
  });
});
