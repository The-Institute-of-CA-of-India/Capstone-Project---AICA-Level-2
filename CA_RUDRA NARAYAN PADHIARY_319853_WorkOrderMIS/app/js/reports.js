/* WO MIS — report builders, alert engine, shared table rendering */
'use strict';
(function (M) {
  const E = M.esc, C = M.C;
  const R = M.R = {};

  // ---------- shared HTML helpers ----------
  const GLYPH = { G: '✓', Y: '!', R: '✕', B: '•', N: '·' };
  M.chip = (c, l) => '<span class="chip ' + c + '"><b aria-hidden="true">' + GLYPH[c] + '</b>' + E(l) + '</span>';
  M.stChip = l => M.chip(M.xport.statusCode(l), l);
  M.DAYST = { 'Updated': 'G', 'Pending': 'R', 'Partially Updated': 'Y', 'Awaiting Certification': 'Y', 'No work day': 'B' };
  M.dayChip = l => M.chip(M.DAYST[l] || 'B', l);
  M.bar = (pct, cls) => '<div class="bar ' + (cls || '') + '"><i style="width:' + Math.max(0, Math.min(100, pct || 0)).toFixed(1) + '%"></i></div>';
  M.table = function (rep, o) {
    o = o || {};
    const isN = c => ['num', 'int', 'money', 'pct'].includes(c.t);
    const cell = (c, r) => {
      if (o.cell) { const h = o.cell(c, r); if (h != null) return h; }
      const v = r[c.k];
      if (c.t === 'status') return v ? (c.day ? M.dayChip(v) : M.stChip(v)) : '';
      if (c.t === 'money') return v == null || v === '' ? '' : M.fm(v);
      return E(M.xport.cellText(c, v));
    };
    if (!rep.rows.length) return '<div class="tw"><div class="empty"><b>' + E(o.emptyTitle || 'No records') + '</b>' + E(o.emptyText || 'Nothing matches the selected period and filters.') + '</div></div>';
    return '<div class="tw ' + (o.cls || '') + '"><table><thead><tr>' + rep.cols.map(c => '<th class="' + (isN(c) ? 'n ' : '') + (c.h.length > 14 ? 'wrap' : '') + '">' + E(c.h) + '</th>').join('') + '</tr></thead><tbody>' +
      rep.rows.map((r, i) => '<tr ' + (o.rowAttr ? o.rowAttr(r, i) : '') + '>' + rep.cols.map(c => '<td class="' + (isN(c) ? 'n' : c.t === 'date' ? 'nw' : '') + '">' + cell(c, r) + '</td>').join('') + '</tr>').join('') +
      (rep.totals ? '<tr class="tot">' + rep.cols.map(c => '<td class="' + (isN(c) ? 'n' : '') + '">' + (c.t === 'money' && rep.totals[c.k] != null && rep.totals[c.k] !== '' ? M.fm(rep.totals[c.k]) : E(M.xport.cellText(c, rep.totals[c.k]))) + '</td>').join('') + '</tr>' : '') +
      '</tbody></table></div>';
  };
  const sumCols = (rows, keys, label, labelKey) => { const t = {}; keys.forEach(k => t[k] = rows.reduce((s, r) => s + M.num(r[k]), 0)); t[labelKey || 'woNo'] = label || 'Total'; return t; };
  const singleUom = wos => { const u = [...new Set(wos.map(w => (w.uom || '').trim()))]; return u.length === 1; };
  R.singleUom = singleUom;
  const cf = area => (M.S.settings.customFields || []).filter(f => f.area === area);
  const lineIter = (P, wos, key, fn) => wos.forEach(w => C.days(w.id, P.from, P.to).forEach(r => (r.day[key] || []).forEach((ln, i) => fn(w, r, ln, i))));

  // ---------- report builders ----------
  R.summary = function () {
    const P = M.period(), wos = M.woList(); const su = singleUom(wos);
    const rows = wos.map(w => {
      const s = M.woSummary(w, P);
      return { woNo: w.woNo, sl: w.itemNo || 1, name: w.name, loc: w.location, inch: w.inchargeName, uom: w.uom, mgmt: s.mgmt, min: s.min, actual: s.ag.prod, cert: s.ag.cert, pend: s.ag.pend, tPct: s.tPct, mPct: s.mPct, variance: s.ag.prod - s.mgmt, cum: s.cum, balance: s.balance, prog: s.progress, valueDone: s.ag.prod * s.rate, run: s.ag.run, bd: s.ag.bd, idle: s.ag.idle, scrap: s.ag.scrap, mp: s.ag.mp, diesel: s.ag.dieselL, otH: s.ag.otHours, otC: s.ag.otCost, pen: s.pot, st: s.st.l, wst: w.status };
    });
    const t = sumCols(rows, ['valueDone', 'run', 'bd', 'idle', 'scrap', 'mp', 'diesel', 'otH', 'pen'].concat(su ? ['mgmt', 'min', 'actual', 'cert', 'pend', 'variance', 'cum', 'balance'] : []), 'Total');
    if (su && t.mgmt) { t.tPct = t.actual / t.mgmt * 100; t.mPct = t.min ? t.actual / t.min * 100 : null; }
    return {
      title: 'Management Summary MIS', sheet: 'Management Summary', period: P.label, rows, totals: rows.length ? t : null,
      note: su ? '' : 'Quantities are not totalled because the selected work orders use different units of measurement; value and resource columns are totalled.',
      cols: [{ h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Site', k: 'loc', t: 'text' }, { h: 'Site In-charge', k: 'inch', t: 'text' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'Mgmt Target', k: 'mgmt', t: 'num' }, { h: 'Min Production Target', k: 'min', t: 'num' }, { h: 'Actual Production', k: 'actual', t: 'num' }, { h: 'Certified Qty', k: 'cert', t: 'num' }, { h: 'Pending Certification', k: 'pend', t: 'num' }, { h: 'Target Achievement %', k: 'tPct', t: 'pct' }, { h: 'Min Production %', k: 'mPct', t: 'pct' }, { h: 'Shortfall / Surplus', k: 'variance', t: 'num' }, { h: 'Cumulative Production', k: 'cum', t: 'num' }, { h: 'Balance WO Qty', k: 'balance', t: 'num' }, { h: 'WO Progress %', k: 'prog', t: 'pct' }, { h: 'Production Value', k: 'valueDone', t: 'money' }, { h: 'Equip. Running', k: 'run', t: 'int' }, { h: 'Equip. Breakdown', k: 'bd', t: 'int' }, { h: 'Equip. Idle', k: 'idle', t: 'int' }, { h: 'Equip. Scrap', k: 'scrap', t: 'int' }, { h: 'Manpower (latest)', k: 'mp', t: 'int' }, { h: 'Diesel Issued (L)', k: 'diesel', t: 'num' }, { h: 'Overtime Hours', k: 'otH', t: 'num' }, { h: 'Potential Penalty', k: 'pen', t: 'money' }, { h: 'Performance', k: 'st', t: 'status' }, { h: 'WO Status', k: 'wst', t: 'text' }]
    };
  };

  R.monthly = function () {
    const P = M.period(), rows = M.monthRows(M.woList(), P).map(r => ({ _r: r, woNo: r.wo.woNo, sl: r.wo.itemNo || 1, name: r.wo.name, month: M.ml(r.ym), uom: r.wo.uom, mgmt: r.t.mgmt, min: r.t.min, actual: r.actual, cert: r.cert, uncert: r.uncert, variance: r.variance, tPct: r.tPct, mPct: r.mPct, balance: r.balance, st: r.st.l, ov: r.t.overridden ? 'Month override' : '' }));
    return {
      title: 'Work Order-wise Monthly MIS', sheet: 'Monthly MIS', period: P.label, rows,
      cols: [{ h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Reporting Month', k: 'month', t: 'text' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'Management Monthly Target', k: 'mgmt', t: 'num' }, { h: 'Monthly Min Production Target', k: 'min', t: 'num' }, { h: 'Actual Monthly Production', k: 'actual', t: 'num' }, { h: 'Certified Quantity', k: 'cert', t: 'num' }, { h: 'Uncertified Production', k: 'uncert', t: 'num' }, { h: 'Production Shortfall / Surplus', k: 'variance', t: 'num' }, { h: 'Target Achievement %', k: 'tPct', t: 'pct' }, { h: 'Min Production Achievement %', k: 'mPct', t: 'pct' }, { h: 'Balance WO Quantity', k: 'balance', t: 'num' }, { h: 'Monthly Performance Status', k: 'st', t: 'status' }, { h: 'Target Source', k: 'ov', t: 'text' }]
    };
  };

  // every expected or entered day for the filtered work orders
  R.dayRows = function (P) {
    const out = [], today = M.today();
    M.woList().forEach(w => {
      const seen = new Set();
      C.days(w.id, P.from, P.to).forEach(r => { seen.add(r.date); out.push({ w, date: r.date, day: r.day, a: r.a, st: r.a.nowork ? 'No work day' : r.st }); });
      C.expectedDates(w, P.from, P.to).forEach(d => { if (!seen.has(d)) out.push({ w, date: d, day: null, a: C.dayAgg(null), st: 'Pending', due: d === today }); });
    });
    return out.sort((a, b) => a.date === b.date ? (String(a.w.woNo).localeCompare(String(b.w.woNo), undefined, { numeric: true }) || (a.w.itemNo || 1) - (b.w.itemNo || 1)) : a.date < b.date ? 1 : -1);
  };

  R.production = function (filt) {
    const P = M.period(), cfs = cf('production');
    let rows = R.dayRows(P).map(x => {
      const prod = (x.day && x.day.prod) || [];
      const o = { _x: x, date: x.date, woNo: x.w.woNo, sl: x.w.itemNo || 1, name: x.w.name, inch: x.w.inchargeName, shifts: prod.length > 1 ? prod.map(p => (p.shift || '-') + ': ' + M.fq(M.num(p.qty))).join(', ') : (prod[0] && prod[0].shift) || '', prod: x.day ? x.a.prod : null, cert: x.day ? x.a.cert : null, pend: x.day ? x.a.pend : null, uom: x.w.uom, remarks: prod.map(p => p.remarks).filter(Boolean).join('; '), manual: prod.map(p => p.manual).filter(Boolean).join('; '), adj: prod.some(p => p.adjAuth) ? 'Authorised adjustment: ' + prod.map(p => p.adjReason).filter(Boolean).join('; ') : '', st: x.due ? 'Pending' : x.st, by: x.day ? M.nameOf(x.day.by) : '', at: x.day ? M.fdt(x.day.at) : '' };
      cfs.forEach(f => o['cf_' + f.key] = x.day && x.day.custom ? x.day.custom[f.key] : '');
      return o;
    });
    if (filt && filt.prodStatus) rows = rows.filter(r => r.st === filt.prodStatus);
    if (filt && filt.cert === 'pending') rows = rows.filter(r => r.pend > 0);
    if (filt && filt.cert === 'certified') rows = rows.filter(r => r.prod > 0 && !(r.pend > 0));
    const su = singleUom(M.woList());
    return {
      title: 'Daily Production Register', sheet: 'Daily Production', period: P.label, rows,
      totals: su && rows.length ? Object.assign(sumCols(rows, ['prod', 'cert', 'pend']), { woNo: '', date: 'Total' }) : null,
      cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Site In-charge', k: 'inch', t: 'text' }, { h: 'Shift', k: 'shifts', t: 'text' }, { h: 'Daily Production Qty', k: 'prod', t: 'num' }, { h: 'Daily Certified Qty', k: 'cert', t: 'num' }, { h: 'Daily Pending Certification', k: 'pend', t: 'num' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'Daily Remarks', k: 'remarks', t: 'text' }, { h: 'Additional Manual Entry', k: 'manual', t: 'text' }]
        .concat(cfs.map(f => ({ h: f.label, k: 'cf_' + f.key, t: f.type === 'number' ? 'num' : 'text' })))
        .concat([{ h: 'Data Entry Status', k: 'st', t: 'status', day: true }, { h: 'Adjustment', k: 'adj', t: 'text' }, { h: 'Entered / Modified By', k: 'by', t: 'text' }, { h: 'Entry Time', k: 'at', t: 'text' }])
    };
  };

  R.resources = function () {
    const P = M.period(), cfs = cf('site');
    const rows = [];
    M.woList().forEach(w => C.days(w.id, P.from, P.to).forEach(r => {
      const a = Object.assign({}, r.a), cm = C.mpOn(w.id, r.date), ce = C.eqOn(w.id, r.date); if (ce && ce.from) { const c = C.eqCount(ce.lines); a.eqTotal = c.total; a.run = c.run; a.idle = c.idle; a.bd = c.bd; a.scrap = c.scrap; } if (cm && cm.from) { const g = C.dayAgg({ manpower: cm.lines }); ['mp', 'present', 'halfDay', 'absent', 'otPersons', 'otHours'].forEach(k => a[k] = g[k] + (k === 'otPersons' ? r.a.otLegP : k === 'otHours' ? r.a.otLegH : 0)); }
      const o = { date: r.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, dieselL: a.dieselL, eqTotal: a.eqTotal, run: a.run, bd: a.bd, idle: a.idle, scrap: a.scrap, eqHours: a.eqHours, mp: a.mp, present: a.present, half: a.halfDay, absent: a.absent, otPersons: a.otPersons, otHours: a.otHours, otCost: a.otCost, notes: r.day.notes || '' };
      cfs.forEach(f => o['cf_' + f.key] = r.day.custom ? r.day.custom[f.key] : '');
      rows.push(o);
    }));
    rows.sort((a, b) => a.date < b.date ? 1 : -1);
    return {
      title: 'Daily Resource Deployment Register', sheet: 'Resource Register', period: P.label, rows,
      totals: rows.length ? Object.assign(sumCols(rows, ['dieselL', 'otPersons', 'otHours'].concat(cfs.filter(f => f.type === 'number').map(f => 'cf_' + f.key))), { woNo: '', date: 'Total' }) : null,
      cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Diesel Issued (L)', k: 'dieselL', t: 'num' }, { h: 'Equipment (total)', k: 'eqTotal', t: 'int' }, { h: 'Running', k: 'run', t: 'int' }, { h: 'Idle', k: 'idle', t: 'int' }, { h: 'Breakdown', k: 'bd', t: 'int' }, { h: 'Scrap', k: 'scrap', t: 'int' }, { h: 'Total Manpower', k: 'mp', t: 'num' }, { h: 'Present', k: 'present', t: 'int' }, { h: 'Half Day', k: 'half', t: 'int' }, { h: 'Absent', k: 'absent', t: 'int' }, { h: 'OT Persons', k: 'otPersons', t: 'int' }, { h: 'OT Hours', k: 'otHours', t: 'num' }, { h: 'Additional Manual Description', k: 'notes', t: 'text' }]
        .concat(cfs.map(f => ({ h: f.label, k: 'cf_' + f.key, t: f.type === 'number' ? 'num' : 'text' })))
    };
  };

  R.certified = function () {
    const P = M.period(), wos = M.woList(), today = M.today();
    const rows = wos.map(w => { const a = C.agg(w.id, P.from, P.to); const to = P.to < today ? P.to : today; const cc = C.cumCert(w.id, to), cp = C.cum(w.id, to); return { woNo: w.woNo, sl: w.itemNo || 1, name: w.name, uom: w.uom, actual: a.prod, cert: a.cert, pct: a.prod ? a.cert / a.prod * 100 : null, certValue: a.cert * M.num(w.rate), cumProd: cp, cumCert: cc, cumPct: cp ? cc / cp * 100 : null, cumCertValue: cc * M.num(w.rate) }; });
    return {
      title: 'Certified Quantity Report', sheet: 'Certified Qty', period: P.label, rows, totals: rows.length ? sumCols(rows, ['certValue', 'cumCertValue'].concat(singleUom(wos) ? ['actual', 'cert', 'cumProd', 'cumCert'] : [])) : null,
      cols: [{ h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'Actual Production', k: 'actual', t: 'num' }, { h: 'Certified Quantity', k: 'cert', t: 'num' }, { h: 'Certified %', k: 'pct', t: 'pct' }, { h: 'Certified Value', k: 'certValue', t: 'money' }, { h: 'Cumulative Production', k: 'cumProd', t: 'num' }, { h: 'Cumulative Certified', k: 'cumCert', t: 'num' }, { h: 'Cumulative Certified %', k: 'cumPct', t: 'pct' }, { h: 'Cumulative Certified Value', k: 'cumCertValue', t: 'money' }]
    };
  };

  R.pendingCert = function () {
    const P = M.period(), today = M.today(), rows = [];
    M.woList().forEach(w => C.days(w.id, P.from, P.to).forEach(r => { if (r.a.pend > 1e-9) rows.push({ date: r.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, inch: w.inchargeName, uom: w.uom, prod: r.a.prod, cert: r.a.cert, pend: r.a.pend, age: M.diffDays(r.date, today), val: r.a.pend * M.num(w.rate), st: 'Awaiting Certification' }); }));
    rows.sort((a, b) => b.age - a.age);
    return {
      title: 'Pending Certification Report', sheet: 'Pending Certification', period: P.label, rows, totals: rows.length ? Object.assign(sumCols(rows, ['val'].concat(singleUom(M.woList()) ? ['prod', 'cert', 'pend'] : [])), { date: 'Total', woNo: '' }) : null,
      cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Site In-charge', k: 'inch', t: 'text' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'Production', k: 'prod', t: 'num' }, { h: 'Certified', k: 'cert', t: 'num' }, { h: 'Pending Certification', k: 'pend', t: 'num' }, { h: 'Pending (days)', k: 'age', t: 'int' }, { h: 'Pending Value', k: 'val', t: 'money' }, { h: 'Status', k: 'st', t: 'status' }]
    };
  };

  const lineRep = (key, title, sheet, cols, map, sumK) => function () {
    const P = M.period(), rows = [];
    lineIter(P, M.woList(), key, (w, r, ln) => rows.push(Object.assign({ date: r.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name }, map(ln, w))));
    rows.sort((a, b) => a.date < b.date ? 1 : -1);
    return { title, sheet, period: P.label, rows, totals: rows.length && sumK ? Object.assign(sumCols(rows, sumK), { date: 'Total', woNo: '' }) : null, cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }].concat(cols) };
  };
  R.equipment = function () { // daily equipment status per work order, from the diesel register
    const P = M.period(), rows = [];
    M.woList().forEach(w => C.eqDays(w.id, P.from, P.to).forEach(r => { const L = r.lines; if (!L.length) return; const by = s => L.filter(e => e.status === s); rows.push({ src: r.from ? 'Carried from ' + M.fd(r.from) : 'Entered', date: r.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, total: L.length, run: by('Running').length, idle: by('Idle').length, bd: by('Breakdown').length, scrap: by('Scrap').length, bdList: by('Breakdown').map(e => (e.name || '') + (e.number ? ' ' + e.number : '') + (e.remarks ? ' — ' + e.remarks : '')).join('; '), st: by('Breakdown').length ? 'Breakdown' : 'Running' }); }));
    rows.sort((a, b) => a.date < b.date ? 1 : -1);
    return { title: 'Equipment Deployment Report', sheet: 'Equipment', period: P.label, rows, cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Total Equipment', k: 'total', t: 'int' }, { h: 'No. Running', k: 'run', t: 'int' }, { h: 'Idle', k: 'idle', t: 'int' }, { h: 'Break Down', k: 'bd', t: 'int' }, { h: 'Scrap', k: 'scrap', t: 'int' }, { h: 'Equipment under Breakdown', k: 'bdList', t: 'text' }, { h: 'Status', k: 'st', t: 'status' }, { h: 'Source', k: 'src', t: 'text' }], note: 'Equipment status is taken from the daily diesel register (one line per equipment). Days without their own list show the equipment carried forward automatically.' };
  };
  R.manpower = function () { // one row per employee per day; days without their own entry show the crew carried forward
    const P = M.period(), rows = [];
    M.woList().forEach(w => C.mpDays(w.id, P.from, P.to).forEach(x => x.lines.forEach(m => {
      const srcTxt = x.from ? 'Carried from ' + M.fd(x.from) : 'Entered';
      if (C.isEmpLine(m)) rows.push({ date: x.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, emp: m.emp || '', pass: m.pass || '', cat: m.cat || '', desig: m.desig || '', att: m._carried ? 'Not entered' : m.att || 'Present', ot: m._carried ? '' : m.ot === 'Yes' ? 'Yes' : 'No', otCat: m.ot === 'Yes' ? m.otCat || '' : '', otH: m.ot === 'Yes' && (m.att || 'Present') !== 'Absent' ? C.otHours(m.otCat) : 0, remarks: m.remarks || '', src: srcTxt });
      else { const n = ['skilled', 'unskilled', 'operators', 'supervisors', 'drivers'].reduce((a, k) => a + M.num(m[k]), 0); rows.push({ date: x.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, emp: (m.category || 'Head count') + ' — ' + n + ' persons (older entry)', pass: '', cat: '', desig: '', att: '', ot: '', otCat: '', otH: 0, remarks: m.remarks || '', src: srcTxt }); }
    })));
    rows.sort((a, b) => a.date === b.date ? (a.woNo + a.emp).localeCompare(b.woNo + b.emp) : a.date < b.date ? 1 : -1);
    return { title: 'Manpower Deployment Report', sheet: 'Manpower', period: P.label, rows, totals: rows.length ? Object.assign(sumCols(rows, ['otH']), { date: 'Total', woNo: '', emp: rows.filter(r => r.att === 'Present').length + ' present, ' + rows.filter(r => r.att === 'Half day').length + ' half day, ' + rows.filter(r => r.att === 'Absent').length + ' absent' + (rows.some(r => r.att === 'Not entered') ? ', ' + rows.filter(r => r.att === 'Not entered').length + ' attendance not entered' : '') }) : null, note: 'Days without their own manpower entry show the latest saved crew, carried forward automatically (Source column).', cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Employee Name', k: 'emp', t: 'text' }, { h: 'Safety Pass Number', k: 'pass', t: 'text' }, { h: 'Category of Manpower', k: 'cat', t: 'text' }, { h: 'Designation', k: 'desig', t: 'text' }, { h: 'Attendance', k: 'att', t: 'status' }, { h: 'OT Applicable', k: 'ot', t: 'text' }, { h: 'OT Hours Category', k: 'otCat', t: 'text' }, { h: 'OT Hours', k: 'otH', t: 'num' }, { h: 'Remarks', k: 'remarks', t: 'text' }, { h: 'Source', k: 'src', t: 'text' }] };
  };
  R.diesel = function () {
    const P = M.period(), rows = [];
    M.woList().forEach(w => C.days(w.id, P.from, P.to).forEach(r => (r.day.diesel || []).forEach(l => rows.push({ date: r.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, eq: l.name || l.equipment || '', no: l.number || '', st: l.status || '', litres: M.num(l.litres), remarks: l.remarks || '' }))));
    rows.sort((a, b) => a.date < b.date ? 1 : -1);
    return { title: 'Diesel Consumption Report', sheet: 'Diesel', period: P.label, rows, totals: rows.length ? Object.assign(sumCols(rows, ['litres']), { date: 'Total', woNo: '' }) : null, cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Equipment Name', k: 'eq', t: 'text' }, { h: 'Equipment Number', k: 'no', t: 'text' }, { h: 'Status', k: 'st', t: 'status' }, { h: 'Diesel Issued (L)', k: 'litres', t: 'num' }, { h: 'Remarks', k: 'remarks', t: 'text' }] };
  };
  R.overtime = function () { // employees with OT applicable = Yes (including crews carried forward) plus older overtime register lines
    const P = M.period(), rows = [];
    M.woList().forEach(w => {
      C.mpDays(w.id, P.from, P.to).forEach(x => x.lines.filter(m => C.isEmpLine(m) && m.ot === 'Yes' && (m.att || 'Present') !== 'Absent').forEach(m => rows.push({ date: x.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, emp: m.emp || '', pass: m.pass || '', cat: m.cat || '', desig: m.desig || '', otCat: m.otCat || '', otH: C.otHours(m.otCat), remarks: m.remarks || '', src: x.from ? 'Carried from ' + M.fd(x.from) : 'Entered' })));
      C.days(w.id, P.from, P.to).forEach(r => (r.day.overtime || []).forEach(o => rows.push({ date: r.date, woNo: w.woNo, sl: w.itemNo || 1, name: w.name, emp: (o.category || 'Overtime') + ' — ' + M.num(o.persons) + ' persons (older entry)', pass: '', cat: '', desig: '', otCat: M.num(o.hours) + ' h/person', otH: M.num(o.persons) * M.num(o.hours), remarks: o.remarks || '', src: 'Entered' })));
    });
    rows.sort((a, b) => a.date < b.date ? 1 : -1);
    return { title: 'Overtime Report', sheet: 'Overtime', period: P.label, rows, totals: rows.length ? Object.assign(sumCols(rows, ['otH']), { date: 'Total', woNo: '', emp: rows.length + ' OT entries' }) : null, note: 'OT hours: P+1 = 1 hour … P+8 = 8 hours; Normal OT counts the hours set in Users & Settings. Days without their own manpower entry use the crew carried forward.', cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Employee Name', k: 'emp', t: 'text' }, { h: 'Safety Pass Number', k: 'pass', t: 'text' }, { h: 'Category of Manpower', k: 'cat', t: 'text' }, { h: 'Designation', k: 'desig', t: 'text' }, { h: 'OT Hours Category', k: 'otCat', t: 'text' }, { h: 'OT Hours', k: 'otH', t: 'num' }, { h: 'Remarks', k: 'remarks', t: 'text' }, { h: 'Source', k: 'src', t: 'text' }] };
  };

  R.penalty = function () {
    const P = M.period(), rows = M.monthRows(M.woList(), P).map(r => ({ _r: r, woNo: r.wo.woNo, sl: r.wo.itemNo || 1, name: r.wo.name, month: M.ml(r.ym), clause: r.wo.penaltyClause || '', uom: r.wo.uom, min: r.t.min, actual: r.actual, short: r.pn.shortfall, formula: r.pn.formula, pot: r.pn.potential, proj: r.pn.projected ? 'Projected (month running)' : 'Actual month', act: r.t.sheet.actualPenalty === '' || r.t.sheet.actualPenalty == null ? null : M.num(r.t.sheet.actualPenalty), remarks: r.t.sheet.penaltyRemarks || '' }));
    return {
      title: 'Penalty Monitoring Report', sheet: 'Penalty', period: P.label, rows, totals: rows.length ? Object.assign(sumCols(rows, ['pot', 'act']), { month: '' }) : null,
      note: 'Potential penalty is calculated only for work orders whose penalty rule has been configured and approved. No penalty is imposed automatically.',
      cols: [{ h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Month', k: 'month', t: 'text' }, { h: 'Penalty Clause Description', k: 'clause', t: 'text' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'Monthly Min Production Requirement', k: 'min', t: 'num' }, { h: 'Actual Production', k: 'actual', t: 'num' }, { h: 'Shortfall', k: 'short', t: 'num' }, { h: 'Penalty Rate / Formula', k: 'formula', t: 'text' }, { h: 'Potential Penalty Amount', k: 'pot', t: 'money' }, { h: 'Basis', k: 'proj', t: 'text' }, { h: 'Actual Penalty Amount', k: 'act', t: 'money' }, { h: 'Remarks', k: 'remarks', t: 'text' }]
    };
  };

  R.completion = function () {
    const today = M.today(), rows = M.woList().map(w => {
      const cum = C.cum(w.id, today), qty = M.num(w.qty), bal = qty - cum;
      const last30 = C.agg(w.id, M.addDays(today, -29), today).prod / 30;
      const proj = bal <= 0 ? 'Quantity completed' : last30 > 0 ? M.fd(M.addDays(today, Math.ceil(bal / last30))) : 'No recent production';
      const projISO = bal > 0 && last30 > 0 ? M.addDays(today, Math.ceil(bal / last30)) : null;
      const late = w.status !== 'Completed' && ((w.end && w.end < today && bal > 0) || (projISO && w.end && projISO > w.end));
      return { woNo: w.woNo, sl: w.itemNo || 1, name: w.name, start: w.start, end: w.end, uom: w.uom, qty, cum, bal, prog: qty ? cum / qty * 100 : 0, el: w.start && w.end ? Math.min(100, Math.max(0, M.diffDays(w.start, today) / Math.max(1, M.diffDays(w.start, w.end)) * 100)) : null, rem: w.end ? M.diffDays(today, w.end) : null, rate30: last30, proj, st: w.status === 'Completed' ? 'Completed' : late ? (w.end < today ? 'Delayed' : 'Projected delay') : 'On schedule', wst: w.status };
    });
    return {
      title: 'Work Order Completion Report', sheet: 'WO Completion', period: 'As on ' + M.fd(today), rows,
      cols: [{ h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Start Date', k: 'start', t: 'date' }, { h: 'Completion Date', k: 'end', t: 'date' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'WO Quantity', k: 'qty', t: 'num' }, { h: 'Cumulative Production', k: 'cum', t: 'num' }, { h: 'Balance Quantity', k: 'bal', t: 'num' }, { h: 'Quantity Progress %', k: 'prog', t: 'pct' }, { h: 'Time Elapsed %', k: 'el', t: 'pct' }, { h: 'Remaining Days', k: 'rem', t: 'int' }, { h: 'Avg Daily Rate (30 days)', k: 'rate30', t: 'num' }, { h: 'Projected Completion', k: 'proj', t: 'text' }, { h: 'Schedule Status', k: 'st', t: 'status' }, { h: 'WO Status', k: 'wst', t: 'text' }]
    };
  };

  R.pendingData = function () {
    const P = M.period(), today = M.today();
    const rows = R.dayRows(P).filter(x => x.st !== 'Updated' && x.st !== 'No work day').map(x => ({ date: x.date, woNo: x.w.woNo, sl: x.w.itemNo || 1, name: x.w.name, inch: x.w.inchargeName, phone: x.w.inchargePhone, st: x.due ? 'Pending' : x.st, what: !x.day ? (x.due ? 'Today’s entry not yet made' : 'No daily entry') : x.st === 'Awaiting Certification' ? 'Certified qty ' + M.fq(x.a.cert) + ' of ' + M.fq(x.a.prod) : x.st === 'Partially Updated' ? 'Missing: ' + [!x.a.hasEq && 'equipment', !x.a.hasMp && 'manpower'].filter(Boolean).join(', ') : 'Production quantity missing', age: M.diffDays(x.date, today), _x: x }));
    return {
      title: 'Pending Data Report', sheet: 'Pending Data', period: P.label, rows,
      cols: [{ h: 'Date', k: 'date', t: 'date' }, { h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: 'Site In-charge', k: 'inch', t: 'text' }, { h: 'Phone', k: 'phone', t: 'text' }, { h: 'Status', k: 'st', t: 'status', day: true }, { h: 'What is pending', k: 'what', t: 'text' }, { h: 'Days Outstanding', k: 'age', t: 'int' }]
    };
  };

  // consolidated MIS, grouped by: period | day | month | quarter | cum
  R.consolidated = function (group) {
    const P = M.period(), today = M.today(), fy = M.S.settings.fyStart, cfs = M.S.settings.customFields || [];
    group = group || 'period';
    const buckets = w => {
      if (group === 'cum') return [{ key: 'Inception to date', from: w.start || '0000-01-01', to: today }];
      if (group === 'period') return [{ key: P.label, from: P.from, to: P.to }];
      if (group === 'day') return C.days(w.id, P.from, P.to).map(r => ({ key: M.fd(r.date), from: r.date, to: r.date, sort: r.date }));
      const months = M.monthsIn(P.from, P.to);
      if (group === 'month') return months.map(ym => ({ key: M.ml(ym), from: ym + '-01' > P.from ? ym + '-01' : P.from, to: M.monthEnd(ym) < P.to ? M.monthEnd(ym) : P.to, sort: ym }));
      const qs = {}; months.forEach(ym => { const q = M.quarterOf(ym, fy); const f = ym + '-01' > P.from ? ym + '-01' : P.from, t = M.monthEnd(ym) < P.to ? M.monthEnd(ym) : P.to; if (!qs[q.key]) qs[q.key] = { key: q.label, from: f, to: t, sort: q.key }; else qs[q.key].to = t; });
      return Object.values(qs);
    };
    const rows = [];
    M.woList().forEach(w => buckets(w).filter(b => group === 'cum' || group === 'period' || ((!w.start || b.to >= w.start) && (!w.end || b.from <= w.end))).forEach(b => {
      const a = C.agg(w.id, b.from, b.to);
      let mg = 0, mn = 0;
      C.woMonths(w, b.from, b.to).forEach(ym => { const t = C.targets(w, ym); const share = group === 'day' ? 1 / M.dim(ym) : 1; mg += t.mgmt * share; mn += t.min * share; });
      const cum = C.cum(w.id, b.to < today ? b.to : today);
      const o = { woNo: w.woNo, sl: w.itemNo || 1, name: w.name, bucket: b.key, start: w.start, end: w.end, inch: w.inchargeName, phone: w.inchargePhone, desc: w.desc, clause: w.penaltyClause, uom: w.uom, rate: M.num(w.rate), qty: M.num(w.qty), value: M.num(w.qty) * M.num(w.rate), mgmt: mg, min: mn, actual: a.prod, cert: a.cert, pend: a.pend, balance: M.num(w.qty) - cum, diesel: a.dieselL, run: a.run, bd: a.bd, idle: a.idle, scrap: a.scrap, mp: a.mp, mpAvg: a.mpAvg, otH: a.otHours, otP: a.otPersons, notes: a.notes.slice(-3).join(' | '), _sort: (b.sort || '') + w.woNo + '/' + String(w.itemNo || 1).padStart(3, '0') };
      cfs.forEach(f => { const vals = C.days(w.id, b.from, b.to).map(r => r.day.custom && r.day.custom[f.key]).filter(v => v !== '' && v != null); o['cf_' + f.key] = f.type === 'number' ? vals.reduce((s, v) => s + M.num(v), 0) : vals.slice(-2).join(' | '); });
      rows.push(o);
    }));
    if (group === 'day' || group === 'month' || group === 'quarter') rows.sort((x, y) => x._sort < y._sort ? -1 : 1);
    const cols = [{ h: 'WO No.', k: 'woNo', t: 'text' }, { h: 'Sl. No.', k: 'sl', t: 'int' }, { h: 'Work Order Name', k: 'name', t: 'text' }, { h: group === 'day' ? 'Date' : group === 'month' ? 'Month' : group === 'quarter' ? 'Quarter' : 'Period', k: 'bucket', t: 'text' }, { h: 'WO Start Date', k: 'start', t: 'date' }, { h: 'WO Completion Date', k: 'end', t: 'date' }, { h: 'Site In-charge', k: 'inch', t: 'text' }, { h: 'Phone Number', k: 'phone', t: 'text' }, { h: 'Work Order Description', k: 'desc', t: 'text' }, { h: 'Penalty Clause', k: 'clause', t: 'text' }, { h: 'UOM', k: 'uom', t: 'text' }, { h: 'Rate', k: 'rate', t: 'num' }, { h: 'Work Order Quantity', k: 'qty', t: 'num' }, { h: 'Total Work Order Value', k: 'value', t: 'money' }, { h: 'Management Monthly Target', k: 'mgmt', t: 'num' }, { h: 'Monthly Minimum Production', k: 'min', t: 'num' }, { h: 'Actual Production', k: 'actual', t: 'num' }, { h: 'Certified Quantity', k: 'cert', t: 'num' }, { h: 'Pending Certification', k: 'pend', t: 'num' }, { h: 'Balance WO Quantity', k: 'balance', t: 'num' }, { h: 'Diesel Issued (L)', k: 'diesel', t: 'num' }, { h: 'Equipment Running', k: 'run', t: 'int' }, { h: 'Equipment Breakdown', k: 'bd', t: 'int' }, { h: 'Equipment Idle', k: 'idle', t: 'int' }, { h: 'Equipment Scrap', k: 'scrap', t: 'int' }, { h: 'Total Manpower (latest)', k: 'mp', t: 'int' }, { h: 'Avg Manpower / Day', k: 'mpAvg', t: 'num' }, { h: 'Total Overtime Hours', k: 'otH', t: 'num' }, { h: 'Employees on OT', k: 'otP', t: 'int' }, { h: 'Additional Manual Remarks', k: 'notes', t: 'text' }]
      .concat(cfs.map(f => ({ h: f.label, k: 'cf_' + f.key, t: f.type === 'number' ? 'num' : 'text' })));
    const lbl = { period: 'Selected period', day: 'Daily', month: 'Monthly', quarter: 'Quarterly', cum: 'Cumulative' }[group];
    return { title: 'Work Order-wise Consolidated MIS Report (' + lbl + ')', sheet: 'Consolidated MIS', period: group === 'cum' ? 'Inception to ' + M.fd(today) : P.label, rows, totals: rows.length ? Object.assign(sumCols(rows, ['value', 'diesel', 'otH', 'otP']), { bucket: '' }) : null, cols, note: 'Equipment and manpower columns show the latest reported day in each period (stock figures); production, diesel and overtime are period totals.' };
  };

  R.CATALOG = [
    ['summary', 'Management Summary MIS', 'One row per work order: targets, actual, certified, resources, penalty and status.'],
    ['monthly', 'Work Order-wise Monthly MIS', 'Month-by-month target vs minimum vs actual with achievement % and status.'],
    ['production', 'Daily Production Register', 'Every expected day: production, certification, pending, status, who entered it.'],
    ['resources', 'Daily Resource Deployment Register', 'Daily diesel, equipment, manpower and overtime per work order.'],
    ['certified', 'Certified Quantity Report', 'Certified vs actual for the period and cumulative, with certified value.'],
    ['pendingCert', 'Pending Certification Report', 'Every day with uncertified quantity, its age and value.'],
    ['equipment', 'Equipment Deployment Report', 'Daily equipment status: running, idle, breakdown and scrap, with breakdown details.'],
    ['manpower', 'Manpower Deployment Report', 'Employee-wise: safety pass, category, designation, attendance and OT by day.'],
    ['diesel', 'Diesel Consumption Report', 'Diesel issued per equipment with equipment number, status and remarks.'],
    ['overtime', 'Overtime Report', 'Employees on OT with OT hours category and hours.'],
    ['penalty', 'Penalty Monitoring Report', 'Shortfall against minimum production and approved penalty exposure.'],
    ['completion', 'Work Order Completion Report', 'Progress, time elapsed, projected completion and delay status.'],
    ['pendingData', 'Pending Data Report', 'Missing, partial and uncertified daily entries to chase.'],
    ['consolidated', 'Consolidated MIS Report', 'Every master and operational field per work order for the period.']
  ];
  R.build = key => key === 'consolidated' ? R.consolidated(M.S.misGroup || 'period') : R[key]();
  R.fileBase = rep => (rep.sheet || rep.title).replace(/[^A-Za-z0-9]+/g, '_') + '_' + rep.period.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '');
  R.exportRep = function (rep, fmt) {
    if (!M.can('export')) { M.toast('Your role cannot export reports', 'bad'); return; }
    const base = R.fileBase(rep);
    if (fmt === 'xlsx') M.xport.save(base + '.xlsx', M.xport.xlsx(rep));
    else if (fmt === 'pdf') M.xport.save(base + '.pdf', M.xport.pdf(rep));
    else M.xport.save(base + '.csv', M.xport.csv(rep));
  };
  M.exportBtns = (id) => M.can('export') ? '<div class="row" data-exp="' + id + '"><button class="btn sm" data-f="xlsx" type="button">Excel</button><button class="btn sm" data-f="pdf" type="button">PDF</button><button class="btn sm" data-f="csv" type="button">CSV</button></div>' : '';
  M.bindExport = (root, map) => root.querySelectorAll('[data-exp]').forEach(g => g.querySelectorAll('button').forEach(b => b.onclick = () => R.exportRep(map[g.dataset.exp](), b.dataset.f)));

  // ---------- alert engine ----------
  M.alerts = function () {
    const P = M.period(), today = M.today(), yest = M.addDays(today, -1), th = M.S.settings.thresholds, out = [];
    const add = (sev, type, w, title, detail, go) => out.push({ sev, type, w, title, detail, go });
    const wos = M.woList();
    M.monthRows(wos, P).forEach(r => {
      if (!r.t.mgmt && !r.t.min) return;
      const cur = M.ym(today);
      if (r.ym < cur) {
        if (r.actual < r.t.min) add('R', 'Minimum production not achieved', r.wo, M.ml(r.ym) + ': ' + M.fq(r.actual) + ' of minimum ' + M.fq(r.t.min) + ' ' + (r.wo.uom || ''), 'Shortfall ' + M.fq(r.t.min - r.actual) + ' (' + M.fp(r.mPct) + ' of minimum)', 'monthly');
        else if (r.actual < r.t.mgmt) add('Y', 'Monthly target not achieved', r.wo, M.ml(r.ym) + ': ' + M.fq(r.actual) + ' of target ' + M.fq(r.t.mgmt) + ' ' + (r.wo.uom || ''), 'Achievement ' + M.fp(r.tPct), 'monthly');
      } else if (r.ym === cur && r.st.c === 'Y' && r.wo.status === 'Active') add('Y', 'Monthly target not achieved', r.wo, 'Running below pro-rata minimum for ' + M.ml(r.ym), M.fq(r.actual) + ' so far vs ' + M.fq(r.t.min * M.num(today.slice(8)) / M.dim(cur)) + ' expected by today', 'monthly');
      if (r.pn.configured && r.pn.approved && r.pn.potential > 0) add('R', 'Potential penalty exposure', r.wo, M.ml(r.ym) + ': ' + M.fm(r.pn.potential) + (r.pn.projected ? ' projected' : ''), 'Shortfall ' + M.fq(r.pn.shortfall) + ' · ' + r.pn.formula, 'penalty');
      else if (r.pn.shortfall > 0 && !(r.pn.configured && r.pn.approved)) add('Y', 'Potential penalty exposure', r.wo, M.ml(r.ym) + ': shortfall ' + M.fq(r.pn.shortfall) + (r.pn.projected ? ' projected' : '') + ' — penalty rule ' + (r.pn.configured ? 'awaiting approval' : 'not configured'), 'Configure and approve the contract penalty rule to estimate exposure', 'penalty');
    });
    wos.forEach(w => {
      const active = w.status === 'Active';
      if (active) {
        const exp = C.expectedDates(w, P.from < M.addDays(today, -30) ? M.addDays(today, -30) : P.from, yest).filter(d => !C.dayOf(w.id, d));
        if (exp.length) add(exp.length >= th.missingDays ? 'R' : 'Y', 'Daily production not updated', w, exp.length + ' day' + (exp.length > 1 ? 's' : '') + ' without a daily entry', 'Latest missing: ' + exp.slice(-4).map(M.fd).join(', '), 'pending');
      }
      const pendRows = C.days(w.id, P.from, P.to).filter(r => r.a.pend > 1e-9);
      if (pendRows.length) { const q = pendRows.reduce((s, r) => s + r.a.pend, 0), old = M.diffDays(pendRows[0].date, today); add(old > 15 ? 'R' : 'Y', 'Certification pending', w, M.fq(q) + ' ' + (w.uom || '') + ' awaiting certification', pendRows.length + ' day(s); oldest ' + old + ' days (' + M.fd(pendRows[0].date) + ')', 'register'); }
      const eqd = C.eqDays(w.id, M.addDays(today, -3), today), le = eqd[eqd.length - 1];
      const last = le ? (() => { const c = C.eqCount(le.lines); return { date: le.date, day: { diesel: le.lines }, a: { bd: c.bd, idle: c.idle, eqTotal: c.total } }; })() : null;
      if (last && last.a.bd > 0) add('R', 'Equipment breakdown', w, last.a.bd + ' equipment under breakdown on ' + M.fd(last.date), C.eqLines(last.day).filter(e => e.status === 'Breakdown').map(e => (e.name || 'Equipment') + (e.number ? ' ' + e.number : '') + (e.remarks ? ' — ' + e.remarks : '')).join('; '), 'site');
      if (last && last.a.eqTotal > 0 && last.a.idle / last.a.eqTotal * 100 > th.idlePct) add('Y', 'Excessive equipment idle time', w, M.fp(last.a.idle / last.a.eqTotal * 100) + ' of equipment idle on ' + M.fd(last.date), last.a.idle + ' of ' + last.a.eqTotal + ' units idle (threshold ' + th.idlePct + '%)', 'site');
      const d1 = C.agg(w.id, M.addDays(today, -6), today).dieselL, d0 = C.agg(w.id, M.addDays(today, -13), M.addDays(today, -7)).dieselL;
      if (d0 > 0 && (d1 - d0) / d0 * 100 > th.dieselRisePct) add('Y', 'Diesel consumption increase', w, 'Diesel up ' + M.fp((d1 - d0) / d0 * 100) + ' vs previous 7 days', M.fq(d1) + ' L last 7 days vs ' + M.fq(d0) + ' L the 7 days before', 'site');
      const ot = C.days(w.id, M.addDays(today, -6), today).filter(r => r.a.otPersons > 0 && r.a.otHours / r.a.otPersons > th.otHoursPerPerson);
      if (ot.length) add('Y', 'Excessive overtime', w, ot.length + ' day(s) above ' + th.otHoursPerPerson + ' OT hours per person (last 7 days)', ot.map(r => M.fd(r.date) + ': ' + M.fq(r.a.otHours / r.a.otPersons) + ' h/person').join('; '), 'site');
      if (w.status !== 'Completed' && w.end) {
        const rem = M.diffDays(today, w.end), bal = M.num(w.qty) - C.cum(w.id, today);
        if (rem < 0 && bal > 0) add('R', 'Work order delayed', w, 'Completion date ' + M.fd(w.end) + ' passed ' + (-rem) + ' days ago', 'Balance ' + M.fq(bal) + ' ' + (w.uom || '') + ' still to execute', 'workorders');
        else if (rem >= 0 && rem <= th.nearEndDays) add('Y', 'Work order approaching completion date', w, rem + ' days to completion (' + M.fd(w.end) + ')', 'Balance ' + M.fq(Math.max(0, bal)) + ' ' + (w.uom || ''), 'workorders');
        if (rem >= 0 && bal > 0 && active) { const rate = C.agg(w.id, M.addDays(today, -29), today).prod / 30; if (rate > 0 && bal / rate > rem + 1) add('Y', 'Work order delayed', w, 'At the current rate the balance needs ' + Math.ceil(bal / rate) + ' days; ' + rem + ' remain', 'Avg ' + M.fq(rate) + ' ' + (w.uom || '') + '/day over last 30 days', 'workorders'); }
      }
    });
    const order = { R: 0, Y: 1, B: 2 };
    return out.sort((a, b) => order[a.sev] - order[b.sev]);
  };
  M.alertsCount = () => { try { return M.alerts().filter(a => a.sev === 'R').length; } catch (e) { return 0; } };
  M.alertHtml = a => '<div class="al ' + a.sev + '"><span class="ai" aria-hidden="true">' + (a.sev === 'R' ? '✕' : '!') + '</span><div><b>' + E(a.type) + '</b> · <a href="#' + a.go + '">' + E(M.woRef(a.w)) + '</a> ' + E(a.w.name) + (a.w.itemDesc ? ' — ' + E(a.w.itemDesc) : '') + '<p>' + E(a.title) + (a.detail ? ' — ' + E(a.detail) : '') + '</p></div><span class="at">' + (a.sev === 'R' ? 'Critical' : 'Attention') + '</span></div>';
})(window.M);
