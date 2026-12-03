// Runs the ORIGINAL browser-tool engine (recon-engine.js + SheetJS) and prints a JSON summary.
// usage: node run_reference.js files <tally.xlsx> <gstr.xlsx>     (reads files exactly like the browser app)
//        node run_reference.js aoa <input.json>                   ({T:aoa, G:aoa} – bypasses SheetJS)
const path = require('path');
const fs = require('fs');
const E = require(path.join(__dirname, 'recon-engine.js'));
function sideFromAoaList(sheets, src) {
  sheets = sheets.map(s => ({ name: s.name, aoa: s.aoa, det: E.detectHeaderRow(s.aoa) }));
  let best = null;
  if (src === 'G') best = sheets.find(s => /^b2b$/i.test(s.name.trim()) && s.det.fields >= 4) || null;
  if (!best) { best = sheets[0]; for (const s of sheets) if (s.det.fields > best.det.fields || (s.det.fields === best.det.fields && s.det.score > best.det.score)) best = s; }
  const labels = E.buildHeaders(best.aoa, best.det.index);
  const map = E.autoMap(labels, best.aoa, best.det.index);
  const p = E.parseRecords(best.aoa, best.det.index, map, src, { labels });
  return { sheet: best.name, hdr: best.det.index, labels, map, records: p.records, excluded: p.excluded };
}
function readFile(file) {
  const XLSX = require(path.join(__dirname, 'xlsx.bundle.js'));
  const wb = XLSX.readFile(file, { cellDates: false });
  return wb.SheetNames.map(n => {
    const ws = wb.Sheets[n]; const keys = Object.keys(ws).filter(k => k[0] !== '!');
    if (!keys.length) return { name: n, aoa: [] };
    const r = XLSX.utils.decode_range(ws['!ref'] || 'A1:A1'); r.s.r = 0; r.s.c = 0;
    for (const k of keys) { const c = XLSX.utils.decode_cell(k); if (c.r > r.e.r) r.e.r = c.r; if (c.c > r.e.c) r.e.c = c.c; }
    return { name: n, aoa: E.fillMerges(XLSX.utils.sheet_to_json(ws, { header: 1, raw: true, defval: '', blankrows: true, range: r }), ws['!merges']) };
  });
}
(async () => {
  const mode = process.argv[2];
  let T, G;
  if (mode === 'files') { T = sideFromAoaList(readFile(process.argv[3]), 'T'); G = sideFromAoaList(readFile(process.argv[4]), 'G'); }
  else { const inp = JSON.parse(fs.readFileSync(process.argv[3], 'utf8')); T = sideFromAoaList([{ name: 'S', aoa: inp.T }], 'T'); G = sideFromAoaList([{ name: 'B2B', aoa: inp.G }], 'G'); }
  const settings = mode === 'aoa' ? JSON.parse(fs.readFileSync(process.argv[3], 'utf8')).S || {} : {};
  const res = await E.reconcile(T.records, G.records, Object.assign({}, E.DEFAULT_SETTINGS, settings), { links: [], forbidden: [] });
  const rec = r => ({ id: r.id, gstin: r.gstin, inv: r.inv, name: r.name, date: E.fmtDate(r.date), taxable: r.taxable, igst: r.igst, cgst: r.cgst, sgst: r.sgst, rcm: r.rcm, issues: r.issues.map(i => i.code) });
  const out = {
    T: { sheet: T.sheet, hdr: T.hdr, map: T.map, records: T.records.map(rec), excluded: T.excluded.map(x => x.row) },
    G: { sheet: G.sheet, hdr: G.hdr, map: G.map, records: G.records.map(rec), excluded: G.excluded.map(x => x.row) },
    rows: res.rows.map(r => ({ status: r.status, t: r.t.map(x => x.id), g: r.g.map(x => x.id), method: r.method, notes: r.notes, explanation: r.explanation, conf: r.confidence })),
    counts: E.summarize(res.rows).counts, fin: E.summarize(res.rows).fin
  };
  process.stdout.write(JSON.stringify(out));
})();
