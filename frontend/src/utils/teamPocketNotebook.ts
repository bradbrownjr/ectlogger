import { jsPDF } from 'jspdf';
import type { BinderPaperSize } from '../services/teamBinder';
import type { RadioPlan } from '../services/teamRadioPlans';
import { pdfFileStem } from './markdownDocsPdf';
import { bookPaper } from './pdfExport';
import { byRole, channelLine, channelTitle, PLAN_KINDS, windowText, withZone, zoneSentence } from './radioPlan';

// ARRL, The RST System (voice omits tone): https://www.arrl.org/quick-reference-operating-aids
const READABILITY = ['Unreadable', 'Only an occasional word', 'Hard to read', 'Little difficulty', 'Perfect copy'];
const STRENGTH = ['Barely audible', 'Very weak', 'Weak', 'Fair', 'Fairly good', 'Good', 'Moderately strong', 'Strong', 'Extremely strong'];

// ITU Radio Regulations (2024), Appendix 14: https://search.itu.int/history/HistoryDigitalCollectionDocLibrary/1.49.48.en.102.pdf#page=298
const ALPHABET = ['Alfa', 'Bravo', 'Charlie', 'Delta', 'Echo', 'Foxtrot', 'Golf', 'Hotel', 'India', 'Juliett', 'Kilo', 'Lima', 'Mike',
  'November', 'Oscar', 'Papa', 'Quebec', 'Romeo', 'Sierra', 'Tango', 'Uniform', 'Victor', 'Whiskey', 'X-ray', 'Yankee', 'Zulu'];

export function exportPocketNotebook(team: { id: number; name: string }, plans: RadioPlan[], size: BinderPaperSize) {
  const pdf = new jsPDF({ unit: 'mm', format: size });
  const paper = bookPaper(size);
  const width = paper.width / 2;
  const height = paper.height / 2;
  const margin = 8;
  const textWidth = width - 2 * margin;
  const lineHeight = 4;
  const bottom = height - 16;
  const today = new Date().toISOString().slice(0, 10);
  let panel = 0;
  let x = 0;
  let top = 0;
  let y = 0;
  let heading = '';

  function start(title: string) {
    const position = panel % 4;
    if (position === 0) {
      if (panel) pdf.addPage();
      pdf.setDrawColor(150);
      pdf.setLineDashPattern([1, 1], 0);
      pdf.line(width, 4, width, paper.height - 4);
      pdf.line(4, height, paper.width - 4, height);
      pdf.setLineDashPattern([], 0);
    }
    panel += 1;
    heading = title;
    x = (position % 2) * width + margin;
    top = Math.floor(position / 2) * height;
    pdf.setFont('helvetica', 'normal').setFontSize(8);
    pdf.text(`Made ${today}  |  ${panel}`, x, top + height - 11);
    const address = `${window.location.host}/teams/${team.id}/binder`;
    pdf.text((pdf.splitTextToSize(address, textWidth) as string[])[0], x, top + height - 7);
    pdf.setFont('helvetica', 'bold').setFontSize(13);
    y = top + 12;
    for (const line of pdf.splitTextToSize(title, textWidth) as string[]) {
      pdf.text(line, x, y);
      y += 5;
    }
    y += 2;
  }

  function write(text: string, { bold = false, gap = 2 } = {}) {
    const font = () => pdf.setFont('helvetica', bold ? 'bold' : 'normal').setFontSize(9);
    font();
    const lines = pdf.splitTextToSize(text, textWidth) as string[];
    for (const line of lines) {
      if (y > top + bottom) {
        start(heading.endsWith('(continued)') ? heading : `${heading} (continued)`);
        font();
      }
      pdf.text(line, x, y);
      y += lineHeight;
    }
    y += gap;
  }

  const active = plans.flatMap((plan) => !plan.archived && plan.adopted ? [plan.adopted] : []);
  if (!active.length) {
    start('Pocket notebook');
    write(team.name, { bold: true });
    write('No adopted radio plan.');
  }
  for (const plan of active) {
    start('Radio plan');
    write(team.name);
    write(plan.name, { bold: true });
    const timed = (text: string) => withZone(text, plan.timezone);
    write(zoneSentence(plan.timezone));
    if (plan.purpose) write(timed(plan.purpose));
    if (plan.start_when) write(`Start listening: ${timed(plan.start_when)}`);
    for (const window of plan.windows) write(windowText(window, plan.timezone));
    if (plan.if_unheard) write(`If nobody is heard: ${timed(plan.if_unheard)}`);
    if (plan.switch_authority) write(`Who may order a switch: ${timed(plan.switch_authority)}`);
    for (const group of byRole(plan.entries)) {
      for (const entry of group.entries) {
        write(group.label, { bold: true, gap: 0 });
        write(entry.channel ? `${channelTitle(entry.channel)}  ${channelLine(entry.channel)}` : `${PLAN_KINDS[entry.kind]}: ${entry.detail ?? ''}`);
        if (entry.switch_when) write(`Switch when: ${timed(entry.switch_when)}`);
        if (entry.depends_on.length) write(`Depends on: ${entry.depends_on.join(', ')}`);
      }
    }
  }

  start('Signal reports');
  // FEMA NIMS 2017, p. 57, calls for plain language in incident communications:
  // https://www.fema.gov/sites/default/files/2020-07/fema_nims_doctrine-2017.pdf#page=67
  // Radio check examples: City of Beaverton CERT Communications Field Operations Guide, p. 32:
  // https://apps3.beavertonoregon.gov/AppFiles/CERT/docscert/CommunicationsFOGv1.1.pdf#page=32
  write('On an incident, use plain words such as "loud and clear" or "weak but readable."');
  write('Amateur voice reports give readability first, then strength. "Five nine" means perfect copy and an extremely strong signal.');
  write('Readability (1 to 5)', { bold: true, gap: 0 });
  READABILITY.forEach((value, i) => write(`${i + 1}  ${value}`, { gap: 0 }));
  y += 2;
  write('Strength (1 to 9)', { bold: true, gap: 0 });
  STRENGTH.forEach((value, i) => write(`${i + 1}  ${value}`, { gap: 0 }));

  start('Phonetic alphabet');
  pdf.setFont('helvetica', 'normal').setFontSize(10);
  ALPHABET.forEach((word, i) => {
    pdf.text(`${String.fromCharCode(65 + i)}  ${word}`, x + Math.floor(i / 13) * textWidth / 2, y + (i % 13) * 6);
  });
  y += 84;
  write('Print at actual size. Cut along the dashed lines. Stack the numbered pages in order.');

  function log() {
    start('Radio log');
    const station = x + 17;
    const message = station + 25;
    const end = x + textWidth;
    const last = y + Math.floor((top + bottom - y) / 6) * 6;
    pdf.setFont('helvetica', 'bold').setFontSize(8);
    pdf.text('Time', x + 1, y);
    pdf.text('Station', station + 1, y);
    pdf.text('Message or note', message + 1, y);
    pdf.setDrawColor(120);
    pdf.setLineWidth(0.2);
    for (let line = y + 2; line <= last; line += 6) pdf.line(x, line, end, line);
    const ruledBottom = y + 2 + Math.floor((last - y - 2) / 6) * 6;
    pdf.line(station, y - 4, station, ruledBottom);
    pdf.line(message, y - 4, message, ruledBottom);
  }

  // At least two log pages. Fill spare quarters with more ruled pages.
  log();
  log();
  while (panel % 4) log();
  pdf.save(`${pdfFileStem(team.name)}_pocket_notebook_${today}.pdf`);
}
