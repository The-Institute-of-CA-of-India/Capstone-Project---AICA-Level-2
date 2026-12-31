import { crc32 } from 'node:zlib';
import { LABELS } from './common.mjs';

export const NOTICE = 'UDIN verification records the ICAI lookup outcome. It does not independently certify the accuracy of financial figures.';
const date = value => value ? new Date(value).toISOString().replace('T', ' ').slice(0, 19) + ' UTC' : 'Unavailable';
const basis = { historical: 'Historical database result', fresh: 'New lookup', attempt: 'Unsuccessful attempt' };
const headings = ['UDIN', 'Status', 'Result basis', 'Verification or attempt time', 'Source', 'Auditor', 'Membership no.',
  'Document particulars', 'Financial particulars', 'Evidence / reference'];
const columns = item => [
  item.udin, LABELS[item.status], basis[item.basis], date(item.checked), item.source,
  item.auditor, item.membership, item.document, item.financial, item.evidence,
].map(value => value || 'Unavailable');

const xml = input => String(input).replace(/[^\u0009\u000A\u000D\u0020-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, '')
  .replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' })[char]);
const sheet = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const pkg = 'http://schemas.openxmlformats.org/package/2006';

// Store the small Open XML parts in a ZIP container using the standard CRC-32.
function zip(files) {
  const records = [];
  const directory = [];
  let offset = 0;
  for (const [path, contents] of Object.entries(files)) {
    const name = Buffer.from(path);
    const data = Buffer.from(contents);
    const crc = crc32(data);
    const header = Buffer.alloc(30);
    header.writeUInt32LE(0x04034b50, 0);
    header.writeUInt16LE(20, 4);
    header.writeUInt16LE(33, 12);
    header.writeUInt32LE(crc, 14);
    header.writeUInt32LE(data.length, 18);
    header.writeUInt32LE(data.length, 22);
    header.writeUInt16LE(name.length, 26);
    const entry = Buffer.alloc(46);
    entry.writeUInt32LE(0x02014b50, 0);
    entry.writeUInt16LE(20, 4);
    entry.writeUInt16LE(20, 6);
    entry.writeUInt16LE(33, 14);
    entry.writeUInt32LE(crc, 16);
    entry.writeUInt32LE(data.length, 20);
    entry.writeUInt32LE(data.length, 24);
    entry.writeUInt16LE(name.length, 28);
    entry.writeUInt32LE(offset, 42);
    records.push(header, name, data);
    directory.push(entry, name);
    offset += header.length + name.length + data.length;
  }
  const index = Buffer.concat(directory);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(directory.length / 2, 8);
  end.writeUInt16LE(directory.length / 2, 10);
  end.writeUInt32LE(index.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...records, index, end]);
}

export function excel(title, items, demo, privateEdition = false) {
  const rows = [[demo ? 'DEMONSTRATION — SYNTHETIC RESULTS' : privateEdition ? 'Sulabham' : 'AAI Centralized UDIN Verification Portal'],
    [title], [NOTICE], headings, ...items.map(columns)];
  return workbook(rows, [23, 25, 26, 28, 40, 24, 16, 47, 47, 58], 4, 'Verification');
}

export function batchWorkbook(udins) {
  return workbook([['UDIN'], ...udins.map(udin => [udin])], [25], 1, 'Sheet1');
}

function workbook(rows, widths, headerRow, sheetName) {
  const lastColumn = String.fromCharCode(64 + widths.length);
  const report = headerRow === 4;
  const grid = rows.map((row, i) => {
    const number = i + 1;
    const height = i > 3 ? Math.min(240, 15 * Math.max(1, ...row.map((s, j) =>
      s.split('\n').reduce((sum, line) => sum + Math.max(1, Math.ceil(line.length / (widths[j] - 3))), 0)))) : 22;
    return `<row r="${number}" ht="${height}" customHeight="1">${row.map((value, col) =>
      `<c r="${String.fromCharCode(65 + col)}${number}" s="${i === 0 || number === headerRow ? 1 : 0}" t="inlineStr"><is><t xml:space="preserve">${xml(value)}</t></is></c>`
    ).join('')}</row>`;
  }).join('');
  return zip({
    '[Content_Types].xml': `<Types xmlns="${pkg}/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
      <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
      <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`,
    '_rels/.rels': `<Relationships xmlns="${pkg}/relationships"><Relationship Id="rId1" Type="${rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    'xl/workbook.xml': `<workbook xmlns="${sheet}" xmlns:r="${rel}"><sheets><sheet name="${sheetName}" sheetId="1" r:id="rId1"/></sheets></workbook>`,
    'xl/_rels/workbook.xml.rels': `<Relationships xmlns="${pkg}/relationships">
      <Relationship Id="rId1" Type="${rel}/worksheet" Target="worksheets/sheet1.xml"/>
      <Relationship Id="rId2" Type="${rel}/styles" Target="styles.xml"/></Relationships>`,
    'xl/worksheets/sheet1.xml': `<worksheet xmlns="${sheet}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="${headerRow}" topLeftCell="A${headerRow + 1}" state="frozen"/></sheetView></sheetViews>
      <cols>${widths.map((width, i) => `<col min="${i+1}" max="${i+1}" width="${width}" customWidth="1"/>`).join('')}</cols>
      <sheetData>${grid}</sheetData>${report ? `<autoFilter ref="A${headerRow}:${lastColumn}${rows.length}"/>
      <mergeCells count="3"><mergeCell ref="A1:J1"/><mergeCell ref="A2:J2"/><mergeCell ref="A3:J3"/></mergeCells>` : ''}</worksheet>`,
    'xl/styles.xml': `<styleSheet xmlns="${sheet}">
      <fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>
      <fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF123449"/><bgColor indexed="64"/></patternFill></fill></fills>
      <borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
      <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
      <cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
      <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1" applyFont="1" applyFill="1"><alignment vertical="center"/></xf></cellXfs>
      <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`,
  });
}

function pdfText(input) {
  const original = String(input);
  const visible = original.replaceAll('₹', 'INR ').replace(/[\u2012-\u2015]/g, '-')
    .replace(/[\u0000-\u001f\u007f-\u009f]/g, ' ')
    .replace(/[^\u0020-\u007e\u00a0-\u00ff]/gu, character => `[U+${character.codePointAt(0).toString(16).toUpperCase()}]`);
  const actual = Buffer.from('\uFEFF' + original, 'utf16le').swap16().toString('hex');
  const bytes = Buffer.from(visible, 'latin1').toString('hex');
  return `/Span << /ActualText <${actual}> >> BDC <${bytes}> Tj EMC`;
}
function wrap(text, limit = 80) {
  const lines = [];
  for (const paragraph of text.split(/\r?\n/u)) {
    let line = '';
    for (const word of paragraph.split(/\s+/u)) {
      if (line && line.length + word.length >= limit) {
        lines.push(line);
        line = '';
      }
      let tail = word;
      while (tail.length > limit) {
        lines.push(tail.slice(0, limit));
        tail = tail.slice(limit);
      }
      line += (line ? ' ' : '') + tail;
    }
    lines.push(line);
  }
  return lines;
}
export function pdf(title, items, demo, privateEdition = false) {
  const objects = ['', '', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>'];
  const pages = [];
  let stream;
  let y;
  const text = (line, x, location, font = 'F1', size = 10, colour = '0.09 0.17 0.22') => {
    stream += `BT /${font} ${size} Tf ${colour} rg 1 0 0 1 ${x} ${location} Tm ${pdfText(line)} ET\n`;
  };
  const flush = () => {
    text(`Page ${pages.length + 1}   |   Confidential verification record`, 42, 28, 'F1', 9);
    const streamId = objects.push(`<< /Length ${Buffer.byteLength(stream)} >>\nstream\n${stream}endstream`);
    pages.push(objects.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842]
      /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ${streamId} 0 R >>`));
  };
  const next = () => {
    if (stream != null) flush();
    stream = privateEdition
      ? '0.06 0.14 0.28 rg 0 745 595 97 re f\n0.28 0.73 0.52 rg 0 745 595 3 re f\n'
      : '0.06 0.18 0.25 rg 0 745 595 97 re f\n';
    text(privateEdition ? 'Sulabham' : 'AAI CENTRALIZED UDIN VERIFICATION PORTAL', 42, 809, 'F2', 11, '1 1 1');
    text(demo ? 'Demonstration | Synthetic results' : 'Verification report', 42, 781, 'F2', 18, '1 1 1');
    text(title, 42, 728, 'F1', 10);
    for (const [index, line] of wrap(NOTICE, 90).entries()) text(line, 42, 709 - index * 12, 'F1', 9);
    y = 670;
  };
  next();
  for (const item of items) {
    if (y < 100) next();
    text(`${item.udin}  |  ${LABELS[item.status]}`, 42, y, 'F2', 12);
    y -= 19;
    const values = columns(item);
    for (let i = 2; i < headings.length; i++) {
      for (const line of wrap(`${headings[i]}  ${values[i]}`)) {
        if (y < 58) {
          next();
          text(`${item.udin}  |  Continued`, 42, y, 'F2', 12);
          y -= 19;
        }
        text(line, 42, y);
        y -= 14;
      }
    }
    y -= 16;
  }
  if (!items.length) text('No completed outcomes for this period.', 42, y);
  flush();
  objects[0] = '<< /Type /Catalog /Pages 2 0 R >>';
  objects[1] = `<< /Type /Pages /Count ${pages.length} /Kids [${pages.map(id => id + ' 0 R').join(' ')}] >>`;
  let contents = '%PDF-1.7\n';
  const offsets = objects.map((object, i) => {
    const offset = contents.length;
    contents += `${i + 1} 0 obj\n${object}\nendobj\n`;
    return offset;
  });
  const crossRef = contents.length;
  contents += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${offsets.map(offset =>
    String(offset).padStart(10, '0') + ' 00000 n \n').join('')}`;
  contents += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${crossRef}\n%%EOF\n`;
  return Buffer.from(contents, 'ascii');
}
