/**
 * PDF Export Utility
 * 
 * Uses html2canvas to capture DOM elements and jsPDF to generate PDFs.
 * Properly clips content at page boundaries to prevent partial repeats.
 *
 * The screen follows the app's theme; only the export is light. A capture
 * copies the element into a hidden frame, recolors the copy for paper, and
 * captures that, so the page the user is looking at never changes color
 * (a dark-mode user is never flashed with a white page). A PDF is laid out
 * in that frame at the width of a US Letter page, so a report exported from
 * a phone is the same document as one exported from a desktop rather than a
 * long, phone-shaped strip.
 */

import type { jsPDF } from 'jspdf';
import { loadPdfTools } from './loadPdfTools';
import { PRINT_PAGE_WIDTH, RUNNING_FOOTER_MM } from '../components/traffic/print/printStyles';
import { DARK_TILE_LAYER_CLASS } from './mapTiles';

export interface PdfExportOptions {
  /** Filename without extension */
  filename: string;
  /** Page orientation */
  orientation?: 'portrait' | 'landscape';
  /** Add timestamp to filename */
  addTimestamp?: boolean;
  /** Scale factor for better quality (default: 2) */
  scale?: number;
  /** Page margins in mm */
  margin?: number;
  /** Use page breaks (sections with pageBreakBefore style become separate pages) */
  usePageBreaks?: boolean;
  /**
   * DOM capture strategy: clone (default) lays a light-mode copy out at
   * page width; live captures the element exactly as it is on screen.
   */
  captureMode?: 'clone' | 'live';
  /**
   * Running footer drawn on every page: this label on the left (e.g. the
   * net name and date) and "Page X of Y" on the right, so a page separated
   * from the rest of a printed report still says what it belongs to.
   * Reserves a band at the bottom of each page so content never runs under it.
   */
  pageFooter?: string;
  revisionFooter?: string;
}

// Height reserved above the bottom margin for the running footer, in mm.
const PAGE_FOOTER_BAND_MM = RUNNING_FOOTER_MM;

// US Letter, in mm. A4 until 2026-10-04; the clubs using this print on Letter.
const LETTER_MM = { width: 215.9, height: 279.4 };

// CSS px per mm of paper. The form-accurate print views (ICS-309, ICS-213,
// radiogram) are drawn PRINT_PAGE_WIDTH px wide to fill a portrait Letter
// page inside 10 mm margins, so every PDF uses the same density and those
// views keep fitting exactly.
const PAPER_PX_PER_MM = PRINT_PAGE_WIDTH / (LETTER_MM.width - 20);

// Attributes a page can put on its own elements to steer the export copy.
//   data-export-hide          left out of the export (a screen-only control)
//   data-export-show="flex"   hidden on screen (display: none), shown in the
//                             export with this display value
//   data-export-colors='{"#9fb3ea":"#1f3d8f"}'
//                             within this element, a color the screen uses in
//                             place of a print color goes back to the print
//                             color (a report accent lightened for dark mode)
//   data-export-unbound       a box that scrolls on screen (a frozen table,
//                             utils/frozenTable.ts) prints whole: no height
//                             limit, no scrolling, no sticky cells
const EXPORT_HIDE_ATTR = 'data-export-hide';
export const EXPORT_UNBOUND_ATTR = 'data-export-unbound';
const EXPORT_SHOW_ATTR = 'data-export-show';
const EXPORT_COLORS_ATTR = 'data-export-colors';

// The most a chart is enlarged to fill a wider page (see captureElementAsCanvas)
const CHART_MAX_GROWTH = 1.6;

/**
 * Draw the running footer on every page of a finished PDF. Text is drawn by
 * jsPDF, not captured from the page, so it uses jsPDF's built-in Helvetica.
 */
const drawPageFooters = (
  pdf: jsPDF,
  label: string,
  pageWidth: number,
  pageHeight: number,
  margin: number,
  revision: string = ''
): void => {
  const total = pdf.getNumberOfPages();
  const ruleY = pageHeight - margin - PAGE_FOOTER_BAND_MM + 2;
  const textY = ruleY + 4;
  for (let page = 1; page <= total; page++) {
    pdf.setPage(page);
    pdf.setDrawColor(221, 224, 230);
    pdf.setLineWidth(0.2);
    pdf.line(margin, ruleY, pageWidth - margin, ruleY);
    pdf.setFont('helvetica', 'normal');
    pdf.setFontSize(8);
    pdf.setTextColor(123, 129, 144);
    const pageText = `${revision ? `${revision}  ` : ''}Page ${page} of ${total}`;
    const labelWidth = pageWidth - margin * 2 - pdf.getTextWidth(pageText) - 6;
    // A very long net name is cut to one line rather than colliding with the page number.
    const fitted = (pdf.splitTextToSize(label, labelWidth) as string[])[0] ?? '';
    const shown = fitted.length < label.length ? `${fitted}...` : fitted;
    pdf.text(shown, margin, textY);
    pdf.text(pageText, pageWidth - margin, textY, { align: 'right' });
  }
};

/**
 * Parse a computed CSS color ("rgb(r, g, b)" / "rgba(r, g, b, a)") into its
 * channels, or null for anything else (e.g. "transparent").
 */
const parseRgb = (color: string): { r: number; g: number; b: number; a: number } | null => {
  const parts = color.match(/[\d.]+/g);
  if (!parts || parts.length < 3) return null;
  return {
    r: parseFloat(parts[0]),
    g: parseFloat(parts[1]),
    b: parseFloat(parts[2]),
    a: parts.length >= 4 ? parseFloat(parts[3]) : 1,
  };
};

const brightnessOf = ({ r, g, b }: { r: number; g: number; b: number }): number =>
  (r * 299 + g * 587 + b * 114) / 1000;

// Chroma (max channel minus min channel) above this means the color is an
// intentional hue -- a status badge, a role color -- rather than a dark-mode
// theme surface, which is always grey (#121212, #1e1e1e, elevation overlays).
// Brightness alone cannot tell the two apart: the "Listening Only" purple
// (#9c27b0) is darker than 128, so it was whitened out of every export while
// the green "Checked In" badge survived only by scoring 135.
const COLORED_SURFACE_MIN_CHROMA = 40;

// Marks, on the throwaway clone only, an element whose background is kept as
// a deliberate color, so light text on top of it is left alone too.
const COLORED_SURFACE_ATTR = 'data-export-colored-surface';

const toHex = ({ r, g, b }: { r: number; g: number; b: number }): string =>
  '#' + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');

const hexOfCssColor = (color: string | null): string | null => {
  if (!color) return null;
  const rgb = parseRgb(color);
  return rgb && rgb.a > 0 ? toHex(rgb) : null;
};

/**
 * Put print colors back wherever a `data-export-colors` map says the screen
 * substituted its own (see the attribute notes above). Covers text, fills,
 * borders, gradients, and SVG fill/stroke, which is how charts draw.
 */
const restorePrintColors = (root: HTMLElement): void => {
  const view = root.ownerDocument.defaultView!;
  const scopes = [root, ...Array.from(root.querySelectorAll(`[${EXPORT_COLORS_ATTR}]`))]
    .filter((el) => el.hasAttribute(EXPORT_COLORS_ATTR)) as HTMLElement[];
  scopes.forEach((scope) => {
    let map: Record<string, string>;
    try {
      map = JSON.parse(scope.getAttribute(EXPORT_COLORS_ATTR) || '{}');
    } catch {
      return;
    }
    const swaps = Object.entries(map).map(([screen, print]) => ({
      screen: screen.toLowerCase(),
      print,
      screenRgb: (() => {
        const n = parseInt(screen.slice(1), 16);
        return `rgb(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255})`;
      })(),
    }));
    if (!swaps.length) return;
    const elements = [scope, ...Array.from(scope.querySelectorAll('*'))] as (HTMLElement | SVGElement)[];
    elements.forEach((el) => {
      const cs = view.getComputedStyle(el);
      swaps.forEach(({ screen, print, screenRgb }) => {
        if (hexOfCssColor(cs.color) === screen) el.style.color = print;
        if (hexOfCssColor(cs.backgroundColor) === screen) el.style.backgroundColor = print;
        (['Top', 'Right', 'Bottom', 'Left'] as const).forEach((side) => {
          if (hexOfCssColor(cs.getPropertyValue(`border-${side.toLowerCase()}-color`)) === screen) {
            el.style.setProperty(`border-${side.toLowerCase()}-color`, print);
          }
        });
        if (cs.backgroundImage.includes(screenRgb)) {
          el.style.backgroundImage = cs.backgroundImage.split(screenRgb).join(print);
        }
        if (el instanceof view.SVGElement) {
          (['fill', 'stroke', 'stop-color'] as const).forEach((prop) => {
            if (hexOfCssColor(cs.getPropertyValue(prop)) === screen) {
              el.setAttribute(prop, print);
              el.style.setProperty(prop, print);
            }
          });
        }
      });
    });
  });
};

/**
 * Recolor an export copy for paper. Only grey dark backgrounds (theme
 * surfaces) are repainted; colored backgrounds and the light text sitting on
 * them are preserved. Dark mode's translucent white rules and secondary text
 * become their light-mode greys rather than vanishing or going full black.
 */
const applyLightModeStyles = (element: HTMLElement): void => {
  const view = element.ownerDocument.defaultView!;

  // Dark-mode map tiles are darkened with a CSS filter class; paper gets the
  // plain tiles underneath.
  element.querySelectorAll(`.${DARK_TILE_LAYER_CLASS}`).forEach((el) => el.classList.remove(DARK_TILE_LAYER_CLASS));

  restorePrintColors(element);

  // html2canvas loses the text of an MUI Chip (an inline-flex box around a
  // clipped label): the percentages on the schedule report's leaderboard came
  // out as blank pills. Laid out as a plain inline-block pill, the way
  // NetReport's StatusBadge already is, the text survives.
  element.querySelectorAll('.MuiChip-root').forEach((el) => {
    const chip = el as HTMLElement;
    const height = view.getComputedStyle(chip).height;
    Object.assign(chip.style, { display: 'inline-block', lineHeight: height, verticalAlign: 'middle', whiteSpace: 'nowrap' });
  });
  element.querySelectorAll('.MuiChip-label').forEach((el) => {
    Object.assign((el as HTMLElement).style, { display: 'inline', overflow: 'visible', textOverflow: 'clip' });
  });

  // Apply white background to the root element
  element.style.backgroundColor = '#ffffff';
  element.style.color = '#000000';

  const allElements = element.querySelectorAll('*') as NodeListOf<HTMLElement>;

  // Pass 1: backgrounds and rules. Read every computed style before writing
  // any, so a repainted parent never changes what a child reports.
  const styles = Array.from(allElements, (el) => view.getComputedStyle(el));
  const textColors = styles.map((s) => s.color);
  const borderColors = styles.map((s) =>
    (['top', 'right', 'bottom', 'left'] as const).map((side) => s.getPropertyValue(`border-${side}-color`))
  );
  allElements.forEach((el, i) => {
    const bg = parseRgb(styles[i].backgroundColor);
    if (bg && bg.a > 0) {
      const chroma = Math.max(bg.r, bg.g, bg.b) - Math.min(bg.r, bg.g, bg.b);
      if (chroma >= COLORED_SURFACE_MIN_CHROMA && bg.a >= 0.5) {
        el.setAttribute(COLORED_SURFACE_ATTR, '');
      } else if (brightnessOf(bg) < 128) {
        // Dark grey theme surface - make it light
        el.style.backgroundColor = '#ffffff';
        el.style.color = '#000000';
      } else if (bg.a < 1 && bg.a >= 0.1 && brightnessOf(bg) > 200) {
        // Dark mode's translucent white fill (a divider line, a plain chip)
        // would be white on white
        el.style.backgroundColor = '#e0e0e0';
      }
    }
    (['top', 'right', 'bottom', 'left'] as const).forEach((side, s) => {
      const border = parseRgb(borderColors[i][s]);
      if (border && border.a > 0 && border.a < 1 && brightnessOf(border) > 200) {
        el.style.setProperty(`border-${side}-color`, '#e0e0e0');
      }
    });
  });

  // Pass 2: light text (dark-mode body text) becomes dark, unless it sits
  // on a preserved colored surface, e.g. white text on a status badge.
  // Dark mode's dimmed secondary text becomes light mode's grey.
  allElements.forEach((el, i) => {
    const text = parseRgb(textColors[i]);
    if (text && brightnessOf(text) > 200 && !el.closest(`[${COLORED_SURFACE_ATTR}]`)) {
      el.style.color = text.a < 0.85 ? '#555555' : '#000000';
    }
  });
};

/**
 * Make every box that scrolls sideways fit the page instead. A box with
 * overflow-x auto/scroll only shows its left part on paper, which is how the
 * net report's ICS-309 (a form drawn PRINT_PAGE_WIDTH px wide, inside a
 * padded card that is narrower) and a wide check-in log lost their right
 * columns in the PDF (GitHub #23). Inside such a box, anything wider than the
 * box is held to the box's width and table cells wrap their text rather than
 * holding a line, so text keeps its size and the table gets taller. Outer
 * boxes go first, since fitting one changes what its inner boxes measure.
 */
const fitWideContent = (root: HTMLElement): void => {
  const view = root.ownerDocument.defaultView!;
  // A frozen table's box (data-export-unbound) scrolled on screen too; by now
  // it is overflow: visible, so it is found by its attribute, and measured
  // against the box around it.
  const scrollers = [root, ...Array.from(root.querySelectorAll<HTMLElement>('*'))].filter((el) => {
    const overflowX = view.getComputedStyle(el).overflowX;
    return overflowX === 'auto' || overflowX === 'scroll' || el.hasAttribute(EXPORT_UNBOUND_ATTR);
  });
  scrollers.forEach((box) => {
    const tooWide = box.scrollWidth > box.clientWidth + 1
      || (box.parentElement !== null && box.offsetWidth > box.parentElement.clientWidth + 1);
    if (!tooWide) return;
    box.style.maxWidth = '100%';
    box.querySelectorAll<HTMLElement>('*').forEach((el) => {
      if (el.offsetWidth > box.clientWidth) el.style.maxWidth = '100%';
    });
    box.querySelectorAll<HTMLElement>('table').forEach((table) => {
      table.style.maxWidth = '100%';
    });
    // break-word, not anywhere: it leaves a column's minimum width at its
    // longest word, so a callsign stays whole and only a word wider than any
    // column could be is broken
    box.querySelectorAll<HTMLElement>('th, td').forEach((cell) => {
      Object.assign(cell.style, { whiteSpace: 'normal', overflowWrap: 'break-word', minWidth: '0' });
    });
    // A grid with more columns than a page can hold even wrapped (net 137's
    // 17-column site coverage grid needs about twice the page) prints in
    // column groups, each repeating its first column, so every column shows
    // at full size. Scaling it to fit would take its text under 8 px.
    box.querySelectorAll<HTMLTableElement>('table').forEach((table) => {
      if (table.scrollWidth > box.clientWidth + 1) splitTableColumns(table, box.clientWidth);
    });
  });
};

/**
 * Split columns 1..n (column 0 is the row label, repeated in every group)
 * into groups whose widths, with column 0's, fit `available`. A column wider
 * than the page on its own still gets a group. Returns each group's column
 * indexes, column 0 first.
 */
export const groupTableColumns = (widths: number[], available: number): number[][] => {
  const groups: number[][] = [];
  let current: number[] = [0];
  let used = widths[0] ?? 0;
  for (let col = 1; col < widths.length; col++) {
    if (current.length > 1 && used + widths[col] > available) {
      groups.push(current);
      current = [0];
      used = widths[0];
    }
    current.push(col);
    used += widths[col];
  }
  groups.push(current);
  return groups;
};

/**
 * Replace a too-wide table with one copy per column group (groupTableColumns),
 * stacked. Only a plain grid: a table with merged cells is left as it is.
 */
const splitTableColumns = (table: HTMLTableElement, available: number): void => {
  const rows = Array.from(table.rows);
  if (rows.length === 0 || table.querySelector('[colspan]:not([colspan="1"]), [rowspan]:not([rowspan="1"])')) return;
  // A table too wide for its box lays its columns out at their narrowest
  const widths = Array.from(rows[0].cells, (cell) => cell.getBoundingClientRect().width);
  const groups = groupTableColumns(widths, available - 2);
  if (groups.length < 2) return;
  groups.forEach((group, g) => {
    const part = table.cloneNode(true) as HTMLTableElement;
    Array.from(part.rows).forEach((row) => {
      for (let col = row.cells.length - 1; col >= 0; col--) {
        if (!group.includes(col)) row.deleteCell(col);
      }
    });
    if (g > 0) part.style.marginTop = '16px';
    table.parentElement!.insertBefore(part, table);
  });
  table.remove();
};

/** A vertical extent of the capture, in canvas px. */
export interface PdfRange { top: number; bottom: number }

/**
 * A table whose heading row is drawn again at the top of every page its body
 * runs on to: `top`-`headBottom` is the heading, `bottom` the table's end.
 */
export interface PdfRepeatHead { top: number; headBottom: number; bottom: number }

/** One PDF page: the slice of the capture it shows, after a repeated heading if any. */
export interface PdfPageSlice { top: number; bottom: number; head?: PdfRange }

/**
 * Plan the pages of a PDF cut from one tall capture. This is the one place
 * the report PDF decides where a page ends:
 *
 * - A cut never passes through an avoid range (a table row, an image, a line
 *   of text, a data-pdf-avoid-break block): it moves up to just above it.
 *   A range taller than a page is cut anyway, since moving above it would
 *   only leave a near-empty page.
 * - `breaks` are forced page breaks (the top and bottom of every
 *   data-pdf-page sheet, see measureLayout): a page ends there even if it
 *   has room left, so a sheet that lays out its own page (the ICS-309) gets
 *   a page to itself.
 * - When a page starts inside the body of a table in `repeatHeads`, the
 *   page first shows that table's heading row, and holds that much less.
 */
export const planPageSlices = (
  totalHeight: number,
  pageHeight: number,
  avoidRanges: PdfRange[],
  breaks: number[] = [],
  repeatHeads: PdfRepeatHead[] = []
): PdfPageSlice[] => {
  const pages: PdfPageSlice[] = [];
  let cursor = 0;
  while (cursor < totalHeight) {
    // The innermost table this page continues, if any
    const continued = repeatHeads
      .filter((r) => cursor >= r.headBottom && cursor < r.bottom)
      .sort((a, b) => b.top - a.top)[0];
    const head = continued ? { top: continued.top, bottom: continued.headBottom } : undefined;
    const room = pageHeight - (head ? head.bottom - head.top : 0);
    let cutEnd = Math.min(cursor + Math.max(room, 1), totalHeight);
    const forced = breaks.filter((b) => b > cursor && b < cutEnd);
    if (forced.length) cutEnd = Math.min(...forced);
    // Walk up from the cut to find a gap between avoid-break elements
    let adjusted = true;
    let safety = 0;
    while (adjusted && safety < avoidRanges.length + 1) {
      adjusted = false;
      safety++;
      for (const range of avoidRanges) {
        if (range.bottom - range.top >= room) continue;
        if (range.top >= cursor && range.top < cutEnd && range.bottom > cutEnd) {
          cutEnd = Math.max(cursor + 1, range.top);
          adjusted = true;
          break;
        }
      }
    }
    pages.push({ top: cursor, bottom: cutEnd, ...(head && { head }) });
    cursor = cutEnd;
  }
  return pages;
};

/**
 * Page cut positions [0, cut1, ..., totalHeight] for a capture with no
 * repeated headings (see planPageSlices).
 */
export const computeSmartBoundaries = (
  totalHeight: number,
  pageHeight: number,
  avoidRanges: PdfRange[],
  breaks: number[] = []
): number[] => [0, ...planPageSlices(totalHeight, pageHeight, avoidRanges, breaks).map((p) => p.bottom)];

/**
 * Extract an arbitrary vertical slice from a canvas (not necessarily page-sized)
 */
const getCanvasSlice = (
  sourceCanvas: HTMLCanvasElement,
  sliceTop: number,
  sliceHeight: number,
  head?: PdfRange
): HTMLCanvasElement => {
  const sliceCanvas = document.createElement('canvas');
  const ctx = sliceCanvas.getContext('2d');
  
  if (!ctx) {
    throw new Error('Could not get canvas context');
  }

  // Calculate the source Y position and height for this slice
  const sourceHeight = Math.min(sliceHeight, sourceCanvas.height - sliceTop);
  // A continued table's heading row, drawn above the slice
  const headHeight = head ? Math.round(head.bottom - head.top) : 0;

  // Set the slice canvas size
  sliceCanvas.width = sourceCanvas.width;
  sliceCanvas.height = sourceHeight + headHeight;

  // Fill with white background
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, sliceCanvas.width, sliceCanvas.height);

  if (head && headHeight > 0) {
    ctx.drawImage(sourceCanvas, 0, Math.round(head.top), sourceCanvas.width, headHeight, 0, 0, sourceCanvas.width, headHeight);
  }

  // Draw only the portion of the source canvas that belongs on this slice
  ctx.drawImage(
    sourceCanvas,
    0, sliceTop,                         // Source x, y
    sourceCanvas.width, sourceHeight,    // Source width, height
    0, headHeight,                       // Destination x, y
    sourceCanvas.width, sourceHeight     // Destination width, height
  );

  return sliceCanvas;
};

/**
 * html2canvas measures an SVG with its transform already applied, then applies
 * the transform again (HTML elements have theirs cleared first). Leaflet places
 * its line drawing with a transform, so every line landed away from its
 * markers. Placing the copy with left/top instead draws it once.
 */
const placeMapDrawings = (root: HTMLElement): void => {
  root.querySelectorAll<SVGElement>('.leaflet-overlay-pane > svg').forEach((svg) => {
    const { m41: left, m42: top } = new DOMMatrixReadOnly(svg.style.transform);
    Object.assign(svg.style, { transform: 'none', left: `${left}px`, top: `${top}px` });
  });
};

const html2canvasOptions = (scale: number) => ({
  scale,
  useCORS: true,
  allowTaint: true,
  backgroundColor: '#ffffff',
  logging: false,
  // Wait for images to load
  imageTimeout: 5000,
  // Capture even problematic cross-origin content
  foreignObjectRendering: false,
  // Remove proxies - direct capture
  removeContainer: true,
  onclone: (_doc: Document, el: HTMLElement) => placeMapDrawings(el),
});

/**
 * A hidden, same-origin frame `width` CSS px wide carrying a copy of every
 * stylesheet in the page. The width is the frame's viewport, so the page's
 * own breakpoints lay a copy out for that width (a phone exporting a report
 * gets the same layout as a desktop), not for the phone's screen.
 */
const createExportFrame = async (width: number): Promise<HTMLIFrameElement> => {
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.tabIndex = -1;
  Object.assign(frame.style, {
    position: 'fixed', left: '-100000px', top: '0', width: `${width}px`, height: '100px', border: '0',
  });
  document.body.appendChild(frame);
  const doc = frame.contentDocument!;
  doc.open();
  doc.write('<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#ffffff"></body></html>');
  doc.close();

  const loads: Promise<unknown>[] = [];
  const rules: string[] = [];
  Array.from(document.styleSheets).forEach((sheet) => {
    try {
      // MUI's styles live only in the CSSOM (no text in their <style> tags)
      rules.push(Array.from(sheet.cssRules, (r) => r.cssText).join('\n'));
    } catch {
      // A cross-origin sheet (web fonts) can't be read; link it instead
      if (!sheet.href) return;
      const link = doc.createElement('link');
      link.rel = 'stylesheet';
      link.href = sheet.href;
      loads.push(new Promise((resolve) => { link.onload = resolve; link.onerror = resolve; }));
      doc.head.appendChild(link);
    }
  });
  const style = doc.createElement('style');
  style.textContent = rules.join('\n');
  doc.head.appendChild(style);
  await Promise.race([Promise.all(loads), new Promise((resolve) => setTimeout(resolve, 3000))]);
  return frame;
};

// How long a capture waits for map tiles before taking the picture anyway, so
// a blocked or dead tile server can't hang an export.
const MAP_TILE_WAIT_MS = 10000;
// Leaflet fades each tile in over 0.2 s after it arrives; a tile captured
// mid-fade comes out washed out or missing.
const MAP_TILE_SETTLE_MS = 300;

/**
 * Wait until every map tile inside `element` has finished downloading (or
 * failed), and no new ones have been requested for MAP_TILE_SETTLE_MS.
 *
 * A map that was just reshaped or re-fitted for an export (the report's PNG
 * map, see NetReport.tsx) asks for the tiles its new view exposes, and on an
 * ordinary connection those take longer than any fixed pause: captured
 * early, every missing tile is a grey square in the picture. Waiting on the
 * tiles themselves works however slow the connection is.
 */
const waitForMapTiles = async (element: HTMLElement): Promise<void> => {
  if (!element.querySelector('.leaflet-container')) return;
  const deadline = Date.now() + MAP_TILE_WAIT_MS;
  let settledSince: number | null = null;
  while (Date.now() < deadline) {
    const tiles = Array.from(element.querySelectorAll<HTMLImageElement>('img.leaflet-tile'));
    // complete is true for a tile that failed as well as one that loaded
    if (tiles.every((tile) => tile.complete)) {
      settledSince ??= Date.now();
      if (Date.now() - settledSince >= MAP_TILE_SETTLE_MS) return;
    } else {
      settledSince = null;
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
};

/**
 * A Leaflet map can't re-lay itself out in a copy: its tiles are positioned
 * for the size it has on screen. When the copy is a different width, each
 * map is captured as it stands and replaced by that picture, at its own size
 * or narrower to fit the page. Returns the pictures in document order (null
 * where a map couldn't be captured, which then stays as it was).
 */
const captureMaps = async (element: HTMLElement, scale: number): Promise<(string | null)[]> => {
  const { html2canvas } = await loadPdfTools();
  return Promise.all(
    Array.from(element.querySelectorAll('.leaflet-container'), async (map) => {
      try {
        const canvas = await html2canvas(map as HTMLElement, {
          ...html2canvasOptions(scale),
          onclone: (_doc, el) => {
            placeMapDrawings(el);
            el.querySelectorAll(`.${DARK_TILE_LAYER_CLASS}`).forEach((t) => t.classList.remove(DARK_TILE_LAYER_CLASS));
            el.querySelectorAll('.leaflet-control-zoom').forEach((z) => ((z as HTMLElement).style.display = 'none'));
          },
        });
        return canvas.toDataURL('image/png');
      } catch {
        return null;
      }
    })
  );
};

interface PageLayout {
  /** Vertical extents (canvas px) of rows and other blocks a page cut must not split. */
  avoidRanges: PdfRange[];
  /** Forced page breaks: the top and bottom of every data-pdf-page sheet. */
  breaks: number[];
  /** Tables whose heading row repeats on each page they run on to. */
  repeatHeads: PdfRepeatHead[];
}

interface CapturedElement extends PageLayout {
  canvas: HTMLCanvasElement;
}

// What a page cut must not pass through: table rows, images, anything a
// caller opts in with data-pdf-avoid-break (e.g. a map card that would
// otherwise render as two useless half-images), and every line of text.
// Text lines are measured from the text itself (one client rect per line),
// so a paragraph or list item can break between its lines but never through
// one. Until 2026-11-15 only rows were protected, so the net script PDF cut a
// list item in half across pages.
//
// A data-pdf-page element is a sheet that lays out its own page, repeating
// its own form header (ICS309PrintView): it gets a page to itself. Every
// other table with a heading row repeats that row on each page its body runs
// on to (GitHub #23: the check-in log broke across pages with no heading),
// and its heading is kept on the same page as its first row.
const measureLayout = (root: HTMLElement, pxScale: number): PageLayout => {
  const rootTop = root.getBoundingClientRect().top;
  const toRange = (r: DOMRect) => ({ top: (r.top - rootTop) * pxScale, bottom: (r.bottom - rootTop) * pxScale });
  const ranges = Array.from(root.querySelectorAll('tr, img, [data-pdf-avoid-break]'), (el) => toRange(el.getBoundingClientRect()));
  const doc = root.ownerDocument;
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const textRange = doc.createRange();
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.textContent || !node.textContent.trim()) continue;
    textRange.selectNodeContents(node);
    for (const rect of Array.from(textRange.getClientRects())) {
      if (rect.height > 0) ranges.push(toRange(rect));
    }
  }

  const breaks = Array.from(root.querySelectorAll('[data-pdf-page]'), (el) => toRange(el.getBoundingClientRect()))
    .flatMap((r) => [r.top, r.bottom]);

  const repeatHeads: PdfRepeatHead[] = [];
  root.querySelectorAll('thead').forEach((thead) => {
    const table = thead.closest('table');
    if (!table || thead.closest('[data-pdf-page]')) return;
    const head = toRange(thead.getBoundingClientRect());
    const firstRow = table.querySelector('tbody tr');
    repeatHeads.push({ top: head.top, headBottom: head.bottom, bottom: toRange(table.getBoundingClientRect()).bottom });
    if (firstRow) ranges.push({ top: head.top, bottom: toRange(firstRow.getBoundingClientRect()).bottom });
  });

  return { avoidRanges: ranges, breaks, repeatHeads };
};

/**
 * Capture a DOM element to a canvas. Shared by exportToPdf and exportToPng so
 * there is exactly one place that knows how to deal with canvas-cloning
 * (Leaflet maps) and CORS-tainted tiles.
 *
 * clone (default): copy the element into an export frame `layoutWidth` px
 * wide (the element's own width when not given), recolor the copy for paper
 * and capture it. Nothing on screen changes. live: capture the element as it
 * is on screen.
 */
const captureElementAsCanvas = async (
  element: HTMLElement,
  scale: number,
  captureMode: 'clone' | 'live' = 'clone',
  layoutWidth?: number
): Promise<CapturedElement> => {
  const { html2canvas } = await loadPdfTools();
  await waitForMapTiles(element);
  if (captureMode === 'live') {
    const canvas = await html2canvas(element, html2canvasOptions(scale));
    return { canvas, ...measureLayout(element, scale) };
  }

  const width = Math.round(layoutWidth ?? element.offsetWidth);
  const mapImages = width !== element.offsetWidth ? await captureMaps(element, scale) : [];
  const frame = await createExportFrame(width);
  try {
    const doc = frame.contentDocument!;
    const clone = doc.importNode(element, true) as HTMLElement;
    clone.removeAttribute('id');
    clone.style.width = '100%';
    clone.style.boxSizing = 'border-box';
    clone.style.margin = '0';
    doc.body.appendChild(clone);

    // A copied <canvas> starts blank: cloning copies its attributes, never
    // its drawn pixels. Both trees list canvases in the same order, so pair
    // them by index (before any map below is swapped out).
    const originalCanvases = element.querySelectorAll('canvas');
    clone.querySelectorAll('canvas').forEach((target, i) => {
      const source = originalCanvases[i];
      const ctx = target.getContext('2d');
      if (source && ctx && source.width && source.height) ctx.drawImage(source, 0, 0);
    });

    // Maps captured above, swapped in as pictures (see captureMaps)
    const originalMaps = element.querySelectorAll('.leaflet-container');
    clone.querySelectorAll('.leaflet-container').forEach((map, i) => {
      const src = mapImages[i];
      if (!src) return;
      const img = doc.createElement('img');
      img.src = src;
      img.alt = '';
      Object.assign(img.style, {
        display: 'block', width: `${(originalMaps[i] as HTMLElement).offsetWidth}px`,
        maxWidth: '100%', height: 'auto', margin: '0 auto',
      });
      const holder = map.parentElement;
      map.replaceWith(img);
      // The map's box was sized for the map; let it fit the picture instead
      if (holder && holder !== clone) holder.style.height = 'auto';
    });

    // A chart is drawn at the pixel size it had on screen. In a wider copy,
    // grow it to the width it now has, up to CHART_MAX_GROWTH so a phone's
    // chart doesn't turn into a poster; a narrower copy shrinks it to fit.
    // Its SVG keeps its viewBox, so setting the size scales the drawing.
    if (width !== element.offsetWidth) {
      clone.querySelectorAll('.recharts-wrapper').forEach((node) => {
        const wrapper = node as HTMLElement;
        const svg = wrapper.querySelector(':scope > svg');
        const w = wrapper.offsetWidth, h = wrapper.offsetHeight;
        // Recharts 3 puts a zero-width box between a responsive chart and its
        // container: measure the container, and open the box up so the chart
        // can be centered in it.
        const holder = wrapper.closest<HTMLElement>('.recharts-responsive-container') ?? wrapper.parentElement;
        if (wrapper.parentElement && wrapper.parentElement !== holder) wrapper.parentElement.style.width = '100%';
        if (!svg || !holder || !w || !h || wrapper.querySelector('.recharts-legend-wrapper')) return;
        const factor = Math.min(holder.clientWidth / w, CHART_MAX_GROWTH);
        // Recharts caps the wrapper at its screen size with max-width/max-height
        Object.assign(wrapper.style, { width: `${w * factor}px`, height: `${h * factor}px`, maxWidth: 'none', maxHeight: 'none', margin: '0 auto' });
        // Without a viewBox a resized SVG only gets a bigger canvas, not a bigger drawing
        if (!svg.getAttribute('viewBox')) svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
        svg.setAttribute('width', String(w * factor));
        svg.setAttribute('height', String(h * factor));
        if (holder.classList.contains('recharts-responsive-container')) holder.style.height = `${h * factor}px`;
      });
    }

    // Map zoom buttons are screen controls, not content; leave them out of
    // every PDF and image. The attribution control stays (OSM requires it).
    clone.querySelectorAll('.leaflet-control-zoom').forEach((el) => {
      (el as HTMLElement).style.display = 'none';
    });
    clone.querySelectorAll(`[${EXPORT_HIDE_ATTR}]`).forEach((el) => {
      (el as HTMLElement).style.display = 'none';
    });
    clone.querySelectorAll(`[${EXPORT_UNBOUND_ATTR}]`).forEach((el) => {
      Object.assign((el as HTMLElement).style, { maxHeight: 'none', overflow: 'visible' });
      el.querySelectorAll('th, td').forEach((cell) => { (cell as HTMLElement).style.position = 'static'; });
    });
    clone.querySelectorAll(`[${EXPORT_SHOW_ATTR}]`).forEach((el) => {
      (el as HTMLElement).style.display = el.getAttribute(EXPORT_SHOW_ATTR) || 'block';
    });

    applyLightModeStyles(clone);

    // Let the copy's images and fonts finish before measuring or capturing
    await Promise.all(Array.from(clone.querySelectorAll('img'), (img) => img.decode().catch(() => undefined)));
    await doc.fonts?.ready;
    fitWideContent(clone);
    frame.style.height = `${Math.ceil(clone.getBoundingClientRect().height)}px`;

    const canvas = await html2canvas(clone, html2canvasOptions(scale));
    return { canvas, ...measureLayout(clone, canvas.width / clone.offsetWidth) };
  } finally {
    frame.remove();
  }
};

/** One finished PDF page: its picture, and where and how large it is drawn, in mm from the margin. */
export interface PdfPage { image: string; left: number; width: number; height: number }
interface PageBox { scale: number; contentWidth: number; contentHeight: number }

/** Cut an element of any length into pages (planPageSlices). */
const flowPages = async (
  element: HTMLElement,
  { scale, captureMode = 'clone', contentWidth, contentHeight }: PageBox & { captureMode?: 'clone' | 'live' }
): Promise<PdfPage[]> => {
  // Lay the copy out at the page's own width, so text prints at a
  // readable size and the PDF is the same from any screen
  const { canvas, avoidRanges, breaks, repeatHeads } = await captureElementAsCanvas(
    element, scale, captureMode, contentWidth * PAPER_PX_PER_MM
  );
  const mmPerPx = contentWidth / canvas.width;
  const pageHeightPx = contentHeight / mmPerPx;

  // Plan the pages: cuts between rows, sheets on pages of their own,
  // continued tables headed again (planPageSlices)
  const slices = planPageSlices(canvas.height, pageHeightPx, avoidRanges, breaks, repeatHeads);
  // A last slice of a few pixels is only bottom padding and a card's
  // closing border; don't spend a page on it
  const last = slices[slices.length - 1];
  if (slices.length > 1 && !last.head && last.bottom - last.top < pageHeightPx * 0.03) {
    slices.pop();
  }

  return slices.map((slice) => {
    // Extract just this page's portion of the canvas
    const pageCanvas = getCanvasSlice(canvas, slice.top, slice.bottom - slice.top, slice.head);
    // Use JPEG (0.85 quality) — dramatically smaller than PNG with minimal
    // visible quality loss for text/table content (~70-80% size reduction).
    return { image: pageCanvas.toDataURL('image/jpeg', 0.85), left: 0, width: contentWidth, height: pageCanvas.height * mmPerPx };
  });
};

/** One page per element, scaled down to fit when it is taller than the paper. */
const sheetPages = async (
  sheets: HTMLElement[],
  { scale, contentWidth, contentHeight, widenTallPages }: PageBox & { widenTallPages?: boolean }
): Promise<PdfPage[]> => {
  const pages: PdfPage[] = [];
  for (const sheet of sheets) {
    const layoutWidth = contentWidth * PAPER_PX_PER_MM;
    let { canvas } = await captureElementAsCanvas(sheet, scale, 'clone', layoutWidth);
    const tooTall = (canvas.height * contentWidth) / canvas.width / contentHeight;
    // Text reflows, so a sheet wider by the square root is about as much shorter: the paper's own shape.
    if (widenTallPages && tooTall > 1) {
      ({ canvas } = await captureElementAsCanvas(sheet, scale, 'clone', layoutWidth * Math.sqrt(tooTall)));
    }
    let width = contentWidth;
    let height = (canvas.height * contentWidth) / canvas.width;
    if (height > contentHeight) {
      width *= contentHeight / height;
      height = contentHeight;
    }
    pages.push({ image: canvas.toDataURL('image/jpeg', 0.85), left: (contentWidth - width) / 2, width, height });
  }
  return pages;
};

/** Draw pages one to a sheet. The document already has its first, blank page. */
const placePages = (pdf: jsPDF, pages: PdfPage[], margin: number): void => {
  pages.forEach((page, i) => {
    if (i > 0) pdf.addPage();
    pdf.addImage(page.image, 'JPEG', margin + page.left, margin, page.width, page.height);
  });
};

/**
 * Export a DOM element to PDF
 *
 * @param element - The DOM element to capture
 * @param options - Export options
 */
export const exportToPdf = async (
  element: HTMLElement,
  options: PdfExportOptions
): Promise<void> => {
  const {
    filename,
    orientation = 'portrait',
    addTimestamp = true,
    scale = 2,
    margin = 10,
    captureMode = 'clone',
    pageFooter,
    revisionFooter,
  } = options;

  try {
    const { jsPDF } = await loadPdfTools();
    const pdf = new jsPDF({
      orientation,
      unit: 'mm',
      format: 'letter',
    });

    const pageWidth = orientation === 'portrait' ? LETTER_MM.width : LETTER_MM.height;
    const pageHeight = orientation === 'portrait' ? LETTER_MM.height : LETTER_MM.width;
    const contentWidth = pageWidth - (margin * 2);
    const contentHeight = pageHeight - (margin * 2) - (pageFooter ? PAGE_FOOTER_BAND_MM : 0);

    const pages = await flowPages(element, { scale, captureMode, contentWidth, contentHeight });
    placePages(pdf, pages, margin);

    if (pageFooter) {
      drawPageFooters(pdf, pageFooter, pageWidth, pageHeight, margin, revisionFooter);
    }

    // Generate filename
    let finalFilename = filename;
    if (addTimestamp) {
      const timestamp = new Date().toISOString().split('T')[0];
      finalFilename = `${filename}_${timestamp}`;
    }

    // Save the PDF
    pdf.save(`${finalFilename}.pdf`);
  } catch (error) {
    console.error('Failed to export PDF:', error);
    throw error;
  }
};

export interface PngExportOptions {
  /** Filename without extension */
  filename: string;
  /** Add timestamp to filename */
  addTimestamp?: boolean;
  /** Scale factor for better quality (default: 2) */
  scale?: number;
  /** DOM capture strategy: clone (default, light mode at the element's width) or live element */
  captureMode?: 'clone' | 'live';
  /** Cut away empty white margins and leave an even border (social images). */
  trim?: boolean;
}

// Anything lighter than this in every channel counts as page background.
const TRIM_WHITE_THRESHOLD = 245;

/**
 * Crop a canvas to its non-white content plus an even `pad` on every side.
 * Returns the source untouched if it can't be read (a canvas tainted by a
 * cross-origin image) or is entirely white.
 */
const trimWhitespace = (source: HTMLCanvasElement, pad: number): HTMLCanvasElement => {
  let data: Uint8ClampedArray;
  try {
    data = source.getContext('2d')!.getImageData(0, 0, source.width, source.height).data;
  } catch {
    return source;
  }
  const { width, height } = source;
  let top = height, bottom = -1, left = width, right = -1;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      if (data[i] < TRIM_WHITE_THRESHOLD || data[i + 1] < TRIM_WHITE_THRESHOLD || data[i + 2] < TRIM_WHITE_THRESHOLD) {
        if (y < top) top = y;
        if (y > bottom) bottom = y;
        if (x < left) left = x;
        if (x > right) right = x;
      }
    }
  }
  if (bottom < 0) return source;
  const out = document.createElement('canvas');
  out.width = right - left + 1 + pad * 2;
  out.height = bottom - top + 1 + pad * 2;
  const ctx = out.getContext('2d')!;
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, out.width, out.height);
  ctx.drawImage(source, left, top, right - left + 1, bottom - top + 1, pad, pad, right - left + 1, bottom - top + 1);
  return out;
};

/**
 * Return a copy of the canvas with a small attribution footer appended:
 * "Created with ECTLogger" plus the address of the instance it came from.
 * PNG exports are meant to be shared (e.g. posted to Facebook), so the image
 * itself says where it came from. window.location.host rather than a fixed
 * URL, so a self-hosted instance credits its own address.
 */
const withAttributionFooter = (source: HTMLCanvasElement, scale: number): HTMLCanvasElement => {
  const footerHeight = 32 * scale;
  const canvas = document.createElement('canvas');
  canvas.width = source.width;
  canvas.height = source.height + footerHeight;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    throw new Error('Could not get canvas context');
  }

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(source, 0, 0);

  // Hairline divider between the content and the footer
  ctx.fillStyle = '#e0e0e0';
  ctx.fillRect(0, source.height, canvas.width, Math.max(1, scale));

  ctx.fillStyle = '#757575';
  ctx.font = `${12 * scale}px ${window.getComputedStyle(document.body).fontFamily}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(
    `Created with ECTLogger \u00b7 ${window.location.host}`,
    canvas.width / 2,
    source.height + footerHeight / 2
  );

  return canvas;
};

/**
 * Export a DOM element to a single PNG image (e.g. a report section for a
 * social media post) -- same clone/light-mode/canvas-copy capture as
 * exportToPdf, minus the page-splitting.
 */
export const exportToPng = async (
  element: HTMLElement,
  options: PngExportOptions
): Promise<void> => {
  const {
    filename,
    addTimestamp = true,
    scale = 2,
    captureMode = 'clone',
    trim = false,
  } = options;

  try {
    const { canvas: captured } = await captureElementAsCanvas(element, scale, captureMode);
    const canvas = withAttributionFooter(trim ? trimWhitespace(captured, 28 * scale) : captured, scale);

    let finalFilename = filename;
    if (addTimestamp) {
      const timestamp = new Date().toISOString().split('T')[0];
      finalFilename = `${filename}_${timestamp}`;
    }

    const blob: Blob | null = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
    if (!blob) {
      throw new Error('Failed to encode PNG');
    }
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${finalFilename}.png`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  } catch (error) {
    console.error('Failed to export PNG:', error);
    throw error;
  }
};

/**
 * Export a DOM element by ID to PNG
 *
 * @param elementId - The ID of the element to capture
 * @param options - Export options
 */
export const exportElementToPng = async (
  elementId: string,
  options: PngExportOptions
): Promise<void> => {
  const element = document.getElementById(elementId);
  if (!element) {
    throw new Error(`Element with ID "${elementId}" not found`);
  }
  return exportToPng(element, options);
};

/**
 * Export a view that lays out its own pages: every element inside the one
 * with this id that carries data-pdf-page becomes one PDF page, captured on
 * its own. Use it for a form whose continuation pages repeat its header
 * (ICS214PrintView, ICS205PrintView), which slicing one tall capture can't
 * do. A page taller than the paper is scaled down to fit rather than cut.
 * Landscape (the ICS-205) lays each page out at the landscape page's width.
 */
export const exportPagesToPdf = async (
  elementId: string,
  options: Pick<PdfExportOptions, 'filename' | 'addTimestamp' | 'scale' | 'margin' | 'orientation'> & {
    /** Lay a page too tall for the paper out again on a wider sheet, so it fills the paper and shrinks less. */
    widenTallPages?: boolean;
  }
): Promise<void> => {
  const root = document.getElementById(elementId);
  if (!root) throw new Error(`Element with ID "${elementId}" not found`);
  const pages = Array.from(root.querySelectorAll<HTMLElement>('[data-pdf-page]'));
  if (pages.length === 0) throw new Error(`No pages inside "${elementId}"`);
  const { filename, addTimestamp = true, scale = 2, margin = 10, orientation = 'portrait' } = options;
  const { jsPDF } = await loadPdfTools();
  const pdf = new jsPDF({ orientation, unit: 'mm', format: 'letter' });
  const paperWidth = orientation === 'portrait' ? LETTER_MM.width : LETTER_MM.height;
  const paperHeight = orientation === 'portrait' ? LETTER_MM.height : LETTER_MM.width;
  const contentWidth = paperWidth - margin * 2;
  const contentHeight = paperHeight - margin * 2;
  placePages(pdf, await sheetPages(pages, { scale, contentWidth, contentHeight, widenTallPages: options.widenTallPages }), margin);
  const stamp = addTimestamp ? `_${new Date().toISOString().split('T')[0]}` : '';
  pdf.save(`${filename}${stamp}.pdf`);
};

// ========== A PDF OF MANY PARTS (the team binder) ==========
// Each part is captured by itself, starts on a page of its own and counts its
// own pages, so one part can be printed again without touching the rest.
const BOOK_MARGIN_MM = 10;
// Two lines of footer.
const BOOK_FOOTER_MM = 11;
const BOOK_SCALE = 2;
const A4_MM = { width: 210, height: 297 };
export type BookPaper = 'letter' | 'a4';
export const bookPaper = (size: BookPaper) => size === 'a4' ? A4_MM : LETTER_MM;

export function bookPrintSize(size: BookPaper) {
  const { width, height } = bookPaper(size);
  return {
    width: Math.round((width - BOOK_MARGIN_MM * 2) * PAPER_PX_PER_MM),
    pageHeight: Math.floor((height - BOOK_MARGIN_MM * 2) * PAPER_PX_PER_MM),
  };
}

export interface BookPart {
  pages: PdfPage[];
  /** What the part is, beside "Page 2 of 4". Null for a blank form, which is a whole page with no footer. */
  label: string | null;
  appendedPages?: number;
}

/**
 * Capture one part. sheets: every data-pdf-page inside is a page, shrunk to
 * fit; otherwise the element is cut into pages wherever it is long.
 */
export const captureBookPart = async (
  element: HTMLElement,
  { sheets = false, footer = true, paperSize = 'letter' }: { sheets?: boolean; footer?: boolean; paperSize?: BookPaper } = {}
): Promise<PdfPage[]> => {
  const paper = bookPaper(paperSize);
  const box = {
    scale: BOOK_SCALE,
    contentWidth: paper.width - BOOK_MARGIN_MM * 2,
    contentHeight: paper.height - BOOK_MARGIN_MM * 2 - (footer ? BOOK_FOOTER_MM : 0),
  };
  return sheets
    ? sheetPages(Array.from(element.querySelectorAll<HTMLElement>('[data-pdf-page]')), { ...box, widenTallPages: true })
    : flowPages(element, box);
};

/** Draw the generated sheets and their running footers. An uploaded PDF follows its title sheet. */
export const makeBook = async (parts: BookPart[], { below, paperSize = 'letter' }: { below: string; paperSize?: BookPaper }): Promise<jsPDF> => {
  const { jsPDF } = await loadPdfTools();
  const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: paperSize });
  placePages(pdf, parts.flatMap((part) => part.pages), BOOK_MARGIN_MM);
  const paper = bookPaper(paperSize);
  const right = paper.width - BOOK_MARGIN_MM;
  const ruleY = paper.height - BOOK_MARGIN_MM - BOOK_FOOTER_MM + 3;
  const fit = (text: string, width: number) => {
    const first = (pdf.splitTextToSize(text, width) as string[])[0] ?? '';
    return first.length < text.length ? `${first}...` : first;
  };
  let sheet = 0;
  parts.forEach((part) => part.pages.forEach((_, i) => {
    sheet += 1;
    if (part.label === null) return;
    pdf.setPage(sheet);
    pdf.setDrawColor(150, 155, 165);
    pdf.setLineWidth(0.2);
    pdf.line(BOOK_MARGIN_MM, ruleY, right, ruleY);
    pdf.setFontSize(9);
    pdf.setTextColor(40, 44, 52);
    pdf.setFont('helvetica', 'bold');
    const count = `Page ${i + 1} of ${part.pages.length + (part.appendedPages ?? 0)}`;
    pdf.text(fit(part.label, right - BOOK_MARGIN_MM - pdf.getTextWidth(count) - 6), BOOK_MARGIN_MM, ruleY + 4);
    pdf.text(count, right, ruleY + 4, { align: 'right' });
    pdf.setFont('helvetica', 'normal');
    pdf.setFontSize(8);
    pdf.text(fit(below, right - BOOK_MARGIN_MM), BOOK_MARGIN_MM, ruleY + 8);
  }));
  return pdf;
};

/**
 * Export a DOM element by ID to PDF
 * 
 * @param elementId - The ID of the element to capture
 * @param options - Export options
 */
export const exportElementToPdf = async (
  elementId: string,
  options: PdfExportOptions
): Promise<void> => {
  const element = document.getElementById(elementId);
  if (!element) {
    throw new Error(`Element with ID "${elementId}" not found`);
  }
  return exportToPdf(element, options);
};
