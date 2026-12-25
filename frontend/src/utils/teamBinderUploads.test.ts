import { jsPDF } from 'jspdf';
import { decodePDFRawStream, degrees, PDFArray, PDFDocument, PDFName, PDFRawStream } from '@cantoo/pdf-lib';
import { describe, expect, it, vi } from 'vitest';
import type { TeamLibraryItem } from '../services/api';
import { changesSince, copyParts, withPdfFallbacks, type BinderPart } from './teamBinder';
import { insertBinderUploads, planBinderUploads } from './teamBinderUploads';

const pdfHex = (text: string) => Array.from(new TextEncoder().encode(text), (byte) => byte.toString(16).padStart(2, '0')).join('').toUpperCase();
const footer = { label: () => 'Example team', below: "Leader's copy" };
const upload = (id: number, size: number): BinderPart => ({
  key: `library:${id}`, title: `Manual ${id}`, section: 'library', digest: id.toString(16),
  content: {
    type: 'pdf',
    item: { id, kind: 'file', title: `Manual ${id}` } as TeamLibraryItem,
    file: { id, size, file_name: 'manual.pdf', uploaded_at: '2026-12-25', is_current: true, content_type: 'application/pdf' },
  },
});

async function fixture() {
  const doc = await PDFDocument.create();
  const page = doc.addPage([320, 400]);
  page.drawText('Portrait');
  const landscape = doc.addPage([550, 350]);
  landscape.drawText('Landscape');
  const rotated = doc.addPage([330, 450]);
  rotated.setMediaBox(5, 10, 330, 450);
  rotated.setCropBox(15, 20, 310, 430);
  rotated.setRotation(degrees(90));
  rotated.drawText('Rotated');
  const form = doc.getForm();
  form.createTextField('private field').addToPage(page);
  doc.addJavaScript('Test', 'app.alert("Test")');
  await doc.attach(new Uint8Array([1]), 'private.txt');
  const action = doc.context.obj({ S: 'JavaScript', JS: doc.context.stream('app.alert("Test")') });
  const link = doc.context.obj({ Type: 'Annot', Subtype: 'Link', Rect: [0, 0, 100, 100], A: action });
  page.node.addAnnot(doc.context.register(link));
  return (await doc.save()).slice().buffer;
}

describe('binder uploads', () => {
  it('inserts portrait, landscape and rotated pages after their title, with numbered footers and no active features', async () => {
    const bytes = await fixture();
    const part = upload(1, bytes.byteLength);
    const plan = await planBinderUploads([part], async () => bytes, footer);
    expect(plan.fallbacks).toEqual([]);
    const append = plan.uploads.get(part.key)!;
    expect(append.getPageCount()).toBe(3);

    const generated = new jsPDF();
    generated.addPage();
    generated.addPage();
    const output = await insertBinderUploads(generated.output('arraybuffer'), [{ after: 2, pages: append }]);
    const combined = await PDFDocument.load(output);
    expect(combined.getPageCount()).toBe(6);
    const pages = combined.getPages();
    expect(pages.slice(2, 5).map((page) => page.getSize())).toEqual([
      { width: 320, height: 400 }, { width: 550, height: 350 }, { width: 330, height: 450 },
    ]);
    expect(pages[4].getRotation().angle).toBe(90);
    expect(pages[4].getCropBox()).toEqual({ x: 15, y: 20, width: 310, height: 430 });
    expect(combined.catalog.has(PDFName.of('AcroForm'))).toBe(false);
    expect(combined.catalog.has(PDFName.of('Names'))).toBe(false);
    expect(pages.slice(2, 5).every((page) => !page.node.Annots()?.size())).toBe(true);
    const objects = combined.context.enumerateIndirectObjects().map(([, value]) => value.toString()).join('\n');
    expect(objects).not.toMatch(/EmbeddedFile|JavaScript|AcroForm|private\.txt/);
    for (const [i, page] of pages.slice(2, 5).entries()) {
      const contents = page.node.lookup(PDFName.of('Contents'), PDFArray);
      const footerStream = contents.lookup(contents.size() - 1, PDFRawStream);
      const operators = new TextDecoder().decode(decodePDFRawStream(footerStream).decode());
      expect(operators.toUpperCase()).toContain(pdfHex(`Page ${i + 2} of 4`));
      expect(operators.toUpperCase()).toContain(pdfHex(footer.below));
    }
  });

  it('lists encrypted, damaged and inaccessible files on the separate sheet without losing a good one', async () => {
    const normal = await fixture();
    const locked = await PDFDocument.create();
    locked.addPage();
    locked.encrypt({ userPassword: 'synthetic', ownerPassword: 'example' });
    const encrypted = (await locked.save()).slice().buffer;
    const damaged = normal.slice(0, 32);
    const files = [encrypted, damaged, null, normal];
    const candidates = files.map((file, i) => upload(i + 1, file?.byteLength ?? 1));
    const plan = await planBinderUploads(candidates, async (id) => {
      const file = files[id - 1];
      if (file === null) throw new Error('Download refused');
      return file;
    }, footer);
    expect(plan.fallbacks.map(({ reason }) => reason)).toEqual(['encrypted', 'damaged', 'unavailable']);
    expect([...plan.uploads.keys()]).toEqual(['library:4']);

    const parts = withPdfFallbacks(candidates, plan.fallbacks);
    expect(parts.map(({ key }) => key)).toEqual(['library:4', 'library']);
    const last = copyParts(parts);
    expect(last[1].pdf_fallbacks).toEqual(plan.fallbacks);
    const next = candidates.map((part) => part.key === 'library:1' ? { ...part, digest: 'f' } : part);
    const changes = changesSince(last, withPdfFallbacks(next, last[1].pdf_fallbacks!));
    expect(changes.add.map(({ key }) => key)).toEqual(['library:1']);
    expect(changes.replace.map(({ key }) => key)).toEqual(['library']);
  });

  it('sends a filled-in, signed or commented PDF to the separate sheet, and copies a blank form', async () => {
    const make = async (mark: (doc: PDFDocument) => void) => {
      const doc = await PDFDocument.create();
      doc.addPage([300, 300]);
      mark(doc);
      return (await doc.save()).slice().buffer;
    };
    const field = (value?: string) => (doc: PDFDocument) => {
      const text = doc.getForm().createTextField('name');
      if (value) text.setText(value);
      text.addToPage(doc.getPage(0));
    };
    const box = (ticked: boolean) => (doc: PDFDocument) => {
      const check = doc.getForm().createCheckBox('box');
      check.addToPage(doc.getPage(0));
      if (ticked) check.check();
    };
    const note = (entries: object) => (doc: PDFDocument) => doc.getPage(0).node.addAnnot(
      doc.context.register(doc.context.obj({ Type: 'Annot', Rect: [0, 0, 50, 50], ...entries })));
    const signed = (doc: PDFDocument) => note({ Subtype: 'Widget', FT: 'Sig', V: doc.context.register(doc.context.obj({ Type: 'Sig' })) })(doc);
    const files = await Promise.all([field('Jo Example'), box(true), signed, note({ Subtype: 'Stamp' }), note({ Subtype: 'FreeText' }),
      field(), box(false), note({ Subtype: 'Link' }), note({ Subtype: 'Popup' })].map(make));
    const plan = await planBinderUploads(files.map((file, i) => upload(i + 1, file.byteLength)), async (id) => files[id - 1], footer);
    expect(plan.fallbacks.map(({ key, reason }) => `${key} ${reason}`)).toEqual([1, 2, 3, 4, 5].map((id) => `library:${id} filled_in`));
    expect([...plan.uploads.keys()]).toEqual([6, 7, 8, 9].map((id) => `library:${id}`));
  });

  it('limits bytes before download and counts source pages across files', async () => {
    const source = await PDFDocument.create();
    for (let i = 0; i < 100; i += 1) source.addPage([150, 150]);
    const bytes = (await source.save()).slice().buffer;
    const read = vi.fn(async () => bytes);
    const parts = [upload(1, bytes.byteLength), upload(2, bytes.byteLength), upload(3, bytes.byteLength)];
    const plan = await planBinderUploads(parts, read, footer);
    expect([...plan.uploads.keys()]).toEqual(['library:1', 'library:2']);
    expect(plan.fallbacks.map(({ reason }) => reason)).toEqual(['page_limit']);
    expect(read).toHaveBeenCalledTimes(2);

    read.mockClear();
    const oversized = await planBinderUploads([upload(1, 50_000_001)], read, footer);
    expect(oversized.fallbacks.map(({ reason }) => reason)).toEqual(['size_limit']);
    expect(read).not.toHaveBeenCalled();
  });
});
