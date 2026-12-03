/*!
 * GST Purchase Reconciliation Engine
 * Pure JavaScript, no DOM access, no network access.
 * Used by app.js in the browser and by the automated tests in Node.
 *
 * All money values are held as integer PAISE to avoid floating-point errors.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ReconEngine = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* ------------------------------------------------------------------ */
  /* 1. FIELD DEFINITIONS & HEADER RECOGNITION                           */
  /* ------------------------------------------------------------------ */

  const FIELDS = [
    { key: 'gstin',   label: 'GSTIN of Supplier', required: true },
    { key: 'name',    label: 'Supplier Name',     required: false },
    { key: 'invoice', label: 'Invoice Number',    required: true },
    { key: 'date',    label: 'Invoice Date',      required: false, recommended: true },
    { key: 'taxable', label: 'Taxable Value',     required: true },
    { key: 'igst',    label: 'IGST',              required: false, recommended: true },
    { key: 'cgst',    label: 'CGST',              required: false, recommended: true },
    { key: 'sgst',    label: 'SGST / UTGST',      required: false, recommended: true },
    { key: 'gross',   label: 'Invoice Value / Gross Total', required: false, check: true },
    { key: 'roundoff', label: 'Round Off',         required: false, check: true },
    { key: 'tds',     label: 'TDS deducted',      required: false, check: true },
    { key: 'rcm',     label: 'Reverse charge (Y/N)', required: false, rcmGroup: true },
    { key: 'rcmTax',  label: 'RCM tax ledger column(s)', required: false, rcmGroup: true }
  ];
  // Fields that may be the SUM of several Excel columns (e.g. Tally ledger-wise columns).
  const MULTI_FIELDS = ['taxable', 'igst', 'cgst', 'sgst', 'roundoff', 'tds', 'rcmTax'];
  const AMOUNT_FIELDS = ['taxable', 'igst', 'cgst', 'sgst'];
  const CHECK_FIELDS = ['gross', 'roundoff', 'tds'];
  const AMOUNT_LABEL = { taxable: 'Taxable Value', igst: 'IGST', cgst: 'CGST', sgst: 'SGST' };

  // [pattern, score]; header text is lower-cased and stripped of non-alphanumerics first.
  const HEADER_RULES = {
    gstin: {
      pos: [['gstinofsupplier', 100], ['suppliergstin', 100], ['gstinofthesupplier', 100], ['partygstin', 95],
            ['gstinuin', 90], ['gstinno', 85], ['gstin', 80], ['gstnumber', 70], ['gstno', 70]],
      neg: ['ecommerce', 'operator', 'recipient', 'company', 'own', 'status']
    },
    name: {
      pos: [['tradelegalname', 100], ['nameofsupplier', 100], ['suppliername', 100], ['nameofthesupplier', 100],
            ['legalname', 90], ['tradename', 90], ['partyname', 90], ['partyaccountname', 90], ['particulars', 70],
            ['ledgername', 60], ['name', 40]],
      neg: ['gstin', 'operator', 'ecommerce', 'state']
    },
    invoice: {
      pos: [['supplierinvoiceno', 100], ['supplierinvoicenumber', 100], ['supplierbillno', 95], ['invoicenumber', 95],
            ['invoiceno', 95], ['billno', 85], ['billnumber', 85], ['documentnumber', 80], ['documentno', 80],
            ['docno', 75], ['referenceno', 60], ['refno', 60], ['vouchernumber', 45], ['voucherno', 45], ['invoice', 40]],
      neg: ['date', 'value', 'type', 'amount', 'period']
    },
    date: {
      pos: [['supplierinvoicedate', 100], ['supplierbilldate', 95], ['invoicedate', 95], ['billdate', 85],
            ['documentdate', 80], ['docdate', 75], ['referencedate', 60], ['date', 40]],
      neg: ['filing', 'period', 'cancellation', 'amendment', 'due', 'return', 'gstr']
    },
    taxable: {
      pos: [['taxablevalue', 100], ['taxableamount', 95], ['assessablevalue', 90], ['taxable', 80]],
      neg: ['nontaxable', 'exempt', 'nil', 'actualitc', 'considered', 'itcamount', 'reduction', 'declared', 'ims', 'reduced', 'rcm', 'reverse'], negWords: ['rate']
    },
    igst: {
      pos: [['integratedtax', 100], ['inputigst', 98], ['igstamount', 98], ['igst', 95], ['integrated', 70]],
      neg: ['percent', 'cess', 'actualitc', 'considered', 'itcamount', 'reduction', 'declared', 'ims', 'reduced', 'rcm', 'reverse'], negWords: ['rate']
    },
    cgst: {
      pos: [['centraltax', 100], ['inputcgst', 98], ['cgstamount', 98], ['cgst', 95], ['central', 70]],
      neg: ['percent', 'cess', 'actualitc', 'considered', 'itcamount', 'reduction', 'declared', 'ims', 'reduced', 'rcm', 'reverse'], negWords: ['rate']
    },
    sgst: {
      pos: [['stateuttax', 100], ['statetax', 100], ['sgstutgst', 100], ['inputsgst', 98], ['sgstamount', 98],
            ['sgst', 95], ['utgst', 90], ['utilitytax', 0]],
      neg: ['percent', 'cess', 'placeofsupply', 'actualitc', 'considered', 'itcamount', 'reduction', 'declared', 'ims', 'reduced', 'rcm', 'reverse'], negWords: ['rate']
    },
    gross: {
      pos: [['grosstotal', 100], ['invoicevalue', 95], ['totalinvoicevalue', 95], ['billamount', 80], ['invoiceamount', 80], ['gross', 70]],
      neg: ['note', 'document', 'taxable']
    },
    roundoff: { pos: [['roundoff', 100], ['rounding', 90], ['roundedoff', 100]], neg: [] },
    tds: { pos: [['tdsfor', 100], ['tdson', 100], ['tds', 90]], neg: ['tdsrate', 'receivable'] },
    rcm: { pos: [['supplyattractreversecharge', 100], ['attractreversecharge', 100], ['reversecharge', 95], ['rcmapplicable', 90], ['rcmyn', 90]], neg: ['tax', 'payable', 'amount', 'igst', 'cgst', 'sgst'] },
    rcmTax: { pos: [['rcm', 90], ['reversecharge', 90]], neg: ['attract', 'applicable', 'yn'] }
  };

  function headerToken(s) {
    return String(s == null ? '' : s).toLowerCase().replace(/[^a-z0-9]/g, '');
  }

  function scoreHeader(field, text) {
    const t = headerToken(text);
    if (!t) return 0;
    const rule = HEADER_RULES[field];
    for (const n of rule.neg) if (t.includes(n)) return 0;
    // whole-word exclusions (e.g. "IGST Rate %" is not an amount, but "Integrated Tax" contains the letters "rate")
    const words = String(text).toLowerCase().split(/[^a-z0-9%]+/);
    for (const w of rule.negWords || []) if (words.includes(w)) return 0;
    if (words.includes('%') && rule !== HEADER_RULES.taxable) return 0;
    let best = 0;
    for (const [p, s] of rule.pos) if (t.includes(p) && s > best) best = s;
    return best;
  }

  function cellText(v) {
    if (v == null) return '';
    if (v instanceof Date) return v.toISOString().slice(0, 10);
    return String(v).replace(/\s+/g, ' ').trim();
  }

  /** Copies the value of every merged range into all its cells (portal headings are merged). */
  function fillMerges(aoa, merges) {
    for (const m of merges || []) {
      if (m.e.r - m.s.r > 5) continue; // only header-style merges
      const v = (aoa[m.s.r] || [])[m.s.c];
      if (v == null || v === '') continue;
      for (let r = m.s.r; r <= m.e.r; r++) {
        if (!aoa[r]) aoa[r] = [];
        for (let c = m.s.c; c <= m.e.c; c++) if (aoa[r][c] == null || aoa[r][c] === '') aoa[r][c] = v;
      }
    }
    return aoa;
  }

  /** Composite header labels. A blank header cell inherits the text above (merged headers);
   *  when the row above is a group-heading row (e.g. "Tax amount" / "Actual ITC amount considered…")
   *  its text is prefixed: "Tax amount › Integrated tax(₹)". */
  function buildHeaders(aoa, hdrIdx) {
    const width = Math.max(0, ...aoa.slice(Math.max(0, hdrIdx - 2), hdrIdx + 6).map(r => (r ? r.length : 0)));
    const above = hdrIdx > 0 ? (aoa[hdrIdx - 1] || []) : [];
    const groupRow = new Set(above.map(cellText).filter(Boolean)).size >= 3;
    const out = [];
    for (let c = 0; c < width; c++) {
      const child = cellText((aoa[hdrIdx] || [])[c]);
      const parent = hdrIdx > 0 ? cellText(above[c]) : '';
      let label = child;
      if (child && groupRow && parent && parent !== child) label = parent + ' › ' + child;
      if (!label && parent) label = parent;
      if (!label && hdrIdx > 1) label = cellText((aoa[hdrIdx - 2] || [])[c]);
      out.push(label);
    }
    return out;
  }

  function scoreHeaderRow(labels) {
    let total = 0, fields = 0;
    for (const f of FIELDS) {
      if (f.check || f.rcmGroup) continue;
      let best = 0;
      for (const l of labels) best = Math.max(best, scoreHeader(f.key, l));
      if (best > 0) { total += best; fields++; }
    }
    return { total, fields };
  }

  /** Finds the most probable header row in the first 40 rows. */
  function detectHeaderRow(aoa) {
    let bestIdx = 0, best = { total: -1, fields: 0 };
    const limit = Math.min(aoa.length, 40);
    for (let i = 0; i < limit; i++) {
      const row = aoa[i] || [];
      if (!row.some(v => cellText(v))) continue;
      const sc = scoreHeaderRow(buildHeaders(aoa, i));
      if (sc.fields > best.fields || (sc.fields === best.fields && sc.total > best.total)) { best = sc; bestIdx = i; }
    }
    return { index: bestIdx, score: best.total, fields: best.fields };
  }

  // Column headings that are never part of the taxable value in a ledger-wise (Tally) register.
  const NOT_TAXABLE_TOKENS = ['gross', 'grandtotal', 'roundoff', 'rounding', 'tds', 'tcs', 'cess', 'igst', 'cgst', 'sgst', 'utgst', 'integratedtax',
    'centraltax', 'stateut', 'statetax', 'narration', 'voucher', 'gstin', 'invoice', 'particular', 'discount', 'quantity', 'closingbal', 'openingbal', 'rcm', 'reverse'];
  const NOT_TAXABLE_WORDS = ['total', 'rate', 'date', 'qty', 'pan', 'place', 'state', 'address', 'balance', 'value', 'amount', 'type', 'no', 'number',
    'ref', 'reference', 'order', 'godown', 'bill', 'party', 'serial', 'sl', 'gst', 'uin'];
  function notTaxableHeading(label) {
    const t = headerToken(label);
    if (NOT_TAXABLE_TOKENS.some(x => t.includes(x))) return true;
    const words = String(label).toLowerCase().split(/[^a-z0-9]+/);
    return words.some(w => NOT_TAXABLE_WORDS.includes(w));
  }

  function columnProfile(aoa, hdrIdx, c) {
    let nums = 0, nonzero = 0, text = 0;
    for (let i = hdrIdx + 1; i < aoa.length; i++) {
      const v = (aoa[i] || [])[c];
      if (v == null || v === '') continue;
      if (typeof v === 'number') { nums++; if (v !== 0) nonzero++; continue; }
      const p = parseAmount(v);
      if (!p.invalid && !p.blank) { nums++; if (p.v) nonzero++; } else if (!p.blank) text++;
    }
    return { nums, nonzero, text };
  }

  /**
   * Assigns columns to fields. Identity fields get one column each.
   * Amount fields may get SEVERAL columns which are added up – e.g. a Tally register with
   * "INPUT CGST (9%)" + "INPUT CGST 2.5%", or (no "Taxable Value" column) the taxable value
   * built as the sum of every purchase / expense ledger column.
   * @returns map {field: colIdx | colIdx[] | -1} plus map.ledgerMode (true when taxable was derived)
   */
  function autoMap(labels, aoa, hdrIdx) {
    const scores = {};
    for (const f of FIELDS) scores[f.key] = labels.map(l => scoreHeader(f.key, l));
    const map = {}, used = new Set();
    // a) identity fields – best single column (greedy by score)
    const single = ['gstin', 'invoice', 'date', 'name', 'gross'];
    const cand = [];
    for (const k of single) scores[k].forEach((s, c) => { if (s > 0) cand.push({ k, c, s }); });
    cand.sort((a, b) => b.s - a.s || a.c - b.c);
    for (const x of cand) { if (map[x.k] != null || used.has(x.c)) continue; map[x.k] = x.c; used.add(x.c); }
    // a2) reverse-charge flag: a Y/N text column
    {
      let bc = -1, bsc = 0;
      scores.rcm.forEach((sc, c) => { if (sc > bsc && !used.has(c)) { const p = aoa ? columnProfile(aoa, hdrIdx, c) : { nums: 0 }; if (!p.nums) { bsc = sc; bc = c; } } });
      if (bc >= 0) { map.rcm = bc; used.add(bc); }
    }
    // a3) RCM tax ledger columns (e.g. "RCM CGST Payable", "Input IGST (RCM)") – numeric, kept apart from normal input tax
    {
      const cols = [];
      scores.rcmTax.forEach((sc, c) => { if (sc > 0 && !used.has(c) && aoa && columnProfile(aoa, hdrIdx, c).nonzero > 0) cols.push(c); });
      if (cols.length) { map.rcmTax = cols.length === 1 ? cols[0] : cols; cols.forEach(c => used.add(c)); }
    }
    // b) tax heads, round-off, TDS – every strongly matching column (first one if only weak matches)
    for (const k of ['igst', 'cgst', 'sgst', 'roundoff', 'tds']) {
      const strong = [], weak = [];
      scores[k].forEach((s, c) => { if (used.has(c)) return; if (s >= 90) strong.push(c); else if (s > 0) weak.push([s, c]); });
      weak.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
      // the tax-amount block of the GST portal comes first; never take a later duplicate block
      const cols = strong.length ? (k === 'roundoff' || k === 'tds' || !aoa ? strong : strong.filter(c => !isPortalDuplicate(labels, c))) : (weak.length ? [weak[0][1]] : []);
      if (cols.length) { map[k] = cols.length === 1 ? cols[0] : cols; cols.forEach(c => used.add(c)); }
    }
    // c) taxable value – a real "Taxable Value" column, else the sum of ledger columns
    let best = -1, bs = 0;
    scores.taxable.forEach((s, c) => { if (!used.has(c) && s > bs) { bs = s; best = c; } });
    map.ledgerMode = false;
    if (best >= 0 && bs >= 80) { map.taxable = best; used.add(best); }
    else if (aoa) {
      const cols = [];
      labels.forEach((l, c) => {
        if (used.has(c) || !l) return;
        if (notTaxableHeading(l)) return;
        const p = columnProfile(aoa, hdrIdx, c);
        if (p.nonzero > 0 && p.text === 0) cols.push(c);
      });
      if (cols.length) { map.taxable = cols.length === 1 ? cols[0] : cols; map.ledgerMode = true; cols.forEach(c => used.add(c)); }
      else if (best >= 0) { map.taxable = best; used.add(best); }
    } else if (best >= 0) { map.taxable = best; used.add(best); }
    for (const f of FIELDS) if (map[f.key] == null) map[f.key] = -1;
    return map;
  }

  /** True when a column has an identical tax label earlier in the sheet (second block such as "Actual ITC…"). */
  function isPortalDuplicate(labels, c) {
    const leaf = l => headerToken(String(l).split('›').pop());
    for (let i = 0; i < c; i++) if (leaf(labels[i]) === leaf(labels[c]) && scoreHeader('igst', labels[i]) + scoreHeader('cgst', labels[i]) + scoreHeader('sgst', labels[i]) > 0) return true;
    return false;
  }

  function colsOf(v) { return Array.isArray(v) ? v : (v != null && v >= 0 ? [v] : []); }

  /* ------------------------------------------------------------------ */
  /* 2. VALUE PARSERS                                                    */
  /* ------------------------------------------------------------------ */

  const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
  const GSTIN_RE_LOOSE = /^[0-9]{2}[A-Z0-9]{10}[0-9A-Z]{3}$/; // UIN / TDS / NRTP style 15-char ids
  const GSTIN_CHARS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';

  function gstinCheckChar(first14) {
    let sum = 0;
    for (let i = 0; i < 14; i++) {
      const v = GSTIN_CHARS.indexOf(first14[i]);
      if (v < 0) return null;
      const p = v * (i % 2 === 0 ? 1 : 2);
      sum += Math.floor(p / 36) + (p % 36);
    }
    return GSTIN_CHARS[(36 - (sum % 36)) % 36];
  }

  /** @returns 'VALID' | 'BLANK' | 'INVALID_FORMAT' | 'INVALID_CHECKSUM' */
  function validateGSTIN(g) {
    if (!g) return 'BLANK';
    if (g.length !== 15) return 'INVALID_FORMAT';
    if (!GSTIN_RE.test(g)) return GSTIN_RE_LOOSE.test(g) ? 'VALID_SPECIAL' : 'INVALID_FORMAT';
    const st = parseInt(g.slice(0, 2), 10);
    if (!(st >= 1 && st <= 38) && st !== 97 && st !== 99) return 'INVALID_FORMAT';
    return gstinCheckChar(g.slice(0, 14)) === g[14] ? 'VALID' : 'INVALID_CHECKSUM';
  }

  /** Converts a JS number to integer paise with Excel-like (15 significant digit) half-up rounding. */
  function numberToPaise(n) {
    if (!isFinite(n)) return null;
    const neg = n < 0;
    const s = Number(Math.abs(n).toPrecision(15)).toFixed(6);
    const [ip, fp] = s.split('.');
    let p = parseInt(ip, 10) * 100 + parseInt(fp.slice(0, 2), 10);
    if (fp.charCodeAt(2) >= 53) p += 1;
    return neg ? -p : p;
  }

  /**
   * Parses Indian-style amounts: 1,23,456.78 | ₹ 2,500 | Rs. 100/- | (500.00) | 1,000.00 Dr | blank | '-'
   * @returns {{v:number|null, blank:boolean, invalid:boolean}}  v in paise
   */
  function parseAmount(raw, absolute) {
    if (raw == null || raw === '') return { v: 0, blank: true, invalid: false };
    if (typeof raw === 'number') {
      const p = numberToPaise(raw);
      if (p == null) return { v: 0, blank: false, invalid: true };
      return { v: absolute ? Math.abs(p) : p, blank: false, invalid: false };
    }
    if (typeof raw === 'boolean') return { v: 0, blank: false, invalid: true };
    let s = String(raw).trim();
    if (s === '' || /^[-–—]+$/.test(s) || /^nil$/i.test(s)) return { v: 0, blank: true, invalid: false };
    let neg = false;
    if (/^\(.*\)$/.test(s)) { neg = true; s = s.slice(1, -1); }
    s = s.replace(/₹|rs\.?|inr/gi, '').replace(/\/-\s*$/, '');
    const drcr = s.match(/\s*(dr|cr)\.?\s*$/i);
    if (drcr) s = s.slice(0, drcr.index);
    s = s.replace(/[,\s]/g, '');
    if (/^-/.test(s)) { neg = !neg; s = s.slice(1); }
    if (/-$/.test(s)) { neg = !neg; s = s.slice(0, -1); }
    if (!/^\d*\.?\d+$|^\d+\.$/.test(s)) return { v: 0, blank: false, invalid: true };
    let p = numberToPaise(parseFloat(s));
    if (p == null) return { v: 0, blank: false, invalid: true };
    if (neg) p = -p;
    return { v: absolute ? Math.abs(p) : p, blank: false, invalid: false };
  }

  const MONTHS = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12 };

  function mkDate(y, m, d) {
    y = +y; m = +m; d = +d;
    if (y < 100) y += 2000;
    if (!(y >= 1990 && y <= 2100 && m >= 1 && m <= 12 && d >= 1)) return null;
    const dim = new Date(Date.UTC(y, m, 0)).getUTCDate();
    if (d > dim) return null;
    return { y, m, d, day: Math.round(Date.UTC(y, m - 1, d) / 86400000) };
  }

  function excelSerialToDate(n) {
    if (!(n > 0 && n < 2958466)) return null;
    // Excel epoch 1899-12-30 (accounts for the 1900 leap-year bug for dates after 1-Mar-1900)
    const ms = Math.round((Math.floor(n) - 25569) * 86400000);
    const dt = new Date(ms);
    return mkDate(dt.getUTCFullYear(), dt.getUTCMonth() + 1, dt.getUTCDate());
  }

  /** Parses Excel serials, JS Dates and common Indian date strings (DD-MM-YYYY first). */
  function parseDate(raw) {
    if (raw == null || raw === '') return { v: null, blank: true, invalid: false };
    if (raw instanceof Date && !isNaN(raw)) return { v: mkDate(raw.getFullYear(), raw.getMonth() + 1, raw.getDate()), blank: false, invalid: false };
    if (typeof raw === 'number') { const v = excelSerialToDate(raw); return { v, blank: false, invalid: !v }; }
    const s = String(raw).trim().replace(/\s+/g, ' ');
    if (!s) return { v: null, blank: true, invalid: false };
    let m, v = null;
    if ((m = s.match(/^(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})(?:[ T].*)?$/))) v = mkDate(m[1], m[2], m[3]);
    else if ((m = s.match(/^(\d{1,2})[-\/. ](\d{1,2})[-\/. ](\d{2}|\d{4})(?: .*)?$/))) v = mkDate(m[3], m[2], m[1]);
    else if ((m = s.match(/^(\d{1,2})[-\/ .]?([A-Za-z]{3,9})[-\/ .,]*(\d{2}|\d{4})$/))) {
      const mo = MONTHS[m[2].toLowerCase().slice(0, 4)] || MONTHS[m[2].toLowerCase().slice(0, 3)];
      if (mo) v = mkDate(m[3], mo, m[1]);
    } else if ((m = s.match(/^([A-Za-z]{3,9})[ -](\d{1,2}),?[ -](\d{2}|\d{4})$/))) {
      const mo = MONTHS[m[1].toLowerCase().slice(0, 3)];
      if (mo) v = mkDate(m[3], mo, m[2]);
    } else if (/^\d{5}(\.\d+)?$/.test(s)) v = excelSerialToDate(parseFloat(s));
    return { v, blank: false, invalid: !v };
  }

  function fmtDate(d) {
    if (!d) return '';
    return String(d.d).padStart(2, '0') + '-' + String(d.m).padStart(2, '0') + '-' + d.y;
  }

  function fmtMoney(p) {
    if (p == null) return '';
    const neg = p < 0; p = Math.abs(p);
    const r = Math.floor(p / 100), ps = String(p % 100).padStart(2, '0');
    let s = String(r);
    if (s.length > 3) { // Indian digit grouping
      const last3 = s.slice(-3); let rest = s.slice(0, -3);
      rest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',');
      s = rest + ',' + last3;
    }
    return (neg ? '-' : '') + s + '.' + ps;
  }

  function invoiceText(raw) {
    if (raw == null) return '';
    if (typeof raw === 'number') {
      if (Number.isInteger(raw)) return String(raw);
      return String(Number(raw.toPrecision(15)));
    }
    if (raw instanceof Date) return fmtDate(mkDate(raw.getFullYear(), raw.getMonth() + 1, raw.getDate()));
    return String(raw).replace(/[  -​]/g, ' ').trim();
  }

  /* ------------------------------------------------------------------ */
  /* 3. RECORD IMPORT & VALIDATION                                       */
  /* ------------------------------------------------------------------ */

  const ISSUE_TEXT = {
    GSTIN_BLANK: 'GSTIN is blank – record cannot be auto-matched',
    INVALID_FORMAT: 'GSTIN format is invalid',
    INVALID_CHECKSUM: 'GSTIN check digit is invalid',
    INV_BLANK: 'Invoice number is blank – record cannot be auto-matched',
    DATE_BLANK: 'Invoice date is blank',
    DATE_INVALID: 'Invoice date could not be read',
    AMOUNT_INVALID: 'Amount is not a valid number (treated as 0)',
    DUPLICATE: 'Duplicate invoice in the same file',
    NO_GST: 'No taxable value and no GST (e.g. TDS-only or adjustment voucher) – not expected in GSTR-8A',
    GROSS_MISMATCH: 'Taxable value + GST does not agree with the invoice value / gross total – check that every ledger column is mapped'
  };

  /**
   * @param aoa        rows (array of arrays) as read by SheetJS with header:1, raw:true
   * @param hdrIdx     0-based header row index
   * @param map        {field: colIdx|-1}
   * @param src        'T' (Tally) or 'G' (GSTR)
   */
  function parseRecords(aoa, hdrIdx, map, src, opts) {
    opts = opts || {};
    const records = [], excluded = [];
    for (let i = hdrIdx + 1; i < aoa.length; i++) {
      const row = aoa[i] || [];
      if (!row.some(v => cellText(v) !== '')) continue; // fully blank line – not a record
      const get = k => { const cs = colsOf(map[k]); return cs.length ? row[cs[0]] : ''; };
      const gstin = cellText(get('gstin')).toUpperCase().replace(/\s/g, '');
      const inv = invoiceText(get('invoice'));
      const name = cellText(get('name'));
      // Report total rows (Tally "Grand Total", portal "Total") are excluded but REPORTED, never silently dropped.
      const rowText = row.map(cellText).join(' ');
      if (!gstin && !inv && /(^|\s)(grand\s*)?(sub\s*)?total\b/i.test(rowText)) {
        excluded.push({ src, row: i + 1, reason: 'Total / summary line (no GSTIN and no invoice number)', text: rowText.slice(0, 160) });
        continue;
      }
      const r = { id: src + (i + 1), src, row: i + 1, gstin, name, inv, issues: [] };
      r.gstinStatus = validateGSTIN(gstin);
      if (r.gstinStatus === 'BLANK') r.issues.push({ code: 'GSTIN_BLANK' });
      else if (r.gstinStatus === 'INVALID_FORMAT' || r.gstinStatus === 'INVALID_CHECKSUM') r.issues.push({ code: r.gstinStatus, detail: gstin });
      if (!inv) r.issues.push({ code: 'INV_BLANK' });
      const dRaw = get('date');
      const pd = parseDate(dRaw);
      r.date = pd.v; r.dateRaw = cellText(dRaw);
      if (map.date >= 0) {
        if (pd.blank) r.issues.push({ code: 'DATE_BLANK' });
        else if (pd.invalid) r.issues.push({ code: 'DATE_INVALID', detail: r.dateRaw });
      }
      r.rcm = /^\s*(y|yes)\s*$/i.test(cellText(get('rcm')));
      for (const k of AMOUNT_FIELDS.concat(CHECK_FIELDS, ['rcmTax'])) {
        let v = 0;
        for (const c of colsOf(map[k])) {
          const pa = parseAmount(row[c], !!opts.absAmounts);
          v += pa.v;
          if (pa.invalid && AMOUNT_FIELDS.includes(k)) r.issues.push({ code: 'AMOUNT_INVALID', detail: (AMOUNT_LABEL[k]) + ' – column "' + cellText((opts.labels || [])[c] || '') + '": "' + cellText(row[c]) + '"' });
        }
        r[k] = v;
      }
      const tax = r.igst + r.cgst + r.sgst;
      if (r.taxable === 0 && tax === 0) r.issues.push({ code: 'NO_GST' });
      else if (src === 'T' && colsOf(map.gross).length && r.gross) {
        // Gross Total = taxable + GST − TDS ± round off (Tally shows round off without sign)
        const diff = r.gross - (r.taxable + tax - Math.abs(r.tds));
        if (Math.abs(diff) > Math.abs(r.roundoff) + 100) r.issues.push({ code: 'GROSS_MISMATCH', detail: 'Invoice value ₹' + fmtMoney(r.gross) + ' vs taxable + tax' + (r.tds ? ' − TDS' : '') + ' ₹' + fmtMoney(r.taxable + tax - Math.abs(r.tds)) + ' (difference ₹' + fmtMoney(diff) + ')' });
      }
      records.push(r);
    }
    return { records, excluded };
  }

  /* ------------------------------------------------------------------ */
  /* 4. INVOICE NUMBER NORMALISATION                                     */
  /* ------------------------------------------------------------------ */

  const DEFAULT_SETTINGS = {
    separators: ' -/\\._,#:;\'"()[]',
    ignoreCase: true,
    stripLeadingZeros: true,
    stripFY: true,               // ignore FY suffix such as /2025-26 in Level-3 numeric comparison
    enableL3: true,
    enableL4: true,
    enableL5: true,              // numeric portion + date (amounts differ)  -> reported as TAX DIFFERENCE
    enableL6: true,              // same amounts + date, number written differently -> PARTIALLY MATCHED (confirm)
    rcmSeparate: true,           // RCM invoices: tax is payable by the recipient, so only taxable value decides the status
    fuzzyThreshold: 80,          // %
    tol: { taxable: 100, igst: 100, cgst: 100, sgst: 100 }, // paise (₹1.00 each)
    dateTolDays: 0,              // date difference above this => flagged (PARTIALLY MATCHED)
    validationWindowDays: 7,     // Level-3/4 candidates must have dates within this window
    absAmounts: false
  };

  function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\\-]/g, '\\$&'); }

  function stripZeros(run) { const s = run.replace(/^0+/, ''); return s === '' ? '0' : s; }

  /** Level-2 key: upper-case, separators removed, leading zeros dropped from each numeric run.
   *  Adjacent numeric runs that were separated keep a '|' marker so 2025/1 ≠ 202/51. */
  function normKey(inv, S) {
    if (!inv) return '';
    let s = S.ignoreCase ? inv.toUpperCase() : inv;
    const seps = S.separators || '';
    const tokens = seps ? s.split(new RegExp('[' + escapeRe(seps) + ']+')) : [s];
    let out = '';
    for (const tok of tokens) {
      if (!tok) continue;
      const t = S.stripLeadingZeros ? tok.replace(/\d+/g, stripZeros) : tok;
      if (out && /\d$/.test(out) && /^\d/.test(t)) out += '|';
      out += t;
    }
    return out;
  }

  const FY_RES = [
    /(?:F\.?Y\.?\s*)?(20\d{2})\s*[-\/]\s*(20\d{2}|\d{2})/g, // 2025-26, 2025/2026, FY2025-26
    /(20\d{2})(\d{2})$/                                     // trailing compact 202526
  ];

  function removeFY(s) {
    let out = s.replace(FY_RES[0], (m, a, b) => {
      const y1 = +a, y2 = b.length === 2 ? 2000 + +b : +b;
      return y2 === y1 + 1 ? ' ' : m;
    });
    const m = out.match(FY_RES[1]);
    if (m && 2000 + +m[2] === +m[1] + 1) out = out.slice(0, m.index);
    // two-digit financial year written as its own part: 25-26, /25-26, 25-26/
    // (scanned position by position so that "30/25-26" still finds "25-26")
    const re = /(?<![0-9])(\d{2})\s*[-\/]\s*(\d{2})(?![0-9])/g; let mm; const cut = [];
    while ((mm = re.exec(out))) {
      if (+mm[2] === +mm[1] + 1 && +mm[1] >= 15 && +mm[1] <= 60) cut.push([mm.index, mm.index + mm[0].length]);
      else re.lastIndex = mm.index + 1;
    }
    for (let i = cut.length - 1; i >= 0; i--) out = out.slice(0, cut[i][0]) + ' ' + out.slice(cut[i][1]);
    return out.replace(/F\.?Y\.?\s*$/i, '');
  }

  function numericKeysOf(s) {
    const runs = s.match(/\d+/g) || [];
    if (!runs.length) return [];
    const a = stripZeros(runs.join(''));
    const b = runs.map(stripZeros).join('');
    return a === b ? [a] : [a, b];
  }

  /** Drops parts that mix letters and digits (supplier codes such as HS35/, SB19WB) and keeps the plain numbers. */
  function plainNumberParts(s) {
    return s.split(/[^A-Z0-9]+/i).filter(t => /^\d+$/.test(t)).join('/');
  }

  function numericKeys(inv, S) {
    if (!inv) return [];
    const set = new Set(numericKeysOf(inv));
    const noFY = S.stripFY ? removeFY(inv.toUpperCase()) : inv.toUpperCase();
    if (S.stripFY) for (const k of numericKeysOf(noFY)) set.add(k);
    // e.g. "HS35/0211/25-26" -> 211 (the 35 belongs to the supplier's prefix)
    if (/[A-Z]\d|\d[A-Z]/i.test(noFY)) {
      const plain = plainNumberParts(noFY);
      if (plain) for (const k of numericKeysOf(plain)) set.add(k);
    }
    set.delete('0');
    return [...set];
  }

  function alphaKey(inv, S) {
    const s = S.stripFY ? removeFY(inv.toUpperCase()) : inv.toUpperCase();
    return s.replace(/[^A-Z]/g, '');
  }

  function exactKey(inv) { return inv.replace(/\s+/g, ' ').trim(); }

  function levenshtein(a, b) {
    if (a === b) return 0;
    const m = a.length, n = b.length;
    if (!m) return n; if (!n) return m;
    let prev = new Array(n + 1), cur = new Array(n + 1);
    for (let j = 0; j <= n; j++) prev[j] = j;
    for (let i = 1; i <= m; i++) {
      cur[0] = i;
      for (let j = 1; j <= n; j++) {
        const c = a[i - 1] === b[j - 1] ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + c);
      }
      [prev, cur] = [cur, prev];
    }
    return prev[n];
  }

  function similarity(a, b) {
    a = (a || '').replace(/\|/g, ''); b = (b || '').replace(/\|/g, '');
    if (!a || !b) return 0;
    return Math.round((1 - levenshtein(a, b) / Math.max(a.length, b.length)) * 100);
  }

  function prepareKeys(recs, S) {
    for (const r of recs) {
      r.kExact = exactKey(r.inv);
      r.kNorm = normKey(r.inv, S);
      r.kNum = numericKeys(r.inv, S);
      r.kAlpha = alphaKey(r.inv, S);
      r.totalTax = r.igst + r.cgst + r.sgst;
      r.eligible = !!(r.gstin && r.inv);
    }
  }

  /** Marks duplicates inside one source: same GSTIN + same normalised invoice number. Never merges them. */
  function markDuplicates(recs) {
    const groups = new Map();
    for (const r of recs) {
      r.dup = null;
      if (!r.gstin || !r.kNorm) continue;
      const k = r.gstin + '\u0000' + r.kNorm;
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(r);
    }
    const out = [];
    let gid = 0;
    for (const [, members] of groups) {
      if (members.length < 2) continue;
      gid++;
      const same = members.every(m => AMOUNT_FIELDS.every(f => m[f] === members[0][f]));
      const info = { group: (members[0].src === 'T' ? 'TD' : 'GD') + gid, count: members.length, sameAmounts: same, members: members.map(m => m.id) };
      for (const m of members) m.dup = info;
      out.push(info);
    }
    return out;
  }

  /* ------------------------------------------------------------------ */
  /* 5. MATCHING                                                         */
  /* ------------------------------------------------------------------ */

  function within(a, b, tol) { return Math.abs(a - b) <= tol; }

  function datesWithin(t, g, days) {
    if (!t.date || !g.date) return true; // missing date: rely on amounts only
    return Math.abs(t.date.day - g.date.day) <= days;
  }

  function isRcmPair(t, g, S) { return S.rcmSeparate && (g.rcm || t.rcm); }
  function financialOK(t, g, S) {
    const totTol = S.tol.igst + S.tol.cgst + S.tol.sgst;
    const taxOK = isRcmPair(t, g, S) || within(t.totalTax, g.totalTax, totTol);
    return within(t.taxable, g.taxable, S.tol.taxable) && taxOK && datesWithin(t, g, S.validationWindowDays);
  }
  function headsOK(t, g, S) {
    const heads = isRcmPair(t, g, S) ? ['taxable'] : AMOUNT_FIELDS;
    return heads.every(f => within(t[f], g[f], S.tol[f]));
  }

  /** Returns {ok, sim} for the given level. */
  function levelTest(level, t, g, S) {
    switch (level) {
      case 1: return { ok: t.kExact === g.kExact };
      case 2: return { ok: !!t.kNorm && t.kNorm === g.kNorm };
      case 3: {
        if (!t.kNum.length || !g.kNum.length) return { ok: false };
        if (!t.kNum.some(k => g.kNum.includes(k))) return { ok: false };
        // INV/001 vs ABC/001 must never match: differing alphabetic prefixes are rejected
        if (t.kAlpha && g.kAlpha && t.kAlpha !== g.kAlpha) return { ok: false };
        return { ok: financialOK(t, g, S) };
      }
      case 4: {
        if (t.kNorm.length < 3 || g.kNorm.length < 3) return { ok: false };
        const sim = similarity(t.kNorm, g.kNorm);
        if (sim < S.fuzzyThreshold) return { ok: false, sim };
        if (!financialOK(t, g, S)) return { ok: false, sim };
        // all four heads must agree for a fuzzy suggestion
        if (!headsOK(t, g, S)) return { ok: false, sim };
        return { ok: true, sim };
      }
      case 5: { // same numeric portion + same supplier + dates close, amounts may differ
        if (!t.date || !g.date || !t.kNum.length || !g.kNum.length) return { ok: false };
        if (!t.kNum.some(k => g.kNum.includes(k))) return { ok: false };
        if (t.kAlpha && g.kAlpha && t.kAlpha !== g.kAlpha) return { ok: false };
        return { ok: Math.abs(t.date.day - g.date.day) <= S.validationWindowDays };
      }
      case 6: { // invoice number written differently, but every amount and the date agree
        if (!t.date || !g.date || !t.taxable) return { ok: false };
        // conflicting prefixes (INV/001 vs ABC/001) are evidence of DIFFERENT invoices – never pair them
        if (t.kAlpha && g.kAlpha && t.kAlpha !== g.kAlpha) return { ok: false };
        if (Math.abs(t.date.day - g.date.day) > S.validationWindowDays) return { ok: false };
        return { ok: headsOK(t, g, S), sim: similarity(t.kNorm, g.kNorm) };
      }
    }
    return { ok: false };
  }

  const STATUS = {
    EXACT: 'EXACT MATCH',
    FORMAT: 'MATCHED WITH INVOICE FORMAT DIFFERENCE',
    TAXDIFF: 'MATCHED WITH TAX DIFFERENCE',
    PARTIAL: 'PARTIALLY MATCHED',
    ONLY_T: 'ONLY IN TALLY',
    ONLY_G: 'ONLY IN GSTR-8A',
    DUP: 'DUPLICATE INVOICE',
    AMB: 'AMBIGUOUS MATCH'
  };
  const MATCHED_STATUSES = [STATUS.EXACT, STATUS.FORMAT, STATUS.TAXDIFF, STATUS.PARTIAL];

  const METHOD_NAME = {
    1: 'L1 – Exact invoice number',
    2: 'L2 – Normalised invoice number',
    3: 'L3 – Numeric portion + financial validation',
    4: 'L4 – Fuzzy similarity + financial validation',
    5: 'L5 – Numeric portion + invoice date',
    6: 'L6 – Same amounts + invoice date',
    M: 'Manual link'
  };

  function sum(recs, f) { let s = 0; for (const r of recs) s += r[f]; return s; }

  function q(s) { return '"' + s + '"'; }

  function explain(level, t, g, S, sim) {
    const parts = ['Same GSTIN (' + t.gstin + ').'];
    if (level === 1) parts.push('Invoice numbers identical after trimming spaces: ' + q(t.kExact) + '.');
    if (level === 2) parts.push('Normalised invoice numbers equal: ' + q(t.inv) + ' → ' + t.kNorm + ', ' + q(g.inv) + ' → ' + g.kNorm + '.');
    if (level === 3) {
      const k = t.kNum.find(x => g.kNum.includes(x));
      parts.push('Numeric portion equal (' + k + ') for ' + q(t.inv) + ' and ' + q(g.inv) + '; alphabetic parts compatible (' +
        (t.kAlpha || '—') + ' / ' + (g.kAlpha || '—') + '); taxable value and total tax within tolerance' +
        (t.date && g.date ? '; dates ' + Math.abs(t.date.day - g.date.day) + ' day(s) apart (window ' + S.validationWindowDays + ')' : '; date not available on one side') + '.');
    }
    if (level === 4) parts.push('Invoice numbers ' + sim + '% similar (' + t.kNorm + ' vs ' + g.kNorm + '); taxable value, every tax head and date validated. Fuzzy match – please review and confirm.');
    if (level === 5) {
      const k = t.kNum.find(x => g.kNum.includes(x));
      parts.push('Numeric portion equal (' + k + ') for ' + q(t.inv) + ' and ' + q(g.inv) + '; alphabetic parts compatible; invoice dates ' + Math.abs(t.date.day - g.date.day) + ' day(s) apart. Only one invoice qualifies on each side. Amounts are compared below.');
    }
    if (level === 6) parts.push('Invoice numbers differ (' + q(t.inv) + ' vs ' + q(g.inv) + ') but taxable value, IGST, CGST, SGST all agree and invoice dates are ' + Math.abs(t.date.day - g.date.day) + ' day(s) apart; only one invoice qualifies on each side. Please verify the invoice number and confirm.');
    return parts.join(' ');
  }

  function buildMatchRow(tRecs, gRecs, level, S, extra) {
    const totals = {}, diffs = {};
    for (const f of AMOUNT_FIELDS) {
      totals['t_' + f] = sum(tRecs, f); totals['g_' + f] = sum(gRecs, f);
      diffs[f] = totals['t_' + f] - totals['g_' + f];
    }
    const notes = [];
    const rcm = !!(S.rcmSeparate && (gRecs.some(r => r.rcm) || tRecs.some(r => r.rcm)));
    const taxDiffHeads = AMOUNT_FIELDS.filter(f => Math.abs(diffs[f]) > S.tol[f] && !(rcm && f !== 'taxable'));
    if (rcm) {
      const t8 = sum(gRecs, 'igst') + sum(gRecs, 'cgst') + sum(gRecs, 'sgst');
      notes.push('RCM supply (GSTR-8A: reverse charge = Y) – GST ₹' + fmtMoney(t8) + ' is payable by you under reverse charge; status is based on taxable value, the tax is reconciled in the RCM report');
      const booked = sum(tRecs, 'igst') + sum(tRecs, 'cgst') + sum(tRecs, 'sgst');
      if (booked) notes.push('Input GST ₹' + fmtMoney(booked) + ' is booked in the Tally purchase voucher for this RCM supply – check');
    }
    for (const f of taxDiffHeads) notes.push(AMOUNT_LABEL[f] + ' differs by ₹' + fmtMoney(diffs[f]));
    let dateMismatch = false, dateDiff = null, gstinDiff = false;
    if (tRecs.length === 1 && gRecs.length === 1) {
      const t = tRecs[0], g = gRecs[0];
      if (t.date && g.date) {
        dateDiff = t.date.day - g.date.day;
        if (Math.abs(dateDiff) > S.dateTolDays) { dateMismatch = true; notes.push('Invoice dates differ by ' + Math.abs(dateDiff) + ' day(s)'); }
      } else notes.push('Invoice date missing in ' + (!t.date && !g.date ? 'both files' : !t.date ? 'Tally' : 'GSTR-8A'));
      if (t.gstin !== g.gstin) { gstinDiff = true; notes.push('Different GSTINs linked manually (' + t.gstin + ' vs ' + g.gstin + ') – correct the GSTIN in Tally'); }
    }
    if (tRecs.some(r => r.issues && r.issues.some(i => i.code === 'NO_GST'))) notes.push('Tally voucher has no taxable value and no GST (TDS-only / adjustment entry) – the purchase and ITC may be booked in another voucher or not booked');
    else if (tRecs.length && tRecs.every(r => !r.taxable) && sum(tRecs, 'igst') + sum(tRecs, 'cgst') + sum(tRecs, 'sgst')) notes.push('Tally voucher has GST but no taxable value in the purchase / expense ledger columns – check the ledger used');
    const multi = tRecs.length > 1 || gRecs.length > 1;
    if (multi) notes.push('Split / consolidated reconciliation approved by user (' + tRecs.length + ' Tally : ' + gRecs.length + ' GSTR-8A)');
    const invEqual = tRecs.length === 1 && gRecs.length === 1 && tRecs[0].kExact === gRecs[0].kExact;
    let status;
    if (taxDiffHeads.length) status = STATUS.TAXDIFF;
    else if (multi || gstinDiff) status = STATUS.PARTIAL;
    else if (level === 4 || level === 6) status = STATUS.PARTIAL;
    else if (dateMismatch) status = STATUS.PARTIAL;
    else if (invEqual) status = STATUS.EXACT;
    else status = STATUS.FORMAT;
    const sim = extra && extra.sim != null ? extra.sim
      : similarity(tRecs.map(r => r.kNorm).join(''), gRecs.map(r => r.kNorm).join(''));
    let confidence;
    if (level === 1) confidence = 100;
    else if (level === 2) confidence = 95;
    else if (level === 3) confidence = (tRecs[0].date && gRecs[0].date && tRecs[0].date.day === gRecs[0].date.day) ? 90 : 85;
    else if (level === 4) confidence = Math.min(80, sim);
    else if (level === 5) confidence = 75;
    else if (level === 6) confidence = 60;
    else confidence = 100;
    const ids = tRecs.map(r => r.id).sort().join(',') + '|' + gRecs.map(r => r.id).sort().join(',');
    return Object.assign({
      rcm, key: 'M:' + ids, kind: 'MATCH', t: tRecs, g: gRecs, level,
      method: METHOD_NAME[level], status, confidence, sim, notes, diffs, totals, dateDiff,
      explanation: level === 'M' ? (extra && extra.explanation) || 'Linked manually by user.' : explain(level, tRecs[0], gRecs[0], S, sim)
    }, extra || {});
  }

  function singleRow(r, status, extra) {
    const isT = r.src === 'T';
    const totals = {}, diffs = {};
    for (const f of AMOUNT_FIELDS) {
      totals['t_' + f] = isT ? r[f] : 0; totals['g_' + f] = isT ? 0 : r[f];
      diffs[f] = totals['t_' + f] - totals['g_' + f];
    }
    return Object.assign({
      rcm: !!r.rcm, key: (isT ? 'T:' : 'G:') + r.id, kind: isT ? 'T' : 'G', t: isT ? [r] : [], g: isT ? [] : [r],
      level: null, method: '', status, confidence: null, sim: null, notes: [], diffs, totals, explanation: ''
    }, extra || {});
  }

  /** Small union-find for building connected components of candidate edges. */
  function components(edges) {
    const parent = new Map();
    const find = x => { while (parent.get(x) !== x) { parent.set(x, parent.get(parent.get(x))); x = parent.get(x); } return x; };
    for (const e of edges) {
      for (const n of [e.t.id, e.g.id]) if (!parent.has(n)) parent.set(n, n);
      const a = find(e.t.id), b = find(e.g.id);
      if (a !== b) parent.set(a, b);
    }
    const comps = new Map();
    for (const e of edges) {
      const root = find(e.t.id);
      if (!comps.has(root)) comps.set(root, { t: new Map(), g: new Map(), edges: [] });
      const c = comps.get(root);
      c.t.set(e.t.id, e.t); c.g.set(e.g.id, e.g); c.edges.push(e);
    }
    return [...comps.values()];
  }

  /**
   * Main reconciliation.
   * @param T  Tally records    @param G  GSTR records
   * @param S  settings         @param manual {links:[{t:[ids], g:[ids], remark, ts}], forbidden:[ 'Tid|Gid' ]}
   * @param onProgress optional (fraction) callback; returns a Promise
   */
  async function reconcile(T, G, S, manual, onProgress) {
    S = Object.assign({}, DEFAULT_SETTINGS, S || {});
    S.tol = Object.assign({}, DEFAULT_SETTINGS.tol, S.tol || {});
    manual = manual || { links: [], forbidden: [] };
    const forbidden = new Set(manual.forbidden || []);
    prepareKeys(T, S); prepareKeys(G, S);
    const dupT = markDuplicates(T), dupG = markDuplicates(G);
    const byId = new Map([...T, ...G].map(r => [r.id, r]));
    const used = new Set();
    const rows = [];
    const skippedLinks = [];

    // 1. Manual links take precedence over every automatic decision.
    for (const link of manual.links || []) {
      const tr = link.t.map(id => byId.get(id)), gr = link.g.map(id => byId.get(id));
      if (tr.some(x => !x) || gr.some(x => !x) || [...link.t, ...link.g].some(id => used.has(id)) || !tr.length || !gr.length) {
        skippedLinks.push(link); continue;
      }
      [...link.t, ...link.g].forEach(id => used.add(id));
      rows.push(buildMatchRow(tr, gr, 'M', S, {
        manual: true, linkId: link.id, method: METHOD_NAME.M + (link.fromLevel ? ' (confirmed ' + METHOD_NAME[link.fromLevel].slice(0, 2) + ' suggestion)' : ''),
        explanation: 'Linked manually by user' + (link.ts ? ' on ' + link.ts : '') + (link.remark ? ' – "' + link.remark + '"' : '') + '.'
      }));
    }

    // 2. Automatic matching, strictly within the same GSTIN.
    const groups = new Map();
    for (const r of [...T, ...G]) {
      if (used.has(r.id) || !r.eligible) continue;
      if (!groups.has(r.gstin)) groups.set(r.gstin, { t: [], g: [] });
      groups.get(r.gstin)[r.src === 'T' ? 't' : 'g'].push(r);
    }
    const amb = new Map(); // id -> {level, cands:[{id, inv, level, sim}]}
    const levels = [1, 2].concat(S.enableL3 ? [3] : [], S.enableL4 ? [4] : [], S.enableL5 ? [5] : [], S.enableL6 ? [6] : []);
    let gi = 0; const gTotal = groups.size || 1;
    for (const [, grp] of groups) {
      gi++;
      if (onProgress && gi % 25 === 0) { onProgress(gi / gTotal); await new Promise(r => setTimeout(r, 0)); }
      if (!grp.t.length || !grp.g.length) continue;
      for (const level of levels) {
        const tFree = grp.t.filter(r => !used.has(r.id));
        const gFree = grp.g.filter(r => !used.has(r.id));
        if (!tFree.length || !gFree.length) break;
        const edges = [];
        for (const t of tFree) for (const g of gFree) {
          if (forbidden.has(t.id + '|' + g.id)) continue;
          const res = levelTest(level, t, g, S);
          if (res.ok) edges.push({ t, g, sim: res.sim });
        }
        for (const c of components(edges)) {
          const ts = [...c.t.values()], gs = [...c.g.values()];
          if (ts.length === 1 && gs.length === 1 && !ts[0].dup && !gs[0].dup) {
            rows.push(buildMatchRow(ts, gs, level, S, { sim: c.edges[0].sim }));
          } else {
            for (const r of [...ts, ...gs]) {
              const others = c.edges.filter(e => e.t === r || e.g === r).map(e => {
                const o = e.t === r ? e.g : e.t;
                return { id: o.id, inv: o.inv, row: o.row, level, sim: similarity(r.kNorm, o.kNorm), dup: !!o.dup };
              });
              amb.set(r.id, { level, cands: others });
            }
          }
          for (const r of [...ts, ...gs]) used.add(r.id);
        }
      }
    }
    if (onProgress) onProgress(1);

    // 3. Hints for records that remain unmatched (never matched automatically – shown for the user to decide).
    const hints = new Map();
    const free = [...T, ...G].filter(r => !used.has(r.id) && !r.dup && r.inv);
    const freeG = free.filter(r => r.src === 'G'), freeT = free.filter(r => r.src === 'T');
    const tolT = S.tol.taxable;
    const hintFor = (r, pool) => {
      const out = [];
      for (const o of pool) {
        const sameG = r.gstin === o.gstin;
        const numEq = r.kNum.length && o.kNum.length && r.kNum.some(k => o.kNum.includes(k)) && (!r.kAlpha || !o.kAlpha || r.kAlpha === o.kAlpha);
        const amtEq = r.taxable !== 0 && Math.abs(r.taxable - o.taxable) <= tolT;
        const gap = r.date && o.date ? Math.abs(r.date.day - o.date.day) : null;
        let why = '';
        if (sameG && (numEq || amtEq) && (gap == null || gap <= 45)) why = numEq && amtEq ? 'same number and taxable value' : numEq ? 'same invoice number' : 'same taxable value';
        else if (!sameG && r.gstin && o.gstin && (r.kNorm === o.kNorm || numEq) && amtEq && (gap == null || gap <= 31)) why = 'same invoice number and taxable value under a DIFFERENT GSTIN (' + o.gstin + ')';
        if (!why) continue;
        if (sameG && !numEq && gap != null && gap > 15) continue; // amount-only hints need close dates
        out.push({ id: o.id, inv: o.inv, row: o.row, level: 'hint', sim: similarity(r.kNorm, o.kNorm), dup: false, hint: why, crossGstin: !sameG, gap, score: (numEq ? 2 : 0) + (amtEq ? 2 : 0) + (sameG ? 1 : 0) - (gap || 0) / 100 });
      }
      return out.sort((a, b) => b.score - a.score).slice(0, 5);
    };
    for (const r of freeT) { const h = hintFor(r, freeG); if (h.length) hints.set(r.id, h); }
    for (const r of freeG) { const h = hintFor(r, freeT); if (h.length) hints.set(r.id, h); }

    // 4. Everything not matched gets exactly one row (each record appears in exactly one row).
    for (const r of [...T, ...G]) {
      if (used.has(r.id) && !amb.has(r.id)) continue;
      const a = amb.get(r.id);
      const side = r.src === 'T' ? 'GSTR-8A' : 'Tally';
      const candTxt = a ? a.cands.map(c => q(c.inv) + ' (row ' + c.row + (c.dup ? ', duplicate' : '') + ')').join(', ') : '';
      if (r.dup) {
        rows.push(singleRow(r, STATUS.DUP, {
          dupGroup: r.dup.group, cands: a ? a.cands : [],
          method: a ? 'Not auto-matched (duplicate)' : '',
          explanation: 'Invoice appears ' + r.dup.count + ' times in ' + (r.src === 'T' ? 'Tally' : 'GSTR-8A') + ' for this GSTIN (group ' + r.dup.group + ', ' +
            (r.dup.sameAmounts ? 'identical amounts' : 'DIFFERENT amounts') + '). Duplicates are never merged – resolve manually.' +
            (a ? ' Possible ' + side + ' counterpart(s): ' + candTxt + '.' : ' No ' + side + ' counterpart found.')
        }));
      } else if (a) {
        rows.push(singleRow(r, STATUS.AMB, {
          cands: a.cands, method: 'Ambiguous at ' + METHOD_NAME[a.level].slice(0, 2),
          explanation: (a.cands.length > 1 ? 'More than one ' + side + ' invoice qualifies' : 'The ' + side + ' candidate also qualifies for another invoice or is a duplicate') +
            ' at ' + METHOD_NAME[a.level] + '. Candidates: ' + candTxt + '. Select the correct one manually.'
        }));
      } else {
        const why = [];
        if (!r.gstin) why.push('GSTIN blank');
        if (!r.inv) why.push('invoice number blank');
        const noGst = r.issues.some(i => i.code === 'NO_GST');
        const h = hints.get(r.id) || [];
        rows.push(singleRow(r, r.src === 'T' ? STATUS.ONLY_T : STATUS.ONLY_G, {
          noGst, cands: h, hasHint: h.length > 0, crossHint: h.some(x => x.crossGstin),
          method: h.length ? 'Possible counterpart – not auto-matched' : '',
          explanation: (why.length ? 'Not eligible for automatic matching (' + why.join(', ') + ').' : 'No ' + side + ' invoice with the same GSTIN qualified at any matching level.') +
            (noGst ? ' This entry has no taxable value and no GST (e.g. TDS-only / adjustment voucher), so it is not expected in GSTR-8A.' : '') +
            (h.length ? ' POSSIBLE COUNTERPART(S) – verify and link manually: ' + h.map(x => q(x.inv) + ' (row ' + x.row + ': ' + x.hint + (x.gap ? ', dates ' + x.gap + ' day(s) apart' : '') + ')').join('; ') + '.' : '')
        }));
      }
    }

    for (const row of rows) {
      const any = row.t[0] || row.g[0];
      row.gstin = (row.t[0] && row.t[0].gstin) || (row.g[0] && row.g[0].gstin) || '';
      row.name = (row.t.find(r => r.name) || row.g.find(r => r.name) || {}).name || '';
      row.sortDay = any && any.date ? any.date.day : null;
    }
    rows.sort((a, b) => (a.gstin < b.gstin ? -1 : a.gstin > b.gstin ? 1 : 0) || ((a.sortDay || 0) - (b.sortDay || 0)));
    return { rows, dupT, dupG, skippedLinks, settings: S };
  }

  /** Counts & financial totals for a set of rows. */
  function summarize(rows) {
    const c = { tally: 0, gstr: 0, matched: 0 };
    for (const k of Object.values(STATUS)) c[k] = 0;
    const fin = {};
    for (const f of AMOUNT_FIELDS) fin[f] = { t: 0, g: 0 };
    for (const r of rows) {
      c.tally += r.t.length; c.gstr += r.g.length;
      c[r.status] = (c[r.status] || 0) + 1;
      if (MATCHED_STATUSES.includes(r.status)) c.matched++;
      for (const f of AMOUNT_FIELDS) { fin[f].t += r.totals['t_' + f]; fin[f].g += r.totals['g_' + f]; }
    }
    fin.total = { t: fin.igst.t + fin.cgst.t + fin.sgst.t, g: fin.igst.g + fin.cgst.g + fin.sgst.g };
    return { counts: c, fin };
  }

  /** RCM lines and totals: 8A RCM tax vs tax booked in Tally. */
  function rcmSummary(rows) {
    const list = rows.filter(r => r.rcm || r.t.some(x => x.rcmTax));
    const tot = { n: 0, taxable8A: 0, taxableT: 0, igst: 0, cgst: 0, sgst: 0, bookedT: 0, rcmTaxT: 0, notInTally: 0, notInTallyTax: 0, noTaxable: 0 };
    for (const r of list) {
      tot.n++;
      for (const f of ['igst', 'cgst', 'sgst']) tot[f] += sum(r.g, f);
      tot.taxable8A += sum(r.g, 'taxable'); tot.taxableT += sum(r.t, 'taxable');
      tot.bookedT += sum(r.t, 'igst') + sum(r.t, 'cgst') + sum(r.t, 'sgst');
      tot.rcmTaxT += sum(r.t, 'rcmTax');
      const g8 = sum(r.g, 'igst') + sum(r.g, 'cgst') + sum(r.g, 'sgst');
      if (!r.t.length) { tot.notInTally++; tot.notInTallyTax += g8; }
      else if (r.g.length && !sum(r.t, 'taxable')) tot.noTaxable++;
    }
    tot.tax8A = tot.igst + tot.cgst + tot.sgst;
    // B: RCM recorded / paid in Tally = invoices the user has reviewed (confirmed)
    tot.conf = { n: 0, igst: 0, cgst: 0, sgst: 0, total: 0 };
    tot.withRcm8A = 0;
    for (const r of list) {
      if (!r.g.some(x => x.rcm)) continue;
      tot.withRcm8A++;
      if (!r.reviewed) continue;
      const h = rcmPaidHeads(r);
      tot.conf.n++; tot.conf.igst += h.igst; tot.conf.cgst += h.cgst; tot.conf.sgst += h.sgst;
    }
    tot.conf.total = tot.conf.igst + tot.conf.cgst + tot.conf.sgst;
    return { list, tot };
  }

  /** RCM amount recorded in Tally for one reviewed line, by head. Default = the 8A RCM tax;
   *  when the user typed the Tally amount (r.rcmPaid) it is split over the heads in the 8A proportion. */
  function rcmPaidHeads(r) {
    const g = { igst: sum(r.g, 'igst'), cgst: sum(r.g, 'cgst'), sgst: sum(r.g, 'sgst') };
    const g8 = g.igst + g.cgst + g.sgst;
    if (r.rcmPaid == null || r.rcmPaid === g8) return g;
    if (!g8) return { igst: 0, cgst: Math.round(r.rcmPaid / 2), sgst: r.rcmPaid - Math.round(r.rcmPaid / 2) };
    const igst = Math.round(r.rcmPaid * g.igst / g8), cgst = Math.round(r.rcmPaid * g.cgst / g8);
    return { igst, cgst, sgst: r.rcmPaid - igst - cgst };
  }

  /** Ranks candidate counterparts for the manual-matching screen. */
  function rankCandidates(base, pool, S) {
    S = Object.assign({}, DEFAULT_SETTINGS, S || {});
    return pool.map(o => {
      const sim = similarity(base.kNorm, o.kNorm);
      const numHit = base.kNum && o.kNum && base.kNum.some(k => o.kNum.includes(k));
      const dTax = Math.abs(base.taxable - o.taxable);
      const amtScore = dTax === 0 ? 1 : Math.max(0, 1 - dTax / Math.max(1, Math.abs(base.taxable)));
      const sameG = base.gstin === o.gstin;
      const dateGap = base.date && o.date ? Math.abs(base.date.day - o.date.day) : null;
      const score = (sameG ? 40 : 0) + sim * 0.3 + (numHit ? 10 : 0) + amtScore * 20 + (dateGap != null ? Math.max(0, 10 - dateGap) : 0);
      return { rec: o, sim, numHit, sameG, dateGap, score: Math.round(score) };
    }).sort((a, b) => b.score - a.score);
  }

  function toExcelSerial(d) { return d ? (Date.UTC(d.y, d.m - 1, d.d) - Date.UTC(1899, 11, 30)) / 86400000 : null; }

  return {
    rcmSummary, rcmPaidHeads, FIELDS, AMOUNT_FIELDS, CHECK_FIELDS, MULTI_FIELDS, AMOUNT_LABEL, fillMerges, colsOf, columnProfile, STATUS, MATCHED_STATUSES, METHOD_NAME, ISSUE_TEXT, DEFAULT_SETTINGS,
    detectHeaderRow, buildHeaders, autoMap, scoreHeader, parseRecords, validateGSTIN, gstinCheckChar,
    parseAmount, parseDate, numberToPaise, fmtMoney, fmtDate, toExcelSerial, normKey, numericKeys, alphaKey,
    similarity, prepareKeys, markDuplicates, reconcile, summarize, rankCandidates, removeFY
  };
});
