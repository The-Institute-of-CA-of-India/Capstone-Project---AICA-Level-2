/* WO MIS — automated test suite. Runs in the browser against an in-memory test database (tests/mock.js).
   Open tests/test.html (or START_MIS.bat option 3). Nothing here touches real data. */
(function () {
  const T = [], R = { pass: 0, fail: 0, list: [] };
  const test = (name, fn) => T.push({ name, fn });
  const eq = (a, b, msg) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error((msg || 'expected equal') + ': got ' + JSON.stringify(a) + ', expected ' + JSON.stringify(b)); };
  const near = (a, b, msg) => { if (Math.abs(a - b) > 0.01) throw new Error((msg || 'expected') + ' ' + b + ', got ' + a); };
  const ok = (c, msg) => { if (!c) throw new Error(msg || 'assertion failed'); };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const settle = async () => { await sleep(120); M.C.reindex(); };
  let M, A, B, today, fresh, last, lastStart, lastEnd;

  // ---------------- date & helper functions ----------------
  test('Date helpers: days in month, add days, month lists', () => {
    eq(M.dim('2024-02'), 29); eq(M.dim('2026-02'), 28); eq(M.dim('2026-11'), 30);
    eq(M.addDays('2026-12-31', 1), '2027-01-01'); eq(M.diffDays('2026-11-01', '2026-11-29'), 28);
    eq(M.monthsIn('2026-11-15', '2027-02-02'), ['2026-11', '2026-12', '2027-01', '2027-02']);
    eq(M.fd('2026-11-29'), '29-11-2026');
  });
  test('Financial year: April start, FY label and quarter', () => {
    eq(M.fyOf('2026-03-31', 4), 2025); eq(M.fyOf('2026-04-01', 4), 2026); eq(M.fyLabel(2026), 'FY 2026-27');
    eq(M.quarterOf('2026-11', 4).label, 'Q3 FY 2026-27'); eq(M.quarterOf('2027-01', 4).q, 4);
  });
  test('Reporting period: month, FY, calendar year, range', () => {
    const f = M.S.filter, keep = Object.assign({}, f);
    Object.assign(f, { mode: 'month', month: '2026-02' }); eq([M.period().from, M.period().to], ['2026-02-01', '2026-02-28']);
    Object.assign(f, { mode: 'fy', fy: 2026 }); eq([M.period().from, M.period().to], ['2026-04-01', '2027-03-31']);
    Object.assign(f, { mode: 'cy', cy: 2025 }); eq([M.period().from, M.period().to], ['2025-01-01', '2025-12-31']);
    Object.assign(f, { mode: 'range', from: '2026-11-20', to: '2026-11-10' }); eq([M.period().from, M.period().to], ['2026-11-10', '2026-11-20'], 'reversed range is swapped');
    Object.assign(f, keep);
  });

  // ---------------- work order master ----------------
  test('Work order value = quantity × rate (auto-calculated on save)', async () => {
    A = { woNo: 'T-001', name: 'Test excavation', start: M.addMonths(M.ym(today), -3) + '-01', end: M.addDays(today, 60), uom: 'Cum', rate: 85, qty: 100000, mgmtTarget: 9000, minTarget: 7000, status: 'Active', inchargeName: 'Tester A', location: 'Test site' };
    await M.DB.saveWO(A, null); await settle();
    eq(M.S.wo[A.id].value, 8500000);
  });
  test('Work order form blocks duplicate number and missing fields', async () => {
    M.woForm(null); await sleep(50);
    const f = document.querySelector('#woF'); f.woNo.value = 't-001'; f.name.value = '';
    document.querySelector('#woSave').click(); await sleep(50);
    const msg = document.querySelector('#woErr').textContent;
    M.closeModal();
    ok(/already exists/.test(msg), 'duplicate WO number not caught: ' + msg); ok(/name is required/.test(msg), 'missing name not caught');
  });
  test('Work order form warns when minimum exceeds management target', async () => {
    M.woForm(null); await sleep(50);
    const f = document.querySelector('#woF');
    Object.entries({ woNo: 'T-X', name: 'x', start: '2026-01-01', end: '2026-12-31', uom: 'Nos', rate: '1', qty: '10', mgmtTarget: '5', minTarget: '9' }).forEach(([k, v]) => f[k].value = v);
    document.querySelector('#woSave').click(); await sleep(50);
    const msg = document.querySelector('#woErr').textContent; M.closeModal();
    ok(/minimum is higher/.test(msg), 'min > target not flagged');
  });

  test('Work order with additional items: each item gets its own line, value, targets and entries', async () => {
    const W = { woNo: 'T-050', name: 'Multi item', start: M.addMonths(M.ym(today), -2) + '-01', end: M.addDays(today, 90), uom: 'Cum', rate: 100, qty: 1000, mgmtTarget: 300, minTarget: 200, status: 'Active',
      items: [{ id: 'it2', desc: 'Plastering', uom: 'SFT', rate: 25, qty: 40000, mgmtTarget: 9000, minTarget: 7000, penaltyClause: 'Rs 2/SFT shortfall' }, { id: 'it3', desc: 'Bags supply', uom: 'Bags', rate: 400, qty: 500, mgmtTarget: '', minTarget: '' }] };
    await M.DB.saveWO(W, null); await settle();
    const v2 = M.S.wo[W.id + '~it2'], v3 = M.S.wo[W.id + '~it3'];
    ok(v2 && v3, 'item lines missing'); eq([v2.woNo, v2.uom, v2.value, v2.mgmtTarget, v2.itemNo, v2.itemDesc], ['T-050', 'SFT', 1000000, 9000, 2, 'Plastering']); eq([v3.woNo, v3.itemNo], ['T-050', 3]); eq(M.woRef(v2), 'T-050 (Sl. 2)');
    eq(M.S.wo[W.id].value, 100000, 'item 1 value');
    await M.DB.saveDay(v2.id, today, { prod: [{ shift: 'A Shift', qty: 500, cert: 400 }] }); await settle();
    eq(M.C.dayAgg(M.C.dayOf(v2.id, today)).pend, 100); eq(M.C.dayOf(W.id, today), null, 'entry leaked into item 1');
    const f = M.S.filter, keep = Object.assign({}, f); Object.assign(f, { mode: 'month', month: M.ym(today), wo: W.id });
    eq(M.woList().map(x => x.woNo + '/' + x.itemNo), ['T-050/1', 'T-050/2', 'T-050/3'], 'filter by work order includes its items');
    const sm = M.R.summary(); ok(sm.cols[1].h === 'Sl. No.' && sm.rows.map(r => r.sl).join() === '1,2,3', 'Sl. No. column missing from reports'); Object.assign(f, keep);
    const upd = M.clone(v2); upd.penaltyRule = { type: 'unit', rate: 2, approved: true }; await M.DB.saveWO(upd, M.clone(v2)); await settle();
    eq(M.S.woRaw[W.id].items[0].penaltyRule.rate, 2, 'item penalty rule not saved to parent'); eq(M.S.woRaw[W.id].items.length, 2);
    ok(M.backup().wo[W.id].items.length === 2 && !M.backup().wo[W.id + '~it2'], 'backup should hold the stored work order only');
  });
  test('Work order form: + Add another UOM / item saves a second item', async () => {
    M.woForm(null); await sleep(50);
    const fm = document.querySelector('#woF');
    Object.entries({ woNo: 'T-060', name: 'Form items', start: '2026-01-01', end: '2027-12-31', rate: '10', qty: '100' }).forEach(([k, v]) => fm[k].value = v);
    fm.uomSel.value = 'MT';
    document.querySelector('#itemAdd').click(); await sleep(30);
    const card = document.querySelector('[data-item="0"]');
    const set = (sel, v) => { const el = card.querySelector(sel); el.value = v; el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input')); };
    set('[data-iuom]', '__manual'); set('[data-ik=uomManual]', 'RFT'); set('[data-ik=rate]', '50'); set('[data-ik=qty]', '200'); set('[data-ik=desc]', 'Railing');
    ok(/₹10,000/.test(card.textContent), 'item value not calculated'); ok(/₹11,000/.test(document.querySelector('#woTotal').textContent), 'WO total not shown');
    document.querySelector('#woSave').click(); await sleep(200); await settle();
    const p = Object.values(M.S.woRaw).find(x => x.woNo === 'T-060'); ok(p && p.items.length === 1 && p.items[0].uom === 'RFT', 'item not saved');
    ok(Object.values(M.S.wo).some(x => x.woNo === 'T-060' && x.itemNo === 2 && x.itemDesc === 'Railing' && x.name === 'Form items'), 'item line missing');
    ok(Object.values(M.S.wo).every(x => x.woNo === M.S.woRaw[x.parentId || x.id].woNo), 'WO number must stay as entered (no -2, -3 suffixes)');
  });

  // ---------------- daily entries & calculations ----------------
  test('Daily calculations: pending, diesel, manpower and overtime cost; equipment status from diesel lines', () => {
    const a = M.C.dayAgg({ prod: [{ qty: 1000, cert: 650 }], trucks: [{ count: 3, rate: 1800, units: 2 }], diesel: [{ litres: 400, rate: 92.5 }], manpower: [{ skilled: 10, unskilled: 20, operators: 5, supervisors: 2, drivers: 3 }], overtime: [{ persons: 4, hours: 3, rate: 100 }], equip: [{ total: 5, running: 3, breakdown: 1, idle: 1, scrap: 0 }] });
    const b = M.C.dayAgg({ diesel: [{ name: 'EX', status: 'Running', litres: 50 }, { name: 'DP', status: 'Idle', litres: 0 }, { name: 'CR', status: 'Breakdown' }, { name: 'OLD', status: 'Scrap' }] });
    eq([b.eqTotal, b.run, b.idle, b.bd, b.scrap, b.dieselL, b.hasEq], [4, 1, 1, 1, 1, 50, true]);
    eq(a.pend, 350); eq(a.truckCost, 10800); eq(a.dieselCost, 37000); eq(a.mp, 40); eq(a.otHours, 12); eq(a.otCost, 1200); eq([a.run, a.bd, a.idle, a.scrap], [3, 1, 1, 0]);
  });
  test('Day status: Pending → Awaiting Certification → Partially Updated → Updated', () => {
    const s = d => M.C.dayStatus(d, M.C.dayAgg(d));
    eq(s(null), 'Pending'); eq(s({ prod: [{ qty: '' }] }), 'Pending');
    eq(s({ prod: [{ qty: 10, cert: 5 }] }), 'Awaiting Certification');
    eq(s({ prod: [{ qty: 10, cert: 10 }] }), 'Partially Updated');
    eq(s({ prod: [{ qty: 10, cert: 10 }], equip: [{ total: 1 }], manpower: [{ skilled: 1 }] }), 'Updated');
    eq(s({ nowork: true }), 'Updated', 'no-work day counts as updated');
  });
  test('Saving many days quickly keeps every day (no overwrite within a month sheet)', async () => {
    const dates = M.datesIn(lastStart, lastEnd);
    for (const d of dates) await M.DB.saveDay(A.id, d, { prod: [{ shift: 'General', qty: 300, cert: d < M.addDays(lastStart, 20) ? 300 : 200 }], equip: [{ name: 'EX', total: 4, running: 3, breakdown: 1, idle: 0, scrap: 0, reason: 'test' }], manpower: [{ skilled: 10 }], diesel: [{ litres: 100, rate: 90 }], trucks: [], overtime: [], notes: '', custom: {} });
    await settle();
    eq(M.C.days(A.id, lastStart, lastEnd).length, dates.length);
  });
  test('Monthly monitoring: achievement %, minimum %, uncertified, variance, balance', async () => {
    const f = M.S.filter, keep = Object.assign({}, f); Object.assign(f, { mode: 'month', month: last, wo: '', loc: '', inch: '', status: '', q: '' });
    const r = M.monthRows([M.S.wo[A.id]], M.period())[0], n = M.dim(last);
    const act = 300 * n, cert = 300 * 20 + 200 * (n - 20);
    eq(r.actual, act); eq(r.cert, cert); eq(r.uncert, act - cert);
    near(r.tPct, act / 9000 * 100, 'target %'); near(r.mPct, act / 7000 * 100, 'minimum %');
    eq(r.variance, act - 9000); eq(r.balance, 100000 - act);
    eq(r.st.c, act >= 9000 ? 'G' : act >= 7000 ? 'Y' : 'R', 'status colour');
    Object.assign(f, keep);
  });
  test('Management target and minimum target stay separate; month override applies to one month only', async () => {
    await M.DB.saveMonth(A.id, last, { mgmtTarget: 12000, minTarget: '' }); await settle();
    const t = M.C.targets(M.S.wo[A.id], last), t2 = M.C.targets(M.S.wo[A.id], M.addMonths(last, -1));
    eq([t.mgmt, t.min, t.overridden], [12000, 7000, true]); eq([t2.mgmt, t2.min], [9000, 7000]);
    await M.DB.saveMonth(A.id, last, { mgmtTarget: '', minTarget: '' }); await settle();
  });
  test('Monthly status colours for a closed month', () => {
    const past = M.addMonths(M.ym(today), -2), t = { mgmt: 100, min: 80 };
    eq(M.C.monthStatus(100, t, past).c, 'G'); eq(M.C.monthStatus(90, t, past).c, 'Y'); eq(M.C.monthStatus(50, t, past).c, 'R');
    eq(M.C.monthStatus(0, t, M.addMonths(M.ym(today), 2)).c, 'B', 'future month is blue');
  });
  test('Cumulative production and balance quantity', () => {
    const cum = M.C.cum(A.id, today); eq(cum, 300 * M.dim(last)); eq(M.num(M.S.wo[A.id].qty) - cum, 100000 - 300 * M.dim(last));
  });

  // ---------------- penalty ----------------
  test('Penalty is NOT estimated until the rule is configured AND approved', () => {
    const w = Object.assign({}, M.S.wo[A.id], { penaltyRule: { type: 'unit', rate: 10, approved: false } });
    const past = M.addMonths(M.ym(today), -2);
    eq(M.C.penalty(w, past, 5000, { mgmt: 9000, min: 7000 }).potential, 0, 'unapproved');
    eq(M.C.penalty(Object.assign({}, w, { penaltyRule: { type: 'none' } }), past, 5000, { mgmt: 9000, min: 7000 }).potential, 0, 'none');
  });
  test('Penalty formulas: per unit, % of shortfall value, fixed, cap', () => {
    const past = M.addMonths(M.ym(today), -2), t = { mgmt: 9000, min: 7000 }, base = M.S.wo[A.id];
    const p = rule => M.C.penalty(Object.assign({}, base, { penaltyRule: Object.assign({ approved: true }, rule) }), past, 5000, t);
    eq(p({ type: 'unit', rate: 10 }).potential, 20000); eq(p({ type: 'unit', rate: 10 }).shortfall, 2000);
    eq(p({ type: 'pctval', pct: 1 }).potential, 2000 * 85 * 0.01);
    eq(p({ type: 'fixed', fixed: 50000 }).potential, 50000);
    eq(p({ type: 'unit', rate: 10, cap: 15000 }).potential, 15000);
    eq(M.C.penalty(Object.assign({}, base, { penaltyRule: { type: 'fixed', fixed: 1, approved: true } }), past, 7500, t).potential, 0, 'no shortfall → no penalty');
  });

  // ---------------- registers, pending data, alerts ----------------
  test('Expected working days skip weekly off days; missing days appear in Pending Data report', async () => {
    const s = M.S.settings; s.offDays = [0];
    const exp = M.C.expectedDates(M.S.wo[A.id], lastStart, lastEnd);
    ok(exp.every(d => M.weekday(d) !== 0), 'Sunday expected'); s.offDays = [];
    const f = M.S.filter, keep = Object.assign({}, f); Object.assign(f, { mode: 'month', month: M.addMonths(last, -1), wo: A.id });
    const rep = M.R.pendingData(); ok(rep.rows.length > 0 && rep.rows.every(r => r.st === 'Pending'), 'missing days not reported');
    Object.assign(f, keep);
  });
  test('Equipment breakdown and certification-pending alerts fire', async () => {
    const d = M.addDays(today, -1);
    await M.DB.saveDay(A.id, d, { prod: [{ shift: 'General', qty: 100, cert: 40 }], equip: [{ name: 'Crane', total: 2, running: 1, breakdown: 1, idle: 0, scrap: 0, reason: 'Gearbox' }], manpower: [{ skilled: 5 }], diesel: [], trucks: [], overtime: [] });
    await settle();
    const f = M.S.filter, keep = Object.assign({}, f); Object.assign(f, { mode: 'month', month: M.ym(today), wo: '' });
    const al = M.alerts().map(a => a.type);
    Object.assign(f, keep);
    ok(al.includes('Equipment breakdown'), 'no breakdown alert'); ok(al.includes('Certification pending'), 'no certification alert');
  });
  test('Delayed work order alert when completion date has passed', async () => {
    B = { woNo: 'T-002', name: 'Late job', start: M.addMonths(M.ym(today), -3) + '-01', end: M.addDays(today, -5), uom: 'MT', rate: 100, qty: 5000, mgmtTarget: 1000, minTarget: 800, status: 'Active' };
    await M.DB.saveWO(B, null); await settle();
    ok(M.alerts().some(a => a.type === 'Work order delayed' && a.w.id === B.id && a.sev === 'R'), 'delay alert missing');
  });
  test('Mixed UOMs are added up in value (₹), single UOM in quantity', () => {
    eq(M.mode([M.S.wo[A.id], M.S.wo[B.id]]), 'val'); eq(M.mode([M.S.wo[A.id]]), 'qty');
  });

  // ---------------- daily entry screen validation ----------------
  test('Daily entry: certified more than production is refused without authorised adjustment', async () => {
    M.entryTarget = { wo: A.id, date: today }; M.go('entry'); await sleep(150);
    const q = document.querySelector('[data-k=qty]'), c = document.querySelector('[data-k=cert]');
    q.value = '100'; q.dispatchEvent(new Event('input')); await sleep(20);
    document.querySelector('[data-k=cert]').value = '150'; document.querySelector('[data-k=cert]').dispatchEvent(new Event('input')); await sleep(30);
    document.querySelector('#eSave').click(); await sleep(80);
    const err = document.querySelector('#eErr'); ok(!err.hidden && /exceeds production/.test(err.textContent), 'not blocked: ' + err.textContent);
    eq(M.C.dayOf(A.id, today), null, 'nothing saved');
  });
  test('Daily entry: authorised adjustment with reason is accepted for Administrator', async () => {
    const box = document.querySelector('[data-adj]'); ok(box, 'adjustment checkbox missing'); box.click(); await sleep(30);
    const r = document.querySelector('[data-adjr]'); r.value = 'Client re-measurement'; r.dispatchEvent(new Event('input'));
    document.querySelector('#eSave').click(); await sleep(150);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    await settle();
    const d = M.C.dayOf(A.id, today); ok(d && d.prod[0].adjAuth === true && d.prod[0].cert === 150, 'adjusted entry not saved');
  });
  test('Daily entry: diesel line needs equipment name and status; status drives equipment counts', async () => {
    document.querySelector('[data-tab=diesel]').click(); await sleep(30);
    const heads = [...document.querySelectorAll('#eBody th')].map(t => t.textContent).filter(Boolean);
    eq(heads, ['Equipment name', 'Equipment number', 'Status', 'Diesel issued (litres)', 'Remarks']);
    while (document.querySelector('#eBody [data-del]')) { document.querySelector('#eBody [data-del]').click(); await sleep(10); } // start without carried-forward lines
    eq([...document.querySelector('#eBody').querySelectorAll('tbody tr')].length >= 0, true);
    document.querySelector('#eAdd').click(); await sleep(30);
    const set = (k, v) => { const el = document.querySelector('#eBody tbody tr:last-child [data-k=' + k + ']'); el.value = v; el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input')); };
    set('name', 'Excavator'); set('litres', '120');
    document.querySelector('#eSave').click(); await sleep(80);
    ok(/select the status/.test(document.querySelector('#eErr').textContent), 'missing status not caught');
    eq([...document.querySelectorAll('#eBody tbody tr:last-child [data-k=status] option')].map(o => o.textContent), ['Select', 'Running', 'Idle', 'Breakdown', 'Scrap']);
    set('status', 'Breakdown'); set('number', 'EX-07'); set('remarks', 'Hydraulic leak');
    document.querySelector('[data-tab=diesel]').click();
    document.querySelector('#eAdd').click(); await sleep(30);
    set('name', 'Dumper'); set('number', 'DP-02'); set('status', 'Running'); set('litres', '80');
    document.querySelector('#eSave').click(); await sleep(200);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    await settle();
    const a = M.C.dayAgg(M.C.dayOf(A.id, today));
    eq([a.eqTotal, a.run, a.bd, a.idle, a.scrap, a.dieselL], [2, 1, 1, 0, 0, 200]);
    ok(M.R.equipment().rows.some(r => r.bdList.includes('EX-07')), 'breakdown missing from equipment report');
    ok(M.R.diesel().rows.some(r => r.no === 'DP-02' && r.st === 'Running' && r.litres === 80), 'diesel report line missing');
  });
  test('Daily entry: equipment number can be chosen from the list (fills the name) or entered manually', async () => {
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -3) }; M.go('entry'); await sleep(150);
    document.querySelector('[data-tab=diesel]').click(); await sleep(30);
    document.querySelector('#eAdd').click(); await sleep(30);
    const row = () => document.querySelector('#eBody tbody tr:last-child'), sel = () => row().querySelector('[data-eqno]');
    const opts = [...sel().options].map(o => o.value);
    ok(opts.includes('EX-07') && opts.includes('DP-02'), 'saved equipment numbers not offered: ' + opts.join(','));
    eq(opts[opts.length - 1], '__manual', 'manual option missing');
    sel().value = 'DP-02'; sel().dispatchEvent(new Event('change')); await sleep(20);
    eq(row().querySelector('[data-k=name]').value, 'Dumper', 'name not filled from equipment number');
    ok(row().querySelector('input[data-k=number]').hidden, 'manual box should stay hidden');
    sel().value = '__manual'; sel().dispatchEvent(new Event('change')); await sleep(20);
    const inp = row().querySelector('input[data-k=number]'); ok(!inp.hidden, 'manual box not shown');
    inp.value = 'NEW-99'; inp.dispatchEvent(new Event('input'));
    const st = row().querySelector('[data-k=status]'); st.value = 'Idle'; st.dispatchEvent(new Event('change'));
    document.querySelector('#eSave').click(); await sleep(200);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    await settle();
    const saved = M.C.dayOf(A.id, M.addDays(fresh, -3)).diesel.find(l => l.number === 'NEW-99');
    ok(saved && saved.name === 'Dumper' && saved.status === 'Idle' && !('_manual' in saved), 'manual equipment number not saved cleanly');
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -4) }; M.go('entry'); await sleep(150); document.querySelector('[data-tab=diesel]').click(); document.querySelector('#eAdd').click(); await sleep(30);
    ok([...document.querySelector('#eBody tbody tr:last-child [data-eqno]').options].some(o => o.value === 'NEW-99'), 'manually entered number not offered next time');
    M.entryState.dirty = false;
  });
  test('Daily entry: equipment name can be chosen from the list or entered manually', async () => {
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -5) }; M.go('entry'); await sleep(150);
    document.querySelector('[data-tab=diesel]').click(); await sleep(30);
    document.querySelector('#eAdd').click(); document.querySelector('#eAdd').click(); await sleep(30);
    const rows = document.querySelectorAll('#eBody tbody tr'), r1 = rows[rows.length - 2], r2 = rows[rows.length - 1];
    const names = [...r1.querySelector('[data-eqname]').options].map(o => o.value);
    ok(names.includes('Excavator') && names.includes('Dumper') && names[names.length - 1] === '__manual', 'name list wrong: ' + names.join(','));
    const pick = (row, sel, v) => { const el = row.querySelector(sel); el.value = v; el.dispatchEvent(new Event('change')); };
    pick(r1, '[data-eqname]', 'Excavator'); ok(r1.querySelector('input[data-k=name]').hidden, 'manual name box should be hidden');
    pick(r1, '[data-eqno]', 'EX-07'); pick(r1, '[data-k=status]', 'Running');
    pick(r2, '[data-eqname]', '__manual'); const ni = r2.querySelector('input[data-k=name]'); ok(!ni.hidden, 'manual name box not shown');
    ni.value = 'Motor Grader'; ni.dispatchEvent(new Event('input'));
    pick(r2, '[data-eqno]', '__manual'); const no = r2.querySelector('input[data-k=number]'); no.value = 'MG-01'; no.dispatchEvent(new Event('input')); pick(r2, '[data-k=status]', 'Idle');
    document.querySelector('#eSave').click(); await sleep(200);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    await settle();
    const L = M.C.dayOf(A.id, M.addDays(fresh, -5)).diesel;
    ok(L.some(l => l.name === 'Excavator' && l.number === 'EX-07') && L.some(l => l.name === 'Motor Grader' && l.number === 'MG-01' && !('_manName' in l)), 'names not saved: ' + JSON.stringify(L));
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -6) }; M.go('entry'); await sleep(150); document.querySelector('[data-tab=diesel]').click(); document.querySelector('#eAdd').click(); await sleep(30);
    ok([...document.querySelector('#eBody tbody tr:last-child [data-eqname]').options].some(o => o.value === 'Motor Grader'), 'manual name not offered next time');
    M.entryState.dirty = false;
  });
  test('OT hours from OT category: P+n = n hours, Normal OT from settings, manual text', () => {
    eq([M.C.otHours('P+1'), M.C.otHours('P+8'), M.C.otHours('p + 3'), M.C.otHours(''), M.C.otHours('2.5 hrs')], [1, 8, 3, 0, 2.5]);
    const keep = M.S.settings.normalOtHours; M.S.settings.normalOtHours = 4; eq(M.C.otHours('Normal OT'), 4); M.S.settings.normalOtHours = keep;
    const a = M.C.dayAgg({ manpower: [{ emp: 'A', pass: 'SP1', cat: 'Skilled', desig: 'Operator', ot: 'Yes', otCat: 'P+2' }, { emp: 'B', pass: 'SP2', cat: 'Unskilled', desig: 'Helper', ot: 'No', otCat: '' }, { emp: 'C', cat: 'High Skilled', desig: 'Manager', ot: 'Yes', otCat: 'P+5' }] });
    eq([a.mp, a.skilled, a.unskilled, a.highSkilled, a.operators, a.helpers, a.managers, a.otPersons, a.otHours, a.hasMp], [3, 1, 1, 1, 1, 1, 1, 2, 7, true]);
  });
  test('Daily entry: manpower is one line per employee with category, designation and OT', async () => {
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -7) }; M.go('entry'); await sleep(150);
    ok(![...document.querySelectorAll('[data-tab]')].some(b => /Overtime/.test(b.textContent)), 'overtime section still present');
    document.querySelector('[data-tab=manpower]').click(); await sleep(30);
    eq([...document.querySelectorAll('#eBody th')].map(t => t.textContent).filter(Boolean), ['Employee name', 'Safety pass number', 'Category of manpower', 'Designation', 'Attendance', 'OT applicable', 'OT hours category', 'Remarks']);
    document.querySelector('#eAdd').click(); document.querySelector('#eAdd').click(); await sleep(30);
    const rows = () => [...document.querySelectorAll('#eBody tbody tr')], r = i => rows()[rows().length - 2 + i];
    const val = (row, sel, v) => { const el = row.querySelector(sel); el.value = v; el.dispatchEvent(new Event('input')); el.dispatchEvent(new Event('change')); };
    eq([...r(0).querySelector('[data-k=cat]').options].map(o => o.textContent), ['Select', 'Unskilled', 'Skilled', 'Semi Skilled', 'High Skilled']);
    eq([...r(0).querySelector('[data-pk$="|desig"]').options].map(o => o.value), ['', 'Operator', 'Supervisor', 'Drivers', 'Helper', 'Manager', '__manual']);
    ok(/Not applicable/.test(r(0).textContent), 'OT category should be closed when OT is No');
    val(r(0), '[data-k=emp]', 'Ramesh'); val(r(0), '[data-k=pass]', 'SP-101'); val(r(0), '[data-k=cat]', 'Skilled'); val(r(0), '[data-pk$="|desig"]', 'Operator');
    val(r(0), '[data-k=ot]', 'Yes'); await sleep(30);
    const otSel = r(0).querySelector('[data-pk$="|otCat"]'); ok(otSel, 'OT category not opened');
    eq([...otSel.options].map(o => o.value), ['', 'Normal OT', 'P+1', 'P+2', 'P+3', 'P+4', 'P+5', 'P+6', 'P+7', 'P+8', '__manual']);
    document.querySelector('#eSave').click(); await sleep(80);
    ok(/OT hours category/.test(document.querySelector('#eErr').textContent), 'missing OT category not caught');
    val(r(0), '[data-pk$="|otCat"]', 'P+3');
    val(r(1), '[data-k=emp]', 'Suresh'); val(r(1), '[data-k=pass]', 'SP-102'); val(r(1), '[data-k=cat]', 'Semi Skilled');
    val(r(1), '[data-pk$="|desig"]', '__manual'); const di = r(1).querySelector('input[data-k=desig]'); ok(!di.hidden, 'manual designation box hidden'); di.value = 'Rigger'; di.dispatchEvent(new Event('input'));
    document.querySelector('#eSave').click(); await sleep(200);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    await settle();
    const L = M.C.dayOf(A.id, M.addDays(fresh, -7)).manpower;
    ok(L.some(m => m.emp === 'Ramesh' && m.ot === 'Yes' && m.otCat === 'P+3') && L.some(m => m.emp === 'Suresh' && m.desig === 'Rigger' && m.ot === 'No'), 'manpower not saved: ' + JSON.stringify(L));
    ok(L.every(m => !Object.keys(m).some(k => k[0] === '_')), 'helper flags leaked into data');
    const a = M.C.dayAgg(M.C.dayOf(A.id, M.addDays(fresh, -7))); eq([a.mp, a.otPersons, a.otHours], [2, 1, 3]);
    { const f = M.S.filter, keep = Object.assign({}, f); Object.assign(f, { mode: 'month', month: M.ym(M.addDays(fresh, -7)) });
      try { ok(M.R.overtime().rows.some(x => x.emp === 'Ramesh' && x.otH === 3) && M.R.manpower().rows.some(x => x.pass === 'SP-102' && x.desig === 'Rigger'), 'reports missing employees'); } finally { Object.keys(f).forEach(k => delete f[k]); Object.assign(f, keep); } }
    M.entryState.dirty = false;
  });
  test('Daily entry: employee name and safety pass can be chosen (details fill in) or entered manually', async () => {
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -8) }; M.go('entry'); await sleep(150);
    document.querySelector('[data-tab=manpower]').click(); await sleep(30);
    document.querySelector('#eAdd').click(); document.querySelector('#eAdd').click(); document.querySelector('#eAdd').click(); await sleep(30);
    const rows = () => [...document.querySelectorAll('#eBody tbody tr')], r = i => rows()[rows().length - 3 + i];
    const pick = (row, sel, v) => { const el = row.querySelector(sel); el.value = v; el.dispatchEvent(new Event('change')); };
    const names = [...r(0).querySelector('[data-kn$="|emp"]').options].map(o => o.value), passes = [...r(0).querySelector('[data-kn$="|pass"]').options].map(o => o.value);
    ok(names.includes('Ramesh') && names.includes('Suresh') && names[names.length - 1] === '__manual', 'employee list wrong: ' + names);
    ok(passes.includes('SP-101') && passes.includes('SP-102'), 'pass list wrong: ' + passes);
    pick(r(0), '[data-kn$="|emp"]', 'Ramesh'); await sleep(30);
    eq([r(0).querySelector('[data-kn$="|pass"]').value, r(0).querySelector('[data-k=cat]').value, r(0).querySelector('[data-pk$="|desig"]').value], ['SP-101', 'Skilled', 'Operator'], 'details not filled from name');
    pick(r(1), '[data-kn$="|pass"]', 'SP-102'); await sleep(30);
    eq(r(1).querySelector('[data-kn$="|emp"]').value, 'Suresh', 'name not filled from pass');
    eq(r(1).querySelector('input[data-k=desig]').value, 'Rigger', 'manual designation not carried over');
    pick(r(2), '[data-kn$="|emp"]', '__manual'); const ni = r(2).querySelector('input[data-k=emp]'); ok(!ni.hidden, 'manual name box hidden'); ni.value = 'Mahesh'; ni.dispatchEvent(new Event('input'));
    pick(r(2), '[data-kn$="|pass"]', '__manual'); const pi = r(2).querySelector('input[data-k=pass]'); pi.value = 'SP-103'; pi.dispatchEvent(new Event('input'));
    pick(r(2), '[data-k=cat]', 'Unskilled'); pick(r(2), '[data-pk$="|desig"]', 'Helper');
    document.querySelector('#eSave').click(); await sleep(200);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    await settle();
    const L = M.C.dayOf(A.id, M.addDays(fresh, -8)).manpower;
    eq(L.map(m => m.emp + '/' + m.pass + '/' + m.desig).sort(), ['Mahesh/SP-103/Helper', 'Ramesh/SP-101/Operator', 'Suresh/SP-102/Rigger']);
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -9) }; M.go('entry'); await sleep(150); document.querySelector('[data-tab=manpower]').click(); document.querySelector('#eAdd').click(); await sleep(30);
    ok([...document.querySelector('#eBody tbody tr:last-child [data-kn$="|emp"]').options].some(o => o.value === 'Mahesh'), 'new employee not offered next time');
    M.entryState.dirty = false;
  });
  test('Attendance: Present / Absent / Half day; manpower counts 1 / 0 / 0.5; absent cannot have OT', async () => {
    const a = M.C.dayAgg({ manpower: [{ emp: 'A', att: 'Present' }, { emp: 'B', att: 'Absent', ot: 'Yes', otCat: 'P+2' }, { emp: 'C', att: 'Half day' }, { emp: 'D' }] });
    eq([a.mp, a.present, a.absent, a.halfDay, a.otPersons], [2.5, 2, 1, 1, 0]);
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -10) }; M.go('entry'); await sleep(150);
    document.querySelector('[data-tab=manpower]').click(); document.querySelector('#eAdd').click(); await sleep(30);
    const row = () => document.querySelector('#eBody tbody tr:last-child'), set = (sel, v) => { const el = row().querySelector(sel); el.value = v; el.dispatchEvent(new Event('input')); el.dispatchEvent(new Event('change')); };
    const att = row().querySelector('[data-k=att]'); eq([...att.options].map(o => o.textContent), ['Present', 'Absent', 'Half day']); eq(att.value, 'Present', 'default should be Present');
    set('[data-k=ot]', 'Yes'); await sleep(20); set('[data-k=att]', 'Absent'); await sleep(30);
    eq(row().querySelector('[data-k=ot]').value, 'No', 'OT should switch off for Absent');
    ok(M.R.manpower().cols.some(c => c.h === 'Attendance') && M.R.resources().cols.some(c => c.h === 'Absent'), 'attendance missing from reports');
    M.entryState.dirty = false;
  });
  test('Manpower carry forward: name, pass, category, designation copied and locked; attendance, OT, remarks entered manually', async () => {
    const d0 = M.addDays(fresh, -7), d1 = M.addDays(fresh, -6);
    eq(M.C.dayOf(A.id, d1), null, 'test date should be empty');
    M.entryTarget = { wo: A.id, date: d1 }; M.go('entry'); await sleep(150);
    ok(/carried forward/.test(document.querySelector('#main').textContent), 'carry-forward notice missing');
    const prevL = M.C.dayOf(A.id, d0).manpower, cur = M.entryState.day.manpower;
    eq(cur.map(m => [m.emp, m.pass, m.cat, m.desig]), prevL.map(m => [m.emp, m.pass, m.cat, m.desig]), 'name, pass, category, designation not carried');
    ok(cur.every(m => m.att === '' && m.ot === '' && m.otCat === '' && m.remarks === ''), 'attendance, OT, OT category and remarks must start blank: ' + JSON.stringify(cur));
    document.querySelector('[data-tab=manpower]').click(); await sleep(30);
    const r0 = document.querySelector('#eBody tbody tr');
    eq(r0.querySelectorAll('.mp-lock').length, 4, 'name, pass, category and designation should be locked');
    ok(!r0.querySelector('[data-k=emp],[data-k=pass],[data-k=cat],[data-k=desig]'), 'locked columns must not be editable');
    document.querySelector('#eSave').click(); await sleep(200);
    ok(/select attendance/.test(document.querySelector('#eErr').textContent) && /OT applicable/.test(document.querySelector('#eErr').textContent), 'saving without attendance / OT must be stopped');
    eq(M.C.dayOf(A.id, d1), null, 'nothing should be saved yet');
    eq(document.querySelector('#eBody tbody tr').querySelectorAll('.mp-lock').length, 4, 'lock must stay after a stopped save');
    const setSel = (el, v) => { el.value = v; el.dispatchEvent(new Event('input')); el.dispatchEvent(new Event('change')); };
    for (let i = 0; i < cur.length; i++) { setSel(document.querySelectorAll('#eBody tbody tr')[i].querySelector('[data-k=att]'), i === 0 ? 'Half day' : 'Present'); await sleep(10); setSel(document.querySelectorAll('#eBody tbody tr')[i].querySelector('[data-k=ot]'), 'No'); await sleep(10); }
    document.querySelector('#eSave').click(); await sleep(200);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    await settle();
    const L = M.C.dayOf(A.id, d1).manpower; eq(L.length, prevL.length); eq(L[0].att, 'Half day', 'modification not saved'); eq(M.C.dayOf(A.id, d0).manpower[0].att || 'Present', prevL[0].att || 'Present', 'previous day must not change');
    M.entryTarget = { wo: A.id, date: d1 }; M.go('entry'); await sleep(150);
    ok(!/carried forward/.test(document.querySelector('#main').textContent), 'saved day should not show carry-forward notice');
  });
  test('Manpower shows automatically on later days in reports even when those days are not saved', () => {
    const d6 = M.addDays(fresh, -6), d2 = M.addDays(fresh, -2), d3 = M.addDays(fresh, -3);
    eq(M.C.dayOf(A.id, d2), null, 'day -2 should have no saved entry');
    const c = M.C.mpOn(A.id, d2); ok(c && c.from === d6, 'crew not carried to an unsaved day: ' + JSON.stringify(c && c.from));
    eq(c.lines.map(m => m.emp + '/' + m.pass + '/' + m.desig), M.C.dayOf(A.id, d6).manpower.map(m => m.emp + '/' + m.pass + '/' + m.desig), 'identity not carried');
    ok(c.lines.every(m => m.att === '' && m.ot === '' && m._carried), 'attendance/OT must not be carried');
    eq(M.C.dayAgg({ manpower: c.lines }).attPending, c.lines.length, 'carried crew counts as attendance not entered');
    ok(M.C.mpOn(A.id, d3) && M.C.mpOn(A.id, d3).lines.length > 0, 'a day saved without employees must get the crew carried forward');
    const f = M.S.filter, keep = Object.assign({}, f); Object.assign(f, { mode: 'range', from: d2, to: d2, wo: A.id });
    ok(M.R.manpower().rows.some(r => r.date === d2 && /Carried from/.test(r.src) && r.att === 'Not entered'), 'manpower report missing carried day');
    eq(M.C.agg(A.id, d2, d2).mp, M.C.dayAgg({ manpower: c.lines }).mp, 'dashboard manpower missing carried crew');
    Object.assign(f, keep);
  });
  test('A day saved earlier without a crew shows the crew entered on an earlier date', async () => {
    const W = { woNo: 'T-070', name: 'Crew later', start: M.addDays(fresh, -20), end: M.addDays(today, 30), uom: 'Shift', rate: 1950, qty: 700, mgmtTarget: 720, minTarget: 680, status: 'Active' };
    await M.DB.saveWO(W, null); await settle();
    const d1 = M.addDays(fresh, -20), d2 = M.addDays(fresh, -19);
    await M.DB.saveDay(W.id, d2, { prod: [{ shift: 'A Shift', qty: 8, cert: 8 }], manpower: [], diesel: [] });
    await M.DB.saveDay(W.id, d1, { prod: [{ shift: 'A Shift', qty: 8, cert: 8 }], manpower: [{ emp: 'Rajesh', pass: '125', cat: 'Skilled', desig: 'Drivers', att: 'Present', ot: 'Yes', otCat: 'P+2' }], diesel: [] }); await settle();
    eq(M.C.mpOn(W.id, d2).from, d1, 'report should carry the crew to the later saved day');
    M.entryTarget = { wo: W.id, date: d2 }; M.go('entry'); await sleep(150);
    ok(/carried forward/.test(document.querySelector('#main').textContent), 'notice missing on saved day');
    eq(M.entryState.day.manpower.map(m => m.emp), ['Rajesh'], 'crew not shown on the saved day');
    M.entryState.dirty = false;
  });
  test('Daily entry: work order list shows WO number and name only; production lines choose the Sl. No.', async () => {
    const P = Object.values(M.S.woRaw).find(x => x.woNo === 'T-050'), dt = M.addDays(fresh, -12);
    M.entryTarget = { wo: P.id + '~it2', date: dt }; M.go('entry'); await sleep(150);
    eq(M.entryState.woId, P.id, 'opening an item should open its work order');
    const opts = [...document.querySelectorAll('#eWo option')].map(o => o.textContent);
    ok(opts.includes('T-050 — Multi item') && !opts.some(o => /Sl\.|Plastering/.test(o)), 'work order list should not show items: ' + opts.join(' | '));
    document.querySelector('[data-tab=prod]').click(); await sleep(30);
    eq(document.querySelector('#eBody th').textContent, 'Work order (Sl. No. & description)');
    const itemOpts = [...document.querySelector('[data-k=item]').options].map(o => o.textContent);
    eq(itemOpts, ['T-050 · Sl. 1 — Multi item (Cum)', 'T-050 · Sl. 2 — Plastering (SFT)', 'T-050 · Sl. 3 — Bags supply (Bags)']);
    const set = (row, k, v) => { const el = row.querySelector('[data-k=' + k + ']'); el.value = v; el.dispatchEvent(new Event('input')); el.dispatchEvent(new Event('change')); };
    let rows = document.querySelectorAll('#eBody tbody tr:not(#eTot)');
    set(rows[0], 'qty', '40'); set(rows[0], 'cert', '40');
    document.querySelector('#eAdd').click(); await sleep(30);
    rows = document.querySelectorAll('#eBody tbody tr:not(#eTot)');
    set(rows[1], 'item', P.id + '~it2'); await sleep(10); rows = document.querySelectorAll('#eBody tbody tr:not(#eTot)'); set(rows[1], 'shift', 'General'); set(rows[1], 'qty', '600'); set(rows[1], 'cert', '500');
    ok(/Sl\. 1: 40 Cum[\s\S]*Sl\. 2: 600 SFT/.test(document.querySelector('#eTot').textContent), 'per Sl. No. totals missing: ' + document.querySelector('#eTot').textContent);
    document.querySelector('#eSave').click(); await sleep(250);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(250); }
    await settle();
    eq((M.C.dayOf(P.id, dt).prod || []).map(p => p.qty), [40], 'Sl. 1 production'); eq(M.C.dayOf(P.id + '~it2', dt).prod.map(p => p.qty + '/' + p.cert), ['600/500'], 'Sl. 2 production');
    ok(!('item' in M.C.dayOf(P.id + '~it2', dt).prod[0]), 'helper field stored');
    M.entryTarget = { wo: P.id, date: dt }; M.go('entry'); await sleep(150);
    eq(M.entryState.day.prod.map(p => p.item.split('~')[1] || 'main'), ['main', 'it2'], 'reopened entry should show both Sl. No. lines');
    M.entryState.dirty = false;
  });
  test('Equipment details carry forward to the next day (also in reports); diesel litres must be entered manually', async () => {
    const d0 = M.addDays(fresh, -15), d1 = M.addDays(fresh, -14);
    await M.DB.saveDay(A.id, d0, { prod: [{ shift: 'General', qty: 10, cert: 10 }], diesel: [{ name: 'Excavator', number: 'EX-50', status: 'Running', litres: 210, remarks: 'Day shift' }, { name: 'Dumper', number: 'DP-50', status: 'Breakdown', litres: 0, remarks: 'Clutch' }] }); await settle();
    eq(M.C.dayOf(A.id, d1), null, 'test day should be empty');
    const c = M.C.eqOn(A.id, d1); ok(c && c.from === d0 && c.lines.length === 2, 'equipment not carried to the unsaved next day');
    ok(c.lines.every(l => !l.litres), 'litres must not be carried');
    M.entryTarget = { wo: A.id, date: d1 }; M.go('entry'); await sleep(150);
    ok(/carried forward/.test(document.querySelector('#main').textContent), 'carry-forward notice missing');
    eq(M.entryState.day.diesel.map(l => [l.name, l.number, l.status, l.litres, l.remarks]), [['Excavator', 'EX-50', 'Running', '', 'Day shift'], ['Dumper', 'DP-50', 'Breakdown', '', 'Clutch']]);
    window.__keepBlankLitres = true;
    document.querySelector('[data-tab=prod]').click(); await sleep(20);
    const q = document.querySelector('[data-k=qty]'); q.value = '12'; q.dispatchEvent(new Event('input'));
    document.querySelector('#eSave').click(); await sleep(100);
    ok(/litres/.test(document.querySelector('#eErr').textContent), 'blank litres not refused: ' + document.querySelector('#eErr').textContent);
    window.__keepBlankLitres = false;
    document.querySelector('[data-tab=diesel]').click(); await sleep(20);
    const L = document.querySelectorAll('#eBody tbody tr [data-k=litres]'); L[0].value = '180'; L[0].dispatchEvent(new Event('input')); L[1].value = '0'; L[1].dispatchEvent(new Event('input'));
    const st = document.querySelectorAll('#eBody tbody tr [data-k=status]')[1]; st.value = 'Running'; st.dispatchEvent(new Event('change'));
    document.querySelector('#eSave').click(); await sleep(250);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(250); }
    await settle();
    eq(M.C.dayOf(A.id, d1).diesel.map(l => l.number + '/' + l.status + '/' + l.litres), ['EX-50/Running/180', 'DP-50/Running/0']);
    eq(M.C.dayOf(A.id, d0).diesel[1].status, 'Breakdown', 'previous day must not change');
  });
  test('Re-opening the same work order and date edits the existing entry (no duplicate)', async () => {
    M.entryTarget = { wo: A.id, date: today }; M.go('entry'); await sleep(150);
    ok(/already exists/.test(document.querySelector('#main').textContent), 'existing-entry notice missing');
    eq(M.C.days(A.id, today, today).length, 1);
  });

  // ---------------- audit, roles, reports, exports ----------------
  test('Audit trail records who changed what, with previous and updated values', async () => {
    const before = M.clone(M.S.wo[A.id]); const w = M.clone(before); w.rate = 90;
    await M.DB.saveWO(w, before); await settle();
    const docs = await M.DB.be.query('audit', { orderBy: 'date', dir: 'desc', limit: 5 });
    const e = docs.flatMap(d => d.entries).reverse().find(x => x.entity === 'Work Order' && x.action === 'Modified');
    ok(e, 'no audit entry'); const ch = e.ch.find(c => c.f === 'rate'); ok(ch && ch.b === '85' && ch.a === '90', 'rate change not captured'); ok(e.by && e.at, 'user/time missing');
    eq(M.S.wo[A.id].value, 9000000, 'value recalculated after rate change');
  });
  test('Role permissions: site in-charge, management, project manager, MIS', () => {
    const me = M.S.me, keep = Object.assign({}, me), wo = M.S.wo[A.id];
    me.id = 'u1'; me.role = 'site'; ok(!M.can('editDay', wo), 'unassigned site user can edit'); ok(M.can('editDay', Object.assign({}, wo, { siteIds: ['u1'] })), 'assigned site user blocked'); ok(!M.can('export'), 'site can export'); ok(!M.can('createWO'));
    me.role = 'mgmt'; ok(M.can('view') && M.can('export') && !M.can('editDay', wo) && !M.can('editWO', wo), 'management rights wrong');
    me.role = 'pm'; ok(M.can('editWO', Object.assign({}, wo, { pmIds: ['u1'] })) && !M.can('editWO', wo) && !M.can('approvePenalty'), 'PM rights wrong');
    me.role = 'mis'; ok(M.can('editDay', wo) && M.can('certAdj', wo) && !M.can('settings'), 'MIS rights wrong');
    Object.assign(me, keep);
  });
  test('Consolidated MIS report contains every required column', () => {
    const need = ['WO No.', 'Work Order Name', 'WO Start Date', 'WO Completion Date', 'Site In-charge', 'Phone Number', 'Work Order Description', 'Penalty Clause', 'UOM', 'Rate', 'Work Order Quantity', 'Total Work Order Value', 'Management Monthly Target', 'Monthly Minimum Production', 'Actual Production', 'Certified Quantity', 'Pending Certification', 'Balance WO Quantity', 'Diesel Issued (L)', 'Equipment Running', 'Equipment Breakdown', 'Equipment Idle', 'Equipment Scrap', 'Total Manpower (latest)', 'Total Overtime Hours', 'Employees on OT', 'Additional Manual Remarks'];
    ['period', 'day', 'month', 'quarter', 'cum'].forEach(g => { const h = M.R.consolidated(g).cols.map(c => c.h); need.forEach(n => ok(h.includes(n), g + ': missing ' + n)); });
  });
  test('Custom field appears in the reports without breaking them', async () => {
    const s = M.clone(M.S.settings); s.customFields = [{ key: 'rain', label: 'Rainfall (mm)', type: 'number', area: 'site' }];
    await M.DB.saveSettings(s); await sleep(150);
    ok(M.R.resources().cols.some(c => c.h === 'Rainfall (mm)'), 'custom column missing'); ok(M.R.consolidated('period').cols.some(c => c.h === 'Rainfall (mm)'));
  });
  test('All 14 reports build for every period type', () => {
    const f = M.S.filter, keep = Object.assign({}, f);
    ['month', 'fy', 'cy', 'all'].forEach(m => { f.mode = m; M.R.CATALOG.forEach(([k]) => { const r = M.R.build(k); ok(Array.isArray(r.rows) && r.cols.length, k + ' failed in ' + m); }); });
    Object.assign(f, keep);
  });
  test('Excel export is a valid workbook with one sheet per report', async () => {
    const blob = M.xport.xlsx(M.R.CATALOG.map(([k]) => M.R.build(k)));
    const u = new Uint8Array(await blob.arrayBuffer()); eq([u[0], u[1]], [0x50, 0x4b], 'not a zip');
    const txt = new TextDecoder().decode(u); ok(txt.includes('xl/worksheets/sheet14.xml') && !txt.includes('sheet15.xml'), '14 sheets expected'); ok(txt.includes('Page &amp;P of &amp;N'), 'page numbers missing');
  });
  test('PDF export has header, period and page numbers', async () => {
    const t = await M.xport.pdf(M.R.summary()).text();
    ok(t.startsWith('%PDF-1.4') && t.trim().endsWith('%%EOF'), 'not a PDF'); ok(/Page 1 of \d+/.test(t), 'page numbers'); ok(t.includes('Reporting period:'), 'period'); ok(t.includes(M.S.settings.companyName.replace(/[()\\]/g, '')), 'company name');
  });
  test('CSV export escapes commas and quotes', async () => {
    const t = await M.xport.csv({ title: 'X', period: 'P', cols: [{ h: 'A', k: 'a', t: 'text' }], rows: [{ a: 'He said "hi", ok' }] }).text();
    ok(t.includes('"He said ""hi"", ok"'), 'bad escaping');
  });
  test('Backup contains work orders, monthly sheets and settings', () => {
    const b = M.backup(); ok(b.app === 'wo-mis' && b.wo[A.id] && Object.keys(b.sheets).length && b.settings, 'backup incomplete');
    ok(JSON.parse(JSON.stringify(b)).wo[A.id].woNo === 'T-001');
  });
  test('Historical months are preserved when a new month starts', () => {
    ok(M.C.days(A.id, lastStart, lastEnd).length === M.dim(last), 'last month changed');
  });
  test('Tata 407 hiring is removed from daily entry, site register and reports', async () => {
    M.entryTarget = { wo: A.id, date: M.addDays(today, -2) }; M.go('entry'); await sleep(150);
    ok(![...document.querySelectorAll('[data-tab]')].some(b => /Tata|truck/i.test(b.textContent)), 'Tata 407 tab still in daily entry');
    eq([...document.querySelectorAll('[data-tab]')].map(b => b.textContent.replace(/\d+$/, '').trim()).slice(1), ['A. Diesel issued', 'B. Manpower deployment', 'C. Additional description & custom fields']);
    ok(!M.R.CATALOG.some(r => /Tata/.test(r[1])) && !M.R.resources().cols.some(c => /Tata|Truck/.test(c.h)) && !M.R.consolidated('period').cols.some(c => /Tata|Truck/.test(c.h)), 'Tata 407 still in reports');
    M.go('site'); await sleep(100); ok(!/Tata 407/.test(document.querySelector('#main').textContent), 'Tata 407 tab still in site register');
  });
  test('Sign-in: Super Admin creates User IDs; wrong password refused; role applied; temporary password must be changed; sign out locks the app', async () => {
    ok(M.S.me.isSuper && M.S.me.role === 'admin', 'not signed in as Super Admin');
    ok(M.auth.validatePw('short1') && M.auth.validatePw('abcdefgh') && !M.auth.validatePw('Abcd1234'), 'password rules wrong');
    const acc = await M.auth.makeAccount('site.ravi', 'Ravi Site', 'site', 'Temp1234', { mustChange: true }); await M.auth.save(acc, 'Created'); await sleep(150);
    ok(M.S.logins['site.ravi'] && M.S.logins['site.ravi'].hash !== 'Temp1234' && !JSON.stringify(M.S.logins['site.ravi']).includes('Temp1234'), 'password stored in plain text');
    M.auth.logout(); await sleep(50);
    eq(M.S.me.role, 'locked'); ok(document.querySelector('#liF'), 'sign-in screen not shown'); ok(document.querySelector('#app').classList.contains('locked'), 'menus visible while signed out');
    eq(M.woList().length, 0, 'work orders visible while signed out');
    let msg = ''; try { await M.auth.login('site.ravi', 'Wrong123'); } catch (e) { msg = e.message; } ok(/Wrong user ID or password/.test(msg), 'wrong password not refused');
    await M.auth.login('SITE.RAVI', 'Temp1234'); M.refresh(); await sleep(400);
    eq([M.S.me.role, M.nameOf(M.S.me.id)], ['site', 'Ravi Site']); ok(!M.allowedPage('setup'), 'site user can open settings');
    ok(document.querySelector('#cpF'), 'temporary password change not requested');
    const f = document.querySelector('#cpF'); f.old.value = 'Temp1234'; f.pw.value = 'Ravi2026x'; f.pw2.value = 'Ravi2026x'; document.querySelector('#cpS').click(); await sleep(300);
    ok(!M.S.logins['site.ravi'].mustChange, 'password change not saved');
    M.auth.logout(); await M.auth.login('site.ravi', 'Ravi2026x'); eq(M.S.me.role, 'site');
    const s2 = Object.assign({}, M.S.logins['site.ravi'], { active: false }); M.auth.logout(); await M.auth.login('superadmin', 'Test1234'); await M.auth.save(s2, 'Modified'); await sleep(150);
    msg = ''; try { await M.auth.login('site.ravi', 'Ravi2026x'); } catch (e) { msg = e.message; } ok(/deactivated/.test(msg), 'deactivated user could sign in');
    await M.auth.login('superadmin', 'Test1234'); M.refresh(); await sleep(150); M.closeModal();
  });
  test('Rename User ID: password kept, work order assignment follows, old ID no longer signs in', async () => {
    const w = M.clone(M.S.woRaw[A.id]); const before = M.clone(w); w.siteIds = ['login:site.ravi']; await M.DB.saveWO(w, before); await sleep(150);
    const acc = M.S.logins['site.ravi']; const n = await M.auth.rename(acc, 'Ravi.Kumar'); await sleep(250);
    ok(M.S.logins['ravi.kumar'] && !M.S.logins['site.ravi'], 'account not moved'); eq(n.userId, 'Ravi.Kumar');
    eq(M.S.woRaw[A.id].siteIds, ['login:ravi.kumar'], 'assignment did not follow');
    eq(M.nameOf('login:site.ravi'), 'Ravi Site', 'old ID in history should show the person');
    const s2 = Object.assign({}, M.S.logins['ravi.kumar'], { active: true }); await M.auth.save(s2, 'Modified'); await sleep(150);
    let msg = ''; try { await M.auth.login('site.ravi', 'Ravi2026x'); } catch (e) { msg = e.message; } ok(/Wrong/.test(msg), 'old ID still signs in');
    await M.auth.login('ravi.kumar', 'Ravi2026x'); eq(M.S.me.role, 'site');
    await M.auth.login('superadmin', 'Test1234'); M.refresh(); await sleep(150); M.closeModal();
    msg = ''; try { await M.auth.rename(M.S.logins['ravi.kumar'], 'superadmin'); } catch (e) { msg = e.message; } ok(/already exists/.test(msg), 'duplicate rename allowed');
  });
  test('Work order access per user ID: restricted users see and edit only the selected work orders', async () => {
    const T050 = Object.values(M.S.woRaw).find(x => x.woNo === 'T-050');
    const acc = await M.auth.makeAccount('mis.only', 'MIS Only', 'mis', 'Mis12345', { woAccess: [A.id] }); await M.auth.save(acc, 'Created');
    const acc2 = await M.auth.makeAccount('mgmt.two', 'Mgmt Two', 'mgmt', 'Mgmt1234', { woAccess: [A.id, T050.id] }); await M.auth.save(acc2, 'Created');
    const acc3 = await M.auth.makeAccount('site.new', 'Site New', 'site', 'Site1234', { woAccess: [T050.id] }); await M.auth.save(acc3, 'Created'); await sleep(200);
    ok(/Only: T-001/.test(M.accessText(M.S.logins['mis.only'])), 'access text wrong: ' + M.accessText(M.S.logins['mis.only']));
    const f = M.S.filter, keep = Object.assign({}, f); Object.assign(f, { wo: '', loc: '', inch: '', status: '', q: '' });
    await M.auth.login('mis.only', 'Mis12345'); M.refresh(); await sleep(200); M.closeModal();
    eq(M.woList().map(w => w.woNo), ['T-001'], 'MIS sees other work orders');
    ok(M.can('editDay', M.S.wo[A.id]) && !M.can('editDay', M.S.wo[T050.id]), 'MIS can edit outside access');
    eq(M.R.summary().rows.map(r => r.woNo), ['T-001'], 'reports show other work orders');
    await M.auth.login('mgmt.two', 'Mgmt1234'); M.refresh(); await sleep(150); M.closeModal();
    eq([...new Set(M.woList().map(w => w.woNo))], ['T-001', 'T-050'], 'management access list wrong');
    await M.auth.login('site.new', 'Site1234'); M.refresh(); await sleep(150); M.closeModal();
    eq([...new Set(M.woList().map(w => w.woNo))], ['T-050'], 'site user list wrong'); ok(M.can('editDay', M.S.wo[T050.id]), 'selected work order should be editable for the site user');
    ok(M.can('editDay', M.S.wo[T050.id + '~it2']), 'items of a selected work order should be editable');
    Object.assign(f, keep);
    await M.auth.login('superadmin', 'Test1234'); M.refresh(); await sleep(150); M.closeModal();
    ok(M.woList({ all: true }).length >= 3, 'Super Admin must see everything');
  });
  test('Screen access per user ID: only selected screens open, downloads can be switched off', async () => {
    const acc = await M.auth.makeAccount('mgmt.lite', 'Mgmt Lite', 'mgmt', 'Lite1234', { woAccess: 'all', pages: ['dashboard', 'monthly'], canExport: false }); await M.auth.save(acc, 'Created'); await sleep(200);
    await M.auth.login('mgmt.lite', 'Lite1234'); M.refresh(); await sleep(200); M.closeModal();
    eq([...document.querySelectorAll('#nav a')].map(a => a.getAttribute('href')).sort(), ['#dashboard', '#help', '#monthly'], 'menu should show only the selected screens');
    ok(!M.allowedPage('reports') && !M.allowedPage('mis') && M.allowedPage('monthly'), 'screen rights wrong');
    ok(!M.can('export'), 'downloads should be off'); M.go('monthly'); await sleep(150); ok(!document.querySelector('#main [data-exp]'), 'download buttons still shown');
    M.go('reports'); await sleep(150); eq(M.current, 'dashboard', 'blocked screen opened');
    const acc2 = await M.auth.makeAccount('site.lite', 'Site Lite', 'site', 'Lite1234', { woAccess: 'all', pages: ['entry', 'reports'] }); await M.auth.login('superadmin', 'Test1234'); await M.auth.save(acc2, 'Created'); await sleep(150);
    await M.auth.login('site.lite', 'Lite1234'); M.refresh(); await sleep(150); M.closeModal();
    ok(M.allowedPage('entry') && !M.allowedPage('reports'), 'a screen outside the role must stay closed even if ticked');
    await M.auth.login('superadmin', 'Test1234'); M.refresh(); await sleep(150); M.closeModal();
  });
  test('Daily Entry: work order can be searched, filtered and clicked', async () => {
    M.entryTarget = { wo: A.id, date: M.addDays(fresh, -1) }; M.go('entry'); await sleep(150);
    document.querySelector('#eWoBtn').click(); await sleep(50);
    const pop = document.querySelector('.wo-pick'); ok(pop, 'picker did not open');
    const q = pop.querySelector('.pk-q'); q.value = B.woNo; q.dispatchEvent(new Event('input')); await sleep(20);
    const vis = [...pop.querySelectorAll('.pk-it')].filter(b => !b.hidden); ok(vis.length >= 1 && vis.every(b => b.dataset.s.includes(B.woNo.toLowerCase())), 'search inside picker');
    q.value = 'zzz-none'; q.dispatchEvent(new Event('input')); await sleep(20); ok(!pop.querySelector('.pk-none').hidden, 'no-match note');
    q.value = ''; q.dispatchEvent(new Event('input')); const st = pop.querySelector('.pk-st'); st.value = 'Active'; st.dispatchEvent(new Event('change')); await sleep(20);
    ok([...pop.querySelectorAll('.pk-it')].filter(b => !b.hidden).every(b => b.dataset.st === 'Active'), 'status filter');
    st.value = ''; st.dispatchEvent(new Event('change'));
    pop.querySelector('.pk-it[data-id="' + B.id + '"]').click(); await sleep(200);
    const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); }
    eq(M.entryState.woId, B.id, 'clicking a work order should open it');
    ok(document.querySelector('#eWoBtn').textContent.includes(B.woNo), 'button shows chosen WO');
    M.entryState.dirty = false;
  });
  test('Manpower chain 01 → 02 → 03 and so on: identity carried and locked every day, attendance/OT blank each day', async () => {
    const W = { woNo: 'T-080', name: 'Chain', start: M.addDays(fresh, -40), end: M.addDays(today, 30), uom: 'Cum', rate: 10, qty: 1000, mgmtTarget: 100, minTarget: 50, status: 'Active' };
    await M.DB.saveWO(W, null); await settle();
    const d1 = M.addDays(fresh, -35), d2 = M.addDays(fresh, -34), d3 = M.addDays(fresh, -33), d6 = M.addDays(fresh, -30);
    await M.DB.saveDay(W.id, d1, { prod: [{ shift: 'General', qty: 5, cert: 5 }], manpower: [{ emp: 'Test Kiran', pass: 'P-1', cat: 'Skilled', desig: 'Operator', att: 'Present', ot: 'Yes', otCat: 'P+2', remarks: 'x' }, { emp: 'Test Mohan', pass: 'P-2', cat: 'Unskilled', desig: 'Helper', att: 'Absent', ot: 'No', otCat: '', remarks: '' }], diesel: [] }); await settle();
    const setSel = (el, v) => { el.value = v; el.dispatchEvent(new Event('input')); el.dispatchEvent(new Event('change')); };
    const open = async d => { M.entryTarget = { wo: W.id, date: d }; M.go('entry'); await sleep(150); document.querySelector('[data-tab=manpower]').click(); await sleep(30); };
    await open(d2);
    eq(M.entryState.day.manpower.map(m => [m.emp, m.pass, m.cat, m.desig, m.att, m.ot, m.remarks]), [['Test Kiran', 'P-1', 'Skilled', 'Operator', '', '', ''], ['Test Mohan', 'P-2', 'Unskilled', 'Helper', '', '', '']], 'day 2');
    eq(document.querySelectorAll('#eBody .mp-lock').length, 8, 'day 2 locked');
    for (let i = 0; i < 2; i++) { setSel(document.querySelectorAll('#eBody tbody tr')[i].querySelector('[data-k=att]'), 'Present'); await sleep(10); setSel(document.querySelectorAll('#eBody tbody tr')[i].querySelector('[data-k=ot]'), 'No'); await sleep(10); }
    document.querySelector('#eSave').click(); await sleep(200); const dlg = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (dlg) { dlg.click(); await sleep(200); } await settle();
    ok(M.C.dayOf(W.id, d2) && M.C.dayOf(W.id, d2).manpower.length === 2, 'day 2 saved');
    await open(d3);
    eq(M.entryState.day.manpower.map(m => [m.emp, m.pass, m.att, m.ot]), [['Test Kiran', 'P-1', '', ''], ['Test Mohan', 'P-2', '', '']], 'day 3 carried from day 2, blank attendance');
    M.entryState.dirty = false; await open(d6);
    eq(M.entryState.day.manpower.map(m => m.emp), ['Test Kiran', 'Test Mohan'], 'later unsaved day still carried'); eq(document.querySelectorAll('#eBody .mp-lock').length, 8, 'later day locked');
    ok(M.C.mpOn(W.id, d6) && M.C.mpOn(W.id, d6).lines.length === 2, 'reports carry to later days');
    M.entryState.dirty = false;
  });
  test('Days saved before the crew was entered (production/diesel only) get the crew too: 01 crew, 02–04 saved empty', async () => {
    const W = { woNo: 'T-090', name: 'Saved first', start: M.addDays(fresh, -60), end: M.addDays(today, 30), uom: 'Cum', rate: 10, qty: 1000, mgmtTarget: 100, minTarget: 50, status: 'Active' };
    await M.DB.saveWO(W, null); await settle();
    const d = n => M.addDays(fresh, -55 + n);
    for (const n of [1, 2, 3]) await M.DB.saveDay(W.id, d(n), { prod: [{ shift: 'General', qty: 5, cert: 5 }], manpower: [], mpNone: true, diesel: [] });
    await M.DB.saveDay(W.id, d(0), { prod: [{ shift: 'General', qty: 5, cert: 5 }], manpower: [{ emp: 'TestEmp', pass: 'RW1', cat: 'High Skilled', desig: 'Operator', att: 'Present', ot: 'Yes', otCat: 'Normal OT', remarks: '' }], diesel: [] }); await settle();
    for (const n of [1, 2, 3, 6]) { const c = M.C.mpOn(W.id, d(n)); ok(c && c.from === d(0) && c.lines[0].emp === 'TestEmp', 'reports: day +' + n + ' not carried'); }
    M.entryTarget = { wo: W.id, date: d(2) }; M.go('entry'); await sleep(150);
    eq(M.entryState.day.manpower.map(m => [m.emp, m.pass, m.att, m._lock]), [['TestEmp', 'RW1', '', true]], 'entry: saved day +2 should show the crew, locked, attendance blank');
    ok(/carried forward/.test(document.querySelector('#main').textContent), 'notice');
    M.entryState.dirty = false;
  });
  test('Daily Entry diesel: Excel-style filter in each column heading', async () => {
    const W = { woNo: 'T-096', name: 'Diesel col filter', start: M.addDays(fresh, -75), end: M.addDays(today, 30), uom: 'Cum', rate: 10, qty: 1000, mgmtTarget: 100, minTarget: 50, status: 'Active' };
    await M.DB.saveWO(W, null); await settle();
    const dd = M.addDays(fresh, -70);
    await M.DB.saveDay(W.id, dd, { prod: [{ shift: 'General', qty: 5, cert: 5 }], manpower: [], diesel: [
      { name: 'BKT TYRE LOADER', number: 'JH05EE4493', status: 'Running', litres: 124, remarks: '' },
      { name: 'BKT TYRE LOADER', number: 'JH05EA2552', status: 'Idle', litres: 0, remarks: 'standby' },
      { name: 'KOBELCO EXCAVATOR', number: 'SK220 EX-10 - 1', status: 'Breakdown', litres: 118.06, remarks: '' }] }); await settle();
    M.entryTarget = { wo: W.id, date: dd }; M.go('entry'); await sleep(150); document.querySelector('[data-tab=diesel]').click(); await sleep(50);
    const rows = () => [...document.querySelectorAll('#eBody tr[data-li]')].filter(r => !r.hidden).length;
    eq([...document.querySelectorAll('#eBody th[data-dcol]')].map(t => t.dataset.dcol), ['name', 'number', 'status', 'litres', 'remarks'], 'filter on all 5 headings');
    const pick = async (col, fn) => { document.querySelector('#eBody th[data-dcol=' + col + '] .thf').click(); await sleep(30); const pop = document.querySelector('.wo-pick'); ok(pop, col + ' list'); await fn(pop); await sleep(30); };
    await pick('name', async pop => { const q = pop.querySelector('.pk-q'); q.value = 'kobel'; q.dispatchEvent(new Event('input')); pop.querySelector('.pk-ok').click(); });
    eq(rows(), 1, 'name search'); ok(document.querySelector('th[data-dcol=name]').classList.contains('fon'), 'active mark');
    await pick('name', async pop => pop.querySelector('.pk-clear').click()); eq(rows(), 3, 'cleared');
    await pick('status', async pop => { pop.querySelector('.pk-all').click(); pop.querySelector('input[value="Idle"]').click(); pop.querySelector('.pk-ok').click(); }); eq(rows(), 1, 'status tick');
    await pick('litres', async pop => { pop.querySelector('.pk-all').click(); pop.querySelector('input[value="0"]').click(); pop.querySelector('input[value="124"]').click(); pop.querySelector('.pk-ok').click(); }); eq(rows(), 1, 'status + litres together');
    ok(!document.querySelector('#dcInfo').hidden, 'info line'); document.querySelector('#dcClr').click(); await sleep(20); eq(rows(), 3, 'clear all');
    await pick('remarks', async pop => { const q = pop.querySelector('.pk-q'); q.value = 'stand'; q.dispatchEvent(new Event('input')); pop.querySelector('.pk-ok').click(); }); eq(rows(), 1, 'remarks search');
    await pick('number', async pop => { pop.querySelector('.pk-clear').click(); }); 
    document.querySelector('#dcClr').click(); M.entryState.dirty = false;
  });
  test('Daily Entry manpower: Excel-style filter in each column heading', async () => {
    const W = { woNo: 'T-097', name: 'MP col filter', start: M.addDays(fresh, -80), end: M.addDays(today, 30), uom: 'Cum', rate: 10, qty: 1000, mgmtTarget: 100, minTarget: 50, status: 'Active' };
    await M.DB.saveWO(W, null); await settle();
    const dd = M.addDays(fresh, -76);
    await M.DB.saveDay(W.id, dd, { prod: [{ shift: 'General', qty: 5, cert: 5 }], diesel: [], manpower: [
      { emp: 'Test Employee One', pass: 'TP-0001', cat: 'High Skilled', desig: 'SUP HIGH RISK', att: 'Present', ot: 'Yes', otCat: 'Normal OT', remarks: '' },
      { emp: 'Test Employee Two', pass: 'TP-0002', cat: 'High Skilled', desig: 'WELDER', att: 'Absent', ot: 'No', otCat: '', remarks: 'leave' },
      { emp: 'Test Employee Three', pass: 'TP-0003', cat: 'Skilled', desig: 'Operator', att: 'Present', ot: 'Yes', otCat: 'P+2', remarks: '' }] }); await settle();
    M.entryTarget = { wo: W.id, date: dd }; M.go('entry'); await sleep(150); document.querySelector('[data-tab=manpower]').click(); await sleep(50);
    const rows = () => [...document.querySelectorAll('#eBody tr[data-li]')].filter(r => !r.hidden).length;
    eq([...document.querySelectorAll('#eBody th[data-dcol]')].map(t => t.dataset.dcol), ['emp', 'pass', 'cat', 'desig', 'att', 'ot', 'otCat', 'remarks'], 'filter on all 8 headings');
    const pick = async (col, fn) => { document.querySelector('#eBody th[data-dcol=' + col + '] .thf').click(); await sleep(30); const pop = document.querySelector('.wo-pick'); ok(pop, col + ' list'); await fn(pop); await sleep(30); };
    const search = (pop, t) => { const q = pop.querySelector('.pk-q'); q.value = t; q.dispatchEvent(new Event('input')); pop.querySelector('.pk-ok').click(); };
    await pick('emp', async pop => search(pop, 'two')); eq(rows(), 1, 'name'); document.querySelector('#dcClr').click(); await sleep(20);
    await pick('pass', async pop => search(pop, '0003')); eq(rows(), 1, 'pass'); document.querySelector('#dcClr').click(); await sleep(20);
    await pick('cat', async pop => search(pop, 'high')); eq(rows(), 2, 'category');
    await pick('att', async pop => search(pop, 'present')); eq(rows(), 1, 'category + attendance'); document.querySelector('#dcClr').click(); await sleep(20);
    await pick('desig', async pop => search(pop, 'weld')); eq(rows(), 1, 'designation'); document.querySelector('#dcClr').click(); await sleep(20);
    await pick('ot', async pop => search(pop, 'yes')); eq(rows(), 2, 'OT'); document.querySelector('#dcClr').click(); await sleep(20);
    await pick('otCat', async pop => search(pop, 'p+2')); eq(rows(), 1, 'OT category'); document.querySelector('#dcClr').click(); await sleep(20);
    await pick('remarks', async pop => search(pop, 'leave')); eq(rows(), 1, 'remarks'); document.querySelector('#dcClr').click(); await sleep(20);
    eq(rows(), 3, 'all back'); M.entryState.dirty = false;
  });
  test('Top filter bar: type to search in each box; picking one fills the others from the Work Order Master', async () => {
    const f = M.S.filter; f.wo = f.loc = f.inch = f.status = ''; f._man = {};
    const L1 = { woNo: 'L-001', name: 'Link one', start: M.addDays(today, -20), end: M.addDays(today, 60), uom: 'Cum', rate: 1, qty: 100, mgmtTarget: 10, minTarget: 5, status: 'On Hold', location: 'Zeta Yard', inchargeName: 'TEST INCHARGE' };
    const L2 = { woNo: 'L-002', name: 'Link two', start: M.addDays(today, -20), end: M.addDays(today, 60), uom: 'Cum', rate: 1, qty: 100, mgmtTarget: 10, minTarget: 5, status: 'Active', location: 'Zeta Yard', inchargeName: 'TEST INCHARGE' };
    await M.DB.saveWO(L1, null); await M.DB.saveWO(L2, null); await settle();
    M.go('dashboard'); await sleep(150);
    const box = id => document.querySelector('#' + id);
    ok(['fWo', 'fLoc', 'fInch', 'fStatus'].every(id => box(id) && box(id).tagName === 'INPUT' && /^Search/.test(box(id).placeholder)), 'each box is a search box showing "Search…"');
    const type = async (id, text) => { const el = box(id); el.focus(); await sleep(20); el.value = text; el.dispatchEvent(new Event('input')); await sleep(30); };
    const choose = async (id, text, match) => { await type(id, text); const it = [...document.querySelectorAll('.fcombo-pop .pk-it')].find(b => b.textContent.includes(match)); ok(it, id + ': option ' + match + ' / pop: ' + (document.querySelector('.fcombo-pop') || {}).textContent + ' / wos: ' + M.woList({ all: true }).map(w => w.woNo).join(',')); it.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); await sleep(150); };
    // work order → site, in-charge and status filled
    await choose('fWo', 'l-001', 'L-001');
    eq([f.wo, f.loc, f.inch, f.status], [L1.id, 'Zeta Yard', 'TEST INCHARGE', 'On Hold'], 'WO fills the other three');
    ok(box('fLoc').value === 'Zeta Yard' && box('fInch').value === 'TEST INCHARGE' && box('fStatus').value === 'On Hold', 'boxes show the filled values');
    document.querySelector('[data-x="fWo"]').click(); await sleep(150);
    eq([f.wo, f.loc, f.inch, f.status], ['', '', '', ''], 'clearing the work order clears the automatic ones');
    // site with two work orders → in-charge filled (same for both), WO and status stay open
    await choose('fLoc', 'zeta', 'Zeta Yard');
    eq([f.wo, f.loc, f.inch, f.status], ['', 'Zeta Yard', 'TEST INCHARGE', ''], 'site fills in-charge only');
    await type('fWo', ''); eq([...document.querySelectorAll('.fcombo-pop .pk-it')].filter(b => /L-00/.test(b.textContent)).length, 2, 'work order list narrowed to that site');
    box('fWo').blur(); await sleep(150);
    // then status → the one work order is filled in
    await choose('fStatus', 'act', 'Active');
    eq([f.wo, f.loc, f.inch, f.status], [L2.id, 'Zeta Yard', 'TEST INCHARGE', 'Active'], 'site + status fills the work order');
    document.querySelector('#fClear').click(); await sleep(150);
    eq([f.wo, f.loc, f.inch, f.status], ['', '', '', ''], 'clear filters');
    // in-charge alone
    await choose('fInch', 'test inch', 'TEST INCHARGE'); eq(f.loc, 'Zeta Yard', 'in-charge fills site'); document.querySelector('#fClear').click(); await sleep(150);
    // remove helper work orders so other tests see the original set
    await M.DB.deleteWO ? M.DB.deleteWO(L1.id) : null; await M.DB.deleteWO ? M.DB.deleteWO(L2.id) : null; await settle();
  });
  test('Work order attachment: upload PDF in the work order form, shown in the master list, saved with the work order', async () => {
    M.S.filter.wo = M.S.filter.loc = M.S.filter.inch = M.S.filter.status = ''; M.S.filter._man = {};
    M.go('workorders'); await sleep(150);
    M.woForm(M.S.wo[A.id]); await sleep(100);
    const inp = document.querySelector('#woAttIn'); ok(inp, 'upload button missing'); ok(/pdf/.test(inp.accept) && /image/.test(inp.accept), 'accepts PDF and images');
    const dt = new DataTransfer(); dt.items.add(new File(['%PDF-1.4 test'], 'WO T-001 sample.pdf', { type: 'application/pdf' })); dt.items.add(new File(['x'], 'notes.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }));
    inp.files = dt.files; inp.dispatchEvent(new Event('change')); await sleep(200);
    ok(document.querySelector('#woAtt').textContent.includes('WO T-001 sample.pdf'), 'uploaded file listed');
    ok(/only PDF or image/.test(document.querySelector('#woAttErr').textContent), 'Word file refused with a message');
    document.querySelector('#woSave').click(); await sleep(300); await settle();
    const saved = M.S.woRaw[A.id].attachments; ok(Array.isArray(saved) && saved.length === 1 && saved[0].name === 'WO T-001 sample.pdf' && saved[0].id, 'attachment saved with the work order: ' + JSON.stringify(saved));
    M.go('workorders'); await sleep(150);
    ok([...document.querySelectorAll('#main th')].some(t => t.textContent === 'Attachment'), 'Attachment column');
    const link = [...document.querySelectorAll('#main .att-l')].find(a => a.textContent.includes('WO T-001 sample')); ok(link && link.target === '_blank', 'link in the list opens the file');
    // remove it again
    M.woForm(M.S.wo[A.id]); await sleep(100); document.querySelector('[data-arm="0"]').click(); await sleep(30); document.querySelector('#woSave').click(); await sleep(300); await settle();
    eq((M.S.woRaw[A.id].attachments || []).length, 0, 'attachment removed');
  });
  test('Work order PDF: text is read and the penalty clause is filled automatically on upload', async () => {
    // build a small PDF like SAP's: hex strings in a Flate-compressed content stream
    const hex = t => [...t].map(c => c.charCodeAt(0).toString(16).padStart(2, '0')).join('').toUpperCase();
    const content = 'BT 14 700 Td <' + hex('Item text: Offline crushing.') + '>Tj ET BT 14 688 Td <' + hex('Penalty Clause: - 20. For poor housekeepin') + '>Tj ET BT 14 676 Td <' + hex('g, penalty up to 2 % of the total bill amount.') + '>Tj ET';
    const z = new Uint8Array(await new Response(new Blob([content]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer());
    const head = '%PDF-1.3\n1 0 obj\n<< /Length ' + z.length + ' /Filter /FlateDecode >>\nstream\r\n', tail = '\r\nendstream\nendobj\n%%EOF';
    const pdf = new Blob([head, z, tail], { type: 'application/pdf' });
    const txt = await M.pdfText(await pdf.arrayBuffer());
    ok(/Penalty Clause: - 20\. For poor housekeepin\ng, penalty up to 2 %/.test(txt), 'PDF text not read: ' + JSON.stringify(txt));
    ok(/housekeeping, penalty/.test(M.unwrapPdf(' For poor housekeepin'.padStart(70, 'x') + '\ng, penalty')), 'split words joined');
    // upload in the work order form → penalty clause filled
    M.woForm(M.S.wo[B.id]); await sleep(100); const ta = document.querySelector('#woF [name=penaltyClause]'); ta.value = '';
    const inp = document.querySelector('#woAttIn'); const dt = new DataTransfer(); dt.items.add(new File([pdf], 'WO-B.pdf', { type: 'application/pdf' })); inp.files = dt.files; inp.dispatchEvent(new Event('change')); await sleep(600);
    ok(/^• Cl\. 20/.test(ta.value), 'penalty clause not filled: ' + ta.value);
    ok(/Penalty Clause/.test(window.__lastSample || ''), 'the PDF text was sent for reading');
    ok(/filled in from WO-B\.pdf/.test(document.querySelector('#woReadMsg').textContent), 'status message');
    // button on an attachment re-reads (asks before replacing)
    ok(document.querySelector('[data-aread="0"]'), 'Read penalty clause button');
    document.querySelector('#woCancel').click(); await sleep(100); const cf = document.querySelector('#modal:not([hidden]) [data-x="1"]'); if (cf) { cf.click(); await sleep(100); }
  });
  test('Every screen renders without error', async () => {
    for (const p of ['dashboard', 'alerts', 'analytics', 'workorders', 'monthly', 'penalty', 'entry', 'register', 'site', 'pending', 'mis', 'reports', 'audit', 'setup', 'help']) {
      M.entryState.dirty = false; M.go(p); await sleep(120);
      const bad = document.querySelector('#main .banner.R'); ok(!bad || !/hit an error/.test(bad.textContent), p + ': ' + (bad && bad.textContent));
      ok(document.querySelector('#main').children.length, p + ' is empty');
    }
  });

  // ---------------- runner ----------------
  async function run() {
    M = window.M;
    // sign in as Super Admin (created on first run) before the tests
    if (!M.auth.hasAny()) { const sa = await M.auth.makeAccount('superadmin', 'Super Admin', 'admin', 'Test1234', { super: true }); await M.auth.save(sa, 'Created'); await sleep(150); }
    await M.auth.login('superadmin', 'Test1234'); M.refresh(); await sleep(150);
    // tests that are not about diesel litres: fill blank litres of carried-forward equipment lines with 0 when they save
    document.addEventListener('click', e => { if (e.target && e.target.id === 'eSave' && !window.__keepBlankLitres && M.entryState.day) (M.entryState.day.diesel || []).forEach(l => { if ((l.litres === '' || l.litres == null) && (l.name || '').trim()) l.litres = 0; }); }, true); today = M.today(); fresh = M.addMonths(M.ym(today), -3) + '-28'; last = M.addMonths(M.ym(today), -1); lastStart = last + '-01'; lastEnd = M.monthEnd(last);
    const panel = document.createElement('div');
    panel.id = 'testPanel';
    panel.style.cssText = 'position:fixed;right:12px;top:12px;bottom:12px;width:min(480px,92vw);z-index:200;background:#fff;color:#172033;border:2px solid #0f2a4a;border-radius:12px;box-shadow:0 10px 40px rgba(0,0,0,.3);display:flex;flex-direction:column;font:13px/1.4 system-ui';
    panel.innerHTML = '<div style="background:#0f2a4a;color:#fff;padding:10px 14px;border-radius:9px 9px 0 0;display:flex;gap:8px;align-items:center"><b style="flex:1">WO MIS automated tests</b><span id="tSum">running…</span><button id="tHide" style="border:0;border-radius:6px;padding:2px 8px;cursor:pointer">Hide</button></div><ol id="tList" style="margin:0;padding:10px 14px 10px 34px;overflow:auto;flex:1"></ol>';
    document.body.appendChild(panel);
    panel.querySelector('#tHide').onclick = () => panel.remove();
    const list = panel.querySelector('#tList');
    for (const t of T) {
      const li = document.createElement('li'); li.style.margin = '3px 0';
      try { await t.fn(); R.pass++; li.innerHTML = '<span style="color:#0a7d27;font-weight:700">PASS</span> '; R.list.push({ name: t.name, ok: true }); }
      catch (e) { R.fail++; li.innerHTML = '<span style="color:#c2302f;font-weight:700">FAIL</span> '; li.title = e.message; R.list.push({ name: t.name, ok: false, error: e.message }); console.error('FAIL', t.name, e); }
      li.appendChild(document.createTextNode(t.name));
      if (!R.list[R.list.length - 1].ok) { const d = document.createElement('div'); d.style.color = '#c2302f'; d.textContent = R.list[R.list.length - 1].error; li.appendChild(d); }
      list.appendChild(li);
    }
    const sum = panel.querySelector('#tSum'); sum.textContent = R.pass + ' passed, ' + R.fail + ' failed';
    panel.firstChild.style.background = R.fail ? '#c2302f' : '#0a7d27';
    window.__testResults = R; console.log('TESTS DONE', R.pass, 'passed', R.fail, 'failed');
  }
  const wait = setInterval(() => { if (window.M && window.M.DB.be && window.M.S.loginsLoaded && document.querySelector('#main .login-card, #nav a')) { clearInterval(wait); setTimeout(run, 200); } }, 100);
})();
