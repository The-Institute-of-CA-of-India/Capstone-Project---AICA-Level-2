/* WO MIS — report export: Excel (.xlsx), PDF and CSV writers with no external libraries */
'use strict';
(function (M) {
  const X = M.xport = {};
  // report = { title, period, cols:[{h,k,t}], rows:[{}], totals:{} | null }
  // t: text | num | int | money | pct | date | status

  const cellText = (c, v) => {
    if (v == null || v === '') return '';
    switch (c.t) {
      case 'num': return M.fq(v);
      case 'int': return M.fq(v, 0);
      case 'money': return M.fq(v, 0);
      case 'pct': return M.fp(v);
      case 'date': return M.fd(v);
      default: return String(v);
    }
  };
  X.cellText = cellText;

  // ---------- CSV ----------
  X.csv = function (rep) {
    const q = s => { s = String(s == null ? '' : s); return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const raw = (c, v) => v == null ? '' : c.t === 'date' ? M.fd(v) : c.t === 'pct' ? (v == null || !isFinite(v) ? '' : M.r2(v)) : ['num', 'int', 'money'].includes(c.t) ? M.r2(M.num(v)) : v;
    const lines = [[M.S.settings.companyName], [rep.title], ['Reporting period: ' + rep.period, 'Generated: ' + M.fdt(Date.now())], [], rep.cols.map(c => c.h + (c.t === 'money' ? ' (Rs)' : c.t === 'pct' ? ' (%)' : ''))];
    rep.rows.forEach(r => lines.push(rep.cols.map(c => raw(c, r[c.k]))));
    if (rep.totals) lines.push(rep.cols.map(c => raw(c, rep.totals[c.k])));
    return new Blob(['﻿' + lines.map(l => l.map(q).join(',')).join('\r\n')], { type: 'text/csv' });
  };

  // ---------- ZIP (store) ----------
  const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  const crc32 = b => { let c = 0xFFFFFFFF; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  X.zip = function (files) { // files: [{name, data:string}]
    const enc = new TextEncoder(), parts = [], central = []; let off = 0;
    const d = new Date(), dt = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate(), tm = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
    files.forEach(f => {
      const name = enc.encode(f.name), data = enc.encode(f.data), crc = crc32(data);
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, 0, true); h.setUint16(10, tm, true); h.setUint16(12, dt, true);
      h.setUint32(14, crc, true); h.setUint32(18, data.length, true); h.setUint32(22, data.length, true); h.setUint16(26, name.length, true); h.setUint16(28, 0, true);
      parts.push(new Uint8Array(h.buffer), name, data);
      const c = new DataView(new ArrayBuffer(46));
      c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true); c.setUint16(10, 0, true); c.setUint16(12, tm, true); c.setUint16(14, dt, true);
      c.setUint32(16, crc, true); c.setUint32(20, data.length, true); c.setUint32(24, data.length, true); c.setUint16(28, name.length, true); c.setUint32(42, off, true);
      central.push(new Uint8Array(c.buffer), name);
      off += 30 + name.length + data.length;
    });
    const csize = central.reduce((s, p) => s + p.length, 0);
    const e = new DataView(new ArrayBuffer(22));
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, csize, true); e.setUint32(16, off, true);
    return new Blob([...parts, ...central, new Uint8Array(e.buffer)], { type: 'application/zip' });
  };

  // ---------- XLSX ----------
  const xe = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '');
  const colName = i => { let s = ''; i++; while (i) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); } return s; };
  const STYLES = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' +
    '<numFmts count="3"><numFmt numFmtId="164" formatCode="#,##0.00"/><numFmt numFmtId="165" formatCode="0.0%"/><numFmt numFmtId="166" formatCode="dd-mm-yyyy"/></numFmts>' +
    '<fonts count="6"><font><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="14"/><color rgb="FF0F2A4A"/><name val="Calibri"/></font><font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><i/><sz val="9"/><color rgb="FF5B6575"/><name val="Calibri"/></font><font><b/><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="12"/><color rgb="FF0F2A4A"/><name val="Calibri"/></font></fonts>' +
    '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF0F2A4A"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE6EAF0"/><bgColor indexed="64"/></patternFill></fill></fills>' +
    '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFC9D0DA"/></left><right style="thin"><color rgb="FFC9D0DA"/></right><top style="thin"><color rgb="FFC9D0DA"/></top><bottom style="thin"><color rgb="FFC9D0DA"/></bottom><diagonal/></border></borders>' +
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="15">' +
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>' + // 0
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>' + // 1 title
    '<xf numFmtId="0" fontId="5" fillId="0" borderId="0" xfId="0" applyFont="1"/>' + // 2 subtitle
    '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>' + // 3 meta
    '<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>' + // 4 header
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>' + // 5 text
    '<xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"/>' + // 6 num
    '<xf numFmtId="3" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"/>' + // 7 money / int
    '<xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"/>' + // 8 pct
    '<xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center"/></xf>' + // 9 date
    '<xf numFmtId="0" fontId="4" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>' + // 10 total text
    '<xf numFmtId="164" fontId="4" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>' + // 11 total num
    '<xf numFmtId="3" fontId="4" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>' + // 12 total money
    '<xf numFmtId="165" fontId="4" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>' + // 13 total pct
    '<xf numFmtId="0" fontId="4" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1"/>' + // 14 status text bold
    '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';

  function sheetXml(rep) {
    const cols = rep.cols, n = cols.length, last = colName(n - 1);
    const rowsXml = [];
    const strCell = (ref, v, s) => '<c r="' + ref + '" t="inlineStr" s="' + s + '"><is><t xml:space="preserve">' + xe(v) + '</t></is></c>';
    const numCell = (ref, v, s) => '<c r="' + ref + '" s="' + s + '"><v>' + v + '</v></c>';
    const generated = M.fdt(Date.now());
    rowsXml.push('<row r="1" ht="20" customHeight="1">' + strCell('A1', M.S.settings.companyName, 1) + '</row>');
    rowsXml.push('<row r="2" ht="17" customHeight="1">' + strCell('A2', rep.title, 2) + '</row>');
    rowsXml.push('<row r="3">' + strCell('A3', 'Reporting period: ' + rep.period + '    |    Generated: ' + generated + '    |    Records: ' + rep.rows.length, 3) + '</row>');
    rowsXml.push('<row r="5" ht="30" customHeight="1">' + cols.map((c, i) => strCell(colName(i) + '5', c.h + (c.t === 'money' ? ' (₹)' : ''), 4)).join('') + '</row>');
    const write = (r, rn, tot) => '<row r="' + rn + '">' + cols.map((c, i) => {
      const ref = colName(i) + rn, v = r[c.k];
      if (v == null || v === '') return tot ? '<c r="' + ref + '" s="10"/>' : '<c r="' + ref + '" s="5"/>';
      switch (c.t) {
        case 'num': return numCell(ref, M.r2(M.num(v)), tot ? 11 : 6);
        case 'int': case 'money': return numCell(ref, Math.round(M.num(v)), tot ? 12 : 7);
        case 'pct': return isFinite(v) ? numCell(ref, M.num(v) / 100, tot ? 13 : 8) : strCell(ref, '—', tot ? 10 : 5);
        case 'date': return tot ? strCell(ref, v, 10) : numCell(ref, M.toUTC(v) / 864e5 + 25569, 9);
        case 'status': return strCell(ref, v, tot ? 10 : 14);
        default: return strCell(ref, v, tot ? 10 : 5);
      }
    }).join('') + '</row>';
    rep.rows.forEach((r, i) => rowsXml.push(write(r, 6 + i, false)));
    if (rep.totals) rowsXml.push(write(rep.totals, 6 + rep.rows.length, true));
    const widths = cols.map(c => { let w = c.h.length * 0.75 + 2; rep.rows.slice(0, 400).forEach(r => { w = Math.max(w, cellText(c, r[c.k]).length + 2); }); return Math.min(c.t === 'text' ? 48 : 20, Math.max(9, w)); });
    const lastRow = 5 + rep.rows.length + (rep.totals ? 1 : 0);
    const ft = xe('&L&8' + M.S.settings.companyName.replace(/&/g, '&&') + ' — ' + rep.title.replace(/&/g, '&&') + '&C&8Page &P of &N&R&8Generated ' + generated);
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">' +
      '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><dimension ref="A1:' + last + Math.max(5, lastRow) + '"/>' +
      '<sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="5" topLeftCell="A6" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>' +
      '<sheetFormatPr defaultRowHeight="15"/><cols>' + widths.map((w, i) => '<col min="' + (i + 1) + '" max="' + (i + 1) + '" width="' + w.toFixed(1) + '" customWidth="1"/>').join('') + '</cols>' +
      '<sheetData>' + rowsXml.join('') + '</sheetData>' +
      (rep.rows.length ? '<autoFilter ref="A5:' + last + (5 + rep.rows.length) + '"/>' : '') +
      (n > 1 ? '<mergeCells count="3"><mergeCell ref="A1:' + last + '1"/><mergeCell ref="A2:' + last + '2"/><mergeCell ref="A3:' + last + '3"/></mergeCells>' : '') +
      '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.6" header="0.3" footer="0.3"/>' +
      '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>' +
      '<headerFooter><oddFooter>' + ft + '</oddFooter></headerFooter></worksheet>';
  }
  X.xlsx = function (reps) {
    if (!Array.isArray(reps)) reps = [reps];
    const names = [];
    const safe = s => { let b = String(s).replace(/[\\\/\?\*\[\]:]/g, ' ').slice(0, 31).trim() || 'Sheet'; let k = b, i = 2; while (names.includes(k)) k = b.slice(0, 28) + ' ' + i++; names.push(k); return k; };
    const sheetNames = reps.map(r => safe(r.sheet || r.title));
    const files = [
      { name: '[Content_Types].xml', data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + reps.map((_, i) => '<Override PartName="/xl/worksheets/sheet' + (i + 1) + '.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>').join('') + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>' },
      { name: '_rels/.rels', data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>' },
      { name: 'docProps/core.xml', data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>' + xe(reps[0].title) + '</dc:title><dc:creator>' + xe(M.S.settings.companyName) + ' MIS</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">' + new Date().toISOString().slice(0, 19) + 'Z</dcterms:created></cp:coreProperties>' },
      { name: 'xl/workbook.xml', data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + sheetNames.map((n, i) => '<sheet name="' + xe(n) + '" sheetId="' + (i + 1) + '" r:id="rId' + (i + 1) + '"/>').join('') + '</sheets><definedNames>' + sheetNames.map((n, i) => '<definedName name="_xlnm.Print_Titles" localSheetId="' + i + '">\'' + xe(n.replace(/'/g, "''")) + '\'!$5:$5</definedName>').join('') + '</definedNames></workbook>' },
      { name: 'xl/_rels/workbook.xml.rels', data: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + reps.map((_, i) => '<Relationship Id="rId' + (i + 1) + '" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet' + (i + 1) + '.xml"/>').join('') + '<Relationship Id="rId' + (reps.length + 1) + '" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>' },
      { name: 'xl/styles.xml', data: STYLES }
    ];
    reps.forEach((r, i) => files.push({ name: 'xl/worksheets/sheet' + (i + 1) + '.xml', data: sheetXml(r) }));
    const z = X.zip(files);
    return new Blob([z], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  };

  // ---------- PDF ----------
  const HW = { R: [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584], B: [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584] };
  const asc = s => String(s == null ? '' : s).replace(/₹/g, 'Rs.').replace(/[−–—]/g, '-').replace(/[·•]/g, '-').replace(/…/g, '...').replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/×/g, 'x').replace(/[^\x20-\x7E]/g, '?');
  const tw = (s, fs, b) => { let w = 0; const t = b ? HW.B : HW.R; for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); w += t[c - 32] || 556; } return w * fs / 1000; };
  const pe = s => s.replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)');
  function wrap(s, w, fs, b, maxLines) {
    s = asc(s); if (!s) return [''];
    const words = s.split(/\s+/), lines = []; let cur = '';
    words.forEach(wd => {
      while (tw(wd, fs, b) > w && wd.length > 1) { // hard-break very long words
        let k = wd.length; while (k > 1 && tw(wd.slice(0, k), fs, b) > w) k--;
        if (cur) { lines.push(cur); cur = ''; } lines.push(wd.slice(0, k)); wd = wd.slice(k);
      }
      const t = cur ? cur + ' ' + wd : wd;
      if (tw(t, fs, b) <= w) cur = t; else { if (cur) lines.push(cur); cur = wd; }
    });
    if (cur) lines.push(cur);
    if (maxLines && lines.length > maxLines) { const l = lines.slice(0, maxLines); let z = l[maxLines - 1]; while (z.length > 1 && tw(z + '...', fs, b) > w) z = z.slice(0, -1); l[maxLines - 1] = z + '...'; return l; }
    return lines;
  }
  const STC = { G: '0.04 0.52 0.16', Y: '0.72 0.48 0.0', R: '0.80 0.18 0.18', B: '0.10 0.39 0.75' };
  X.statusCode = s => { s = String(s || '').toLowerCase(); if (/achieved|on target|updated$|^updated|completed|running|present|ok/.test(s) && !/partial/.test(s)) return 'G'; if (/minimum|pending$|^pending|delayed|critical|breakdown|missing|over|absent/.test(s)) return 'R'; if (/attention|below target|awaiting|partial|hold|warning|idle|approaching|half day/.test(s)) return 'Y'; return 'B'; };

  X.pdf = function (rep0) {
    // very wide reports are split into column groups; the first three (identifying) columns repeat on every group
    const parts = [];
    if (rep0.cols.length > 17) {
      const key = rep0.cols.slice(0, 3), rest = rep0.cols.slice(3), n = Math.ceil(rest.length / 11);
      for (let i = 0; i < n; i++) parts.push(Object.assign({}, rep0, { cols: key.concat(rest.slice(i * 11, (i + 1) * 11)), part: 'Part ' + (i + 1) + ' of ' + n, note: i === n - 1 ? rep0.note : '' }));
    } else parts.push(rep0);
    const big = parts[0].cols.length > 13;
    const PW = big ? 1191 : 842, PH = big ? 842 : 595;
    const pages = [];
    parts.forEach(p => layout(p, PW, PH, pages));
    return assemble(rep0, pages, PW, PH);
  };
  function layout(rep, PW, PH, pages) {
    const cols = rep.cols;
    const mg = 28, avail = PW - mg * 2;
    const right = c => ['num', 'int', 'money', 'pct'].includes(c.t);
    const txt = (c, v) => asc(cellText(c, v));
    let fs = 7.5;
    const natural = f => cols.map(c => {
      const hw = Math.max(...asc(c.h + (c.t === 'money' ? ' (Rs)' : '')).split(' ').map(w => tw(w, f, true)));
      let cw = 0; rep.rows.slice(0, 300).forEach(r => cw = Math.max(cw, tw(txt(c, r[c.k]), f, false)));
      if (rep.totals) cw = Math.max(cw, tw(txt(c, rep.totals[c.k]), f, true));
      return Math.max(hw, Math.min(cw, c.t === 'text' ? 170 : 90), 18) + 6;
    });
    let widths = natural(fs);
    while (widths.reduce((a, b) => a + b, 0) > avail && fs > 5.5) { fs -= 0.5; widths = natural(fs); }
    const sum = widths.reduce((a, b) => a + b, 0);
    widths = widths.map(w => w * avail / sum); // fill the line exactly (shrinks if still too wide; wrapping handles the rest)
    const lh = fs + 2.2;
    let ops = [], y = 0;
    const gen = M.fdt(Date.now());
    const T = (x, yy, s, f, b, color) => ops.push((color || '0.13 0.15 0.19') + ' rg BT /' + (b ? 'F2' : 'F1') + ' ' + f + ' Tf ' + x.toFixed(2) + ' ' + (PH - yy).toFixed(2) + ' Td (' + pe(asc(s)) + ') Tj ET');
    const R = (x, yy, w, h, color) => ops.push(color + ' rg ' + x.toFixed(2) + ' ' + (PH - yy - h).toFixed(2) + ' ' + w.toFixed(2) + ' ' + h.toFixed(2) + ' re f');
    const L = (x1, y1, x2, y2, color, wd) => ops.push(color + ' RG ' + (wd || 0.5) + ' w ' + x1.toFixed(2) + ' ' + (PH - y1).toFixed(2) + ' m ' + x2.toFixed(2) + ' ' + (PH - y2).toFixed(2) + ' l S');
    const hdrLines = cols.map((c, i) => wrap(c.h + (c.t === 'money' ? ' (Rs)' : ''), widths[i] - 5, fs, true, 4));
    const hdrH = Math.max(...hdrLines.map(l => l.length)) * lh + 6;
    function header() {
      R(0, 0, PW, 4, '0.06 0.16 0.29');
      T(mg, 26, M.S.settings.companyName, 13, true, '0.06 0.16 0.29');
      T(mg, 42, rep.title + (rep.part ? '  (' + rep.part + ')' : ''), 10.5, true);
      T(mg, 55, 'Reporting period: ' + rep.period + '    |    Generated: ' + gen + '    |    Records: ' + rep.rows.length, 7.5, false, '0.36 0.40 0.46');
      L(mg, 62, PW - mg, 62, '0.78 0.81 0.86', 0.7);
      y = 70;
      R(mg, y, avail, hdrH, '0.06 0.16 0.29');
      let x = mg;
      cols.forEach((c, i) => { hdrLines[i].forEach((ln, k) => { const w = tw(ln, fs, true); T(right(c) ? x + widths[i] - 3 - w : x + 3, y + 3 + fs + k * lh, ln, fs, true, '1 1 1'); }); x += widths[i]; });
      y += hdrH;
    }
    function newPage() { if (ops.length) pages.push(ops); ops = []; header(); }
    newPage();
    const bottom = PH - 36;
    const drawRow = (r, k, tot) => {
      const cells = cols.map((c, i) => right(c) || c.t === 'date' ? [txt(c, r[c.k])] : wrap(cellText(c, r[c.k]), widths[i] - 5, fs, tot, 3));
      const h = Math.max(...cells.map(l => l.length)) * lh + 4;
      if (y + h > bottom) newPage();
      if (tot) R(mg, y, avail, h, '0.90 0.92 0.94'); else if (k % 2) R(mg, y, avail, h, '0.965 0.972 0.98');
      let x = mg;
      cols.forEach((c, i) => {
        const col = c.t === 'status' && r[c.k] ? STC[X.statusCode(r[c.k])] : null;
        cells[i].forEach((ln, j) => { const w = tw(ln, fs, tot || !!col); T(right(c) ? x + widths[i] - 3 - w : x + 3, y + 2 + fs + j * lh, ln, fs, tot || !!col, col); });
        x += widths[i];
      });
      L(mg, y + h, PW - mg, y + h, '0.86 0.88 0.91', 0.3);
      y += h;
    };
    if (!rep.rows.length) T(mg + 4, y + 16, 'No records for the selected period and filters.', 9, false, '0.36 0.40 0.46');
    rep.rows.forEach((r, k) => drawRow(r, k, false));
    if (rep.totals) drawRow(rep.totals, 0, true);
    if (rep.note) { if (y + 30 > bottom) newPage(); wrap(rep.note, avail, 7.5, false).forEach((ln, i) => T(mg, y + 16 + i * 10, ln, 7.5, false, '0.36 0.40 0.46')); }
    pages.push(ops);
  }
  function assemble(rep, pages, PW, PH) {
    const mg = 28, gen = M.fdt(Date.now());
    let ops;
    const T = (x, yy, s, f, b, color) => ops.push((color || '0.13 0.15 0.19') + ' rg BT /' + (b ? 'F2' : 'F1') + ' ' + f + ' Tf ' + x.toFixed(2) + ' ' + (PH - yy).toFixed(2) + ' Td (' + pe(asc(s)) + ') Tj ET');
    const L = (x1, y1, x2, y2, color, wd) => ops.push(color + ' RG ' + (wd || 0.5) + ' w ' + x1.toFixed(2) + ' ' + (PH - y1).toFixed(2) + ' m ' + x2.toFixed(2) + ' ' + (PH - y2).toFixed(2) + ' l S');
    // footers with page numbers
    const N = pages.length;
    pages.forEach((p, i) => {
      ops = p;
      L(mg, PH - 26, PW - mg, PH - 26, '0.78 0.81 0.86', 0.5);
      T(mg, PH - 15, M.S.settings.companyName + ' - ' + rep.title, 7, false, '0.36 0.40 0.46');
      const pg = 'Page ' + (i + 1) + ' of ' + N; T(PW - mg - tw(pg, 7, false), PH - 15, pg, 7, false, '0.36 0.40 0.46');
      const g = 'Generated ' + gen; T(PW / 2 - tw(g, 7, false) / 2, PH - 15, g, 7, false, '0.36 0.40 0.46');
    });
    // assemble objects
    const objs = [];
    const add = s => { objs.push(s); return objs.length; };
    add('<< /Type /Catalog /Pages 2 0 R >>');
    add('PAGES');
    add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>');
    add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>');
    const kids = [];
    pages.forEach(p => {
      const stream = p.join('\n');
      const cid = add('<< /Length ' + stream.length + ' >>\nstream\n' + stream + '\nendstream');
      kids.push(add('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + PW + ' ' + PH + '] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ' + cid + ' 0 R >>'));
    });
    objs[1] = '<< /Type /Pages /Kids [' + kids.map(k => k + ' 0 R').join(' ') + '] /Count ' + kids.length + ' >>';
    add('<< /Title (' + pe(asc(rep.title)) + ') /Author (' + pe(asc(M.S.settings.companyName)) + ') /Creator (WO MIS Dashboard) >>');
    let out = '%PDF-1.4\n', offs = [];
    objs.forEach((o, i) => { offs.push(out.length); out += (i + 1) + ' 0 obj\n' + o + '\nendobj\n'; });
    const xref = out.length;
    out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' + offs.map(o => String(o).padStart(10, '0') + ' 00000 n \n').join('');
    out += 'trailer\n<< /Size ' + (objs.length + 1) + ' /Root 1 0 R /Info ' + objs.length + ' 0 R >>\nstartxref\n' + xref + '\n%%EOF';
    return new Blob([out], { type: 'application/pdf' }); // content is pure ASCII so string length equals byte length
  };

  // ---------- save ----------
  X.save = async function (filename, blob) {
    let dl = null;
    try { if (window.claude && window.claude.use) dl = await window.claude.use('downloads'); } catch (e) { dl = null; }
    if (dl) {
      try { await dl.save({ filename, data: blob }); M.toast('Saved ' + filename, 'ok'); }
      catch (e) { if (e && e.code === 'declined') M.toast('Download cancelled', 'info'); else if (e && e.code === 'host_unavailable') M.toast('This app view cannot save files — open it in a browser on a computer', 'bad'); else M.toast('Could not save the file (' + (e && e.code || 'error') + ')', 'bad'); }
      return;
    }
    try { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = filename; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000); M.toast('Downloading ' + filename, 'ok'); }
    catch (e) { M.toast('Downloads are not available in this view', 'bad'); }
  };
})(window.M);
