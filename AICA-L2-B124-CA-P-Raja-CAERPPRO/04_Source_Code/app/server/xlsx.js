// Reads and writes simple Excel workbooks with nothing but Node's own zlib.
import { deflateRawSync, inflateRawSync, crc32 } from 'node:zlib';
import { fail } from './util.js';

const esc = (s) => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const unesc = (s) => s.replace(/&(?:#x([\da-f]+)|#(\d+)|(amp|lt|gt|quot|apos));/gi, (_, hex, dec, name) =>
  name ? { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" }[name.toLowerCase()] : String.fromCodePoint(Math.min(0x10ffff, hex ? parseInt(hex, 16) : Number(dec))));
const EPOCH = Date.UTC(1899, 11, 30);
const toSerial = (iso) => (Date.parse(iso + 'T00:00:00Z') - EPOCH) / 864e5;
export const fromSerial = (n) => new Date(EPOCH + Math.floor(n) * 864e5).toISOString().slice(0, 10);
export const column = (i) => (i >= 26 ? column(Math.floor(i / 26) - 1) : '') + String.fromCharCode(65 + (i % 26));

function zip(files) {
  const parts = [], central = [];
  let offset = 0;
  for (const [name, text] of files) {
    const raw = Buffer.from(text), data = deflateRawSync(raw), path = Buffer.from(name);
    const common = Buffer.alloc(26);
    common.writeUInt16LE(20, 0); common.writeUInt16LE(0x800, 2); common.writeUInt16LE(8, 4); common.writeUInt16LE(0, 6); common.writeUInt16LE(0x21, 8);
    common.writeUInt32LE(crc32(raw), 10); common.writeUInt32LE(data.length, 14); common.writeUInt32LE(raw.length, 18); common.writeUInt16LE(path.length, 22);
    parts.push(Buffer.from('PK\x03\x04', 'latin1'), common, path, data);
    const tail = Buffer.alloc(14); tail.writeUInt32LE(offset, 10);
    central.push(Buffer.from('PK\x01\x02\x14\x00', 'latin1'), common, tail, path);
    offset += 30 + path.length + data.length;
  }
  const directory = Buffer.concat(central), end = Buffer.alloc(22);
  end.write('PK\x05\x06', 'latin1'); end.writeUInt16LE(files.length, 8); end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(directory.length, 12); end.writeUInt32LE(offset, 16);
  return Buffer.concat([...parts, directory, end]);
}

/** sheets: [{ name, columns: [{ label, width, date, list }], rows: [[...]] }]; `list` is a cell range offered as a dropdown. */
export function writeXlsx(sheets) {
  const NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main', REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships', PKG = 'http://schemas.openxmlformats.org/package/2006';
  const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  const sheet = ({ columns, rows }) => {
    const text = (ref, v, s) => `<c r="${ref}" t="inlineStr"${s ? ` s="${s}"` : ''}><is><t xml:space="preserve">${esc(v)}</t></is></c>`;
    const line = (cells, r, head) => `<row r="${r}">${cells.map((v, i) => {
      const ref = column(i) + r;
      if (head) return text(ref, v, 1);
      if (v == null || v === '') return '';
      return columns[i].date ? `<c r="${ref}" s="2"><v>${toSerial(v)}</v></c>` : typeof v === 'number' ? `<c r="${ref}"><v>${v}</v></c>` : text(ref, v, 3);
    }).join('')}</row>`;
    const lists = columns.map((c, i) => c.list && `<dataValidation type="list" allowBlank="1" showErrorMessage="0" sqref="${column(i)}2:${column(i)}2000"><formula1>${esc(c.list)}</formula1></dataValidation>`).filter(Boolean);
    return `${HEAD}<worksheet xmlns="${NS}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>`
      + `<cols>${columns.map((c, i) => `<col min="${i + 1}" max="${i + 1}" width="${c.width ?? 18}" customWidth="1"${c.date ? ' style="2"' : ''}/>`).join('')}</cols>`
      + `<sheetData>${line(columns.map((c) => c.label), 1, true)}${rows.map((r, i) => line(r, i + 2)).join('')}</sheetData>`
      + `<autoFilter ref="A1:${column(columns.length - 1)}${rows.length + 1}"/>`
      + (lists.length ? `<dataValidations count="${lists.length}">${lists.join('')}</dataValidations>` : '') + '</worksheet>';
  };
  return zip([
    ['[Content_Types].xml', `${HEAD}<Types xmlns="${PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${sheets.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}</Types>`],
    ['_rels/.rels', `${HEAD}<Relationships xmlns="${PKG}/relationships"><Relationship Id="rId1" Type="${REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
    ['xl/workbook.xml', `${HEAD}<workbook xmlns="${NS}" xmlns:r="${REL}"><sheets>${sheets.map((s, i) => `<sheet name="${esc(s.name)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('')}</sheets></workbook>`],
    ['xl/_rels/workbook.xml.rels', `${HEAD}<Relationships xmlns="${PKG}/relationships">${sheets.map((_, i) => `<Relationship Id="rId${i + 1}" Type="${REL}/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join('')}<Relationship Id="rId${sheets.length + 1}" Type="${REL}/styles" Target="styles.xml"/></Relationships>`],
    ['xl/styles.xml', `${HEAD}<styleSheet xmlns="${NS}"><numFmts count="1"><numFmt numFmtId="164" formatCode="dd\\-mm\\-yyyy"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF145886"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf xfId="0"/><xf xfId="0" fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf xfId="0" numFmtId="164" applyNumberFormat="1"/><xf xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`],
    ...sheets.map((s, i) => [`xl/worksheets/sheet${i + 1}.xml`, sheet(s)]),
  ]);
}

function unzip(buf) {
  let e = buf.length - 22;
  while (e >= 0 && buf.readUInt32LE(e) !== 0x06054b50) e--;
  if (e < 0) throw new Error('not a workbook');
  const files = new Map();
  for (let n = buf.readUInt16LE(e + 10), p = buf.readUInt32LE(e + 16); n--;) {
    const method = buf.readUInt16LE(p + 10), size = buf.readUInt32LE(p + 20), len = buf.readUInt16LE(p + 28), at = buf.readUInt32LE(p + 42);
    const start = at + 30 + buf.readUInt16LE(at + 26) + buf.readUInt16LE(at + 28);
    files.set(buf.toString('utf8', p + 46, p + 46 + len), () => {
      const data = buf.subarray(start, start + size);
      return (method ? inflateRawSync(data, { maxOutputLength: 40e6 }) : data).toString('utf8').replace(/(<\/?)[\w.-]+:(?=[a-zA-Z])/g, '$1');
    });
    p += 46 + len + buf.readUInt16LE(p + 30) + buf.readUInt16LE(p + 32);
  }
  return files;
}

const plain = (xml) => [...xml.replace(/<rPh\b[\s\S]*?<\/rPh>/g, '').matchAll(/<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g)].map((m) => unesc(m[1])).join('');

/** First worksheet as rows of values; numbers stay numbers. */
function readXlsx(buf) {
  const files = unzip(buf), need = (name) => files.get(name)?.() ?? '';
  const id = need('xl/workbook.xml').match(/<sheet\b[^>]*\b(?:\w+:)?id="([^"]+)"/)?.[1];
  const rel = [...need('xl/_rels/workbook.xml.rels').matchAll(/<Relationship\b[^>]*>/g)].map((m) => m[0]).find((r) => r.includes(`Id="${id}"`));
  const target = rel?.match(/Target="([^"]+)"/)?.[1] ?? 'worksheets/sheet1.xml';
  const xml = need(target.startsWith('/') ? target.slice(1) : 'xl/' + target);
  if (!xml) throw new Error('no worksheet');
  const shared = [...need('xl/sharedStrings.xml').matchAll(/<si>([\s\S]*?)<\/si>|<si\/>/g)].map((m) => plain(m[1] ?? ''));
  const rows = [];
  let next = 1;
  for (const [, attrs, inner = ''] of xml.matchAll(/<row\b((?:[^>"]|"[^"]*")*?)(?:\/>|>([\s\S]*?)<\/row>)/g)) {
    const number = Number(attrs.match(/\br="(\d+)"/)?.[1] ?? next);
    next = number + 1;
    const cells = [];
    for (const [, a, body = ''] of inner.matchAll(/<c\b((?:[^>"]|"[^"]*")*?)(?:\/>|>([\s\S]*?)<\/c>)/g)) {
      const letters = a.match(/\br="([A-Z]+)/)?.[1];
      const i = letters ? [...letters].reduce((n, ch) => n * 26 + ch.charCodeAt(0) - 64, 0) - 1 : cells.length;
      if (i > 200) continue;
      const type = a.match(/\bt="(\w+)"/)?.[1], v = body.match(/<v[^>]*>([\s\S]*?)<\/v>/)?.[1];
      cells[i] = type === 'inlineStr' ? plain(body) : v == null ? '' : type === 's' ? shared[Number(v)] ?? '' : type && type !== 'n' ? unesc(v) : Number(v);
    }
    rows.push({ number, cells });
  }
  return rows;
}

function readCsv(text) {
  const rows = [];
  let cells = [], cell = '', quoted = false;
  const endRow = () => { cells.push(cell); rows.push({ number: rows.length + 1, cells }); cells = []; cell = ''; };
  text = text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) { if (ch !== '"') cell += ch; else if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false; }
    else if (ch === '"' && cell === '') quoted = true;
    else if (ch === ',') { cells.push(cell); cell = ''; }
    else if (ch === '\n') endRow();
    else cell += ch;
  }
  if (cell !== '' || cells.length) endRow();
  return rows;
}

/** Excel or CSV file to rows of { number, cells }. */
export function readSheet(buf) {
  if (buf.subarray(0, 4).toString('latin1') === '\xd0\xcf\x11\xe0') fail(422, 'This is an old .xls or a password-protected file. Save it as .xlsx without a password.');
  if (buf.subarray(0, 2).toString() !== 'PK') return readCsv(buf.toString('utf8'));
  try { return readXlsx(buf); } catch { return fail(422, 'This file could not be read. Save it from Excel as .xlsx or .csv and try again.'); }
}
