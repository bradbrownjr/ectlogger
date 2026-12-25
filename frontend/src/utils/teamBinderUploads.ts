import {
  degrees, EncryptedPDFError, PDFArray, PDFDict, PDFDocument, PDFHexString, PDFName, PDFNull, PDFNumber, PDFPage, PDFStream, PDFString, rgb, StandardFonts,
  type PDFFont, type PDFObject,
} from '@cantoo/pdf-lib';
import type { PdfFallback, PdfFallbackReason } from '../services/teamBinder';
import type { BinderPart } from './teamBinder';

const MAX_PAGES = 200;
const MAX_BYTES = 50_000_000;
export type PdfReader = (itemId: number, fileId: number, remainingBytes: number) => Promise<ArrayBuffer | undefined>;

interface Footer {
  label: (part: BinderPart) => string;
  below: string;
}

interface SheetInsert { after: number; pages: PDFDocument }

/** Keep the source's crop and rotation. Coordinates in the footer are measured from the visible bottom left. */
function geometry(page: PDFPage) {
  const media = page.getMediaBox();
  const crop = page.getCropBox();
  const x = Math.max(crop.x, media.x);
  const y = Math.max(crop.y, media.y);
  const width = Math.min(crop.x + crop.width, media.x + media.width) - x;
  const height = Math.min(crop.y + crop.height, media.y + media.height) - y;
  const turn = ((page.getRotation().angle % 360) + 360) % 360;
  const userUnit = page.node.lookupMaybe(PDFName.of('UserUnit'), PDFNumber);
  if (![media.width, media.height, width, height].every((n) => Number.isFinite(n) && n > 0) || turn % 90 !== 0) {
    throw new Error('Invalid PDF page size or rotation');
  }
  const sideways = turn === 90 || turn === 270;
  const point = (left: number, bottom: number) => {
    switch (turn) {
      case 90: return { x: x + width - bottom, y: y + left };
      case 180: return { x: x + width - left, y: y + height - bottom };
      case 270: return { x: x + bottom, y: y + height - left };
      default: return { x: x + left, y: y + bottom };
    }
  };
  return { media, x, y, width, height, displayWidth: sideways ? height : width, displayHeight: sideways ? width : height, turn, point, userUnit };
}

const resourceKeys = new Set(['ExtGState', 'ColorSpace', 'Pattern', 'Shading', 'XObject', 'Font', 'ProcSet', 'Properties']);
const activeKeys = new Set(['AA', 'OpenAction', 'AcroForm', 'Annots', 'AF', 'EmbeddedFiles', 'JavaScript', 'JS', 'EF', 'XFA', 'RichMediaContent']);
const activeTypes = new Set(['Action', 'Annot', 'Filespec', 'EmbeddedFile', 'Catalog', 'Page', 'Pages']);

function pageContent(page: PDFPage) {
  const { context } = page.node;
  const contents = page.node.Contents();
  const resources = page.node.Resources();
  const seen = new Set<PDFObject>();
  // PDFObjectCopier follows references transitively. Prune non-rendering
  // references even inside resource dictionaries before passing them to it.
  const clean = (object: PDFObject | undefined): boolean => {
    const value = context.lookup(object);
    const dict = value instanceof PDFStream ? value.dict : value;
    if (dict instanceof PDFDict) {
      const type = dict.lookup(PDFName.of('Type'));
      const action = dict.lookup(PDFName.of('S'));
      if ((type instanceof PDFName && activeTypes.has(type.decodeText())) || action === PDFName.of('JavaScript')) return false;
      if (seen.has(dict)) return true;
      seen.add(dict);
      for (const [key, child] of dict.entries()) {
        if (activeKeys.has(key.decodeText()) || !clean(child)) dict.delete(key);
      }
    } else if (dict instanceof PDFArray && !seen.has(dict)) {
      seen.add(dict);
      for (let i = 0; i < dict.size(); i += 1) {
        if (!clean(dict.get(i))) dict.set(i, PDFNull);
      }
    }
    return true;
  };
  const renderingResources = context.obj({});
  for (const [key, value] of resources?.entries() ?? []) {
    if (resourceKeys.has(key.decodeText()) && clean(value)) renderingResources.set(key, value);
  }
  const leaf = page.node.clone();
  for (const key of leaf.keys()) leaf.delete(key);
  leaf.set(PDFName.of('Resources'), renderingResources);
  // PDFPageEmbedder needs a stream even for a blank page.
  const stream = contents ?? context.register(context.flateStream(''));
  if (!clean(stream)) throw new Error('Invalid PDF page contents');
  leaf.set(PDFName.of('Contents'), stream);
  return PDFPage.of(leaf, page.ref, page.doc);
}

// Only a page's own content is copied, so anything drawn as an annotation would be missing without a word.
const unprinted = new Set(['Link', 'Popup']);

/** Whether a page shows something the copy would lose: a filled-in field, a signature, a stamp or a comment.
 * PDF 32000-1:2008, 12.5.6 (annotation types), 12.7.3.1 (a field's value, V, may be on its parent). */
function hasMarks(page: PDFPage): boolean {
  const { context } = page.node;
  const annotations = page.node.Annots();
  for (let i = 0; i < (annotations?.size() ?? 0); i += 1) {
    const mark = context.lookup(annotations!.get(i));
    if (!(mark instanceof PDFDict)) continue;
    const kind = mark.lookup(PDFName.of('Subtype'));
    if (kind !== PDFName.of('Widget')) {
      if (!(kind instanceof PDFName) || !unprinted.has(kind.decodeText())) return true;
      continue;
    }
    let field: PDFObject | undefined = mark;
    for (let depth = 0; field instanceof PDFDict && depth < 32; depth += 1) {
      const value: PDFObject | undefined = field.lookup(PDFName.of('V'));
      if (value !== undefined && value !== PDFNull) {
        const text = value instanceof PDFString || value instanceof PDFHexString ? value.decodeText().trim() : value;
        if (text !== '' && text !== PDFName.of('Off')) return true;
        break;
      }
      field = field.lookup(PDFName.of('Parent'));
    }
  }
  return false;
}

function fit(font: PDFFont, text: string, size: number, width: number) {
  const supported = new Set(font.getCharacterSet());
  const safe = Array.from(text, (letter) => supported.has(letter.codePointAt(0)!) ? letter : '?').join('');
  if (font.widthOfTextAtSize(safe, size) <= width) return safe;
  let length = safe.length;
  while (length > 0 && font.widthOfTextAtSize(`${safe.slice(0, length)}...`, size) > width) length -= 1;
  return length ? `${safe.slice(0, length)}...` : '';
}

/** Rebuild the pages in an empty document from their visible content and resources.
 * PDFDocument.embedPages and PDFPageEmbedder build a Form XObject from these two entries.
 * It is a drawing. The donor's catalog, page actions, annotations and widgets never enter the result.
 */
async function prepare(source: PDFDocument, part: BinderPart, footer: Footer) {
  const output = await PDFDocument.create();
  const bold = await output.embedFont(StandardFonts.HelveticaBold);
  const regular = await output.embedFont(StandardFonts.Helvetica);
  const layouts = source.getPages().map(geometry);
  const embedded = await output.embedPages(source.getPages().map(pageContent), layouts.map(({ x, y, width, height }) =>
    ({ left: x, bottom: y, right: x + width, top: y + height })));
  for (const [index, drawing] of embedded.entries()) {
    // Force decoding now. A broken page sends the whole upload to the separate sheet.
    await drawing.embed();
    const { media, x, y, width, height, displayWidth, displayHeight, turn, point, userUnit } = layouts[index];
    const rotation = degrees(turn);
    const page = output.addPage([media.width, media.height]);
    page.setMediaBox(media.x, media.y, media.width, media.height);
    page.setCropBox(x, y, width, height);
    page.setRotation(rotation);
    if (userUnit) page.node.set(PDFName.of('UserUnit'), userUnit);
    const unit = Math.min(1, displayWidth / 240, displayHeight / 180);
    const band = 33 * unit;
    const scale = (displayHeight - band) / displayHeight;
    const center = point(displayWidth / 2, (displayHeight + band) / 2);
    page.drawPage(drawing, { x: center.x - width * scale / 2, y: center.y - height * scale / 2, xScale: scale, yScale: scale });

    const margin = 14 * unit;
    const right = displayWidth - margin;
    const ink = rgb(0.16, 0.17, 0.2);
    const count = `Page ${index + 2} of ${embedded.length + 1}`;
    const size = 9 * unit;
    const countWidth = bold.widthOfTextAtSize(count, size);
    page.drawLine({ start: point(margin, 27 * unit), end: point(right, 27 * unit), thickness: 0.55 * unit, color: rgb(0.59, 0.61, 0.65) });
    page.drawText(fit(bold, footer.label(part), size, right - margin - countWidth - 6 * unit),
      { ...point(margin, 16 * unit), rotate: rotation, size, font: bold, color: ink });
    page.drawText(count, { ...point(right - countWidth, 16 * unit), rotate: rotation, size, font: bold, color: ink });
    page.drawText(fit(regular, footer.below, 8 * unit, right - margin),
      { ...point(margin, 5 * unit), rotate: rotation, size: 8 * unit, font: regular, color: ink });
  }
  return output;
}

async function readPdf(data: ArrayBuffer) {
  const options = { updateMetadata: false, preserveXFA: true };
  try {
    return await PDFDocument.load(data, { ...options, throwOnInvalidObject: true });
  } catch (error) {
    if (error instanceof EncryptedPDFError) throw error;
    // Strict parsing can stop on an encrypted object stream before the
    // library reaches the encryption check. Retry only to classify the file.
    try {
      await PDFDocument.load(data, options);
    } catch (classification) {
      if (classification instanceof EncryptedPDFError) throw classification;
    }
    throw error;
  }
}

/** Plan in binder order. Only whole uploads that fit are accepted, with one title sheet before each. */
export async function planBinderUploads(parts: BinderPart[], read: PdfReader, footer: Footer) {
  const uploads = new Map<string, PDFDocument>();
  const fallbacks: PdfFallback[] = [];
  let pages = 0;
  let bytes = 0;
  let limit: PdfFallbackReason | undefined;
  for (const part of parts) {
    if (part.content.type !== 'pdf') continue;
    const { item, file } = part.content;
    const fallback = (reason: PdfFallbackReason) => fallbacks.push({ key: part.key, digest: part.digest, reason });
    if (!limit && pages === MAX_PAGES) limit = 'page_limit';
    if (!limit && (file.size > MAX_BYTES - bytes || bytes === MAX_BYTES)) limit = 'size_limit';
    if (limit) {
      fallback(limit);
      continue;
    }
    let data: ArrayBuffer | undefined;
    try {
      data = await read(item.id, file.id, MAX_BYTES - bytes);
    } catch {
      fallback('unavailable');
      continue;
    }
    if (!data || data.byteLength > MAX_BYTES - bytes) {
      limit = 'size_limit';
      fallback(limit);
      continue;
    }
    try {
      const source = await readPdf(data);
      const count = source.getPageCount();
      if (!count) throw new Error('Empty PDF');
      if (count > MAX_PAGES - pages) {
        limit = 'page_limit';
        fallback(limit);
        continue;
      }
      if (source.getPages().some(hasMarks)) {
        fallback('filled_in');
        continue;
      }
      uploads.set(part.key, await prepare(source, part, footer));
      pages += count;
      bytes += data.byteLength;
    } catch (err) {
      fallback(err instanceof EncryptedPDFError ? 'encrypted' : 'damaged');
    }
  }
  return { uploads, fallbacks };
}

/** Insert the uploaded sheets after their own title sheet in the generated book. */
export async function insertBinderUploads(generated: ArrayBuffer, inserts: SheetInsert[]) {
  const output = await PDFDocument.load(generated, { updateMetadata: false });
  let offset = 0;
  for (const { after, pages } of inserts) {
    const added = await output.copyPages(pages, pages.getPageIndices());
    added.forEach((page, i) => output.insertPage(after + offset + i, page));
    offset += added.length;
  }
  return output.save();
}
