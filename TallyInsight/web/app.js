/* Tally Insight - user interface. Every figure drills down: report -> group -> ledger -> voucher (journal entry). */
'use strict';
const En = window.Engine;
let E = null, META = null, INS = null, CC = null;
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const enc = encodeURIComponent;
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const NF = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const NF0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const z = n => Math.abs(n || 0) < 0.005;
const fA = n => z(n) ? '' : NF.format(Math.abs(n));                       // plain amount
const fS = n => z(n) ? '0.00' : (n < 0 ? '-' : '') + NF.format(Math.abs(n));  // signed
const fDC = n => z(n) ? '' : NF.format(Math.abs(n)) + (n > 0 ? ' Dr' : ' Cr');
const fL = n => { const a = Math.abs(n || 0); const s = n < 0 ? '-' : ''; if (a >= 1e7) return s + (a / 1e7).toFixed(2) + ' Cr'; if (a >= 1e5) return s + (a / 1e5).toFixed(2) + ' L'; return s + NF0.format(a); };
const fD = d => { if (!d) return ''; const [y, m, dd] = d.split('-'); return `${dd}-${MON[+m - 1]}-${y}`; };
const fM = k => { const [y, m] = k.split('-'); return `${MON[+m - 1]}-${y.slice(2)}`; };
const hL = n => '#/ledger/' + enc(n), hG = n => '#/group/' + enc(n), hV = v => '#/voucher/' + v.i;
const aL = n => `<a href="${hL(n)}">${esc(n)}</a>`, aG = n => `<a href="${hG(n)}">${esc(n)}</a>`;
const aV = (v, t) => `<a href="${hV(v)}">${esc(t ?? (v.n || '(no number)'))}</a>`;
function toast(m) { const t = $('#toast'); t.textContent = m; t.style.display = 'block'; clearTimeout(toast.h); toast.h = setTimeout(() => t.style.display = 'none', 3500); }
async function api(path, body) {
  const r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  if (!r.ok && r.status !== 200) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
  return r.json();
}

/* ---------------- generic sortable / exportable table ---------------- */
const TABLES = {}; let tblSeq = 0;
function cellVal(c, r) { return typeof c.v === 'function' ? c.v(r) : r[c.k]; }
function cellHtml(c, r) {
  const v = cellVal(c, r);
  let h;
  switch (c.t) {
    case 'amt': h = fA(v); break; case 'samt': h = z(v) ? '' : fS(v); break; case 'dc': h = fDC(v); break;
    case 'date': h = fD(v); break; case 'int': h = v == null ? '' : NF0.format(v); break;
    case 'pct': h = v == null ? '' : v.toFixed(c.dp ?? 1) + '%'; break; case 'html': h = v ?? ''; break;
    default: h = esc(v);
  }
  if (c.link && h !== '') { const href = c.link(r); if (href) h = `<a href="${href}">${h}</a>`; }
  if (c.neg && typeof v === 'number' && c.neg(v, r)) h = `<span class="neg">${h}</span>`;
  return h;
}
const isNum = c => ['amt', 'samt', 'dc', 'int', 'pct'].includes(c.t);
function table(cols, rows, opt = {}) {
  const id = 't' + (++tblSeq);
  TABLES[id] = { cols, rows, opt, limit: opt.limit || 1500 };
  return `<div class="tblwrap" style="${opt.maxh ? 'max-height:' + opt.maxh : ''}"><div class="tbltools"><span>${opt.title ? `<b style="color:var(--ink)">${esc(opt.title)}</b> &middot; ` : ''}${NF0.format(rows.length)} rows</span><span><button onclick="exportXLSX('${id}')">Export Excel</button> <button onclick="exportCSV('${id}')">CSV</button></span></div>
  <table class="grid" id="${id}"><thead><tr>${cols.map((c, i) => `<th class="${isNum(c) ? 'n' : ''}" onclick="sortTable('${id}',${i})" title="Sort">${esc(c.label)}</th>`).join('')}</tr></thead>
  <tbody>${bodyHtml(id)}</tbody>${opt.total ? footHtml(id) : ''}</table>${moreBtn(id)}</div>`;
}
function bodyHtml(id) {
  const T = TABLES[id]; const rows = T.rows.slice(0, T.limit);
  return rows.map((r, i) => { const href = T.opt.rowLink ? T.opt.rowLink(r) : ''; const cls = T.opt.rowClass ? T.opt.rowClass(r) : '';
    return `<tr${href ? ` data-href="${href}"` : ''}${cls ? ` class="${cls}"` : ''}>${T.cols.map(c => `<td class="${isNum(c) ? 'n' : ''} ${c.cls ? c.cls(r) : ''}">${cellHtml(c, r)}</td>`).join('')}</tr>`; }).join('') || `<tr><td colspan="${T.cols.length}" class="muted" style="text-align:center;padding:18px">Nothing to show</td></tr>`;
}
function footHtml(id) {
  const T = TABLES[id];
  return `<tfoot><tr>${T.cols.map((c, i) => { if (i === 0) return '<td>Total</td>'; if (!['amt', 'samt', 'dc', 'int'].includes(c.t) || c.noTotal) return '<td></td>';
    const s = T.rows.reduce((a, r) => a + (+cellVal(c, r) || 0), 0); return `<td class="n">${c.t === 'dc' ? fDC(s) : c.t === 'int' ? NF0.format(s) : c.t === 'samt' ? fS(s) : fA(s)}</td>`; }).join('')}</tr></tfoot>`;
}
function moreBtn(id) { const T = TABLES[id]; return T.rows.length > T.limit ? `<button class="btn sec more" onclick="showMore('${id}',this)">Show all ${NF0.format(T.rows.length)} rows</button>` : ''; }
window.showMore = (id, b) => { TABLES[id].limit = 1e9; $('#' + id + ' tbody').innerHTML = bodyHtml(id); b.remove(); };
window.sortTable = (id, i) => {
  const T = TABLES[id], c = T.cols[i]; T.dir = T.sortCol === i ? -T.dir : (isNum(c) ? -1 : 1); T.sortCol = i;
  T.rows.sort((a, b) => { let x = cellVal(c, a), y = cellVal(c, b); if (isNum(c)) { x = +x || 0; y = +y || 0; } else { x = String(x ?? '').toLowerCase(); y = String(y ?? '').toLowerCase(); } return x < y ? -T.dir : x > y ? T.dir : 0; });
  $('#' + id + ' tbody').innerHTML = bodyHtml(id);
};
window.exportCSV = id => {
  const T = TABLES[id];
  const q = s => { s = String(s ?? '').replace(/<[^>]+>/g, ''); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const lines = [T.cols.map(c => q(c.label)).join(',')];
  for (const r of T.rows) lines.push(T.cols.map(c => { const v = cellVal(c, r); if (c.t === 'dc') return q(z(v) ? '' : (Math.abs(v).toFixed(2) + (v > 0 ? ' Dr' : ' Cr'))); if (isNum(c)) return v == null ? '' : (+v).toFixed(2); if (c.t === 'date') return q(fD(v)); return q(v); }).join(','));
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = (T.opt.csv || 'report') + '.csv'; a.click();
};
/* ---------------- Excel (.xlsx) export - real workbook, built in the browser, no add-ins ---------------- */
const CRCT = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function crc32(b) { let c = 0xFFFFFFFF; for (let i = 0; i < b.length; i++) c = CRCT[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
function zipBlob(files, type) {
  const te = new TextEncoder(), parts = [], cd = []; let off = 0;
  for (const f of files) {
    const nm = te.encode(f.name), d = te.encode(f.data), c = crc32(d);
    const h = new DataView(new ArrayBuffer(30)); [[0, 0x04034b50, 4], [4, 20, 2], [6, 0x0800, 2], [8, 0, 2], [10, 0, 2], [12, 0x21, 2], [14, c, 4], [18, d.length, 4], [22, d.length, 4], [26, nm.length, 2], [28, 0, 2]].forEach(([o, v, n]) => n === 4 ? h.setUint32(o, v, true) : h.setUint16(o, v, true));
    parts.push(new Uint8Array(h.buffer), nm, d);
    const C = new DataView(new ArrayBuffer(46)); [[0, 0x02014b50, 4], [4, 20, 2], [6, 20, 2], [8, 0x0800, 2], [10, 0, 2], [12, 0, 2], [14, 0x21, 2], [16, c, 4], [20, d.length, 4], [24, d.length, 4], [28, nm.length, 2], [30, 0, 2], [32, 0, 2], [34, 0, 2], [36, 0, 2], [38, 0, 4], [42, off, 4]].forEach(([o, v, n]) => n === 4 ? C.setUint32(o, v, true) : C.setUint16(o, v, true));
    cd.push(new Uint8Array(C.buffer), nm); off += 30 + nm.length + d.length;
  }
  const size = cd.reduce((s, a) => s + a.length, 0); const e = new DataView(new ArrayBuffer(22));
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, size, true); e.setUint32(16, off, true);
  return new Blob([...parts, ...cd, new Uint8Array(e.buffer)], { type });
}
/* sheet = { name, rows: [[cell]], widths: [n], head: rowIndexOfHeader }  cell = value or {v, s}
   styles: 0 text, 1 header, 2 amount, 3 bold amount, 4 title, 5 integer, 6 bold, 7 date, 8 Dr/Cr amount, 9 muted/wrap */
function xlsxBlob(sheets) {
  const x = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, '');
  const col = i => { let s = ''; i++; while (i) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = (i - m - 1) / 26; } return s; };
  const used = new Set();
  sheets.forEach((sh, i) => { let n = (sh.name || 'Sheet' + (i + 1)).replace(/[\[\]:*?\/\\']/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 31) || 'Sheet'; const b = n.slice(0, 27); let k = 2; while (used.has(n.toLowerCase())) n = b + ' ' + k++; used.add(n.toLowerCase()); sh.nm = n; });
  const X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', NS = 'http://schemas.openxmlformats.org';
  const files = [
    { name: '[Content_Types].xml', data: `${X}<Types xmlns="${NS}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${sheets.map((s, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}</Types>` },
    { name: '_rels/.rels', data: `${X}<Relationships xmlns="${NS}/package/2006/relationships"><Relationship Id="rId1" Type="${NS}/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>` },
    { name: 'docProps/core.xml', data: `${X}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:creator>CA Deepak Jain</dc:creator><cp:lastModifiedBy>CA Deepak Jain</cp:lastModifiedBy><dcterms:created xsi:type="dcterms:W3CDTF">${new Date().toISOString().replace(/\.\d+Z$/, 'Z')}</dcterms:created></cp:coreProperties>` },
    { name: 'xl/workbook.xml', data: `${X}<workbook xmlns="${NS}/spreadsheetml/2006/main" xmlns:r="${NS}/officeDocument/2006/relationships"><sheets>${sheets.map((s, i) => `<sheet name="${x(s.nm)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('')}</sheets></workbook>` },
    { name: 'xl/_rels/workbook.xml.rels', data: `${X}<Relationships xmlns="${NS}/package/2006/relationships">${sheets.map((s, i) => `<Relationship Id="rId${i + 1}" Type="${NS}/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join('')}<Relationship Id="rId${sheets.length + 1}" Type="${NS}/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>` },
    { name: 'xl/styles.xml', data: `${X}<styleSheet xmlns="${NS}/spreadsheetml/2006/main"><numFmts count="3"><numFmt numFmtId="164" formatCode="#,##0.00;[Red]-#,##0.00"/><numFmt numFmtId="165" formatCode="dd-mmm-yyyy"/><numFmt numFmtId="166" formatCode="#,##0.00 &quot;Dr&quot;;#,##0.00 &quot;Cr&quot;;&quot;&quot;"/></numFmts>
<fonts count="4"><font><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="14"/><color rgb="FF0B4F8A"/><name val="Calibri"/></font><font><i/><sz val="9"/><color rgb="FF666666"/><name val="Calibri"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFDCECFA"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left/><right/><top style="thin"/><bottom style="double"/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="10"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"><alignment wrapText="1" vertical="center"/></xf><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="164" fontId="1" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1"/><xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1"/><xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>` }
  ];
  sheets.forEach((sh, si) => {
    const rows = sh.rows; let maxC = 0;
    const body = rows.map((r, ri) => { maxC = Math.max(maxC, r.length); return `<row r="${ri + 1}">${r.map((c, ci) => {
      if (c == null || c === '') return ''; const o = (typeof c === 'object') ? c : { v: c }; const ref = col(ci) + (ri + 1);
      if (typeof o.v === 'number' && isFinite(o.v)) return `<c r="${ref}" s="${o.s ?? 2}"><v>${o.v}</v></c>`;
      return `<c r="${ref}" t="inlineStr" s="${o.s ?? 0}"><is><t xml:space="preserve">${x(o.v)}</t></is></c>`; }).join('')}</row>`; }).join('');
    const w = sh.widths || []; const cols = maxC ? `<cols>${Array.from({ length: maxC }, (_, i) => `<col min="${i + 1}" max="${i + 1}" width="${w[i] || 14}" customWidth="1"/>`).join('')}</cols>` : '';
    const h = sh.head; const pane = h != null ? `<sheetViews><sheetView workbookViewId="0"><pane ySplit="${h + 1}" topLeftCell="A${h + 2}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>` : '';
    const last = sh.lastDataRow ?? rows.length - 1;
    const af = h != null && maxC && last > h ? `<autoFilter ref="A${h + 1}:${col(maxC - 1)}${last + 1}"/>` : '';
    files.push({ name: `xl/worksheets/sheet${si + 1}.xml`, data: `${X}<worksheet xmlns="${NS}/spreadsheetml/2006/main">${pane}${cols}<sheetData>${body}</sheetData>${af}</worksheet>` });
  });
  return zipBlob(files, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
}
function download(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000); }
const xDate = d => { if (!d || !/^\d{4}-\d{2}-\d{2}$/.test(d)) return d || ''; const [y, m, dd] = d.split('-').map(Number); return { v: (Date.UTC(y, m - 1, dd) - Date.UTC(1899, 11, 30)) / 86400000, s: 7 }; };
const plain = h => String(h ?? '').replace(/<br\s*\/?>/gi, '; ').replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&middot;/g, '·').replace(/&rsaquo;/g, '>').trim();
function xCell(c, r) {
  const v = cellVal(c, r);
  switch (c.t) {
    case 'amt': return v == null || v === '' ? '' : { v: Math.round((+v || 0) * 100) / 100, s: 2 };
    case 'samt': return v == null || v === '' ? '' : { v: Math.round((+v || 0) * 100) / 100, s: 2 };
    case 'dc': return v == null || z(v) ? '' : { v: Math.round(v * 100) / 100, s: 8 };
    case 'int': return v == null ? '' : { v: +v, s: 5 };
    case 'pct': { const f = Math.pow(10, c.dp ?? 1); return v == null ? '' : { v: Math.round(v * f) / f, s: 2 }; }
    case 'date': return xDate(v);
    case 'html': return plain(v);
    default: return v == null ? '' : (typeof v === 'number' ? { v, s: 2 } : String(v));
  }
}
function sheetFrom(name, title, subLines, cols, rows, opt = {}) {
  const out = [[{ v: title, s: 4 }]]; (subLines || []).filter(Boolean).forEach(l => out.push([{ v: l, s: 9 }])); out.push([]);
  const head = out.length; out.push(cols.map(c => ({ v: c.label, s: 1 })));
  for (const r of rows) out.push(cols.map(c => xCell(c, r)));
  const last = out.length - 1;
  if (opt.total && rows.length) out.push(cols.map((c, i) => { if (i === 0) return { v: 'Total', s: 6 }; if (!['amt', 'samt', 'dc', 'int'].includes(c.t) || c.noTotal) return ''; const s = rows.reduce((a, r) => a + (+cellVal(c, r) || 0), 0); return { v: Math.round(s * 100) / 100, s: c.t === 'dc' ? 8 : 3 }; }));
  const widths = cols.map((c, i) => { const lens = [String(c.label).length, ...rows.slice(0, 200).map(r => { const v = xCell(c, r); return typeof v === 'object' && v ? (v.s === 7 ? 11 : 14) : String(v).length; })]; return Math.min(60, Math.max(9, Math.max(...lens) + 2)); });
  return { name, rows: out, widths, head, lastDataRow: last };
}
const fileSafe = s => String(s || 'report').replace(/[^A-Za-z0-9 _\-]+/g, '_').replace(/\s+/g, '_').slice(0, 80);
window.exportXLSX = id => {
  const T = TABLES[id]; const h1 = $('#view h1'), sub = $('#view .sub');
  const title = T.opt.title || (h1 ? plain(h1.innerHTML) : 'Report');
  const sh = sheetFrom(T.opt.csv || title, title, [E ? E.company : '', sub ? plain(sub.innerHTML) : '', 'Exported ' + new Date().toLocaleString('en-IN')], T.cols, T.rows, { total: T.opt.total });
  download(xlsxBlob([sh]), fileSafe((E ? E.company + '_' : '') + (T.opt.csv || title)) + '.xlsx');
};
document.addEventListener('click', ev => {
  const tr = ev.target.closest('tr[data-href]');
  if (tr && !ev.target.closest('a,button,input')) location.hash = tr.dataset.href;
});

/* ---------------- charts (SVG) ---------------- */
function barChart(labels, series, opt = {}) {
  const W = 900, H = 240, P = { l: 70, r: 10, t: 10, b: 28 };
  const max = Math.max(1, ...series.flatMap(s => s.data.map(v => Math.abs(v))));
  const n = labels.length, gw = (W - P.l - P.r) / Math.max(1, n), bw = Math.max(3, (gw - 8) / series.length);
  const y = v => P.t + (H - P.t - P.b) * (1 - Math.abs(v) / max);
  let svg = `<svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">`;
  for (let i = 0; i <= 4; i++) { const v = max * i / 4, yy = y(v); svg += `<line x1="${P.l}" x2="${W - P.r}" y1="${yy}" y2="${yy}" stroke="#eee"/><text x="${P.l - 6}" y="${yy + 4}" font-size="11" text-anchor="end" fill="#888">${fL(v)}</text>`; }
  labels.forEach((lb, i) => {
    series.forEach((s, j) => { const v = s.data[i] || 0, x = P.l + i * gw + 4 + j * bw, yy = y(v); svg += `<rect x="${x}" y="${yy}" width="${bw - 1}" height="${H - P.b - yy}" fill="${s.color}" ${opt.link ? `style="cursor:pointer" onclick="location.hash='${opt.link(i, j)}'"` : ''}><title>${esc(s.name)} ${esc(lb)}: ${NF.format(v)}</title></rect>`; });
    svg += `<text x="${P.l + i * gw + gw / 2}" y="${H - 8}" font-size="11" text-anchor="middle" fill="#666">${esc(lb)}</text>`;
  });
  return svg + `</svg><div class="legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join('')}</div>`;
}

/* ---------------- routing ---------------- */
function parseHash() {
  const h = location.hash.replace(/^#\/?/, ''); const [p, qs] = h.split('?');
  const parts = (p || 'dashboard').split('/').map(decodeURIComponent);
  const q = Object.fromEntries(new URLSearchParams(qs || ''));
  return { parts, q };
}
function setQuery(q) { const { parts } = parseHash(); const s = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== '' && v != null)).toString(); location.hash = '#/' + parts.map(enc).join('/') + (s ? '?' + s : ''); }
window.setQuery = setQuery;
const ROUTES = {};
function render() {
  const { parts, q } = parseHash();
  document.querySelectorAll('.side a').forEach(a => { const h = a.getAttribute('href'), L = location.hash; a.classList.toggle('on', h.includes('?') ? L === h : (L === h || L.startsWith(h + '/') || (L.startsWith(h + '?') && !document.querySelector(`.side a[href="${L}"]`)))); });
  const view = $('#view');
  if (parts[0] !== 'load' && !E) { if (typeof toast === 'function') toast('No data loaded yet - load it first'); location.hash = '#/load'; return; }
  const fn = ROUTES[parts[0]] || ROUTES.dashboard;
  for (const k in TABLES) delete TABLES[k];
  try { view.innerHTML = fn(parts.slice(1), q) || ''; } catch (e) { console.error(e); view.innerHTML = `<div class="err">Could not build this view: ${esc(e.message)}</div>`; }
  window.scrollTo(0, 0);
  if (fn.after) fn.after(parts.slice(1), q);
}
window.addEventListener('hashchange', render);
const back = () => `<span class="back" onclick="history.back()">&larr; Back</span>`;
function head(title, sub, crumbs) { return `<div class="crumbs">${back()}${crumbs || ''}</div><h1>${title}</h1>${sub ? `<div class="sub">${sub}</div>` : ''}`; }
const period = () => `${fD(E.from)} to ${fD(E.to)}`;
function groupCrumbs(g) { const chain = []; let x = g; while (x && !x.isRoot) { chain.unshift(x); x = x.parentObj; } return `<a href="#/tb">Trial Balance</a> &rsaquo; ` + chain.map(c => aG(c.name)).join(' &rsaquo; '); }

/* ---------------- data loading ---------------- */
async function loadDataset(key) {
  $('#view').innerHTML = '<div class="empty">Opening data...</div>';
  const D = await api('/api/data?key=' + enc(key));
  E = En.build(D); INS = null; CC = null; META = D;
  E.lastDate = E.V.length ? (E.V[E.V.length - 1].d < E.to ? E.V[E.V.length - 1].d : E.to) : E.to;
  await loadMsmeTags();
  localStorage.setItem('ti_key', key);
  $('#ctx').innerHTML = `<b>${esc(D.company)}</b> &middot; ${period()} &middot; ${NF0.format(E.V.length)} vouchers &middot; ${D.source === 'demo' ? 'SAMPLE DATA' : (D.source === 'zoho' ? 'Zoho Books &middot; ' : '') + 'loaded ' + esc(D.loadedAt.replace('T', ' '))}`;
  $('#ledgerList').innerHTML = [...E.L.keys()].sort().map(n => `<option value="${esc(n)}">`).join('') + [...E.G.keys()].filter(n => n !== 'Primary').sort().map(n => `<option value="${esc(n)}">Group</option>`).join('');
}
window.openDataset = async key => { try { await loadDataset(key); location.hash = '#/dashboard'; render(); } catch (e) { toast('Could not open: ' + e.message); } };
const getCC = () => CC || (CC = En.costCentres(E));
$('#gsearch').addEventListener('change', ev => {
  const v = ev.target.value.trim(); if (!v || !E) return; ev.target.value = '';
  if (E.L.has(v)) location.hash = hL(v); else if (E.G.has(v)) location.hash = hG(v);
  else location.hash = '#/daybook?q=' + enc(v);
});

/* ---------------- active source: only Tally or only the connected Zoho Books organisation is shown ---------------- */
let SRC = 'tally', ZOHO = {};
async function readSource() {
  const c = await api('/api/config').catch(() => ({})); SRC = c.data_source === 'zoho' ? 'zoho' : 'tally';
  ZOHO = SRC === 'zoho' ? await api('/api/zoho').catch(() => ({})) : {};
  if (SRC === 'zoho' && !ZOHO.connected) SRC = 'tally';
}
function visibleCache(list) {
  if (SRC === 'zoho') return list.filter(m => m.source === 'zoho' && (m.zohoOrg ? m.zohoOrg === ZOHO.org_id : (!ZOHO.org_name || m.company === ZOHO.org_name + ' (Zoho Books)')));
  return list.filter(m => m.source !== 'zoho');
}
async function openActive(goDash) {
  await readSource();
  const list = visibleCache(await api('/api/cache').catch(() => []));
  const key = localStorage.getItem('ti_key'); const pick = list.find(m => m.key === key) || list[0];
  E = null; META = null; $('#ctx').innerHTML = 'No data loaded';
  if (pick) { try { await loadDataset(pick.key); } catch (e) { console.error(e); } }
  document.body.classList.toggle('src-zoho', SRC === 'zoho');
  if (goDash) { location.hash = E ? '#/dashboard' : '#/load'; render(); }
}
window.switchSource = async s => {
  const r = await api('/api/source', { source: s }).catch(e => ({ ok: false, error: e.message }));
  if (!r.ok) return toast(r.error);
  toast(s === 'zoho' ? 'Zoho Books is now the active source - Tally is no longer contacted' : 'Tally is now the active source');
  await openActive(true);
};
ROUTES.load = () => {
  const today = new Date(); const fy = today.getMonth() >= 3 ? today.getFullYear() : today.getFullYear() - 1;
  if (SRC === 'zoho') return `<h1>Load data from Zoho Books</h1><div class="sub">Zoho Books is the active source: only this organisation is shown and Tally is not contacted. <button class="btn sec" onclick="switchSource('tally')">Switch to Tally</button></div>
  ${!E ? '<div class="err"><b>No Zoho Books data is loaded yet</b>, so every menu brings you back to this screen. Click <b>Load from Zoho Books</b> below; the reports open once the load finishes.</div>' : ''}
  <div class="grid2"><div class="card"><h2 style="margin-top:0">Zoho Books</h2><div id="zoho" class="muted">Checking...</div><div id="prog" style="display:none"><div class="prog"><div id="pbar" style="width:0"></div></div><div class="log" id="plog"></div></div></div>
  <div class="card"><h2 style="margin-top:0">Previously loaded data (this organisation)</h2><div id="cachelist" class="muted">Loading...</div></div></div>`;
  const html = `<h1>Load data from Tally</h1><div class="sub">Tally must be running on the Tally PC with the company open and Connectivity (ODBC/HTTP server) enabled.</div>
  <div class="grid2"><div class="card"><h2 style="margin-top:0">1. Tally connection</h2>
    <div class="filters"><label>Tally PC (host / IP)<input id="th" value="localhost"></label><label>Port<input id="tp" value="9000" style="min-width:80px"></label>
    <button class="btn pri" onclick="saveConn()">Save &amp; find companies</button></div><div id="connmsg"></div>
    <h2>2. Company and period</h2>
    <div class="filters"><label>Company<select id="co" style="min-width:260px"><option value="">(find companies first)</option></select></label>
    <label>From<input type="date" id="fd" value="${fy}-04-01"></label><label>To<input type="date" id="td" value="${today.toISOString().slice(0, 10)}"></label>
    <button class="btn pri" id="lbtn" onclick="loadTally()">Load from Tally</button></div>
    <label style="display:block;margin:-4px 0 10px"><input type="checkbox" id="chkbal"> Also read Tally closing balances to cross-check (slower on large companies)</label>
    <div class="note">Tip: for accurate bill-wise ageing load from the date the books begin. Large companies are read month by month; this can take a few minutes the first time. Data is cached so later opens are instant.</div>
    <div id="prog" style="display:none"><div class="prog"><div id="pbar" style="width:0"></div></div><div class="log" id="plog"></div></div></div>
  <div class="card"><h2 style="margin-top:0">Zoho Books</h2><div id="zoho" class="muted">Checking...</div></div>
  <div class="card"><h2 style="margin-top:0">Previously loaded data (cached)</h2><div id="cachelist" class="muted">Loading...</div>
    <h2>Try it with sample data</h2><p class="muted">No Tally handy? Load a realistic sample company to explore every report.</p>
    <button class="btn sec" onclick="loadDemo()">Load sample company</button></div>
  ${zexpCard()}</div>`;
  return html;
};
ROUTES.load.after = async () => {
  if (SRC !== 'zoho') try { const c = await api('/api/config'); $('#th').value = c.tally_host; $('#tp').value = c.tally_port; } catch (e) { }
  const list = visibleCache(await api('/api/cache').catch(() => []));
  $('#cachelist').innerHTML = list.length ? `<table class="grid"><thead><tr><th>Company</th><th>Period</th><th class="n">Vouchers</th><th>Loaded</th><th></th></tr></thead><tbody>${list.map(m => `<tr><td>${esc(m.company)}${m.source === 'demo' ? ' <span class="badge b-info">sample</span>' : m.source === 'zoho' ? ' <span class="badge b-info">Zoho</span>' : ''}</td><td>${fD(m.from)} - ${fD(m.to)}</td><td class="n">${NF0.format(m.vouchers)}</td><td>${esc((m.loadedAt || '').replace('T', ' '))}</td><td><button class="btn pri" onclick="openDataset('${esc(m.key)}')">Open</button></td></tr>`).join('')}</tbody></table>` : 'Nothing cached yet.';
  if (SRC !== 'zoho') findCompanies(true); zohoPanel();
};
/* ---------------- Export for Zoho Books: CSV import files built from the open Tally company ---------------- */
function zexpCard() {
  if (!META || META.source === 'zoho' || META.source === 'demo') return `<div class="card"><h2 style="margin-top:0">Export for Zoho Books</h2><p class="muted">Open a Tally company (Previously loaded data &gt; Open) to create Zoho Books import files from it.</p></div>`;
  const f = META.from; const t0 = new Date(f + 'T00:00:00'); t0.setMonth(t0.getMonth() + 3); t0.setDate(t0.getDate() - 1);
  const t = [t0.getFullYear(), String(t0.getMonth() + 1).padStart(2, '0'), String(t0.getDate()).padStart(2, '0')].join('-');
  const to = t < META.to ? t : META.to;
  return `<div class="card"><h2 style="margin-top:0">Export for Zoho Books</h2>
  <p class="muted">Creates ready-to-import Zoho Books files from <b>${esc(META.company)}</b>: chart of accounts, customers, vendors, opening balances and every voucher as a manual journal. Nothing is sent to Zoho - you upload the files yourself.</p>
  <div class="filters"><label>From<input type="date" id="zxf" value="${f}" min="${META.from}" max="${META.to}"></label><label>To<input type="date" id="zxt" value="${to}" min="${META.from}" max="${META.to}"></label></div>
  <label style="display:block;margin:4px 0"><input type="checkbox" id="zxd" checked> Disguise customer, vendor and cost centre names, GSTIN and PAN (recommended for client data)</label>
  <div class="filters"><button class="btn sec" onclick="zexp(true)">Preview</button><button class="btn pri" onclick="zexp(false)">Export for Zoho</button></div><div id="zxmsg"></div></div>`;
}
window.zexp = async preview => {
  const q = `/api/export_zoho?key=${enc(META.key || localStorage.getItem('ti_key'))}&from=${$('#zxf').value}&to=${$('#zxt').value}&disguise=${$('#zxd').checked ? 1 : 0}`;
  if (!preview) { location.href = q; $('#zxmsg').innerHTML = '<div class="note">Download started. A copy is also saved in the app folder under <b>zoho_export</b>. Open <b>00_READ_ME_FIRST.txt</b> inside the zip for the upload steps.</div>'; return; }
  try {
    const r = await api(q + '&info=1');
    $('#zxmsg').innerHTML = `<div class="note">${NF0.format(r.accounts)} accounts, ${NF0.format(r.customers)} customers, ${NF0.format(r.vendors)} vendors, ${NF0.format(r.openingRows)} opening balances as at ${fD(r.obDate)}, ${NF0.format(r.vendorPayments || 0)} vendor payments, ${NF0.format(r.customerReceipts || 0)} customer receipts, ${NF0.format(r.expenses || 0)} direct expenses, ${NF0.format(r.vouchers)} manual journals (${NF0.format(r.journalLines)} lines) in ${r.months.length} monthly file(s), ${NF0.format(r.costCentres)} cost centres. ${r.disguised ? 'Names, GSTIN and PAN are disguised.' : '<b>Real names will be exported.</b>'}</div>`;
  } catch (e) { $('#zxmsg').innerHTML = `<div class="err">${esc(e.message)}</div>`; }
};
/* ---------------- Zoho Books connection (read-only) ---------------- */
async function zohoPanel(msg) {
  const box = $('#zoho'); if (!box) return;
  const z = await api('/api/zoho').catch(e => ({ error: e.message }));
  if (z.error) { box.innerHTML = `<div class="err">${esc(z.error)}</div>`; return; }
  const today = new Date(); const fy = today.getMonth() >= 3 ? today.getFullYear() : today.getFullYear() - 1;
  const dcs = Object.entries(z.dcs || { in: 'India (.in)' }).map(([k, v]) => `<option value="${k}"${k === (z.dc || 'in') ? ' selected' : ''}>${esc(v)}</option>`).join('');
  if (!z.connected) {
    box.classList.remove('muted');
    box.innerHTML = `${msg || ''}<ol class="steps" style="padding-left:18px;margin:4px 0 10px">
      <li>In the Zoho API Console (Self Client) open <b>Generate Code</b> and paste exactly this into <b>Scope</b>:<br><input readonly value="${esc(z.scopes)}" style="width:100%;font-family:monospace" onclick="this.select()"></li>
      <li>Time Duration <b>10 minutes</b>, Scope Description <b>Tally Insight</b>, click <b>Create</b>, choose Zoho Books and your organisation if asked, and copy the code.</li>
      <li>Fill in below and click <b>Connect</b> (within the 10 minutes).</li></ol>
      <div class="filters"><label>Data centre<select id="zdc">${dcs}</select></label>
      <label>Organization ID (optional)<input id="zorg" placeholder="e.g. 60012345678" style="min-width:150px"></label></div>
      <div class="filters"><label>Client ID<input id="zcid" style="min-width:260px" autocomplete="off"></label>
      <label>Client Secret<input id="zsec" type="password" style="min-width:220px" autocomplete="off"></label></div>
      <div class="filters"><label>Code<input id="zcode" style="min-width:320px" autocomplete="off"></label>
      <button class="btn pri" id="zbtn" onclick="zohoConnect()">Connect</button></div>
      <div class="note">Read-only: the app can only read accounts, transactions and contacts - it cannot change anything in Zoho. The key is saved only in this app's folder (zoho.json).</div>`;
    return;
  }
  if (SRC !== 'zoho') { box.classList.remove('muted'); box.innerHTML = `${msg || ''}<div><span class="badge b-ok">Connected</span> ${esc(z.org_name || z.org_id)}</div><p class="muted">Tally is the active source. Switching shows only the Zoho Books organisation and stops contacting Tally.</p><button class="btn pri" onclick="switchSource('zoho')">Switch to Zoho Books</button> <a href="javascript:zohoDisconnect()">Disconnect</a>`; return; }
  const orgs = z.orgs || [];
  const orgSel = orgs.length ? `<select id="zorgsel" onchange="zohoOrg()">${orgs.map(o => `<option value="${esc(o.id)}"${o.id === z.org_id ? ' selected' : ''}>${esc(o.name)} (${esc(o.id)})</option>`).join('')}</select>`
    : `<input id="zorgid" value="${esc(z.org_id)}" placeholder="Organization ID" onchange="zohoOrg()">`;
  box.classList.remove('muted');
  box.innerHTML = `${msg || ''}<div><span class="badge b-ok">Connected</span> ${esc((z.dcs || {})[z.dc] || z.dc)} &middot; since ${esc((z.connectedAt || '').replace('T', ' '))}</div>
    <div class="filters" style="margin-top:8px"><label>Organisation${orgSel}</label></div>
    <div class="filters"><label>From<input type="date" id="zfd" value="${fy}-04-01"></label><label>To<input type="date" id="ztd" value="${today.toISOString().slice(0, 10)}"></label>
    <button class="btn pri" id="zload" onclick="zohoLoad()">Load from Zoho Books</button></div>
    <label style="display:block;margin:-4px 0 10px"><input type="checkbox" id="zfull"> Full reload (read every account from the start). Leave unticked for a quick refresh: only the last 30 days and only accounts in use are read again.</label>
    <div class="note">Free plan allows 1,000 Zoho calls a day; a small company needs roughly one call per account used plus one per 200 transactions. <a href="javascript:zohoDisconnect()">Disconnect Zoho Books</a> (to reconnect with new permissions)</div>`;
}
window.zohoConnect = async () => {
  const b = { dc: $('#zdc').value, client_id: $('#zcid').value, client_secret: $('#zsec').value, code: $('#zcode').value, org_id: $('#zorg').value };
  $('#zbtn').disabled = true; $('#zbtn').textContent = 'Connecting...';
  const r = await api('/api/zoho/connect', b).catch(e => ({ ok: false, error: e.message }));
  if (!r.ok) { $('#zbtn').disabled = false; $('#zbtn').textContent = 'Connect'; toast(r.error); const m = document.createElement('div'); m.className = 'err'; m.textContent = r.error; $('#zoho').prepend(m); return; }
  await openActive(false); location.hash = '#/load'; render();
  if (!r.org_id) zohoPanel(`<div class="err">Connected, but the organisation list could not be read${r.orgNote ? ' (' + esc(r.orgNote) + ')' : ''}. Type your Organization ID below.</div>`);
};
window.zohoOrg = async () => { const s = $('#zorgsel'); const id = s ? s.value : $('#zorgid').value; await api('/api/zoho/org', { org_id: id, org_name: s ? s.options[s.selectedIndex].text.replace(/ \(\d+\)$/, '') : '' }); toast('Organisation saved'); ZOHO = await api('/api/zoho').catch(() => ZOHO); };
window.zohoLoad = async () => { if ($('#zorgid')) await window.zohoOrg(); else if ($('#zorgsel')) await window.zohoOrg(); runLoad({ source: 'zoho', from: $('#zfd').value, to: $('#ztd').value, full: $('#zfull').checked }); };
window.zohoDisconnect = async () => { if (!confirm('Disconnect Zoho Books? Loaded data stays; you will need a new code to connect again.')) return; await api('/api/zoho/disconnect', {}); await openActive(false); location.hash = '#/load'; render(); };
async function findCompanies(silent) {
  const m = $('#connmsg'); if (!m) return; m.innerHTML = '<span class="muted">Contacting Tally...</span>';
  const r = await api('/api/companies').catch(e => ({ ok: false, error: e.message }));
  if (!r.ok) { m.innerHTML = silent ? `<div class="muted">Tally not reachable right now: ${esc(r.error)}</div>` : `<div class="err">${esc(r.error)}</div>`; return; }
  $('#co').innerHTML = r.companies.map(c => `<option value="${esc(c.name)}" data-bf="${c.booksFrom || ''}">${esc(c.name)}${c.booksFrom ? ' (books from ' + fD(c.booksFrom) + ')' : ''}</option>`).join('') || '<option value="">No company open in Tally</option>';
  m.innerHTML = `<span class="badge b-ok">Connected</span> ${r.companies.length} open compan${r.companies.length === 1 ? 'y' : 'ies'} found.`;
}
window.saveConn = async () => { await api('/api/config', { tally_host: $('#th').value, tally_port: $('#tp').value }); findCompanies(false); };
async function runLoad(body) {
  $('#prog').style.display = 'block'; $('#lbtn') && ($('#lbtn').disabled = true);
  const poll = setInterval(async () => { const p = await api('/api/progress').catch(() => null); if (p && $('#pbar')) { $('#pbar').style.width = p.pct + '%'; $('#plog').textContent = p.log.join('\n'); $('#plog').scrollTop = 1e6; } }, 700);
  const r = await api('/api/load', body).catch(e => ({ ok: false, error: e.message }));
  clearInterval(poll); $('#lbtn') && ($('#lbtn').disabled = false);
  if (!r.ok) { $('#plog').textContent += '\n' + r.error; toast(r.error); return; }
  await window.openDataset(r.meta.key);
}
window.loadTally = () => { const co = $('#co').value; if (!co) return toast('Select a company first'); runLoad({ company: co, from: $('#fd').value, to: $('#td').value, skipBalances: !$('#chkbal').checked }); };
window.loadDemo = () => { $('#prog') && ($('#prog').style.display = 'block'); runLoad({ demo: true }); };

/* ---------------- month coverage: flags months Tally did not return, with a one-click re-read ---------------- */
function monthCoverage() {
  if (!E || META.source === 'demo' || META.source === 'zoho') return [];
  const cnt = {}; E.V.forEach(v => { const k = v.d.slice(0, 7); cnt[k] = (cnt[k] || 0) + 1; });
  const st = {}; (META.monthStatus || []).forEach(m => st[m.month] = m);
  const out = []; let [y, m] = E.from.slice(0, 7).split('-').map(Number); const endK = E.to.slice(0, 7);
  for (let k = E.from.slice(0, 7); k <= endK; ) {
    const s = st[k]; const n = cnt[k] || 0;
    const trailing = E.lastDate && k > E.lastDate.slice(0, 7) && (!s || s.status === 'empty');   // months after the last entry in Tally - nothing posted yet
    if (!trailing && (s ? ['failed', 'partial'].includes(s.status) || !n : !n)) out.push({ month: k, n, status: s ? s.status : 'unknown', note: s ? s.note : 'No vouchers in this month (loaded by an older version, reason not recorded)' });
    m++; if (m > 12) { m = 1; y++; } k = `${y}-${String(m).padStart(2, '0')}`;
  }
  return out;
}
function coverageBanner() {
  const c = monthCoverage(); if (!c.length) return '';
  const lab = { failed: 'Tally did not return this month', partial: 'some days missing', empty: 'Tally reports no vouchers', unknown: 'no vouchers loaded' };
  return `<div class="err" id="covban"><b>Check these months:</b> the reports below have no (or incomplete) vouchers for them.
  <table class="grid" style="margin:8px 0;background:#fff"><thead><tr><th>Month</th><th class="n">Vouchers</th><th>Status</th><th>Detail</th><th></th></tr></thead><tbody>
  ${c.map(x => `<tr><td>${fM(x.month)}</td><td class="n">${x.n}</td><td>${lab[x.status] || x.status}</td><td class="muted">${esc(x.note || '')}</td><td><button class="btn sec" onclick="refetchMonth('${x.month}')">Re-read from Tally</button></td></tr>`).join('')}</tbody></table>
  <button class="btn pri" onclick="refetchMonth('${c.map(x => x.month).join(',')}')">Re-read all ${c.length} month${c.length > 1 ? 's' : ''}</button>
  <span class="muted">If Tally's own Day Book also shows nothing for a month, it genuinely has no entries.</span><div class="log" id="covlog" style="display:none"></div></div>`;
}
window.refetchMonth = async months => {
  const list = months.split(','); const key = localStorage.getItem('ti_key');
  const lg = $('#covlog'); if (lg) { lg.style.display = 'block'; lg.textContent = 'Contacting Tally...'; }
  document.querySelectorAll('#covban button').forEach(b => b.disabled = true);
  const poll = setInterval(async () => { const p = await api('/api/progress').catch(() => null); if (p && $('#covlog')) { $('#covlog').textContent = p.log.join('\n'); $('#covlog').scrollTop = 1e6; } }, 800);
  let fail = '';
  for (const mo of list) {
    const [y, m] = mo.split('-').map(Number); const last = new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
    const r = await api('/api/load', { refetchKey: key, from: mo + '-01', to: last }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) { fail = r.error; break; }
  }
  clearInterval(poll);
  if (fail) { toast(fail); if ($('#covlog')) $('#covlog').textContent += '\n' + fail; document.querySelectorAll('#covban button').forEach(b => b.disabled = false); return; }
  const h = location.hash; await loadDataset(key); location.hash = h; render(); toast('Re-read complete');
};

/* ---------------- dashboard ---------------- */
ROUTES.dashboard = () => {
  const F = E.fin, ins = getIns();
  const deb = E.debtors.reduce((s, l) => s + l.cl, 0), cred = -E.creditors.reduce((s, l) => s + l.cl, 0);
  const cash = E.cash.reduce((s, l) => s + l.cl, 0), bank = E.bank.reduce((s, l) => s + l.cl, 0);
  const k = (l, v, s, h) => `<div class="kpi" onclick="location.hash='${h}'"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s || ''}</div></div>`;
  const sales = monthlyGroup('Sales Accounts', -1), purch = monthlyGroup('Purchase Accounts', 1);
  const high = ins.filter(i => i.rows.length && i.severity === 'high');
  const topD = E.debtors.filter(l => l.cl > 0).sort((a, b) => b.cl - a.cl).slice(0, 8);
  const topC = E.creditors.filter(l => l.cl < 0).sort((a, b) => a.cl - b.cl).slice(0, 8);
  return `<h1>Dashboard</h1><div class="sub">${esc(E.company)} &middot; ${period()}</div>
  ${E.V.length ? coverageBanner() : ''}
  ${META && META.zohoNote ? `<div class="err">${esc(META.zohoNote)}</div>` : ''}
  ${!E.V.length ? '<div class="err"><b>No vouchers are loaded</b> for this company and period, so every report shows only ledger balances. Reload from <a href="#/load">Load / Refresh data</a>.</div>' : ''}
  ${META.balances && !/^(tally|opening)/.test(META.balances) ? `<div class="note">Closing balances were ${META.balances === 'partial' ? 'partly ' : ''}calculated from opening balances + Day Book${META.openingFromMaster ? '' : ' and the period starts after the books begin, so some balances may be incomplete - reload from ' + fD(META.booksFrom)}.</div>` : ''}
  ${META.source === 'demo' ? '<div class="note">You are viewing <b>sample data</b>. Use <a href="#/load">Load / Refresh data</a> to connect your Tally company.</div>' : ''}
  <div class="kpis">${(() => { const di = E.G.get('Direct Incomes'); const d = di ? -(di.dr - di.cr) : 0; return F.sales || !d ? k('Sales', fL(F.sales), 'Sales Accounts', hG('Sales Accounts')) : k('Direct income', fL(d), 'Direct Incomes (no Sales Accounts)', hG('Direct Incomes')); })()}${k('Purchases', fL(F.purchases), 'Purchase Accounts', hG('Purchase Accounts'))}
  ${k('Gross profit', fL(F.GP), F.sales ? (F.GP / F.sales * 100).toFixed(1) + '% of sales' : '', '#/pl')}${k('Net profit', fL(F.NP), F.sales ? (F.NP / F.sales * 100).toFixed(1) + '% of sales' : '', '#/pl')}
  ${k('Receivables', fL(deb), E.debtors.length + ' debtors', '#/parties/debtors')}${k('Payables', fL(cred), E.creditors.length + ' creditors', '#/parties/creditors')}
  ${k('Cash in hand', fL(cash), E.cash.length + ' ledger(s)', '#/cashbank')}${k('Bank balance', fL(bank), E.bank.length + ' account(s)', '#/cashbank')}
  ${k('Vouchers', NF0.format(E.V.length), E.excluded.length ? E.excluded.length + ' cancelled/optional excluded' : '', '#/daybook')}${k('Exceptions', ins.filter(i => i.rows.length).length, high.length + ' high priority', '#/insights')}</div>
  <div class="card"><b>Monthly sales vs purchases</b> <span class="muted">(click a bar to open that month's register)</span>${barChart(E.months.map(fM), [{ name: 'Sales', color: '#1f7fd0', data: sales }, { name: 'Purchases', color: '#1e9e4a', data: purch }], { link: (i, j) => `#/registers/${j ? 'Purchase' : 'Sales'}?m=${E.months[i]}` })}</div>
  ${high.length ? `<div class="card"><b>High-priority findings</b><div class="ins" style="margin-top:8px">${high.map(insCard).join('')}</div></div>` : ''}
  <div class="grid2">${table([{ k: 'name', label: 'Top debtors', link: r => hL(r.name) }, { k: 'cl', label: 'Balance', t: 'dc' }], topD, { rowLink: r => hL(r.name), title: 'Top receivables', csv: 'top_debtors' })}
  ${table([{ k: 'name', label: 'Top creditors', link: r => hL(r.name) }, { k: 'cl', label: 'Balance', t: 'dc' }], topC, { rowLink: r => hL(r.name), title: 'Top payables', csv: 'top_creditors' })}</div>`;
};
function monthlyGroup(name, sign) { const g = E.G.get(name); if (!g) return E.months.map(() => 0); const m = En.monthly(E, En.groupLedgers(g)); return m.map(r => sign * r.net); }

/* ---------------- day book & vouchers ---------------- */
ROUTES.daybook = (p, q) => {
  const from = q.from || E.from, to = q.to || E.to, type = q.type || '', s = (q.q || '').toLowerCase(), min = +q.min || 0;
  const types = [...new Set(E.V.map(v => v.t))].sort();
  const rows = E.V.filter(v => v.d >= from && v.d <= to && (!type || v.t === type) && v.amt >= min &&
    (!s || (v.n || '').toLowerCase().includes(s) || (v.p || '').toLowerCase().includes(s) || (v.r || '').toLowerCase().includes(s) || v.e.some(e => e.l.toLowerCase().includes(s))));
  return head('Day Book', `${fD(from)} to ${fD(to)} &middot; click any voucher to see the journal entry`) +
    `<div class="filters"><label>From<input type="date" value="${from}" onchange="setQuery({...parseQ(),from:this.value})"></label>
    <label>To<input type="date" value="${to}" onchange="setQuery({...parseQ(),to:this.value})"></label>
    <label>Voucher type<select onchange="setQuery({...parseQ(),type:this.value})"><option value="">All</option>${types.map(t => `<option ${t === type ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
    <label>Search (no., party, ledger, narration)<input value="${esc(q.q || '')}" onchange="setQuery({...parseQ(),q:this.value})"></label>
    <label>Min amount<input type="number" value="${q.min || ''}" onchange="setQuery({...parseQ(),min:this.value})" style="min-width:100px"></label></div>` +
    voucherTable(rows, 'daybook');
};
window.parseQ = () => parseHash().q;
function voucherTable(rows, csv, extra) {
  return table([{ k: 'd', label: 'Date', t: 'date' }, { label: 'Particulars', v: v => v.p || (v.e[0] && v.e[0].l) || '' }, { k: 't', label: 'Vch Type' }, { k: 'n', label: 'Vch No.' },
  ...(extra || []), { label: 'Debit / Amount', k: 'amt', t: 'amt' }, { label: 'Narration', v: v => (v.r || '').slice(0, 90) }], rows, { rowLink: hV, total: true, csv });
}
ROUTES.voucher = (p) => {
  const v = E.vById.get(p[0]); if (!v) return '<div class="err">Voucher not found</div>';
  const prev = E.V[v.i - 1], next = E.V[v.i + 1];
  const rows = [];
  for (const e of v.e) {
    rows.push(`<tr class="grp"><td>${aL(e.l)}</td><td class="muted">${aG(e.L.group.name)}</td><td class="n">${e.a > 0 ? fA(e.a) : ''}</td><td class="n">${e.a < 0 ? fA(e.a) : ''}</td></tr>`);
    for (const b of e.b || []) rows.push(`<tr class="sub"><td class="ind1">Bill: ${esc(b.t)} ${esc(b.n)}</td><td></td><td class="n">${b.a > 0 ? fA(b.a) : ''}</td><td class="n">${b.a < 0 ? fA(b.a) : ''}</td></tr>`);
    for (const c of e.c || []) rows.push(`<tr class="sub"><td class="ind1">Cost centre: <a href="#/cc/${enc(c.n)}">${esc(c.n)}</a>${c.k ? ' <span class="muted">(' + esc(c.k) + ')</span>' : ''}</td><td></td><td class="n">${c.a > 0 ? fA(c.a) : ''}</td><td class="n">${c.a < 0 ? fA(c.a) : ''}</td></tr>`);
  }
  const dr = v.e.reduce((s, e) => s + (e.a > 0 ? e.a : 0), 0), cr = v.e.reduce((s, e) => s + (e.a < 0 ? -e.a : 0), 0);
  return head(`${esc(v.t)} voucher ${esc(v.n || '')}`, `${fD(v.d)} &middot; journal entry view`, `<a href="#/daybook?from=${v.d}&to=${v.d}">Day Book ${fD(v.d)}</a>`) +
    `<div class="card vhead"><div><span>Date</span>${fD(v.d)}</div><div><span>Voucher type</span>${esc(v.t)} <span class="muted">(${esc(v.bt)})</span></div><div><span>Voucher no.</span>${esc(v.n || '-')}</div>
    <div><span>Party</span>${v.p ? aL(v.p) : '-'}</div><div><span>Reference</span>${esc(v.ref || '-')}</div><div><span>Status</span>${Math.abs(v.diff) > 0.01 ? '<span class="badge b-high">Unbalanced ' + fS(v.diff) + '</span>' : '<span class="badge b-ok">Balanced</span>'}</div></div>
    <div class="tblwrap"><table class="grid"><thead><tr><th>Particulars (ledger)</th><th>Group</th><th class="n">Debit</th><th class="n">Credit</th></tr></thead><tbody>${rows.join('')}</tbody>
    <tfoot><tr><td>Total</td><td></td><td class="n">${fA(dr)}</td><td class="n">${fA(cr)}</td></tr></tfoot></table></div>
    <div class="card"><span class="muted">Narration:</span> ${esc(v.r || '(none)')}</div>
    <div>${prev ? `<a class="btn sec" href="${hV(prev)}">&larr; Previous voucher</a>` : ''} ${next ? `<a class="btn sec" href="${hV(next)}">Next voucher &rarr;</a>` : ''}</div>`;
};

/* ---------------- ledger & group ---------------- */
ROUTES.ledger = (p, q) => {
  const l = E.L.get(p[0]); if (!l) return '<div class="err">Ledger not found</div>';
  const m = q.m || '';
  const ents = l.entries.filter(x => !m || x.v.d.slice(0, 7) === m);
  let bal = m ? l.op + l.entries.filter(x => x.v.d.slice(0, 7) < m).reduce((s, x) => s + x.e.a, 0) : l.op;
  const opening = bal;
  const rows = ents.map(x => { bal += x.e.a; return { v: x.v, d: x.v.d, part: En.contraName(x.v, x.e), t: x.v.t, n: x.v.n, dr: x.e.a > 0 ? x.e.a : 0, cr: x.e.a < 0 ? -x.e.a : 0, bal, nar: x.v.r || '' }; });
  const mon = En.monthly(E, l);
  const party = E.debtors.includes(l) ? 'debtors' : E.creditors.includes(l) ? 'creditors' : '';
  return head(`Ledger: ${esc(l.name)}`, `${m ? 'Month ' + fM(m) : period()} &middot; Opening ${fDC(opening) || '0.00'} &middot; Closing ${fDC(bal) || '0.00'}${party ? ` &middot; <a href="#/agedetail/${party}/${enc(l.name)}">Ageing of this party</a>` : ''}`, groupCrumbs(l.group)) +
    `<div class="grid2"><div>${table([{ k: 'month', label: 'Month', v: r => fM(r.month), link: r => hL(l.name) + '?m=' + r.month }, { k: 'dr', label: 'Debit', t: 'amt' }, { k: 'cr', label: 'Credit', t: 'amt' }, { k: 'cl', label: 'Closing', t: 'dc' }], mon, { title: 'Monthly summary (click a month)', rowLink: r => hL(l.name) + '?m=' + r.month, csv: 'monthly_' + l.name, maxh: '340px' })}</div>
    <div class="card">${barChart(mon.map(r => fM(r.month)), [{ name: 'Debit', color: '#1f7fd0', data: mon.map(r => r.dr) }, { name: 'Credit', color: '#1e9e4a', data: mon.map(r => r.cr) }], { link: i => hL(l.name) + '?m=' + mon[i].month })}</div></div>
    ${m ? `<div class="note">Showing ${fM(m)} only. <a href="${hL(l.name)}">Show full period</a></div>` : ''}
    <div class="tblwrap" style="max-height:none"><div class="tbltools"><span>Opening balance: <b>${fDC(opening) || '0.00'}</b></span><span></span></div></div>` +
    table([{ k: 'd', label: 'Date', t: 'date' }, { k: 'part', label: 'Particulars' }, { k: 't', label: 'Vch Type' }, { k: 'n', label: 'Vch No.' }, { k: 'dr', label: 'Debit', t: 'amt' }, { k: 'cr', label: 'Credit', t: 'amt' }, { k: 'bal', label: 'Balance', t: 'dc', noTotal: true }, { k: 'nar', label: 'Narration', v: r => r.nar.slice(0, 80) }], rows, { rowLink: r => hV(r.v), total: true, csv: 'ledger_' + l.name });
};
ROUTES.group = (p) => {
  const g = E.G.get(p[0]); if (!g) return '<div class="err">Group not found</div>';
  const rows = [...g.children.map(c => ({ name: c.name, kind: 'Group', o: c })), ...g.ledgers.map(l => ({ name: l.name, kind: 'Ledger', o: l }))]
    .filter(r => !(z(r.o.op) && z(r.o.dr) && z(r.o.cr) && z(r.o.cl)));
  const link = r => r.kind === 'Group' ? hG(r.name) : hL(r.name);
  const f = g.f || {};
  return head(`Group: ${esc(g.name)}`, `${period()} &middot; ${f.isRevenue ? 'Profit &amp; Loss item' : 'Balance Sheet item'} &middot; ${f.isDebit ? 'Debit nature' : 'Credit nature'}`, groupCrumbs(g.parentObj && !g.parentObj.isRoot ? g.parentObj : g)) +
    table([{ k: 'name', label: 'Particulars', link }, { k: 'kind', label: 'Type' }, { label: 'Opening', t: 'dc', v: r => r.o.op }, { label: 'Debit', t: 'amt', v: r => r.o.dr }, { label: 'Credit', t: 'amt', v: r => r.o.cr }, { label: 'Closing', t: 'dc', v: r => r.o.cl }], rows, { rowLink: link, total: true, csv: 'group_' + g.name }) +
    `<h2>Monthly movement</h2>` + (() => { const mon = En.monthly(E, En.groupLedgers(g)); return table([{ label: 'Month', v: r => fM(r.month) }, { k: 'dr', label: 'Debit', t: 'amt' }, { k: 'cr', label: 'Credit', t: 'amt' }, { k: 'net', label: 'Net', t: 'dc' }, { k: 'cl', label: 'Closing', t: 'dc', noTotal: true }], mon, { total: true, csv: 'group_monthly_' + g.name }); })();
};
ROUTES.ledgers = () => {
  const rows = [...E.L.values()].filter(l => !(z(l.op) && z(l.dr) && z(l.cr) && z(l.cl)));
  return head('All Ledgers', period()) + table([{ k: 'name', label: 'Ledger', link: r => hL(r.name) }, { label: 'Group', v: r => r.group.name, link: r => hG(r.group.name) }, { label: 'Primary group', v: r => r.primary ? r.primary.name : 'Primary' }, { k: 'op', label: 'Opening', t: 'dc' }, { k: 'dr', label: 'Debit', t: 'amt' }, { k: 'cr', label: 'Credit', t: 'amt' }, { k: 'cl', label: 'Closing', t: 'dc' }, { label: 'Entries', t: 'int', v: r => r.entries.length }], rows, { rowLink: r => hL(r.name), total: true, csv: 'ledgers' });
};

/* ---------------- trial balance, P&L, balance sheet ---------------- */
ROUTES.tb = (p, q) => {
  const flat = q.view === 'ledger';
  const rows = flat ? [...E.L.values()].filter(l => !z(l.cl) || !z(l.dr) || !z(l.cr)).sort((a, b) => (a.primary ? a.primary.name : '').localeCompare(b.primary ? b.primary.name : '') || a.name.localeCompare(b.name))
    : E.ROOT.children.filter(g => !(z(g.op) && z(g.dr) && z(g.cr) && z(g.cl))).concat(E.ROOT.ledgers.filter(l => !z(l.cl)));
  const link = r => r.isLedger ? hL(r.name) : hG(r.name);
  const S = E.stock;
  return head('Trial Balance', `${period()} &middot; closing balances as at ${fD(E.to)}`) +
    `<div class="tabs"><a class="${flat ? '' : 'on'}" href="#/tb">Group-wise</a><a class="${flat ? 'on' : ''}" href="#/tb?view=ledger">Ledger-wise</a></div>` +
    table([{ k: 'name', label: 'Particulars', link }, ...(flat ? [{ label: 'Group', v: r => r.group.name }] : []), { k: 'op', label: 'Opening', t: 'dc' }, { k: 'dr', label: 'Debit', t: 'amt' }, { k: 'cr', label: 'Credit', t: 'amt' },
    { label: 'Closing Dr', t: 'amt', v: r => r.cl > 0 ? r.cl : 0 }, { label: 'Closing Cr', t: 'amt', v: r => r.cl < 0 ? -r.cl : 0 }], rows, { rowLink: link, total: true, csv: 'trial_balance' }) +
    (!z(E.fin.tbDiff) ? `<div class="note">Closing balances differ by <b>${fDC(E.fin.tbDiff)}</b> (Difference in opening balances${!S.inTB && S.opening ? '; Tally carries opening stock of ' + fA(S.opening) + ' outside ledgers' : ''}).</div>` : '') +
    (!S.inTB ? `<div class="muted">Stock (from inventory): opening ${fA(S.opening) || '0.00'}, closing ${fA(S.closing) || '0.00'} - shown in P&amp;L and Balance Sheet.</div>` : '');
};
function tRows(items, sign, depth = 1) {
  // primary group row + its immediate children
  let h = '';
  for (const it of items) {
    h += `<tr class="grp"><td>${aG(it.g.name)}</td><td></td><td class="n">${fA(it.amt) || (z(it.amt) ? '' : '')}${it.amt < 0 ? ' (-)' : ''}</td></tr>`;
    const f = it.g.f, isRev = f.isRevenue;
    const val = o => { const raw = isRev ? (o.dr - o.cr) : o.cl; return f.isDebit ? raw : -raw; };
    const kids = [...it.g.children.map(c => ({ n: c.name, h: hG(c.name), v: val(c) })), ...it.g.ledgers.map(l => ({ n: l.name, h: hL(l.name), v: val(l) }))].filter(k => !z(k.v));
    for (const k of kids.slice(0, 40)) h += `<tr class="sub"><td class="ind1"><a href="${k.h}">${esc(k.n)}</a></td><td class="n">${fA(k.v)}${k.v < 0 ? ' (-)' : ''}</td><td></td></tr>`;
    if (kids.length > 40) h += `<tr class="sub"><td class="ind1"><a href="${hG(it.g.name)}">... ${kids.length - 40} more</a></td><td></td><td></td></tr>`;
  }
  return h;
}
const tLine = (label, amt, href, cls) => `<tr class="${cls || 'grp'}"><td>${href ? `<a href="${href}">${label}</a>` : label}</td><td></td><td class="n">${fA(amt)}${amt < 0 ? ' (-)' : ''}</td></tr>`;
const tTot = (amt) => `<tr class="tot"><td>Total</td><td></td><td class="n">${fA(amt)}</td></tr>`;
function tAcc(lh, lrows, rh, rrows) { return `<div class="tacc"><div><table><thead><tr><th>${lh}</th><th></th><th class="n">Amount</th></tr></thead><tbody>${lrows}</tbody></table></div><div><table><thead><tr><th>${rh}</th><th></th><th class="n">Amount</th></tr></thead><tbody>${rrows}</tbody></table></div></div>`; }
ROUTES.pl = () => {
  const F = E.fin, S = E.stock;
  const gpRow = F.GP >= 0;
  const trL = (S.opening ? tLine('Opening Stock', S.opening, null) : '') + tRows(F.tr.dr) + (gpRow ? tLine('<b>Gross Profit c/o</b>', F.GP) : '');
  const trR = tRows(F.tr.cr) + (S.closing ? tLine('Closing Stock', S.closing, null) : '') + (!gpRow ? tLine('<b>Gross Loss c/o</b>', -F.GP) : '');
  const trTot = F.trDr + S.opening + (gpRow ? F.GP : 0);
  const npRow = F.NP >= 0;
  const plL = (!gpRow ? tLine('Gross Loss b/f', -F.GP) : '') + tRows(F.pl.dr) + (npRow ? tLine('<b>Net Profit</b>', F.NP, '#/bs') : '');
  const plR = (gpRow ? tLine('Gross Profit b/f', F.GP) : '') + tRows(F.pl.cr) + (!npRow ? tLine('<b>Net Loss</b>', -F.NP, '#/bs') : '');
  const plTot = F.plDr + (!gpRow ? -F.GP : 0) + (npRow ? F.NP : 0);
  return head('Profit &amp; Loss Account', `for the period ${period()} &middot; click any group or ledger to drill down to vouchers`) +
    `<h2>Trading Account</h2>` + tAcc('Particulars (Dr)', trL + tTot(trTot), 'Particulars (Cr)', trR + tTot(trTot)) +
    `<h2>Profit &amp; Loss Account</h2>` + tAcc('Particulars (Dr)', plL + tTot(plTot), 'Particulars (Cr)', plR + tTot(plTot)) +
    `<div class="muted">Stock source: ${esc(S.source)}. Amounts marked (-) run against the normal nature of the group. <a href="#/monthlypl">See month-wise trend</a></div>`;
};
ROUTES.bs = () => {
  const F = E.fin, S = E.stock;
  let L = tRows(F.bs.liab);
  L += `<tr class="grp"><td><a href="#/pl">Profit &amp; Loss A/c</a></td><td></td><td class="n">${fA(F.bfKnown + F.residual + F.NP)}${F.bfKnown + F.residual + F.NP < 0 ? ' (-)' : ''}</td></tr>`;
  L += `<tr class="sub"><td class="ind1">Opening balance ${E.ROOT.ledgers.length ? '(' + E.ROOT.ledgers.map(l => aL(l.name)).join(', ') + ')' : ''}</td><td class="n">${fS(F.plLedger)}</td><td></td></tr>`;
  if (!z(F.revOpening)) L += `<tr class="sub"><td class="ind1">Income/expense balances b/f into this period</td><td class="n">${fS(F.revOpening)}</td><td></td></tr>`;
  if (!z(F.residual)) L += `<tr class="sub"><td class="ind1">Prior-period profit / difference in opening balances</td><td class="n">${fS(F.residual)}</td><td></td></tr>`;
  L += `<tr class="sub"><td class="ind1"><a href="#/pl">Current period ${F.NP >= 0 ? 'profit' : 'loss'}</a></td><td class="n">${fS(F.NP)}</td><td></td></tr>`;
  let A = tRows(F.bs.asset);
  if (!S.inTB && S.closing) A += tLine('Closing Stock (inventory)', S.closing, null);
  return head('Balance Sheet', `as at ${fD(E.to)}`) + tAcc('Liabilities', L + tTot(F.liabTotal), 'Assets', A + tTot(F.assets)) +
    (!z(F.residual) ? `<div class="note">The opening P&amp;L figure includes <b>${fS(F.residual)}</b> that Tally carries outside ledger balances (profits of earlier years when the loaded period starts after the books begin, or a difference in opening balances such as opening stock). Load from the date the books begin to reconcile it.</div>` : '') +
    reclassNote();
};
function reclassNote() {
  const dc = E.debtors.filter(l => l.cl < -0.5), cd = E.creditors.filter(l => l.cl > 0.5);
  if (!dc.length && !cd.length) return '';
  return `<div class="note"><b>Reclassification needed:</b> ${dc.length ? `<a href="#/insight/debtorsCr">${dc.length} debtor(s) in credit</a> totalling ${fA(dc.reduce((s, l) => s + l.cl, 0))} (advances from customers - liability)` : ''}${dc.length && cd.length ? '; ' : ''}${cd.length ? `<a href="#/insight/creditorsDr">${cd.length} creditor(s) in debit</a> totalling ${fA(cd.reduce((s, l) => s + l.cl, 0))} (advances to suppliers - asset)` : ''}. Tally nets these within Sundry Debtors / Creditors.</div>`;
}
ROUTES.monthlypl = () => {
  const F = E.fin;
  const lines = [...F.tr.cr.map(x => [x.g, -1]), ...F.tr.dr.map(x => [x.g, 1]), ...F.pl.cr.map(x => [x.g, -1]), ...F.pl.dr.map(x => [x.g, 1])];
  const rows = lines.map(([g, sign]) => { const m = En.monthly(E, En.groupLedgers(g)); const r = { name: g.name, sign, kind: sign < 0 ? 'Income' : 'Expense' }; E.months.forEach((k, i) => r[k] = sign * m[i].net); r.total = E.months.reduce((s, k) => s + r[k], 0); return r; });
  const np = { name: 'Net result (before stock adjustment)', kind: '' }; E.months.forEach(k => np[k] = rows.reduce((s, r) => s + (r.sign < 0 ? r[k] : -r[k]), 0)); np.total = E.months.reduce((s, k) => s + np[k], 0);
  return head('Monthly P&amp;L Trend', `${period()} &middot; income and expense groups by month (stock movement not included)`) +
    table([{ k: 'name', label: 'Group', link: r => r.sign ? hG(r.name) : '' }, { k: 'kind', label: 'Type' }, ...E.months.map(k => ({ k, label: fM(k), t: 'samt' })), { k: 'total', label: 'Total', t: 'samt' }], [...rows, np], { rowLink: r => r.sign ? hG(r.name) : '', csv: 'monthly_pl', rowClass: r => r.sign ? '' : 'tot' });
};
ROUTES.ratios = () => {
  const R = En.ratios(E);
  const fv = r => r.value == null ? 'n/a' : r.unit === '%' ? r.value.toFixed(2) + '%' : r.unit === 'days' ? NF0.format(r.value) + ' days' : r.unit === 'Rs' ? NF.format(r.value) : r.value.toFixed(2) + 'x';
  return head('Ratio Analysis', `${period()} &middot; based on closing balances and period profit`) +
    `<div class="kpis">${R.map(r => `<div class="kpi" style="cursor:default"><div class="l">${esc(r.name)}</div><div class="v">${fv(r)}</div><div class="s">${esc(r.formula)}</div></div>`).join('')}</div>` +
    table([{ k: 'name', label: 'Ratio' }, { label: 'Value', v: fv }, { k: 'formula', label: 'Formula' }, { label: 'Inputs', v: r => r.parts }], R, { csv: 'ratios' });
};

/* ---------------- parties & ageing ---------------- */
ROUTES.parties = (p) => {
  const kind = p[0] === 'creditors' ? 'creditors' : 'debtors', list = E[kind], nat = kind === 'debtors' ? 1 : -1;
  const ag = new Map(En.ageing(E, kind, E.to, 'fifo', En.DEFAULT_BUCKETS).map(r => [r.l, r]));
  const rows = list.filter(l => !(z(l.op) && z(l.dr) && z(l.cr) && z(l.cl))).map(l => { const a = ag.get(l); const last = l.entries.length ? l.entries[l.entries.length - 1].v.d : '';
    return { l, name: l.name, group: l.group.name, op: l.op, dr: l.dr, cr: l.cr, cl: l.cl, last, o90: a ? En.r2(a.items.filter(i => i.days > 90 && i.amt > 0).reduce((s, i) => s + i.amt, 0)) : 0, wrong: l.cl * nat < -0.5 }; });
  const total = list.reduce((s, l) => s + l.cl, 0) * nat; const wrong = rows.filter(r => r.wrong);
  const top10 = rows.filter(r => r.cl * nat > 0).sort((a, b) => b.cl * nat - a.cl * nat).slice(0, 10).reduce((s, r) => s + r.cl * nat, 0);
  const pos = rows.filter(r => r.cl * nat > 0).reduce((s, r) => s + r.cl * nat, 0);
  const turnover = kind === 'debtors' ? rows.reduce((s, r) => s + r.dr, 0) : rows.reduce((s, r) => s + r.cr, 0);
  const title = kind === 'debtors' ? 'Debtors Analysis' : 'Creditors Analysis';
  return head(title, `${period()} &middot; ${rows.length} parties`) +
    `<div class="kpis"><div class="kpi"><div class="l">Net ${kind === 'debtors' ? 'receivable' : 'payable'}</div><div class="v">${fL(total)}</div></div>
    <div class="kpi" onclick="location.hash='#/insight/${kind === 'debtors' ? 'debtorsCr' : 'creditorsDr'}'"><div class="l">${kind === 'debtors' ? 'Debtors in credit' : 'Creditors in debit'}</div><div class="v ${wrong.length ? 'neg' : ''}">${wrong.length}</div><div class="s">${fA(wrong.reduce((s, r) => s + r.cl, 0))}</div></div>
    <div class="kpi"><div class="l">Top-10 concentration</div><div class="v">${pos ? (top10 / pos * 100).toFixed(1) + '%' : '-'}</div><div class="s">of positive balances</div></div>
    <div class="kpi" onclick="location.hash='#/ageing/${kind}'"><div class="l">Over 90 days (FIFO)</div><div class="v">${fL(rows.reduce((s, r) => s + r.o90, 0))}</div><div class="s">open ageing</div></div>
    <div class="kpi"><div class="l">${kind === 'debtors' ? 'Billed (debits)' : 'Billed (credits)'} in period</div><div class="v">${fL(turnover)}</div></div></div>` +
    table([{ k: 'name', label: 'Party', link: r => hL(r.name) }, { k: 'group', label: 'Group' }, { k: 'op', label: 'Opening', t: 'dc' }, { k: 'dr', label: 'Debit', t: 'amt' }, { k: 'cr', label: 'Credit', t: 'amt' }, { k: 'cl', label: 'Closing', t: 'dc' },
    { k: 'o90', label: '> 90 days', t: 'amt' }, { k: 'last', label: 'Last txn', t: 'date' }, { label: 'Flag', t: 'html', v: r => r.wrong ? `<span class="badge b-high">${kind === 'debtors' ? 'Credit balance' : 'Debit balance'}</span>` : '' }],
      rows.sort((a, b) => (b.cl - a.cl) * nat), { rowLink: r => hL(r.name), total: true, csv: kind + '_analysis', rowClass: r => r.wrong ? 'warnrow' : '' });
};
function ageParams(q) { const b = (q.b || En.DEFAULT_BUCKETS.join(',')).split(',').map(Number).filter(x => x > 0).sort((a, b) => a - b); return { asOf: q.asof || E.to, method: q.method === 'bill' ? 'bill' : 'fifo', b: b.length ? b : En.DEFAULT_BUCKETS }; }
function ageFilters(q, P) {
  return `<div class="filters"><label>As on<input type="date" value="${P.asOf}" min="${E.from}" max="${E.to}" onchange="setQuery({...parseQ(),asof:this.value})"></label>
  <label>Method<select onchange="setQuery({...parseQ(),method:this.value})"><option value="fifo" ${P.method === 'fifo' ? 'selected' : ''}>FIFO (oldest debit settled first)</option><option value="bill" ${P.method === 'bill' ? 'selected' : ''}>Bill-wise (Tally bill references)</option></select></label>
  <label>Bucket limits (days)<input value="${P.b.join(',')}" onchange="setQuery({...parseQ(),b:this.value})"></label></div>`;
}
ROUTES.ageing = (p, q) => {
  const kind = p[0] === 'creditors' ? 'creditors' : 'debtors', P = ageParams(q), labels = En.bucketLabels(P.b);
  const res = En.ageing(E, kind, P.asOf, P.method, P.b);
  const qs = `?method=${P.method}&asof=${P.asOf}&b=${P.b.join(',')}`;
  const link = r => `#/agedetail/${kind}/${enc(r.l.name)}${qs}`;
  const tot = labels.map((_, i) => res.reduce((s, r) => s + r.buckets[i], 0));
  return head(`${kind === 'debtors' ? 'Debtors' : 'Creditors'} Ageing`, `as on ${fD(P.asOf)} &middot; ${P.method === 'bill' ? 'bill-wise' : 'FIFO'} method &middot; click a party for bill / voucher detail`) + ageFilters(q, P) +
    `<div class="card">${barChart(labels, [{ name: 'Outstanding', color: kind === 'debtors' ? '#1f7fd0' : '#1e9e4a', data: tot }])}</div>` +
    table([{ label: 'Party', v: r => r.l.name, link }, { label: 'Group', v: r => r.l.group.name }, { k: 'bal', label: 'Ledger balance', t: 'dc' }, { k: 'outstanding', label: 'Outstanding', t: 'amt' },
    ...labels.map((lb, i) => ({ label: lb, t: 'amt', v: r => r.buckets[i] })), { k: 'advance', label: kind === 'debtors' ? 'Advance / Cr' : 'Advance / Dr', t: 'amt' }],
      res.sort((a, b) => b.outstanding - a.outstanding), { rowLink: link, total: true, csv: kind + '_ageing' }) +
    `<div class="muted">FIFO ages the closing balance against the latest invoices; bill-wise uses Tally bill references (New Ref / Agst Ref / Advance / On Account). Bills raised before the loaded period appear as "Opening / not bill-wise".</div>`;
};
ROUTES.agedetail = (p, q) => {
  const kind = p[0] === 'creditors' ? 'creditors' : 'debtors', l = E.L.get(p[1]); if (!l) return '<div class="err">Party not found</div>';
  const P = ageParams(q), labels = En.bucketLabels(P.b);
  const r = En.ageParty(E, l, kind, P.asOf, P.method, P.b);
  return head(`Ageing: ${esc(l.name)}`, `as on ${fD(P.asOf)} &middot; ${P.method === 'bill' ? 'bill-wise' : 'FIFO'} &middot; balance ${fDC(r.bal) || '0.00'} &middot; <a href="${hL(l.name)}">Open ledger</a>`, `<a href="#/ageing/${kind}">${kind === 'debtors' ? 'Debtors' : 'Creditors'} Ageing</a>`) + ageFilters(q, P) +
    `<div class="kpis">${labels.map((lb, i) => `<div class="kpi"><div class="l">${lb}</div><div class="v">${fL(r.buckets[i])}</div></div>`).join('')}<div class="kpi"><div class="l">Advance</div><div class="v">${fL(r.advance)}</div></div></div>` +
    table([{ k: 'date', label: 'Bill / txn date', t: 'date' }, { k: 'ref', label: 'Reference' }, { k: 'type', label: 'Type' }, { k: 'amt', label: 'Pending amount', t: 'samt' }, { k: 'days', label: 'Age (days)', t: 'int', noTotal: true }, { label: 'Bucket', v: x => labels[x.bi] },
    { label: 'Vouchers', t: 'html', v: x => x.vouchers.slice(0, 6).map(v => aV(v, `${v.t} ${v.n || ''} (${fD(v.d)})`)).join('<br>') + (x.vouchers.length > 6 ? `<br>+${x.vouchers.length - 6} more` : '') }],
      r.items, { total: true, csv: 'ageing_' + l.name, rowLink: x => x.vouchers.length === 1 ? hV(x.vouchers[0]) : '' });
};

/* ---------------- cost centres ---------------- */
ROUTES.cc = (p, q) => {
  const C = getCC();
  if (!C.used) return head('Cost Centre Reports', period()) + '<div class="note">No cost-centre allocations were found in the loaded vouchers.</div>';
  if (p[0] && p[1]) {
    const c = C.list.find(x => x.name === p[0]); const lr = c && c.ledgers.get(p[1]); if (!lr) return '<div class="err">Not found</div>';
    const qf = q.from || E.from, qt = q.to || E.to; const ents = lr.entries.filter(x => x.v.d >= qf && x.v.d <= qt);
    return head(`${esc(c.name)} &rsaquo; ${esc(p[1])}`, `cost-centre allocations &middot; ${fD(qf)} to ${fD(qt)}${q.from || q.to ? ` &middot; <a href="#/cc/${enc(c.name)}/${enc(p[1])}">show whole period</a>` : ''}`, `<a href="#/cc">Cost Centres</a> &rsaquo; <a href="#/cc/${enc(c.name)}">${esc(c.name)}</a>`) +
      table([{ label: 'Date', t: 'date', v: x => x.v.d }, { label: 'Vch Type', v: x => x.v.t }, { label: 'Vch No.', v: x => x.v.n }, { label: 'Party / particulars', v: x => x.v.p || En.contraName(x.v, x.e) }, { label: 'Debit', t: 'amt', v: x => x.a > 0 ? x.a : 0 }, { label: 'Credit', t: 'amt', v: x => x.a < 0 ? -x.a : 0 }, { label: 'Narration', v: x => (x.v.r || '').slice(0, 80) }], ents, { rowLink: x => hV(x.v), total: true, csv: 'cc_' + c.name + '_' + p[1] });
  }
  if (p[0]) {
    const c = C.list.find(x => x.name === p[0]); if (!c) return head(`Cost Centre: ${esc(p[0])}`, period(), `<a href="#/cc">Cost Centres</a>`) + '<div class="note">No vouchers in this period are allocated to this cost centre.</div>';
    const rows = [...c.ledgers.values()].map(x => ({ name: x.l.name, group: x.l.primary ? x.l.primary.name : '', dr: x.dr, cr: x.cr, net: x.dr - x.cr, n: x.entries.length }));
    return head(`Cost Centre: ${esc(c.name)}`, `${esc(c.category)} &middot; ${period()} &middot; Income ${fA(c.inc)} &middot; Expenses ${fA(c.exp)} &middot; Net ${fS(c.net)}`, `<a href="#/cc">Cost Centres</a>`) +
      table([{ k: 'name', label: 'Ledger', link: r => `#/cc/${enc(c.name)}/${enc(r.name)}` }, { k: 'group', label: 'Primary group' }, { k: 'dr', label: 'Debit', t: 'amt' }, { k: 'cr', label: 'Credit', t: 'amt' }, { k: 'net', label: 'Net', t: 'dc' }, { k: 'n', label: 'Entries', t: 'int' }], rows.sort((a, b) => Math.abs(b.net) - Math.abs(a.net)), { rowLink: r => `#/cc/${enc(c.name)}/${enc(r.name)}`, total: true, csv: 'cc_' + c.name });
  }
  const rows = C.list.slice().sort((a, b) => a.category.localeCompare(b.category) || a.name.localeCompare(b.name));
  return head('Cost Centre Summary', `${period()} &middot; income, expenses and contribution by cost centre`) +
    table([{ k: 'name', label: 'Cost centre', link: r => '#/cc/' + enc(r.name) }, { k: 'category', label: 'Category' }, { k: 'parent', label: 'Parent' }, { k: 'inc', label: 'Income', t: 'amt' }, { k: 'exp', label: 'Expenses', t: 'amt' }, { k: 'net', label: 'Contribution', t: 'samt', neg: v => v < 0 },
    { label: 'Margin', t: 'pct', v: r => r.inc ? r.net / r.inc * 100 : null }, { k: 'other', label: 'Balance-sheet items', t: 'samt' }], rows, { rowLink: r => '#/cc/' + enc(r.name), total: true, csv: 'cost_centres' });
};
/* ---------------- registers, cash/bank, voucher types ---------------- */
ROUTES.registers = (p, q) => {
  const bt = p[0] || 'Sales'; const m = q.m || '';
  const all = E.V.filter(v => v.bt === bt); const rows = all.filter(v => !m || v.d.slice(0, 7) === m);
  const types = [...new Set(E.V.map(v => v.bt))].sort();
  const mon = E.months.map(k => { const vs = all.filter(v => v.d.slice(0, 7) === k); return { k, n: vs.length, amt: vs.reduce((s, v) => s + v.amt, 0) }; });
  return head(`${esc(bt)} Register`, `${period()}${m ? ' &middot; ' + fM(m) + ` <a href="#/registers/${enc(bt)}">(show all months)</a>` : ''}`) +
    `<div class="tabs">${types.map(t => `<a class="${t === bt ? 'on' : ''}" href="#/registers/${enc(t)}">${esc(t)}</a>`).join('')}</div>` +
    `<div class="grid2">${table([{ label: 'Month', v: r => fM(r.k), link: r => `#/registers/${enc(bt)}?m=${r.k}` }, { k: 'n', label: 'Vouchers', t: 'int' }, { k: 'amt', label: 'Amount', t: 'amt' }], mon, { rowLink: r => `#/registers/${enc(bt)}?m=${r.k}`, total: true, csv: bt + '_monthly', maxh: '360px' })}
    <div class="card">${barChart(mon.map(r => fM(r.k)), [{ name: bt, color: '#1f7fd0', data: mon.map(r => r.amt) }], { link: i => `#/registers/${enc(bt)}?m=${mon[i].k}` })}</div></div>` + voucherTable(rows, bt + '_register');
};
ROUTES.cashbank = () => {
  const rows = [...E.cash, ...E.bank].map(l => ({ l, name: l.name, kind: E.cash.includes(l) ? 'Cash' : 'Bank', op: l.op, dr: l.dr, cr: l.cr, cl: l.cl }));
  const neg = getIns().find(i => i.key === 'cashNeg');
  return head('Cash &amp; Bank Books', period()) + table([{ k: 'name', label: 'Ledger', link: r => hL(r.name) }, { k: 'kind', label: 'Type' }, { k: 'op', label: 'Opening', t: 'dc' }, { k: 'dr', label: 'Receipts (Dr)', t: 'amt' }, { k: 'cr', label: 'Payments (Cr)', t: 'amt' }, { k: 'cl', label: 'Closing', t: 'dc' }], rows, { rowLink: r => hL(r.name), total: true, csv: 'cash_bank' }) +
    (neg && neg.rows.length ? `<div class="note">Cash balance went negative on ${neg.rows.length} day(s). <a href="#/insight/cashNeg">See the days</a></div>` : '');
};
ROUTES.vtypes = () => {
  const by = new Map();
  for (const v of E.V) { const r = by.get(v.t) || { t: v.t, bt: v.bt, n: 0, amt: 0 }; r.n++; r.amt += v.amt; E.months.forEach(k => r[k] = r[k] || 0); r[v.d.slice(0, 7)] = (r[v.d.slice(0, 7)] || 0) + 1; by.set(v.t, r); }
  return head('Voucher Type Summary', `${period()} &middot; number of vouchers by type and month`) + coverageBanner() +
    table([{ k: 't', label: 'Voucher type', link: r => '#/daybook?type=' + enc(r.t) }, { k: 'bt', label: 'Base type' }, ...E.months.map(k => ({ k, label: fM(k), t: 'int', link: r => `#/daybook?type=${enc(r.t)}&from=${k}-01&to=${k}-31` })), { k: 'n', label: 'Count', t: 'int' }, { k: 'amt', label: 'Amount', t: 'amt' }], [...by.values()], { rowLink: r => '#/daybook?type=' + enc(r.t), total: true, csv: 'voucher_types' });
};

/* ---------------- insights ---------------- */
/* ---------------- insights: period filter, category tabs, Excel export ---------------- */
const INS_TABS = [['all', 'All'], ['parties', 'Debtors & Creditors'], ['cash', 'Cash & Bank'], ['tds', 'TDS'], ['gst', 'GST'], ['msme', 'MSME'], ['tax', 'Income-tax (cash)'], ['vouchers', 'Vouchers'], ['control', 'Ledger controls']];
function msmeOpts() { const o = JSON.parse(localStorage.getItem('ti_msme') || '{}'); return { terms: +o.terms || 45, bankRate: o.bankRate != null && o.bankRate !== '' ? +o.bankRate : 6.25, tags: MSMETAGS, tally: (META && META.msme) || {} }; }
function insPeriod(q) {
  q = q || {}; const ss = JSON.parse(sessionStorage.getItem('ti_ip_' + (localStorage.getItem('ti_key') || '')) || '{}');
  let from = q.from || ss.from || E.from, to = q.to || ss.to || E.lastDate;
  if (from < E.from) from = E.from; if (to > E.to) to = E.to; if (to < from) to = from;
  if (q.from || q.to) sessionStorage.setItem('ti_ip_' + (localStorage.getItem('ti_key') || ''), JSON.stringify({ from, to }));
  return { from, to };
}
let INSK = '';
function getInsP(P) { const k = JSON.stringify([P.from, P.to, msmeOpts()]); if (INS && INSK === k) return INS; INSK = k; return (INS = En.insights(E, Object.assign({ msme: msmeOpts() }, P))); }
const getIns = () => getInsP(insPeriod());
function periodBar(P, extra) {
  const opts = [[E.from + '|' + E.lastDate, 'Full period loaded']];
  const ms = E.months.filter(k => k + '-01' <= E.lastDate);
  ms.forEach(k => opts.push([`${k}-01|${monthEnd(k)}`, fM(k)]));
  const q = new Map(); ms.forEach(k => { const [y, m] = k.split('-').map(Number); const fy = m >= 4 ? y : y - 1; const qn = Math.floor(((m + 8) % 12) / 3) + 1; const key = `${fy}-Q${qn}`; if (!q.has(key)) q.set(key, [k, k]); else q.get(key)[1] = k; });
  for (const [key, [a, b]] of q) opts.push([`${a}-01|${monthEnd(b)}`, `${key.split('-')[1]} FY ${key.split('-')[0]}-${String(+key.split('-')[0] + 1).slice(2)} (${fM(a)} to ${fM(b)})`]);
  const cur = P.from + '|' + P.to;
  return `<div class="filters card" style="padding:10px 14px"><label>Exceptions for<select onchange="const [a,b]=this.value.split('|');if(a)setQuery(Object.assign(parseHash().q,{from:a,to:b}))"><option value="">Custom</option>${opts.map(([v, l]) => `<option value="${v}" ${v === cur ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></label>
  <label>From<input type="date" id="ipf" value="${P.from}" min="${E.from}" max="${E.to}"></label><label>To<input type="date" id="ipt" value="${P.to}" min="${E.from}" max="${E.to}"></label>
  <button class="btn sec" onclick="setQuery(Object.assign(parseHash().q,{from:$('#ipf').value,to:$('#ipt').value}))">Apply</button>${extra || ''}
  <span class="muted" style="align-self:center">Balance checks are as at the 'To' date; voucher checks cover vouchers dated in the period. Data runs to ${fD(E.lastDate)}.</span></div>`;
}
const monthEnd = k => { const [y, m] = k.split('-').map(Number); return new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10); };
window.parseHash = parseHash;
function insCard(i) { return `<div class="insc ${i.severity} ${i.rows.length ? '' : 'zero'}" onclick="location.hash='#/insight/${i.key}'"><span class="c">${NF0.format(i.rows.length)}</span><div class="t">${esc(i.title)}</div><span class="badge b-${i.severity}">${i.severity}</span><div class="d">${esc(i.desc)}</div></div>`; }
ROUTES.insights = (p, q) => {
  const P = insPeriod(q); const ins = getInsP(P); const order = { high: 0, medium: 1, info: 2 }; const tab = q.tab || 'all';
  const list = ins.filter(i => tab === 'all' || i.cat === tab).sort((a, b) => (b.rows.length > 0) - (a.rows.length > 0) || order[a.severity] - order[b.severity]);
  const cnt = t => ins.filter(i => (t === 'all' || i.cat === t) && i.rows.length).length;
  return head('Insights &amp; Exceptions', `${esc(E.company)} &middot; ${fD(P.from)} to ${fD(P.to)} &middot; click a card to see the entries and drill to vouchers`) +
    periodBar(P, `<button class="btn pri" onclick="exportInsights('${tab}')">Export ${tab === 'all' ? 'all' : 'this tab'} to Excel</button>`) +
    `<div class="tabs">${INS_TABS.map(([k, l]) => `<a class="${k === tab ? 'on' : ''}" href="#/insights?tab=${k}">${esc(l)} <span class="muted">(${cnt(k)})</span></a>`).join('')}</div>` +
    (tab === 'msme' && !Object.keys(MSMETAGS).length && !Object.keys((META && META.msme) || {}).length ? `<div class="note">No supplier is marked as MSME yet. Open the <a href="#/msme?tab=suppliers">MSME Report</a> to read the registrations from Tally or mark suppliers.</div>` : '') +
    `<div class="ins">${list.map(insCard).join('') || '<div class="muted">No checks in this tab.</div>'}</div>`;
};
function insSheet(i) {
  const cols = i.cols.map(c => COLDEF[c] || { k: c, label: c });
  return sheetFrom(i.title, i.title, [`${E.company} · ${fD(i.from)} to ${fD(i.to)} · severity: ${i.severity}`, i.desc], cols, i.rows, { total: cols.some(c => ['amt', 'dc'].includes(c.t)) && !cols.some(c => c.k === 'difference') });
}
window.exportInsights = tab => {
  const P = insPeriod(); const ins = getInsP(P).filter(i => tab === 'all' || i.cat === tab);
  const lab = Object.fromEntries(INS_TABS);
  const sum = { name: 'Summary', head: 4, rows: [[{ v: 'Insights & Exceptions - ' + E.company, s: 4 }], [{ v: `Period ${fD(P.from)} to ${fD(P.to)} · ${tab === 'all' ? 'all checks' : lab[tab]} · exported ${new Date().toLocaleString('en-IN')}`, s: 9 }], [{ v: 'Each check with entries has its own sheet. Use the filter arrows on the header row.', s: 9 }], [],
    ['Area', 'Check', 'Severity', 'Entries', 'What it means'].map(v => ({ v, s: 1 }))], widths: [20, 48, 10, 9, 110] };
  ins.forEach(i => sum.rows.push([lab[i.cat] || i.cat, i.title, i.severity, { v: i.rows.length, s: 5 }, i.desc]));
  sum.lastDataRow = sum.rows.length - 1;
  const sheets = [sum, ...ins.filter(i => i.rows.length).map(insSheet)];
  download(xlsxBlob(sheets), fileSafe(`${E.company}_Exceptions_${P.from}_to_${P.to}${tab === 'all' ? '' : '_' + lab[tab]}`) + '.xlsx');
};
const COLDEF = {
  date: { k: 'date', label: 'Date', t: 'date' }, type: { k: 'type', label: 'Vch Type' }, no: { k: 'no', label: 'Vch No.' }, party: { k: 'party', label: 'Party / particulars' },
  amount: { k: 'amount', label: 'Amount', t: 'amt' }, narration: { k: 'narration', label: 'Narration', v: r => (r.narration || '').slice(0, 120) }, difference: { k: 'difference', label: 'Difference', t: 'samt' },
  ledger: { k: 'ledger', label: 'Ledger', link: r => hL(r.ledger) }, group: { k: 'group', label: 'Group', link: r => hG(r.group) }, opening: { k: 'opening', label: 'Opening', t: 'dc' }, debit: { k: 'debit', label: 'Debit', t: 'amt' }, credit: { k: 'credit', label: 'Credit', t: 'amt' },
  closing: { k: 'closing', label: 'Closing', t: 'dc' }, balance: { k: 'balance', label: 'Day-end balance', t: 'dc' }, outstanding: { k: 'outstanding', label: 'Outstanding', t: 'amt' }, over180: { k: 'over180', label: '> 180 days', t: 'amt' },
  entries: { k: 'entries', label: 'Entries', t: 'int' }, missingFrom: { k: 'missingFrom', label: 'Missing from' }, missingTo: { k: 'missingTo', label: 'Missing to' }, count: { k: 'count', label: 'Count', t: 'int' }, status: { k: 'status', label: 'Status' }, tally: { k: 'tally', label: 'Tally closing', t: 'dc' }, diff: { k: 'diff', label: 'Difference', t: 'samt' },
  month: { k: 'month', label: 'Deducted in', v: r => r.month === 'Opening' ? 'Opening (before period)' : fM(r.month) }, oldest: { k: 'oldest', label: 'Oldest unpaid deduction', t: 'date' }, due: { k: 'due', label: 'Due date', t: 'date' },
  daysLate: { k: 'daysLate', label: 'Days late', t: 'int', noTotal: true }, interest: { k: 'interest', label: 'Est. interest', t: 'amt' }, minBal: { k: 'minBal', label: 'Lowest balance', t: 'dc' }, avgOut: { k: 'avgOut', label: 'Avg monthly payments', t: 'amt' },
  idle: { k: 'idle', label: 'Core idle (lowest - buffer)', t: 'amt' }, surplus: { k: 'surplus', label: 'Average surplus', t: 'amt' }, buffer: { k: 'buffer', label: 'Buffer', t: 'amt' }, msmeType: { k: 'msmeType', label: 'MSME type' }, ref: { k: 'ref', label: 'Bill ref' },
  treatment: { k: 'treatment', label: 'GST treatment in this bill' }, gstElig: { k: 'gstElig', label: 'Eligible GST', t: 'amt' }, gstInel: { k: 'gstInel', label: 'Ineligible GST', t: 'amt' },
  bill: { k: 'bill', label: 'Bill / party amount', t: 'amt' }, mix: { k: 'mix', label: 'Party pattern' }, side: { k: 'side', label: 'Side' }, igst: { k: 'igst', label: 'IGST', t: 'amt' }, cgst: { k: 'cgst', label: 'CGST + SGST', t: 'amt' },
  partyL: { k: 'ledger', label: 'Party', link: r => r._l ? hL(r._l.name) : '' }, section: { k: 'section', label: 'Section' }, tdsLedger: { k: 'tdsLedger', label: 'TDS ledger', link: r => hL(r.tdsLedger) }, base: { k: 'base', label: 'Amount billed / paid', t: 'samt' }, tds: { k: 'tds', label: 'TDS deducted', t: 'samt' },
  rate: { k: 'rate', label: 'Rate applied', t: 'pct', dp: 2, noTotal: true }, stdRate: { k: 'stdRate', label: 'Rate per ledger', t: 'pct', dp: 2, noTotal: true }, nature: { k: 'nature', label: 'Nature' },
  expected: { k: 'expected', label: 'TDS at ledger rate', t: 'amt' }, short: { k: 'short', label: 'Short (+) / excess (-) deducted', t: 'samt' }
};
ROUTES.insight = (p, q) => {
  const P = insPeriod(q); const i = getInsP(P).find(x => x.key === p[0]); if (!i) return '<div class="err">Insight not found</div>';
  const cols = i.cols.map(c => COLDEF[c] || { k: c, label: c });
  const link = r => r._v ? hV(r._v) : r._d ? hL(r.ledger) + '?m=' + r._d.slice(0, 7) : r._l ? hL(r._l.name) : r.type && r.missingFrom ? '#/daybook?type=' + enc(r.type) : '';
  const tabName = (INS_TABS.find(t => t[0] === i.cat) || [])[1] || '';
  return head(esc(i.title), `<span class="badge b-${i.severity}">${i.severity}</span> ${esc(i.desc)}`, `<a href="#/insights">Insights</a> &rsaquo; <a href="#/insights?tab=${i.cat}">${esc(tabName)}</a>`) +
    periodBar(P, `<button class="btn pri" onclick="exportOneInsight('${i.key}')">Export to Excel</button>`) +
    table(cols, i.rows, { rowLink: link, total: cols.some(c => ['amt', 'dc'].includes(c.t)), csv: 'insight_' + i.key, title: i.title });
};
window.exportOneInsight = key => { const P = insPeriod(); const i = getInsP(P).find(x => x.key === key); download(xlsxBlob([insSheet(i)]), fileSafe(`${E.company}_${i.title}_${P.from}_to_${P.to}`) + '.xlsx'); };

/* ---------------- cost centre x ledger: one / group / all cost centres, YTD / month / month-wise ---------------- */
ROUTES.ccmatrix = (p, q) => {
  const C = getCC(); if (!C.used) return head('Cost Centre x Ledger', period()) + '<div class="note">No cost-centre allocations found.</div>';
  const used = new Set(); C.list.forEach(c => c.ledgers.forEach(lr => lr.entries.forEach(x => used.add(x.v.d.slice(0, 7)))));
  const months = E.months.filter(k => used.has(k)); const lastM = months[months.length - 1] || E.months[E.months.length - 1];
  const sel = q.cc || '', view = ['ytd', 'month', 'monthwise'].includes(q.view) ? q.view : 'ytd', m = q.m && E.months.includes(q.m) ? q.m : lastM;
  const parents = [...new Set(C.list.map(c => c.parent).filter(Boolean))].sort();
  const set = sel === '' ? C.list : sel.startsWith('g:') ? C.list.filter(c => c.parent === sel.slice(2)) : C.list.filter(c => c.name === sel);
  const [a, b] = view === 'ytd' ? [E.from, monthEnd(m)] : view === 'month' ? [m + '-01', monthEnd(m)] : [E.from, E.to];
  const rowsM = new Map(), colsUsed = new Set();
  for (const c of set) for (const [ln, lr] of c.ledgers) for (const x of lr.entries) {
    const d = x.v.d; if (d < a || d > b) continue;
    const k = view === 'monthwise' ? d.slice(0, 7) : c.name;
    let r = rowsM.get(ln); if (!r) { r = { name: ln, group: lr.l.primary ? lr.l.primary.name : '', sub: lr.l.group.name, v: {}, total: 0 }; rowsM.set(ln, r); }
    r.v[k] = (r.v[k] || 0) + x.a; r.total += x.a; colsUsed.add(k);
  }
  const rows = [...rowsM.values()].filter(r => Object.values(r.v).some(v => !z(v))).sort((x, y) => x.group.localeCompare(y.group) || Math.abs(y.total) - Math.abs(x.total));
  const colKeys = view === 'monthwise' ? E.months.filter(k => colsUsed.has(k) || months.includes(k)) : [...colsUsed].sort();
  const single = set.length === 1 ? set[0].name : null;
  const cellLink = (r, k) => {
    if (view === 'monthwise') return single ? `#/cc/${enc(single)}/${enc(r.name)}?from=${k}-01&to=${monthEnd(k)}` : '#/ccv?' + new URLSearchParams({ cc: sel, l: r.name, from: k + '-01', to: monthEnd(k) });
    return `#/cc/${enc(k)}/${enc(r.name)}?from=${a}&to=${b}`;
  };
  const selHtml = `<select onchange="setQuery(Object.assign(parseHash().q,{cc:this.value}))"><option value="">All cost centres (${C.list.length})</option>
    ${parents.length ? `<optgroup label="Cost centre groups">${parents.map(g => `<option value="g:${esc(g)}" ${sel === 'g:' + g ? 'selected' : ''}>All under ${esc(g)} (${C.list.filter(c => c.parent === g).length})</option>`).join('')}</optgroup>` : ''}
    <optgroup label="Single cost centre">${C.list.map(c => c.name).sort().map(n => `<option value="${esc(n)}" ${sel === n ? 'selected' : ''}>${esc(n)}</option>`).join('')}</optgroup></select>`;
  const desc = view === 'ytd' ? `Year to date: ${fD(a)} to ${fD(b)}` : view === 'month' ? `Month of ${fM(m)}` : `Month-wise, ${fD(E.from)} to ${fD(E.to)}${single ? '' : ' (total of the selected cost centres)'}`;
  return head('Cost Centre x Ledger', `${desc} &middot; ${single ? esc(single) : sel.startsWith('g:') ? 'all under ' + esc(sel.slice(2)) : 'all cost centres'} &middot; net amount (Dr / Cr) &middot; click an amount to see its vouchers`) +
    `<div class="filters card" style="padding:10px 14px"><label>Cost centre${selHtml}</label>
    <label>Show<select onchange="setQuery(Object.assign(parseHash().q,{view:this.value}))"><option value="ytd" ${view === 'ytd' ? 'selected' : ''}>YTD (cumulative up to month)</option><option value="month" ${view === 'month' ? 'selected' : ''}>Single month</option><option value="monthwise" ${view === 'monthwise' ? 'selected' : ''}>Month-wise columns</option></select></label>
    <label>Month<select ${view === 'monthwise' ? 'disabled' : ''} onchange="setQuery(Object.assign(parseHash().q,{m:this.value}))">${E.months.map(k => `<option value="${k}" ${k === m ? 'selected' : ''}>${fM(k)}${used.has(k) ? '' : ' (no entries)'}</option>`).join('')}</select></label></div>` +
    table([{ k: 'name', label: 'Ledger', link: r => hL(r.name) }, { k: 'group', label: 'Primary group' },
      ...colKeys.map(k => ({ label: view === 'monthwise' ? fM(k) : k, t: 'dc', v: r => r.v[k] || 0, link: r => r.v[k] ? cellLink(r, k) : '' })), { k: 'total', label: 'Total', t: 'dc' }],
      rows, { total: true, csv: 'cc_x_ledger_' + (single || sel || 'all') + '_' + view + (view === 'monthwise' ? '' : '_' + m), title: 'Cost Centre x Ledger - ' + desc });
};


/* ---------------- ledger x cost centre: one / group / all ledgers, YTD / month / month-wise ---------------- */
function ccLedgerSet(C, sel) { // sel: '' all, 'g:<group>' all ledgers under a group, else one ledger
  const names = new Set(); C.list.forEach(c => c.ledgers.forEach((lr, n) => names.add(n)));
  const all = [...names].map(n => E.L.get(n)).filter(Boolean);
  return sel === '' ? all : sel.startsWith('g:') ? all.filter(l => E.under(l, sel.slice(2))) : all.filter(l => l.name === sel);
}
function ccSet(C, sel) { return !sel ? C.list : sel.startsWith('g:') ? C.list.filter(c => c.parent === sel.slice(2)) : C.list.filter(c => c.name === sel); }
ROUTES.ledgercc = (p, q) => {
  const C = getCC(); if (!C.used) return head('Ledger x Cost Centre', period()) + '<div class="note">No cost-centre allocations found.</div>';
  const used = new Set(); C.list.forEach(c => c.ledgers.forEach(lr => lr.entries.forEach(x => used.add(x.v.d.slice(0, 7)))));
  const months = E.months.filter(k => used.has(k)); const lastM = months[months.length - 1] || E.months[E.months.length - 1];
  const sel = q.l || '', view = ['ytd', 'month', 'monthwise'].includes(q.view) ? q.view : 'ytd', m = q.m && E.months.includes(q.m) ? q.m : lastM;
  const allL = ccLedgerSet(C, ''); const lset = new Set(ccLedgerSet(C, sel).map(l => l.name));
  const groups = new Map(); allL.forEach(l => { for (const g of [l.group, l.primary]) if (g && !g.isRoot) groups.set(g.name, (groups.get(g.name) || 0) + 0); });
  for (const g of groups.keys()) groups.set(g, allL.filter(l => E.under(l, g)).length);
  const [a, b] = view === 'ytd' ? [E.from, monthEnd(m)] : view === 'month' ? [m + '-01', monthEnd(m)] : [E.from, E.to];
  const rowsM = new Map(), colsUsed = new Set();
  for (const c of C.list) for (const [ln, lr] of c.ledgers) {
    if (!lset.has(ln)) continue;
    for (const x of lr.entries) {
      const d = x.v.d; if (d < a || d > b) continue;
      const k = view === 'monthwise' ? d.slice(0, 7) : ln;
      let r = rowsM.get(c.name); if (!r) { r = { name: c.name, category: c.category, parent: c.parent, v: {}, total: 0 }; rowsM.set(c.name, r); }
      r.v[k] = (r.v[k] || 0) + x.a; r.total += x.a; colsUsed.add(k);
    }
  }
  const rows = [...rowsM.values()].filter(r => Object.values(r.v).some(v => !z(v))).sort((x, y) => (x.parent || '').localeCompare(y.parent || '') || Math.abs(y.total) - Math.abs(x.total));
  const colKeys = view === 'monthwise' ? E.months.filter(k => colsUsed.has(k) || months.includes(k)) : [...colsUsed].sort((x, y) => { const lx = E.L.get(x), ly = E.L.get(y); return ((lx && lx.primary && lx.primary.name) || '').localeCompare((ly && ly.primary && ly.primary.name) || '') || x.localeCompare(y); });
  const single = lset.size === 1 ? [...lset][0] : null;
  const cellLink = (r, k) => view === 'monthwise' ? (single ? `#/cc/${enc(r.name)}/${enc(single)}?from=${k}-01&to=${monthEnd(k)}` : '#/ccv?' + new URLSearchParams({ cc: r.name, l: sel, from: k + '-01', to: monthEnd(k) })) : `#/cc/${enc(r.name)}/${enc(k)}?from=${a}&to=${b}`;
  const selHtml = `<select onchange="setQuery(Object.assign(parseHash().q,{l:this.value}))"><option value="">All ledgers with cost centres (${allL.length})</option>
    <optgroup label="Ledger groups">${[...groups].sort((x, y) => x[0].localeCompare(y[0])).map(([g, n]) => `<option value="g:${esc(g)}" ${sel === 'g:' + g ? 'selected' : ''}>All under ${esc(g)} (${n})</option>`).join('')}</optgroup>
    <optgroup label="Single ledger">${allL.map(l => l.name).sort().map(n => `<option value="${esc(n)}" ${sel === n ? 'selected' : ''}>${esc(n)}</option>`).join('')}</optgroup></select>`;
  const desc = view === 'ytd' ? `Year to date: ${fD(a)} to ${fD(b)}` : view === 'month' ? `Month of ${fM(m)}` : `Month-wise, ${fD(E.from)} to ${fD(E.to)}${single ? '' : ' (total of the selected ledgers)'}`;
  const what = single ? esc(single) : sel.startsWith('g:') ? 'all ledgers under ' + esc(sel.slice(2)) : 'all ledgers';
  return head('Ledger x Cost Centre', `${desc} &middot; ${what} &middot; split by cost centre &middot; net amount (Dr / Cr) &middot; click an amount to see its vouchers`) +
    `<div class="filters card" style="padding:10px 14px"><label>Ledger${selHtml}</label>
    <label>Show<select onchange="setQuery(Object.assign(parseHash().q,{view:this.value}))"><option value="ytd" ${view === 'ytd' ? 'selected' : ''}>YTD (cumulative up to month)</option><option value="month" ${view === 'month' ? 'selected' : ''}>Single month</option><option value="monthwise" ${view === 'monthwise' ? 'selected' : ''}>Month-wise columns</option></select></label>
    <label>Month<select ${view === 'monthwise' ? 'disabled' : ''} onchange="setQuery(Object.assign(parseHash().q,{m:this.value}))">${E.months.map(k => `<option value="${k}" ${k === m ? 'selected' : ''}>${fM(k)}${used.has(k) ? '' : ' (no entries)'}</option>`).join('')}</select></label></div>` +
    table([{ k: 'name', label: 'Cost centre', link: r => '#/cc/' + enc(r.name) }, { k: 'parent', label: 'Parent' },
      ...colKeys.map(k => ({ label: view === 'monthwise' ? fM(k) : k, t: 'dc', v: r => r.v[k] || 0, link: r => r.v[k] ? cellLink(r, k) : '' })), { k: 'total', label: 'Total', t: 'dc' }],
      rows, { total: true, csv: 'ledger_x_cc_' + (single || sel || 'all') + '_' + view + (view === 'monthwise' ? '' : '_' + m), title: 'Ledger x Cost Centre - ' + desc });
};
/* cost-centre allocation entries for any cost centre / group selection and ledger / group selection */
ROUTES.ccv = (p, q) => {
  const C = getCC(); const cs = ccSet(C, q.cc || ''); const ls = new Set(ccLedgerSet(C, q.l || '').map(l => l.name));
  const a = q.from || E.from, b = q.to || E.to; const ents = [];
  for (const c of cs) for (const [ln, lr] of c.ledgers) if (ls.has(ln)) for (const x of lr.entries) if (x.v.d >= a && x.v.d <= b) ents.push(Object.assign({ cc: c.name, ln }, x));
  ents.sort((x, y) => x.v.d < y.v.d ? -1 : x.v.d > y.v.d ? 1 : x.v.i - y.v.i);
  const lab = (v, all, g) => !v ? all : v.startsWith('g:') ? g + ' ' + v.slice(2) : v;
  return head('Cost-centre entries', `${esc(lab(q.cc, 'All cost centres', 'all under'))} &middot; ${esc(lab(q.l, 'all ledgers', 'ledgers under'))} &middot; ${fD(a)} to ${fD(b)}`, `<a href="#/cc">Cost Centres</a>`) +
    table([{ label: 'Date', t: 'date', v: x => x.v.d }, { label: 'Cost centre', v: x => x.cc, link: x => '#/cc/' + enc(x.cc) }, { label: 'Ledger', v: x => x.ln, link: x => hL(x.ln) }, { label: 'Vch Type', v: x => x.v.t }, { label: 'Vch No.', v: x => x.v.n },
      { label: 'Party / particulars', v: x => x.v.p || En.contraName(x.v, x.e) }, { label: 'Debit', t: 'amt', v: x => x.a > 0 ? x.a : 0 }, { label: 'Credit', t: 'amt', v: x => x.a < 0 ? -x.a : 0 }, { label: 'Narration', v: x => (x.v.r || '').slice(0, 80) }],
      ents, { rowLink: x => hV(x.v), total: true, csv: 'cc_entries', title: 'Cost-centre entries' });
};

/* ---------------- bank balances / idle funds ---------------- */
ROUTES.bankidle = (p, q) => {
  const asOf = q.asof && q.asof >= E.from && q.asof <= E.to ? q.asof : E.lastDate; const lb = +q.lb || 90; const rate = q.rate != null ? +q.rate : 6.5; const bd = q.bd != null ? +q.bd : 15;
  const B = En.bankSummary(E, asOf, lb, bd).filter(b => b.txns || !z(b.cl) || !z(b.op));
  const tot = k => B.reduce((s, b) => s + (b[k] || 0), 0);
  const idle = tot('idle');
  const k = (l, v, s) => `<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s || ''}</div></div>`;
  const wFrom = B[0] ? B[0].wFrom : asOf;
  const cols = [{ k: 'name', label: 'Bank account', link: r => hL(r.name) }, { k: 'cl', label: `Balance on ${fD(asOf)}`, t: 'dc' }, { k: 'avgPeriod', label: 'Average balance (period)', t: 'dc' }, { k: 'avgWin', label: `Average balance (last ${lb} days)`, t: 'dc' },
    { k: 'minBal', label: `Lowest balance (last ${lb} days)`, t: 'dc' }, { k: 'minDate', label: 'Lowest on', t: 'date' }, { k: 'maxBal', label: 'Highest balance', t: 'dc' }, { k: 'avgOut', label: 'Average monthly payments', t: 'amt' },
    { label: 'Months of payments covered', t: 'pct', v: r => r.cover, noTotal: true }, { k: 'buffer', label: `Buffer (${bd} days of payments)`, t: 'amt' }, { k: 'idle', label: 'Core idle (lowest - buffer)', t: 'amt' }, { k: 'surplus', label: 'Average surplus (average - buffer)', t: 'amt' }, { label: `Income forgone p.a. @ ${rate}% on average surplus`, t: 'amt', v: r => Math.round(r.surplus * rate / 100) },
    { k: 'txns', label: 'Transactions', t: 'int' }, { k: 'last', label: 'Last transaction', t: 'date' }, { k: 'idleDays', label: 'Days since', t: 'int', noTotal: true }];
  cols[8].t = 'html'; cols[8].v = r => r.cover == null ? '<span class="muted">no payments</span>' : r.cover.toFixed(1);
  const monthsRows = E.months.filter(m => m + '-01' <= asOf).map(m => { const r = { month: m }; B.forEach((b, i) => { const x = b.months.find(y => y.month === m); r['a' + i] = x ? x.avg : 0; r['n' + i] = x ? x.min : 0; }); return r; });
  return head('Bank Balance Summary &amp; Idle Funds', `${esc(E.company)} &middot; as at ${fD(asOf)} &middot; daily balances rebuilt from the vouchers`) +
    `<div class="filters card" style="padding:10px 14px"><label>As at<input type="date" value="${asOf}" min="${E.from}" max="${E.to}" onchange="setQuery(Object.assign(parseHash().q,{asof:this.value}))"></label>
    <label>Look-back<select onchange="setQuery(Object.assign(parseHash().q,{lb:this.value}))">${[30, 60, 90, 180, 365].map(d => `<option value="${d}" ${d === lb ? 'selected' : ''}>${d} days</option>`).join('')}</select></label>
    <label>Buffer to keep<select onchange="setQuery(Object.assign(parseHash().q,{bd:this.value}))">${[0, 7, 15, 30, 45].map(d => `<option value="${d}" ${d === bd ? 'selected' : ''}>${d} days of payments</option>`).join('')}</select></label>
    <label>Deposit rate % p.a.<input type="number" step="0.05" value="${rate}" style="width:80px" onchange="setQuery(Object.assign(parseHash().q,{rate:this.value}))"></label></div>` +
    `<div class="kpis">${k('Bank balance', fL(tot('cl')), `${B.length} accounts, ${fD(asOf)}`)}${k('Average balance', fL(tot('avgWin')), `last ${lb} days`)}${k('Average monthly payments', fL(tot('avgOut')), `last ${lb} days`)}${k('Core idle funds', fL(idle), `never used ${fD(wFrom)} - ${fD(asOf)}, after ${bd}-day buffer`)}${k('Average surplus', fL(tot('surplus')), `average balance above the ${bd}-day buffer`)}${k(`Income forgone @ ${rate}%`, fL(tot('surplus') * rate / 100), 'per year on the average surplus')}</div>` +
    `<div class="note"><b>How idle funds are measured:</b> a buffer of ${bd} days of the account's average payments is kept for operations. <b>Core idle</b> = lowest day-end balance in the look-back window minus the buffer: money never touched, safe for a fixed deposit. <b>Average surplus</b> = average balance minus the buffer: money that sat unused on a typical day, suited to an auto-sweep / flexi deposit. Overdraft accounts are not counted.</div>` +
    table(cols, B, { rowLink: r => hL(r.name), total: true, csv: 'bank_idle_funds_' + asOf, title: 'Bank Balance Summary & Idle Funds as at ' + fD(asOf) }) +
    `<h2>Month-wise average and lowest balances</h2>` +
    `<div class="card">${barChart(monthsRows.map(r => fM(r.month)), B.slice(0, 6).map((b, i) => ({ name: b.name + ' (average)', color: ['#1f7fd0', '#2e7d32', '#c62828', '#ef6c00', '#1565c0', '#6d4c41'][i], data: monthsRows.map(r => r['a' + i]) })))}</div>` +
    table([{ label: 'Month', v: r => fM(r.month) }, ...B.flatMap((b, i) => [{ label: b.name + ' - average', t: 'dc', v: r => r['a' + i], noTotal: true, link: r => hL(b.name) + '?m=' + r.month }, { label: b.name + ' - lowest', t: 'dc', v: r => r['n' + i], noTotal: true }])], monthsRows, { csv: 'bank_monthly_balances', title: 'Month-wise average and lowest bank balances' });
};

/* ---------------- MSME report ---------------- */
let MSMETAGS = {};
async function loadMsmeTags() { try { MSMETAGS = (await api('/api/msme')).tags || {}; } catch (e) { MSMETAGS = {}; } }
window.msmeTag = async el => { const r = await api('/api/msme', { ledger: el.dataset.l, type: el.value }).catch(e => ({ ok: false, error: e.message })); if (!r.ok) return toast(r.error || 'Could not save'); MSMETAGS = r.tags; INS = null; toast(el.value ? `${el.dataset.l}: marked ${el.value}` : `${el.dataset.l}: mark removed`); };
window.msmeSet = (k, v) => { const o = JSON.parse(localStorage.getItem('ti_msme') || '{}'); o[k] = v; localStorage.setItem('ti_msme', JSON.stringify(o)); INS = null; render(); };
window.msmeRefresh = async btn => {
  btn.disabled = true; btn.textContent = 'Reading from Tally...';
  const r = await api('/api/msme/refresh', { key: localStorage.getItem('ti_key') }).catch(e => ({ ok: false, error: e.message }));
  btn.disabled = false; btn.textContent = 'Read MSME details from Tally';
  if (!r.ok) return toast(r.error);
  toast(`${r.count} MSME suppliers found - ${r.note}`); const h = location.hash; await loadDataset(localStorage.getItem('ti_key')); location.hash = h; render();
};
ROUTES.msme = (p, q) => {
  const o = msmeOpts(); const asOf = q.asof && q.asof >= E.from && q.asof <= E.to ? q.asof : E.lastDate; const tab = q.tab || 'summary'; const show = q.show || 'msme';
  const M = En.msme(E, asOf, Object.assign({}, o, { from: E.from }));
  const S = M.summary; const isM = t => t && t !== 'Not MSME';
  const known = M.vendors.filter(v => isM(v.type)).length;
  const typeSel = r => `<select data-l="${esc(r.name)}" onchange="msmeTag(this)" onclick="event.stopPropagation()">${['', 'Micro', 'Small', 'Medium', 'Not MSME'].map(t => `<option value="${t}" ${(MSMETAGS[r.name] || '') === t ? 'selected' : ''}>${t || (r.src && r.src !== 'Marked here' ? '(' + (r.type || 'not marked') + ' - ' + r.src + ')' : '(not marked)')}</option>`).join('')}</select>`;
  const tabs = [['summary', 'Summary / disclosure'], ['suppliers', `Suppliers (${known} MSME)`], ['bills', 'Unpaid bills'], ['late', 'Paid late'], ['form1', 'MSME-1 (over 45 days)']];
  let body = '';
  if (tab === 'summary') {
    const L = (t, a, h, s) => ({ t, a, h, s });
    const rows = [L('Principal amount remaining unpaid to MSME suppliers', S.principal, 'bills'), L('Interest due on the above (accrued, unpaid)', S.interestOnOpen, 'bills'),
      L('Amount paid beyond the appointed day during the period', S.paidLate, 'late'), L('Interest due and payable for the period of delay (on payments made late)', S.interestOnLate, 'late'),
      L('Interest accrued and remaining unpaid at the end of the period', S.interestOnOpen + S.interestOnLate, 'bills'),
      L('Section 43B(h): amount unpaid beyond the time limit - Micro & Small (excluding traders)', S.dis43B, 'bills', 'Deductible only in the year of payment'),
      L('MSME-1: amount outstanding for more than 45 days', S.over45, 'form1', 'Half-yearly return to MCA (Apr-Sep by 31 Oct, Oct-Mar by 30 Apr)')];
    body = (known ? '' : `<div class="err"><b>No supplier is identified as MSME yet.</b> Click <b>Read MSME details from Tally</b> (uses the Udyam details in the ledger masters), or mark suppliers on the <a href="#/msme?tab=suppliers&show=all">Suppliers</a> tab. Marks are saved on the server and shared with every user.</div>`) +
      table([{ k: 't', label: 'Particulars (Schedule III / Section 22 of the MSMED Act)', link: r => `#/msme?tab=${r.h}&asof=${asOf}` }, { k: 'a', label: 'Amount', t: 'amt' }, { k: 's', label: 'Note' }], rows, { rowLink: r => `#/msme?tab=${r.h}&asof=${asOf}`, csv: 'msme_disclosure_' + asOf, title: 'MSME disclosure as at ' + fD(asOf) }) +
      `<div class="note">Basis: payment is due within the agreed credit period, which cannot exceed 45 days (${o.terms === 15 ? '15 days used where there is no written agreement' : '45 days used where Tally has no credit period'}). Interest u/s 16 = compound interest with monthly rests at three times the RBI bank rate (${o.bankRate}% x 3 = ${(o.bankRate * 3).toFixed(2)}% p.a.) from the due date. Bills and payments are matched bill-wise where Tally has bill references, otherwise first-in-first-out. Opening balances are treated as bills dated ${fD(E.from)} - load from the earlier year for exact ageing.</div>`;
  } else if (tab === 'suppliers') {
    const list = M.vendors.filter(v => show === 'all' ? (!z(v.cl) || v.l.entries.length) : isM(v.type)).sort((a, b) => (isM(b.type) - isM(a.type)) || b.outstanding - a.outstanding);
    body = `<div class="tabs"><a class="${show !== 'all' ? 'on' : ''}" href="#/msme?tab=suppliers&show=msme&asof=${asOf}">MSME suppliers</a><a class="${show === 'all' ? 'on' : ''}" href="#/msme?tab=suppliers&show=all&asof=${asOf}">All suppliers (to mark MSME)</a></div>` +
      table([{ k: 'name', label: 'Supplier', link: r => hL(r.name) }, { label: 'MSME type (change to mark)', t: 'html', v: typeSel }, { k: 'src', label: 'Source' }, { k: 'udyam', label: 'Udyam no.' }, { k: 'activity', label: 'Activity' }, { k: 'terms', label: 'Credit days', t: 'int', noTotal: true },
        { k: 'cl', label: 'Closing balance', t: 'dc' }, { k: 'outstanding', label: 'Unpaid bills', t: 'amt' }, { k: 'overdue', label: 'Beyond due date', t: 'amt' }, { k: 'interest', label: 'Interest accrued', t: 'amt' }], list, { total: true, csv: 'msme_suppliers_' + asOf, title: 'MSME suppliers as at ' + fD(asOf) });
  } else if (tab === 'bills') {
    body = table([{ label: 'Supplier', v: b => b.l.name, link: b => hL(b.l.name) }, { k: 'type', label: 'MSME type' }, { k: 'ref', label: 'Bill ref / voucher' }, { k: 'date', label: 'Bill date', t: 'date' }, { k: 'amt', label: 'Unpaid amount', t: 'amt' }, { k: 'days', label: 'Days', t: 'int', noTotal: true }, { k: 'due', label: 'Due date', t: 'date' }, { k: 'daysLate', label: 'Days beyond due', t: 'int', noTotal: true }, { k: 'interest', label: 'Interest accrued', t: 'amt' }],
      M.open.slice().sort((a, b) => b.daysLate - a.daysLate), { rowLink: b => b.v ? hV(b.v) : hL(b.l.name), total: true, csv: 'msme_unpaid_bills_' + asOf, title: 'MSME unpaid bills as at ' + fD(asOf), rowClass: b => b.daysLate > 0 ? 'warnrow' : '' });
  } else if (tab === 'late') {
    body = table([{ label: 'Supplier', v: x => x.l.name, link: x => hL(x.l.name) }, { k: 'type', label: 'MSME type' }, { k: 'ref', label: 'Bill ref' }, { k: 'date', label: 'Bill date', t: 'date' }, { k: 'due', label: 'Due date', t: 'date' }, { k: 'payDate', label: 'Paid on', t: 'date' }, { label: 'Payment voucher', v: x => `${x.v.t} ${x.v.n || ''}` }, { k: 'amt', label: 'Amount', t: 'amt' }, { k: 'days', label: 'Days taken', t: 'int', noTotal: true }, { k: 'daysLate', label: 'Days late', t: 'int', noTotal: true }, { k: 'interest', label: 'Interest u/s 16', t: 'amt' }],
      M.late, { rowLink: x => hV(x.v), total: true, csv: 'msme_paid_late_' + asOf, title: 'MSME bills paid after the due date' });
  } else {
    const by = new Map(); M.open.filter(b => b.days > 45).forEach(b => { const r = by.get(b.l.name) || { name: b.l.name, type: b.type, udyam: (o.tally[b.l.name] || {}).udyam || '', amt: 0, since: b.date, bills: 0 }; r.amt += b.amt; r.bills++; if (b.date < r.since) r.since = b.date; by.set(b.l.name, r); });
    body = `<div class="note">Form MSME-1 lists amounts due to Micro and Small enterprises for more than 45 days from acceptance of goods / services, with the reason for delay. Fill the last column in Excel before filing.</div>` +
      table([{ k: 'name', label: 'Name of supplier', link: r => hL(r.name) }, { k: 'type', label: 'Type' }, { k: 'udyam', label: 'Udyam registration' }, { k: 'amt', label: 'Amount due', t: 'amt' }, { k: 'bills', label: 'Bills', t: 'int' }, { label: 'Date from which due', t: 'date', v: r => En.addDays(r.since, 45) }, { label: 'Reason for delay', v: () => '' }],
        [...by.values()].filter(r => r.type !== 'Medium'), { rowLink: r => hL(r.name), total: true, csv: 'msme1_' + asOf, title: 'Form MSME-1 - amounts due over 45 days as at ' + fD(asOf) });
  }
  return head('MSME Report', `${esc(E.company)} &middot; as at ${fD(asOf)} &middot; ${known} MSME supplier(s) &middot; ${esc((META && META.msmeNote) || 'MSME details not yet read from Tally')}`) +
    `<div class="filters card" style="padding:10px 14px"><label>As at<input type="date" value="${asOf}" min="${E.from}" max="${E.to}" onchange="setQuery(Object.assign(parseHash().q,{asof:this.value}))"></label>
    <label>Credit period where Tally has none<select onchange="msmeSet('terms',this.value)"><option value="45" ${o.terms === 45 ? 'selected' : ''}>45 days (written agreement)</option><option value="15" ${o.terms === 15 ? 'selected' : ''}>15 days (no agreement)</option></select></label>
    <label>RBI bank rate %<input type="number" step="0.05" value="${o.bankRate}" style="width:80px" onchange="msmeSet('bankRate',this.value)"></label>
    ${META && META.source === 'zoho' ? '' : '<button class="btn sec" onclick="msmeRefresh(this)">Read MSME details from Tally</button>'}</div>` +
    `<div class="tabs">${tabs.map(([k, l]) => `<a class="${k === tab ? 'on' : ''}" href="#/msme?tab=${k}&asof=${asOf}">${esc(l)}</a>`).join('')}</div>` + body;
};

/* ---------------- error banner (so a script problem is visible instead of a frozen screen) ---------------- */
function showErr(msg) { const v = $('#view'); if (v) v.insertAdjacentHTML('afterbegin', `<div class="err">Screen error: ${esc(msg)}. Press Ctrl+F5 to reload; if it repeats, note the screen name and this message.</div>`); }
window.addEventListener('error', ev => showErr(ev.message || 'unknown error'));
window.addEventListener('unhandledrejection', ev => showErr((ev.reason && ev.reason.message) || String(ev.reason)));
/* ---------------- boot ---------------- */
(async function boot() {
  await openActive(false);
  if (!location.hash || location.hash === '#/' || (!E && location.hash !== '#/load')) location.hash = E ? '#/dashboard' : '#/load';
  render();
})();
