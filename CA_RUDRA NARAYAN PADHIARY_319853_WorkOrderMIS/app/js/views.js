/* WO MIS — screens: dashboard, alerts, work orders, monitoring, registers, MIS, penalty, analytics, reports */
'use strict';
(function (M) {
  const E = M.esc, C = M.C, R = M.R, CH = M.chart, P_ = M.pages;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  const STATUSC = { 'Not Started': 'N', 'Active': 'G', 'On Hold': 'Y', 'Completed': 'B' };
  M.woStChip = s => M.chip(STATUSC[s] || 'N', s || '—');

  // measure: quantities only add up when every selected work order shares one UOM
  M.S.measure = 'auto';
  M.mode = wos => M.S.measure === 'auto' ? (R.singleUom(wos) ? 'qty' : 'val') : M.S.measure;
  const mv = (mode, w, q) => mode === 'val' ? q * M.num(w.rate) : q;
  const mfmt = (mode, wos) => mode === 'val' ? M.fmc : (v => M.fq(v) + (wos[0] && wos[0].uom ? ' ' + wos[0].uom : ''));
  const measureSeg = wos => '<div class="seg" id="measure" title="How to add up work orders">' + [['auto', 'Auto'], ['qty', 'Quantity'], ['val', 'Value ₹']].map(([k, l]) => '<button type="button" data-v="' + k + '" class="' + (M.S.measure === k ? 'on' : '') + '"' + (k === 'qty' && !R.singleUom(wos) ? ' disabled title="Selected work orders use different UOMs"' : '') + '>' + l + '</button>').join('') + '</div>';
  const bindMeasure = root => $$('#measure button', root).forEach(b => b.onclick = () => { M.S.measure = b.dataset.v; M.render(); });
  const noWO = () => '<div class="card empty"><b>No work orders yet</b>' + (M.can('createWO') ? 'Start by adding your first work order in the Work Order Master.<div style="margin-top:12px"><a class="btn pri" href="#workorders">Open Work Order Master</a></div>' : 'Work orders assigned to you will appear here.') + '</div>';

  // ===================== DASHBOARD =====================
  function kpi(c, ic, label, value, sub) { return '<div class="kpi ' + c + '"><div class="k-l"><span class="k-ic">' + M.icon(ic, 16) + '</span>' + E(label) + '</div><div class="k-v" title="' + E(value) + '">' + E(value) + '</div><div class="k-s">' + sub + '</div></div>'; }
  M.dashData = function () {
    const P = M.period(), wos = M.woList(), mode = M.mode(wos), S = wos.map(w => M.woSummary(w, P));
    const t = { mgmt: 0, min: 0, mDue: 0, nDue: 0, act: 0, cert: 0, pend: 0, run: 0, bd: 0, idle: 0, scrap: 0, eq: 0, mp: 0, dl: 0, dc: 0, otH: 0, otC: 0, pen: 0, unconf: 0, value: 0, missing: 0 };
    S.forEach(s => {
      const w = s.wo;
      t.mgmt += mv(mode, w, s.mgmt); t.min += mv(mode, w, s.min); t.mDue += mv(mode, w, s.mDue); t.nDue += mv(mode, w, s.nDue);
      t.act += mv(mode, w, s.ag.prod); t.cert += mv(mode, w, s.ag.cert); t.pend += mv(mode, w, s.ag.pend);
      t.run += s.ag.run; t.bd += s.ag.bd; t.idle += s.ag.idle; t.scrap += s.ag.scrap; t.eq += s.ag.eqTotal; t.mp += s.ag.mp;
      t.dl += s.ag.dieselL; t.dc += s.ag.dieselCost; t.otH += s.ag.otHours; t.otC += s.ag.otCost; t.pen += s.pot; t.unconf += s.shortfallUnconfigured; t.value += s.value; t.missing += s.missing;
    });
    return { P, wos, mode, S, t };
  };
  P_.dashboard = {
    title: 'Management Dashboard', render(main) {
      const { P, wos, mode, S, t } = M.dashData();
      if (!Object.keys(M.S.wo).length) { main.innerHTML = noWO(); return; }
      const f = mfmt(mode, wos), parents = wos.filter(w => !w.parentId), active = parents.filter(w => w.status === 'Active').length, nItems = wos.length;
      const ach = t.mgmt ? t.act / t.mgmt * 100 : null, achDue = t.mDue ? t.act / t.mDue * 100 : null;
      const achC = t.mDue ? (t.act >= t.mDue ? 'G' : t.act >= t.nDue ? 'Y' : 'R') : 'B';
      const varDue = t.act - t.mDue;
      const unit = mode === 'val' ? '<span class="chip N">value basis · mixed UOM</span>' : '';
      const alerts = M.alerts();
      const crit = alerts.filter(a => a.sev === 'R');
      main.innerHTML =
        (M.S.mode === 'local' && !window.WOMIS_DEMO ? '<div class="banner Y">Browser-only mode: the shared database is not available in this view, so entries are saved in this browser only. Open the app from its claude.ai link to use the shared database.</div>' : '') +
        '<div class="kpis">' +
        kpi('B', 'wo', 'Total active work orders', active + ' of ' + parents.length, parents.filter(w => w.status === 'On Hold').length + ' on hold · ' + parents.filter(w => w.status === 'Completed').length + ' completed' + (nItems > parents.length ? ' · ' + nItems + ' items' : '')) +
        kpi('B', 'mis', 'Total work order value', M.fmc(t.value), 'Contract value of ' + parents.length + ' work orders' + (nItems > parents.length ? ' (' + nItems + ' items)' : '')) +
        kpi('B', 'cal', 'Management monthly target', f(t.mgmt), 'For ' + E(P.label) + ' · due to date ' + f(t.mDue) + ' ' + unit) +
        kpi('B', 'cal', 'Monthly minimum production target', f(t.min), 'Due to date ' + f(t.nDue)) +
        kpi(achC, 'chart', 'Actual production', f(t.act), M.chip(achC, achC === 'G' ? 'On / above target' : achC === 'Y' ? 'Needs attention' : achC === 'R' ? 'Below minimum' : 'No target due')) +
        kpi(t.pend > 0 ? 'Y' : 'G', 'pen', 'Certified quantity', f(t.cert), t.act ? M.fp(t.cert / t.act * 100) + ' of production certified' : 'No production yet') +
        kpi(t.pend > 0 ? 'R' : 'G', 'pend', 'Pending certification', f(t.pend), t.pend > 0 ? M.chip('R', 'Follow up with client') : M.chip('G', 'Nothing pending')) +
        kpi(achC, 'chart', 'Monthly target achievement', M.fp(ach), 'vs due to date: <b>' + M.fp(achDue) + '</b>') +
        kpi(varDue >= 0 ? 'G' : 'R', 'chart', 'Production shortfall / surplus', (varDue >= 0 ? '+' : '−') + f(Math.abs(varDue)).replace(/^-|^−/, ''), 'Actual minus target due to date') +
        kpi(t.bd > 0 ? 'R' : 'B', 'truck', 'Total equipment deployed', M.fq(t.eq, 0), M.chip('G', t.run + ' running') + ' ' + (t.bd ? M.chip('R', t.bd + ' breakdown') : '') + ' ' + (t.idle ? M.chip('Y', t.idle + ' idle') : '') + (t.scrap ? ' ' + M.chip('N', t.scrap + ' scrap') : '')) +
        kpi('B', 'audit', 'Total manpower deployed', M.fq(t.mp), 'Present on the latest reported day (half day = 0.5)') +
        kpi('B', 'truck', 'Total diesel issued', M.fq(t.dl) + ' L', 'Litres issued in ' + E(P.label)) +
        kpi(alerts.some(a => a.type === 'Excessive overtime') ? 'Y' : 'B', 'pend', 'Total overtime hours', M.fq(t.otH) + ' h', 'P+1 … P+8 categories, all employees on OT') +
        kpi(t.pen > 0 ? 'R' : t.unconf > 0 ? 'Y' : 'G', 'pen', 'Penalty / risk exposure', M.fmc(t.pen), t.pen > 0 ? 'From approved penalty rules' : t.unconf > 0 ? M.chip('Y', 'Shortfall with no approved rule') : 'No exposure in period') +
        '</div>' +
        '<div class="grid g2" style="margin-top:14px"><div class="card"><div class="hd"><div><h2>Management alerts</h2><p>' + crit.length + ' critical · ' + (alerts.length - crit.length) + ' need attention</p></div><a class="btn sm" href="#alerts">View all</a></div><div class="alerts">' + (alerts.length ? alerts.slice(0, 6).map(M.alertHtml).join('') : '<div class="note G">No exceptions for the selected period and filters.</div>') + '</div></div>' +
        '<div class="card"><div class="hd"><div><h2>Target vs minimum vs actual</h2><p>' + (mode === 'val' ? 'Value (₹), because the work orders use different UOMs' : 'Quantity' + (wos[0] ? ' in ' + E(wos[0].uom || '') : '')) + '</p></div>' + measureSeg(wos) + '</div><div class="fig" id="dTvA"></div></div></div>' +
        '<div class="card" style="margin-top:14px"><div class="hd"><div><h2>Work order matrix — ' + E(P.label) + '</h2><p>Every work order on one screen. Select a work order number to drill down.</p></div>' + M.exportBtns('sum') + '</div>' + matrix(S) + '</div>' +
        '<div class="grid g3" style="margin-top:14px"><div class="card"><h2>Daily production trend</h2><p class="muted">Actual vs certified</p><div class="fig" id="dDaily"></div></div><div class="card"><h2>Equipment status</h2><p class="muted">Latest reported day</p><div class="fig" id="dEq"></div></div><div class="card"><h2>Work order completion</h2><p class="muted">Quantity done vs time elapsed</p><div id="dProg" style="max-height:280px;overflow:auto"></div></div></div>';
      M.bindExport(main, { sum: R.summary });
      bindMeasure(main);
      $$('[data-drill]', main).forEach(a => a.onclick = e => { e.preventDefault(); M.S.filter.wo = a.dataset.drill; M.refresh(); });
      CH.bar('dTvA', { cats: wos.map(M.woRef), series: [{ name: 'Mgmt target', color: 'var(--s1)', vals: S.map(s => mv(mode, s.wo, s.mgmt)) }, { name: 'Min target', color: 'var(--s4)', vals: S.map(s => mv(mode, s.wo, s.min)) }, { name: 'Actual', color: 'var(--s3)', vals: S.map(s => mv(mode, s.wo, s.ag.prod)) }], fmt: f });
      dailyTrend('dDaily', wos, mode, P, f);
      CH.donut('dEq', { items: [{ name: 'Running', val: t.run, color: 'var(--s3)' }, { name: 'Breakdown', val: t.bd, color: 'var(--s6)' }, { name: 'Idle', val: t.idle, color: 'var(--s4)' }, { name: 'Scrap', val: t.scrap, color: 'var(--s5)' }], fmt: v => M.fq(v, 0), centerLabel: 'units', emptyText: 'No equipment reported' });
      $('#dProg').innerHTML = progressList(S);
    }
  };
  function matrix(S) {
    if (!S.length) return '<div class="empty"><b>No work orders match the filters</b>Clear the filters to see every work order.</div>';
    return '<div class="tw matrix sticky1"><table><thead><tr><th>Work order</th><th>In-charge</th><th>UOM</th><th class="n wrap">Mgmt target</th><th class="n wrap">Min target</th><th class="n">Actual</th><th class="n">Certified</th><th class="n">Pending</th><th class="wrap">Target achievement</th><th class="n">Balance WO qty</th><th class="c wrap">Equip. R / B / I / S</th><th class="n">Manpower</th><th class="n">Diesel L</th><th class="n">OT hrs</th><th class="wrap">Progress (qty · time)</th><th class="n wrap">Missing days</th><th>Status</th></tr></thead><tbody>' +
      S.map(s => { const w = s.wo, c = s.st.c; return '<tr><td class="lk"><a href="#" data-drill="' + E(w.id) + '">' + E(M.woRef(w)) + '</a><span class="sub">' + E(w.name) + (w.itemDesc ? ' — ' + E(w.itemDesc) : '') + (w.location ? ' · ' + E(w.location) : '') + '</span></td><td>' + E(w.inchargeName || '') + (w.inchargePhone ? '<span class="sub">' + E(w.inchargePhone) + '</span>' : '') + '</td><td>' + E(w.uom || '') + '</td><td class="n">' + M.fq(s.mgmt) + '</td><td class="n">' + M.fq(s.min) + '</td><td class="n"><b>' + M.fq(s.ag.prod) + '</b></td><td class="n">' + M.fq(s.ag.cert) + '</td><td class="n">' + (s.ag.pend > 0 ? '<b style="color:var(--R)">' + M.fq(s.ag.pend) + '</b>' : '0') + '</td><td><div class="pbar">' + M.bar(s.tPct, c) + '<span>' + M.fp(s.tPct) + ' · min ' + M.fp(s.mPct) + '</span></div></td><td class="n">' + M.fq(s.balance) + '</td><td class="c nw">' + s.ag.run + ' / ' + (s.ag.bd ? '<b style="color:var(--R)">' + s.ag.bd + '</b>' : 0) + ' / ' + s.ag.idle + ' / ' + s.ag.scrap + '</td><td class="n">' + M.fq(s.ag.mp, 0) + '</td><td class="n">' + M.fq(s.ag.dieselL) + '</td><td class="n">' + M.fq(s.ag.otHours) + '</td><td><div class="pbar">' + M.bar(s.progress, 'G') + M.bar(s.elapsedPct, 'T') + '<span>' + M.fp(s.progress) + ' done · ' + M.fp(s.elapsedPct) + ' time</span></div></td><td class="n">' + (s.missing ? '<b style="color:var(--R)">' + s.missing + '</b>' : '0') + '</td><td>' + M.chip(c, s.st.l) + '<span class="sub">' + E(w.status) + '</span></td></tr>'; }).join('') + '</tbody></table></div>';
  }
  function progressList(S) {
    if (!S.length) return '<div class="empty">No work orders</div>';
    return S.map(s => '<div style="margin-bottom:12px"><div class="row" style="font-size:13px"><b>' + E(M.woRef(s.wo)) + '</b><span class="muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1">' + E(s.wo.name) + '</span><span>' + M.fp(s.progress) + '</span></div>' + M.bar(s.progress, s.elapsedPct != null && s.progress + 10 < s.elapsedPct ? 'R' : 'G') + '<div style="margin-top:3px">' + M.bar(s.elapsedPct, 'T') + '</div><div class="muted" style="font-size:11.5px">Time elapsed ' + M.fp(s.elapsedPct) + (s.remDays != null ? ' · ' + (s.remDays >= 0 ? s.remDays + ' days left' : (-s.remDays) + ' days overdue') : '') + '</div></div>').join('');
  }
  function dailyTrend(id, wos, mode, P, f) {
    let from = P.from, to = P.to < M.today() ? P.to : M.today();
    if (M.diffDays(from, to) > 92) from = M.addDays(to, -91);
    const dates = from <= to ? M.datesIn(from, to) : [];
    const a = dates.map(() => 0), c = dates.map(() => 0);
    wos.forEach(w => C.days(w.id, from, to).forEach(r => { const i = M.diffDays(from, r.date); a[i] += mv(mode, w, r.a.prod); c[i] += mv(mode, w, r.a.cert); }));
    CH.line(id, { cats: dates.map(M.fd), xl: dates.map(d => d.slice(8) + '/' + d.slice(5, 7)), series: [{ name: 'Actual', color: 'var(--s1)', vals: a }, { name: 'Certified', color: 'var(--s3)', vals: c }], fmt: f });
  }

  // ===================== ALERTS =====================
  P_.alerts = {
    title: 'Alerts & Exception Reports', render(main) {
      const all = M.alerts(), types = [...new Set(all.map(a => a.type))];
      const sel = M.S.alertType || '';
      const list = sel ? all.filter(a => a.type === sel) : all;
      const T = ['Monthly target not achieved', 'Minimum production not achieved', 'Daily production not updated', 'Certification pending', 'Equipment breakdown', 'Excessive equipment idle time', 'Diesel consumption increase', 'Excessive overtime', 'Work order approaching completion date', 'Work order delayed', 'Potential penalty exposure'];
      main.innerHTML = '<div class="kpis" style="grid-template-columns:repeat(auto-fill,minmax(210px,1fr))">' + T.map(t => { const n = all.filter(a => a.type === t), r = n.some(a => a.sev === 'R'); return '<button type="button" class="kpi ' + (n.length ? (r ? 'R' : 'Y') : 'G') + '" data-t="' + E(t) + '" style="text-align:left;cursor:pointer;' + (sel === t ? 'outline:2px solid var(--focus)' : '') + '"><div class="k-l">' + E(t) + '</div><div class="k-v">' + n.length + '</div><div class="k-s">' + (n.length ? (r ? 'Critical items' : 'Needs attention') : 'All clear') + '</div></button>'; }).join('') + '</div>' +
        '<div class="card" style="margin-top:14px"><div class="hd"><div><h2>' + (sel ? E(sel) : 'All alerts') + ' (' + list.length + ')</h2><p>Thresholds are set by the Administrator in Users & Settings. Select a card to filter.</p></div>' + (sel ? '<button class="btn sm" id="aAll" type="button">Show all</button>' : '') + '</div><div class="alerts">' + (list.length ? list.map(M.alertHtml).join('') : '<div class="note G">No alerts.</div>') + '</div></div>';
      $$('[data-t]', main).forEach(b => b.onclick = () => { M.S.alertType = M.S.alertType === b.dataset.t ? '' : b.dataset.t; M.render(); });
      const aa = $('#aAll', main); if (aa) aa.onclick = () => { M.S.alertType = ''; M.render(); };
    }
  };

  // ===================== WORK ORDER MASTER =====================
  P_.workorders = {
    title: 'Work Order / Service Order Master', render(main) {
      const wos = M.woList(), today = M.today();
      const rows = wos.map(w => { const cum = C.cum(w.id, today); return { w, cum, rem: M.num(w.qty) - cum, days: w.end ? M.diffDays(today, w.end) : null, prog: M.num(w.qty) ? cum / M.num(w.qty) * 100 : 0 }; });
      main.innerHTML = '<div class="row" style="margin-bottom:12px"><p class="muted" style="margin:0">' + wos.filter(w => !w.parentId).length + ' work order(s), ' + wos.length + ' line(s) shown. Each work order’s items are listed under the same WO No. with Sl. No. 1, 2, 3 … Value = quantity × rate; remaining quantity and duration update from daily production.</p><span class="sp"></span>' + (M.can('createWO') ? '<button class="btn pri" id="addWo" type="button">+ Add work order</button>' : '') + '</div>' +
        (rows.length ? '<div class="tw sticky1"><table><thead><tr><th>WO No.</th><th class="n">Sl. No.</th><th>Name / description</th><th>Attachment</th><th>Client</th><th>Site / in-charge</th><th>Start</th><th>Completion</th><th>UOM</th><th class="n">Rate</th><th class="n">WO qty</th><th class="n">WO value</th><th class="n wrap">Mgmt monthly target</th><th class="n wrap">Monthly min production</th><th class="n wrap">Remaining qty</th><th class="n wrap">Remaining duration</th><th>Progress</th><th>Status</th><th></th></tr></thead><tbody>' +
          rows.map(({ w, rem, days, prog }) => '<tr data-wof="' + E([w.woNo, w.name, w.itemDesc || w.desc || '', w.client, w.location, w.inchargeName, w.uom].join(' ').toLowerCase()) + '" data-wono="' + E(String(w.woNo || '').toLowerCase()) + '" data-wonoraw="' + E(String(w.woNo || '').trim()) + '" data-st="' + E(w.status || '') + '" data-cl="' + E(String(w.client || '').trim()) + '"' + (w.parentId ? ' style="--card:var(--card2)"' : '') + '><td class="lk nw"><a href="#" data-view="' + E(w.id) + '">' + E(w.woNo) + '</a></td><td class="n">' + w.itemNo + '</td><td>' + E(w.name) + '<span class="sub">' + E((w.itemDesc || w.desc || '').slice(0, 90)) + '</span></td><td class="nw">' + attCell(w) + '</td><td>' + E(w.client || '') + '</td><td>' + E(w.location || '') + '<span class="sub">' + E(w.inchargeName || '') + (w.inchargePhone ? ' · ' + E(w.inchargePhone) : '') + '</span></td><td class="nw">' + M.fd(w.start) + '</td><td class="nw">' + M.fd(w.end) + '</td><td>' + E(w.uom || '') + '</td><td class="n">' + M.fq(M.num(w.rate)) + '</td><td class="n">' + M.fq(M.num(w.qty)) + '</td><td class="n">' + M.fm(M.num(w.value)) + '</td><td class="n">' + M.fq(M.num(w.mgmtTarget)) + '</td><td class="n">' + M.fq(M.num(w.minTarget)) + '</td><td class="n">' + M.fq(rem) + '</td><td class="n">' + (days == null ? '—' : days >= 0 ? days + ' days' : '<b style="color:var(--R)">' + (-days) + ' overdue</b>') + '</td><td><div class="pbar">' + M.bar(prog, 'G') + '<span>' + M.fp(prog) + '</span></div></td><td>' + M.woStChip(w.status) + '</td><td class="nw">' + (M.can('editWO', w) ? '<button class="btn sm" data-edit="' + E(w.id) + '" type="button">Edit</button>' : '') + '</td></tr>').join('') + '</tbody></table></div>' : noWO());
      const add = $('#addWo', main); if (add) add.onclick = () => woForm(null);
      $$('[data-edit]', main).forEach(b => b.onclick = () => woForm(M.S.wo[b.dataset.edit]));
      $$('[data-atts]', main).forEach(b => b.onclick = e => { e.preventDefault(); attList(M.S.wo[b.dataset.atts]); });
      $$('[data-view]', main).forEach(a => a.onclick = e => { e.preventDefault(); woView(M.S.wo[a.dataset.view]); });
    }
  };
  // Excel-style filter for the Work Order Master: type a WO number (or any text) and the list narrows as you type
  // Excel-style filter for the Work Order Master:
  //  • type in the search box (any part of WO no., name, client, site…) – the list narrows as you type
  //  • or click "Work order no." / "Client" and tick values in the list (with its own search, Select all, OK)
  M.S.woFilter = M.S.woFilter || { q: '', st: '', nos: null, cls: null };
  if (!('nos' in M.S.woFilter)) Object.assign(M.S.woFilter, { nos: null, cls: null });
  const woFilterVals = wos => ({
    nos: [...new Set(wos.map(w => String(w.woNo || '').trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b, undefined, { numeric: true })),
    cls: [...new Set(wos.map(w => String(w.client || '').trim()))].sort((a, b) => a ? b ? a.localeCompare(b) : -1 : 1)
  });
  const pickLabel = (lbl, sel) => E(lbl) + ': <b>' + (sel == null ? 'All' : sel.length === 1 ? E(sel[0] || '(Blanks)') : sel.length + ' selected') + '</b>';
  function woFilterBar(wos) {
    const F = M.S.woFilter, V = woFilterVals(wos);
    const sel = 'height:40px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:15px;background:var(--card)';
    const pbtn = (k, lbl) => '<button type="button" class="btn" data-pick="' + k + '" aria-haspopup="true" style="height:40px;gap:6px' + (F[k] ? ';border-color:var(--pri,#1e3a8a);background:color-mix(in srgb,var(--pri,#1e3a8a) 8%,var(--card))' : '') + '">' + pickLabel(lbl, F[k]) + ' <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button>';
    return '<div class="card" style="padding:10px 12px;margin-bottom:12px;display:flex;flex-wrap:wrap;gap:10px;align-items:center">' +
      '<label style="flex:1 1 240px;display:flex;align-items:center;gap:8px;border:1px solid var(--line);border-radius:8px;padding:0 10px;height:40px;background:var(--card)"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>' +
      '<input id="woQ" type="search" autocomplete="off" placeholder="Type to search: work order no., name, client, site…" value="' + E(F.q) + '" style="border:0;outline:0;flex:1;font-size:16px;background:transparent;min-width:0" aria-label="Search work orders"></label>' +
      pbtn('nos', 'Work order no.') + (V.cls.some(Boolean) ? pbtn('cls', 'Client') : '') +
      '<select id="woSt" style="' + sel + '" aria-label="Filter by status"><option value="">All statuses</option>' + ['Not Started', 'Active', 'On Hold', 'Completed'].map(v => '<option' + (F.st === v ? ' selected' : '') + '>' + v + '</option>').join('') + '</select>' +
      '<button class="btn sm" id="woClr" type="button">Clear all filters</button><span class="muted" id="woCount" style="font-size:13px"></span></div>';
  }
  function woFilterWire(main) {
    const F = M.S.woFilter, q = $('#woQ', main), st = $('#woSt', main);
    const trs = $$('tr[data-wof]', main), V = woFilterVals(M.woList());
    // drop remembered ticks that no longer exist
    ['nos', 'cls'].forEach(k => { if (F[k]) { F[k] = F[k].filter(v => V[k].includes(v)); if (!F[k].length || F[k].length === V[k].length) F[k] = null; } });
    const apply = () => {
      F.q = q.value; F.st = st.value;
      const words = F.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
      let n = 0; const wosShown = new Set();
      trs.forEach(tr => {
        const show = words.every(t => tr.dataset.wof.includes(t)) && (!F.st || tr.dataset.st === F.st) &&
          (!F.nos || F.nos.includes(tr.dataset.wonoraw)) && (!F.cls || F.cls.includes(tr.dataset.cl));
        tr.hidden = !show; if (show) { n++; wosShown.add(tr.dataset.wono); }
      });
      $('#woNone', main).hidden = n > 0;
      const active = words.length || F.st || F.nos || F.cls;
      $('#woCount', main).textContent = active ? 'Showing ' + wosShown.size + ' work order(s), ' + n + ' of ' + trs.length + ' line(s)' : '';
      $('#woClr', main).hidden = !active;
      $$('[data-pick]', main).forEach(b => {
        const k = b.dataset.pick, on = !!F[k];
        b.innerHTML = pickLabel(k === 'nos' ? 'Work order no.' : 'Client', F[k]) + ' <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
        b.style.borderColor = on ? 'var(--pri,#1e3a8a)' : ''; b.style.background = on ? 'color-mix(in srgb,var(--pri,#1e3a8a) 8%,var(--card))' : '';
      });
      $$('th[data-hpick]', main).forEach(th => th.classList.toggle('fon', !!F[th.dataset.hpick]));
    };
    q.addEventListener('input', apply); st.onchange = apply;
    q.addEventListener('keydown', e => { if (e.key === 'Escape') { q.value = ''; apply(); } });
    const clear = e => { if (e) e.preventDefault(); q.value = ''; st.value = ''; F.nos = null; F.cls = null; apply(); q.focus(); };
    $('#woClr', main).onclick = clear; $('#woNoneClr', main).onclick = clear;
    const open = (k, anchor) => woPicker(k, anchor, V[k], apply);
    $$('[data-pick]', main).forEach(b => b.onclick = () => open(b.dataset.pick, b));
    $$('th[data-hpick]', main).forEach(th => { const b = th.querySelector('button'); if (b) b.onclick = e => { e.stopPropagation(); open(th.dataset.hpick, b); }; });
    apply();
  }
  // the drop-down tick list (like Excel's filter list)
  function woPicker(k, anchor, values, done) {
    document.querySelectorAll('.wo-pick').forEach(x => x.remove());
    const F = M.S.woFilter, cur = new Set(F[k] || values), title = k === 'nos' ? 'Work order no.' : 'Client';
    const pop = document.createElement('div'); pop.className = 'wo-pick'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Filter ' + title);
    pop.style.cssText = 'position:fixed;z-index:60;background:var(--card,#fff);border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.18);width:290px;max-width:calc(100vw - 16px);padding:10px;display:flex;flex-direction:column;gap:8px';
    pop.innerHTML = '<b style="font-size:14px">Filter: ' + E(title) + '</b>' +
      '<input type="search" class="pk-q" placeholder="Search ' + E(title.toLowerCase()) + '…" autocomplete="off" style="height:38px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:16px">' +
      '<label style="display:flex;gap:8px;align-items:center;font-size:14px;font-weight:600;min-height:30px;border-bottom:1px solid var(--line);padding-bottom:6px"><input type="checkbox" class="pk-all" style="width:18px;height:18px"> <span class="pk-all-l">(Select all)</span></label>' +
      '<div class="pk-list" style="max-height:260px;overflow:auto;display:flex;flex-direction:column">' + values.map(v => '<label style="display:flex;gap:8px;align-items:center;font-size:14px;min-height:32px" data-v="' + E(v.toLowerCase()) + '"><input type="checkbox" value="' + E(v) + '"' + (cur.has(v) ? ' checked' : '') + ' style="width:18px;height:18px">' + (v ? E(v) : '<i class="muted">(Blanks)</i>') + '</label>').join('') + '</div>' +
      '<div class="pk-none muted" hidden style="font-size:13px;padding:4px 0">No match</div>' +
      '<div style="display:flex;gap:8px;justify-content:flex-end"><button type="button" class="btn sm pk-cancel">Cancel</button><button type="button" class="btn sm pri pk-ok">OK</button></div>';
    document.body.appendChild(pop);
    const r = anchor.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px';
    pop.style.top = (r.bottom + 6 + h > innerHeight && r.top - h - 6 > 0 ? r.top - h - 6 : Math.min(r.bottom + 6, innerHeight - h - 8)) + 'px';
    const pq = pop.querySelector('.pk-q'), all = pop.querySelector('.pk-all'), rowsL = [...pop.querySelectorAll('.pk-list label')];
    const vis = () => rowsL.filter(l => !l.hidden);
    const syncAll = () => { const v = vis(), c = v.filter(l => l.querySelector('input').checked).length; all.checked = v.length > 0 && c === v.length; all.indeterminate = c > 0 && c < v.length; pop.querySelector('.pk-all-l').textContent = pq.value.trim() ? '(Select all search results)' : '(Select all)'; };
    pq.addEventListener('input', () => {
      const t = pq.value.trim().toLowerCase();
      rowsL.forEach(l => { l.hidden = !!t && !l.dataset.v.includes(t); if (t) l.querySelector('input').checked = !l.hidden; });
      if (!t) rowsL.forEach(l => l.querySelector('input').checked = cur.has(l.querySelector('input').value));
      pop.querySelector('.pk-none').hidden = vis().length > 0; syncAll();
    });
    all.onchange = () => { vis().forEach(l => l.querySelector('input').checked = all.checked); };
    rowsL.forEach(l => l.querySelector('input').onchange = syncAll);
    const close = () => { pop.remove(); document.removeEventListener('mousedown', outside, true); document.removeEventListener('keydown', esc, true); };
    const outside = e => { if (!pop.contains(e.target) && !anchor.contains(e.target)) close(); };
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); close(); anchor.focus(); } else if (e.key === 'Enter' && pop.contains(e.target)) { e.preventDefault(); ok(); } };
    const ok = () => {
      const picked = vis().filter(l => l.querySelector('input').checked).map(l => l.querySelector('input').value);
      if (!picked.length) { pop.querySelector('.pk-none').hidden = false; pop.querySelector('.pk-none').textContent = 'Tick at least one value'; return; }
      F[k] = picked.length === values.length ? null : picked; close(); done();
    };
    pop.querySelector('.pk-ok').onclick = ok; pop.querySelector('.pk-cancel').onclick = close;
    setTimeout(() => { document.addEventListener('mousedown', outside, true); document.addEventListener('keydown', esc, true); }, 0);
    syncAll(); pq.focus();
  }
  function userOpts(roles, sel) {
    const users = Object.values(M.S.logins || {}).filter(a => roles.includes(a.role) && a.active !== false).map(a => ['login:' + a.key, a]);
    if (!users.length) return '<small>No user IDs with this role yet — create them in Users & Settings.</small>';
    return users.map(([id, u]) => '<label style="display:flex;gap:8px;align-items:center;font-weight:400;min-height:32px"><input type="checkbox" value="' + E(id) + '"' + ((sel || []).includes(id) ? ' checked' : '') + ' style="width:18px;height:18px">' + E(M.nameOf(id)) + ' <span class="muted">(' + E(M.ROLES[u.role]) + ')</span></label>').join('');
  }
  function woView(w) {
    const today = M.today(), cum = C.cum(w.id, today), cc = C.cumCert(w.id, today);
    const kv = [['Work order number', w.woNo], ['Sl. No.', w.itemNo + (w.itemCount > 1 ? ' of ' + w.itemCount : '')], ['Work order name', w.name], ['Item / activity description', w.itemDesc || '—'], ['Description', w.desc], ['Client / management', w.client], ['Site / project location', w.location], ['Site in-charge', w.inchargeName], ['In-charge phone', w.inchargePhone], ['Start date', M.fd(w.start)], ['Completion date', M.fd(w.end)], ['UOM', w.uom], ['Rate', M.fq(M.num(w.rate))], ['Quantity', M.fq(M.num(w.qty))], ['Total value', M.fm(M.num(w.value))], ['Mgmt monthly target', M.fq(M.num(w.mgmtTarget))], ['Monthly minimum production', M.fq(M.num(w.minTarget))], ['Cumulative production', M.fq(cum)], ['Cumulative certified', M.fq(cc)], ['Remaining quantity', M.fq(M.num(w.qty) - cum)], ['Remaining duration', w.end ? M.diffDays(today, w.end) + ' days' : '—'], ['Status', w.status], ['Project managers', (w.pmIds || []).map(M.nameOf).join(', ') || '—'], ['Site users', (w.siteIds || []).map(M.nameOf).join(', ') || '—'], ['Penalty clause', w.penaltyClause], ['Penalty rule', C.ruleText(w.penaltyRule || {}, w)], ['Created', M.nameOf(w.createdBy) + ' · ' + M.fdt(w.createdAt)], ['Last modified', M.nameOf(w.updatedBy) + ' · ' + M.fdt(w.updatedAt)]];
    const d = M.modal('<header><h3>' + E(M.woRef(w)) + ' — ' + E(w.name) + (w.itemDesc ? ' — ' + E(w.itemDesc) : '') + '</h3>' + M.woStChip(w.status) + '</header><div class="body"><dl class="kv">' + kv.map(([k, v]) => '<dt>' + E(k) + '</dt><dd style="white-space:pre-wrap">' + E(v == null || v === '' ? '—' : v) + '</dd>').join('') + '</dl></div><footer>' + (M.can('editDay', w) ? '<a class="btn" href="#entry-' + E(w.id) + '">Daily entry</a>' : '') + (M.can('editWO', w) ? '<button class="btn pri" id="vEdit" type="button">Edit</button>' : '') + '<button class="btn" id="vClose" type="button">Close</button></footer>');
    $('#vClose', d).onclick = M.closeModal;
    const ve = $('#vEdit', d); if (ve) ve.onclick = () => woForm(w);
    $$('a', d).forEach(a => a.addEventListener('click', M.closeModal));
  }
  // ---- work order attachments (copy of the work order, amendments) ----
  const attsOf = w => { const p = w && (M.parentOf ? M.parentOf(w) : w); return (p && Array.isArray(p.attachments)) ? p.attachments : []; };
  const fsz = n => n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';
  const attIcon = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21.4 11.1 12.2 20.3a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/></svg>';
  function attCell(w) {
    if (w.parentId && w.itemNo > 1) return '';
    const a = attsOf(w); if (!a.length) return '<span class="muted">—</span>';
    return a.length === 1 ? '<a class="att-l" href="' + E(M.attUrl(a[0])) + '" target="_blank" rel="noopener" title="Open ' + E(a[0].name) + '">' + attIcon + ' ' + E(a[0].name.length > 22 ? a[0].name.slice(0, 20) + '…' : a[0].name) + '</a>'
      : '<a class="att-l" href="#" data-atts="' + E(w.id) + '">' + attIcon + ' ' + a.length + ' files</a>';
  }
  function attList(w) {
    const a = attsOf(w);
    const d = M.modal('<header><h3>Attachments · ' + E(w.woNo) + '</h3></header><div class="body">' + (a.length ? '<ul class="att-ul">' + a.map(x => '<li>' + attIcon + ' <a href="' + E(M.attUrl(x)) + '" target="_blank" rel="noopener">' + E(x.name) + '</a><span class="muted"> · ' + fsz(x.size || 0) + (x.at ? ' · ' + M.fd(new Date(x.at).toISOString().slice(0, 10)) : '') + (x.by ? ' · ' + E(M.nameOf(x.by)) : '') + '</span></li>').join('') + '</ul>' : '<p class="muted">No files attached.</p>') + '</div><footer><button class="btn" id="aClose" type="button">Close</button></footer>');
    $('#aClose', d).onclick = M.closeModal;
  }
  M.woAttList = attList;
  // ---- read the penalty clause / terms from an attached work order (PDF text, or a photo / scan) ----
  async function inflate(bytes) {
    // zlib (PDF FlateDecode); keeps whatever was decoded even if junk follows the data
    if (typeof DecompressionStream === 'undefined') return null;
    const ds = new DecompressionStream('deflate'), w = ds.writable.getWriter(), r = ds.readable.getReader(), parts = [];
    w.write(bytes).catch(() => {}); w.close().catch(() => {});
    try { for (;;) { const { done, value } = await r.read(); if (done) break; parts.push(value); } } catch (e) { if (!parts.length) return null; }
    const n = parts.reduce((a, p) => a + p.length, 0), out = new Uint8Array(n); let o = 0; parts.forEach(p => { out.set(p, o); o += p.length; });
    return out;
  }
  const a85 = str => { // ASCII85Decode
    const t = str.replace(/\s/g, '').replace(/^<~/, ''), e = t.indexOf('~>'), d = e >= 0 ? t.slice(0, e) : t, out = []; let g = [];
    for (const ch of d) { if (ch === 'z' && !g.length) { out.push(0, 0, 0, 0); continue; } g.push(ch.charCodeAt(0) - 33); if (g.length === 5) { let v = 0; g.forEach(x => v = v * 85 + x); out.push(v >>> 24 & 255, v >>> 16 & 255, v >>> 8 & 255, v & 255); g = []; } }
    if (g.length) { const n = g.length; while (g.length < 5) g.push(84); let v = 0; g.forEach(x => v = v * 85 + x); [v >>> 24 & 255, v >>> 16 & 255, v >>> 8 & 255, v & 255].slice(0, n - 1).forEach(x => out.push(x)); }
    return new Uint8Array(out);
  };
  const ahx = str => { const h = str.replace(/[^0-9A-Fa-f]/g, ''), o = new Uint8Array(h.length >> 1); for (let i = 0; i < o.length; i++) o[i] = parseInt(h.substr(i * 2, 2), 16); return o; };
  const latin1 = u8 => { let s = ''; for (let i = 0; i < u8.length; i += 8192) s += String.fromCharCode.apply(null, u8.subarray(i, i + 8192)); return s; };
  M.pdfText = async function (buf) {
    const u8 = new Uint8Array(buf), s = latin1(u8), pages = [], seen = new Set(), re = /stream\r?\n/g;
    const un = x => x.replace(/\\([nrtbf()\\]|[0-7]{1,3})/g, (a, b) => ({ n: '\n', r: '', t: ' ', b: '', f: '', '(': '(', ')': ')', '\\': '\\' }[b] ?? String.fromCharCode(parseInt(b, 8))));
    const hx = h => { h = h.replace(/\s/g, ''); if (h.length % 2) h += '0'; let o = ''; for (let i = 0; i < h.length; i += 2) o += String.fromCharCode(parseInt(h.substr(i, 2), 16)); return o; };
    let m;
    while ((m = re.exec(s))) {
      const st = m.index + m[0].length, en = s.indexOf('endstream', st); if (en < 0) break;
      let raw = u8.subarray(st, en);
      const dict = s.slice(Math.max(s.lastIndexOf(' obj', m.index), m.index - 600), m.index);
      if (/ASCII85Decode|\/A85/.test(dict)) raw = a85(s.slice(st, en));
      else if (/ASCIIHexDecode|\/AHx/.test(dict)) raw = ahx(s.slice(st, en));
      let c = null; const z = await inflate(raw); c = z ? latin1(z) : latin1(raw);
      if (!/(Tj|TJ)/.test(c)) { if (z && /(Tj|TJ)/.test(s.slice(st, en))) c = s.slice(st, en); else continue; }
      const lines = []; let cur = '', y = null, t;
      const tok = /(-?[\d.]+)\s+(-?[\d.]+)\s+T[dD]|<([0-9A-Fa-f\s]*)>\s*Tj|\(((?:\\.|[^\\)])*)\)\s*Tj|\[((?:\\.|[^\]])*)\]\s*TJ|T\*/g;
      while ((t = tok.exec(c))) {
        if (t[1] !== undefined) { const ny = +t[2]; if (y !== null && Math.abs(ny - y) > 1) { lines.push(cur); cur = ''; } else if (cur && !cur.endsWith(' ')) cur += ' '; y = ny; }
        else if (t[3] !== undefined) cur += hx(t[3]); else if (t[4] !== undefined) cur += un(t[4]);
        else if (t[5] !== undefined) cur += (t[5].match(/<[0-9A-Fa-f\s]*>|\((?:\\.|[^\\)])*\)/g) || []).map(q => q[0] === '<' ? hx(q.slice(1, -1)) : un(q.slice(1, -1))).join('');
        else { lines.push(cur); cur = ''; }
      }
      lines.push(cur); const pg = lines.map(l => l.replace(/\s+$/, '')).join('\n');
      if (pg.trim() && !seen.has(pg)) { seen.add(pg); pages.push(pg); }
    }
    return pages.join('\n');
  };
  const KEY = /penal|liquidated|\bL\.?D\.?\b|deduct|recover|shortfall|target|minimum|guarante|tonnage|quality|defect|payment basis|terminat|risk and cost|risk & cost|consequence/i;
  // SAP item texts wrap at a fixed width, cutting words ("housekeepin" / "g"): join such lines back
  M.unwrapPdf = txt => { const L = txt.split('\n'), out = []; L.forEach(l => { const p = out.length ? out[out.length - 1] : null; if (p != null && p.length >= 66 && /[A-Za-z]$/.test(p) && /^[a-z]/.test(l)) out[out.length - 1] = p + l; else out.push(l); }); return out.join('\n'); };
  function relevantText(txt) {
    const L = M.unwrapPdf(txt).split('\n'), keep = new Set();
    L.forEach((l, i) => { if (KEY.test(l)) for (let k = Math.max(0, i - 2); k <= Math.min(L.length - 1, i + 6); k++) keep.add(k); });
    let out = [...keep].sort((a, b) => a - b).map(i => L[i]).join('\n').replace(/[ \t]{2,}/g, ' ');
    return out.length > 24000 ? out.slice(0, 24000) : out;
  }
  const ASK = 'You are reading a work order / purchase order issued to a contractor. Write a SHORT summary of its penalty clause and key terms: at most 7 bullet lines, each under 12 words, each starting with "• ". Cover only penalties, liquidated damages (LD), deductions, production target / minimum guarantee and quality penalties — the most important first. Use the form "• What: amount/percentage (Cl. no.)", for example "• Poor housekeeping: up to 2% of bill (Cl. 20)" or "• Delay LD: 0.5%/week, max 5% of order value (GTC 3.0)". Keep every percentage, amount and limit exactly as in the document; add nothing that is not in it. Output only the bullet lines. If there are no such terms, reply exactly NONE.';
  M.readTermsFromFile = async function (fileOrAtt, onStatus) {
    const sample = await (async () => { try { return window.claude && window.claude.use ? await window.claude.use('sample') : null; } catch (e) { return null; } })();
    let blob = fileOrAtt instanceof Blob ? fileOrAtt : null, name = fileOrAtt.name || 'attachment';
    if (!blob) { onStatus && onStatus('Opening ' + name + '…'); const r = await fetch(M.attUrl(fileOrAtt)); if (!r.ok) throw new Error('could not open the attached file'); blob = await r.blob(); }
    const type = blob.type || fileOrAtt.type || '';
    if (/^image\//.test(type)) {
      if (!sample) throw new Error('reading a photo / scan needs the live dashboard opened from its claude.ai link');
      onStatus && onStatus('Reading the photo / scan of ' + name + '…');
      const r = await sample(ASK + '\n\nThe work order is in the attached image.', { images: [blob], modelTier: 'default' });
      return { name, text: (r.text || '').trim() };
    }
    onStatus && onStatus('Reading the text of ' + name + '…');
    const all = await M.pdfText(await blob.arrayBuffer());
    if (all.replace(/\s/g, '').length < 40) throw new Error('this PDF has no readable text (it may be a scan) — attach it as a photo (JPG / PNG) instead, or type the clause');
    const rel = relevantText(all);
    if (!rel.trim()) return { name, text: 'NONE' };
    if (!sample) {
      // without Claude: copy the sentences that mention penalties / damages / targets
      const sent = rel.replace(/\n/g, ' ').split(/(?<=[.;])\s+(?=\d{1,2}\.\s|[A-Z])/).filter(x => /penal|liquidated|target|minimum|deduct|recover/i.test(x)).map(x => '• ' + x.trim().replace(/\s+/g, ' ')).filter((x, i, a) => a.indexOf(x) === i).map(x => x.length > 110 ? x.slice(0, 107).replace(/\s+\S*$/, '') + '…' : x).slice(0, 7);
      return { name, text: sent.join('\n') || 'NONE', basic: true };
    }
    onStatus && onStatus('Picking out the penalty clause and terms…');
    const r = await sample(ASK + '\n\n--- WORK ORDER TEXT (' + name + ') ---\n' + rel, { modelTier: 'default' });
    return { name, text: (r.text || '').trim() };
  };
  function woForm(w0) {
    // always edit the stored parent work order (item lines are edited inside it)
    const raw = w0 ? M.parentOf(w0) : null;
    const isNew = !raw; const before = raw ? M.clone(raw) : null;
    const w = raw ? M.clone(raw) : { status: 'Active', start: M.today(), pmIds: M.S.me.role === 'pm' ? [M.S.me.id] : [], siteIds: [], items: [] };
    const items = (w.items || []).map(it => Object.assign({}, it));
    const f = (k, l, type, o) => { o = o || {}; return '<label class="fld ' + (o.cls || '') + '"><span>' + E(l) + (o.req ? ' <span class="req">*</span>' : '') + '</span>' + (type === 'textarea' ? '<textarea name="' + k + '" rows="' + (o.rows || 3) + '">' + E(w[k] || '') + '</textarea>' : type === 'select' ? '<select name="' + k + '">' + o.opts.map(v => '<option' + (w[k] === v ? ' selected' : '') + '>' + E(v) + '</option>').join('') + '</select>' : '<input name="' + k + '" type="' + type + '" value="' + E(w[k] == null ? '' : w[k]) + '"' + (type === 'number' ? ' step="any" min="0" inputmode="decimal"' : '') + '>') + (o.hint ? '<small>' + o.hint + '</small>' : '') + '</label>'; };
    const uoms = M.uomList();
    const uomPick = (val, attrs) => { const man = !!val && !uoms.includes(val); return '<select ' + attrs + '><option value="">Select UOM</option>' + uoms.map(u => '<option value="' + E(u) + '"' + (val === u ? ' selected' : '') + '>' + E(u) + (u === 'SFT' ? ' (square feet)' : '') + '</option>').join('') + '<option value="__manual"' + (man ? ' selected' : '') + '>Other — enter manually</option></select>'; };
    const manualUom = !!w.uom && !uoms.includes(w.uom);
    const uomField = '<label class="fld"><span>Unit of measurement (UOM) <span class="req">*</span></span>' + uomPick(w.uom, 'name="uomSel" id="uomSel"') + '</label>' +
      '<label class="fld" id="uomManualFld"' + (manualUom ? '' : ' hidden') + '><span>UOM entered manually <span class="req">*</span></span><input name="uom" maxlength="20" value="' + E(manualUom ? w.uom : '') + '" placeholder="e.g. Bags, Kg, RFT"></label>';
    // Client / management name: choose from clients already used, or enter a new one manually
    const clients = [...new Set(Object.values(M.S.woRaw).map(x => String(x.client || '').trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    const manualClient = !!w.client && !clients.includes(w.client);
    const clientField = '<label class="fld"><span>Client / management name</span><select name="clientSel" id="clientSel"><option value="">Select client</option>' + clients.map(c => '<option value="' + E(c) + '"' + (!manualClient && w.client === c ? ' selected' : '') + '>' + E(c) + '</option>').join('') + '<option value="__manual"' + (manualClient || !clients.length ? (manualClient ? ' selected' : '') : '') + '>Other — enter manually</option></select></label>' +
      '<label class="fld" id="clientManualFld"' + (manualClient ? '' : ' hidden') + '><span>Client name entered manually</span><input name="client" maxlength="120" value="' + E(manualClient ? w.client : '') + '" placeholder="Type the client / management name"></label>';
    const isAdmin = M.S.me.role === 'admin';
    const d = M.modal('<header><h3>' + (isNew ? 'New work order' : 'Edit ' + E(w.woNo)) + '</h3></header><form class="body" id="woF" novalidate>' +
      '<div class="form">' + f('woNo', 'Work order number', 'text', { req: 1 }) + f('name', 'Work order name', 'text', { req: 1, cls: 'two' }) + f('status', 'Work order status', 'select', { opts: ['Not Started', 'Active', 'On Hold', 'Completed'] }) +
      f('desc', 'Work order description', 'textarea', { cls: 'full' }) +
      f('start', 'Work order starting date', 'date', { req: 1 }) + f('end', 'Work order completion date', 'date', { req: 1 }) + clientField + f('location', 'Site / project location', 'text') +
      f('inchargeName', 'Site in-charge name', 'text') + f('inchargePhone', 'Site in-charge phone', 'tel') +
      '<div class="fld full" style="margin-top:6px"><span style="font-size:15px;font-weight:600">Sl. No. 1</span></div>' +
      uomField + f('rate', 'Work order rate (₹ per UOM)', 'number', { req: 1 }) + f('qty', 'Work order quantity', 'number', { req: 1 }) +
      '<label class="fld">Total work order value<div class="calc" id="woVal">₹0</div><small>Quantity × rate, calculated</small></label>' +
      f('mgmtTarget', 'Management monthly target', 'number', { hint: 'Quantity per month set by management' }) + f('minTarget', 'Monthly minimum production quantity', 'number', { hint: 'Contractual minimum — kept separate from the target' }) +
      '<label class="fld">Remaining duration<div class="calc" data-dur>—</div></label>' +
      f('penaltyClause', 'Penalty clause / terms and conditions', 'textarea', { cls: 'full', rows: 3 }) +
      '<div class="fld full"><span>Work order attachment <small class="muted" style="font-weight:400">(copy of the work order for future reference)</small></span><div id="woAtt" class="att-box"></div>' +
      '<div class="row" style="margin-top:6px;gap:10px;align-items:center"><label class="btn sm" style="cursor:pointer">' + attIcon + ' Upload file<input type="file" id="woAttIn" accept="application/pdf,image/*" multiple hidden></label><small class="muted">PDF or photo / scan (JPG, PNG), up to 20 MB each. You can attach several files, e.g. the work order and its amendments.</small></div><div id="woAttErr" class="note R" style="margin-top:6px" hidden></div><div id="woReadMsg" class="note" style="margin-top:6px" hidden></div></div>' +
      '</div><div id="itemsBox"></div>' +
      '<div class="row" style="margin:14px 0 4px"><button class="btn" id="itemAdd" type="button">+ Add another UOM / item</button><small class="muted">Each item has its own UOM, rate, quantity, targets and penalty clause, and its own line in daily entry and reports under the same WO No. (Sl. No. 2, 3 …).</small></div>' +
      '<div id="woTotal" class="note" style="margin-top:8px" hidden></div>' +
      (isAdmin ? '<div class="form" style="margin-top:12px"><div class="fld two"><span>Project managers (can manage this WO)</span><div id="pmBox">' + userOpts(['pm'], w.pmIds) + '</div></div><div class="fld two"><span>Site users (can enter daily data)</span><div id="siteBox">' + userOpts(['site', 'pm'], w.siteIds) + '</div></div></div>' : '') +
      '<div id="woErr" class="note R" style="margin-top:12px" hidden></div></form><footer>' + (!isNew && M.can('deleteWO') ? '<button class="btn dan" id="woDel" type="button" style="margin-right:auto">Delete</button>' : '') + '<button class="btn" id="woCancel" type="button">Cancel</button><button class="btn pri" id="woSave" type="button">Save work order</button></footer>');
    $('#modal').dataset.lock = '1';
    const form = $('#woF', d);
    const durText = () => { const e = form.end.value; if (!e) return '—'; const n = M.diffDays(M.today(), e); return n >= 0 ? n + ' days remaining' : -n + ' days past completion'; };
    const itemHasData = it => !!(w.id && (C.idx[w.id + '~' + it.id] || []).length);
    function drawItems() {
      $('#itemsBox', d).innerHTML = items.map((it, i) => { const man = !!it.uom && !uoms.includes(it.uom); return '<div class="card" style="margin-top:14px;box-shadow:none;background:var(--card2)" data-item="' + i + '"><div class="row" style="margin-bottom:10px"><b style="font-size:15px">Sl. No. ' + (i + 2) + '</b><span class="sp"></span><button class="btn sm dan" type="button" data-irm="' + i + '">Remove item</button></div><div class="form">' +
        '<label class="fld two"><span>Item / activity description</span><input data-ik="desc" value="' + E(it.desc || '') + '" placeholder="e.g. Plastering, Coal transport"></label>' +
        '<label class="fld"><span>Unit of measurement (UOM) <span class="req">*</span></span>' + uomPick(it.uom, 'data-iuom') + '</label>' +
        '<label class="fld"' + (man ? '' : ' hidden') + ' data-iman><span>UOM entered manually <span class="req">*</span></span><input data-ik="uomManual" maxlength="20" value="' + E(man ? it.uom : '') + '" placeholder="e.g. Bags, Kg, RFT"></label>' +
        '<label class="fld"><span>Work order rate (₹ per UOM) <span class="req">*</span></span><input data-ik="rate" type="number" step="any" min="0" inputmode="decimal" value="' + E(it.rate == null ? '' : it.rate) + '"></label>' +
        '<label class="fld"><span>Work order quantity <span class="req">*</span></span><input data-ik="qty" type="number" step="any" min="0" inputmode="decimal" value="' + E(it.qty == null ? '' : it.qty) + '"></label>' +
        '<label class="fld">Total work order value<div class="calc" data-ival>' + M.fm(M.num(it.qty) * M.num(it.rate)) + '</div><small>Quantity × rate, calculated</small></label>' +
        '<label class="fld"><span>Management monthly target</span><input data-ik="mgmtTarget" type="number" step="any" min="0" inputmode="decimal" value="' + E(it.mgmtTarget == null ? '' : it.mgmtTarget) + '"></label>' +
        '<label class="fld"><span>Monthly minimum production quantity</span><input data-ik="minTarget" type="number" step="any" min="0" inputmode="decimal" value="' + E(it.minTarget == null ? '' : it.minTarget) + '"></label>' +
        '<label class="fld">Remaining duration<div class="calc" data-dur>' + durText() + '</div></label>' +
        '<label class="fld full"><span>Penalty clause / terms and conditions</span><textarea data-ik="penaltyClause" rows="2">' + E(it.penaltyClause || '') + '</textarea></label>' +
        '</div></div>'; }).join('');
      $$('[data-item]', d).forEach(card => {
        const i = +card.dataset.item, it = items[i];
        $$('[data-ik]', card).forEach(inp => inp.addEventListener('input', () => { const k = inp.dataset.ik; if (k === 'uomManual') it.uom = inp.value.trim(); else it[k] = ['rate', 'qty', 'mgmtTarget', 'minTarget'].includes(k) ? (inp.value === '' ? '' : M.num(inp.value)) : inp.value; $('[data-ival]', card).textContent = M.fm(M.num(it.qty) * M.num(it.rate)); totals(); }));
        $('[data-iuom]', card).addEventListener('change', e => { const man = e.target.value === '__manual'; $('[data-iman]', card).hidden = !man; it.uom = man ? $('[data-ik=uomManual]', card).value.trim() : e.target.value; if (man) $('[data-ik=uomManual]', card).focus(); });
        $('[data-irm]', card).onclick = async () => {
          if (itemHasData(it)) { M.toast('Sl. No. ' + (i + 2) + ' already has daily entries and cannot be removed.', 'bad'); return; }
          items.splice(i, 1); drawItems(); totals();
        };
      });
    }
    function totals() {
      const main = M.num(form.qty.value) * M.num(form.rate.value), all = main + items.reduce((s, it) => s + M.num(it.qty) * M.num(it.rate), 0);
      $('#woVal', d).textContent = M.fm(main);
      $$('[data-dur]', d).forEach(x => x.textContent = durText());
      const t = $('#woTotal', d); t.hidden = !items.length; t.innerHTML = 'Work order total value (Sl. No. 1–' + (items.length + 1) + '): <b>' + M.fm(all) + '</b>';
    }
    drawItems(); totals();
    form.addEventListener('input', totals);
    form.clientSel.addEventListener('change', () => { const man = form.clientSel.value === '__manual'; $('#clientManualFld', d).hidden = !man; if (man) form.client.focus(); });
    form.uomSel.addEventListener('change', () => { const man = form.uomSel.value === '__manual'; $('#uomManualFld', d).hidden = !man; if (man) form.uom.focus(); });
    $('#itemAdd', d).onclick = () => { items.push({ id: M.uid().slice(-8), desc: '', uom: '', rate: '', qty: '', mgmtTarget: '', minTarget: '', penaltyClause: '', penaltyRule: { type: 'none' } }); drawItems(); totals(); const c = $$('[data-item]', d).pop(); if (c) { c.scrollIntoView({ block: 'nearest' }); $('[data-ik=desc]', c).focus(); } };
    $('#woCancel', d).onclick = M.closeModal;
    let atts = (w.attachments || []).map(a => Object.assign({}, a)), busy = 0;
    const drawAtt = () => {
      $('#woAtt', d).innerHTML = (atts.length ? atts.map((a, i) => '<div class="att-row">' + attIcon + '<a href="' + E(M.attUrl(a)) + '" target="_blank" rel="noopener">' + E(a.name) + '</a><span class="muted">' + fsz(a.size || 0) + '</span><button type="button" class="btn sm" data-aread="' + i + '" title="Read the penalty clause / terms from this file into the form">Read penalty clause</button><button type="button" class="btn sm" data-arm="' + i + '">Remove</button></div>').join('') : '<span class="muted" style="font-size:14px">No file attached yet.</span>') +
        (busy ? '<div class="muted" style="font-size:13px;margin-top:4px">Uploading ' + busy + ' file' + (busy === 1 ? '' : 's') + '…</div>' : '');
      $$('[data-arm]', d).forEach(b => b.onclick = () => { atts.splice(+b.dataset.arm, 1); drawAtt(); });
      $$('[data-aread]', d).forEach(b => b.onclick = () => readTerms(atts[+b.dataset.aread], true));
    };
    const fileObj = {};
    let reading = false;
    const readTerms = async (a, asked) => {
      if (reading || !a) return; const msg = $('#woReadMsg', d), ta = form.penaltyClause;
      if (asked && ta.value.trim() && !await M.confirmBox('Replace penalty clause?', 'The penalty clause / terms box already has text. Replace it with what is read from <b>' + E(a.name) + '</b>?', 'Replace')) return;
      reading = true; msg.hidden = false; msg.className = 'note'; msg.textContent = 'Reading ' + a.name + '…';
      try {
        const r = await M.readTermsFromFile(fileObj[a.id] || a, t => { msg.textContent = t; });
        if (!r.text || /^NONE\b/.test(r.text)) { msg.className = 'note Y'; msg.textContent = 'No penalty clause or terms were found in ' + a.name + '. Type them in the box if needed.'; }
        else {
          ta.value = r.text.replace(/^\s*[-*]\s+/gm, '• ');
          ta.dispatchEvent(new Event('input')); ta.style.height = 'auto'; ta.rows = Math.min(14, ta.value.split('\n').length + 1);
          msg.className = 'note G'; msg.textContent = 'Penalty clause / terms filled in from ' + a.name + (r.basic ? ' (copied sentences — the summary needs the live dashboard)' : '') + '. Please check the text, edit if needed, then click Save work order.';
          ta.closest('.fld').scrollIntoView({ block: 'center', behavior: 'smooth' });
        }
      } catch (x) { msg.className = 'note R'; msg.textContent = 'Could not read ' + a.name + ': ' + (x && (x.message || x.code) || 'try again') + (x && x.code === 'not_granted' ? ' (permission to ask Claude was not given)' : ''); }
      reading = false;
    };
    drawAtt();
    $('#woAttIn', d).onchange = async e => {
      const files = [...e.target.files]; e.target.value = ''; const err = $('#woAttErr', d); err.hidden = true; const msgs = [];
      const store = await M.assetStore();
      if (!store) { err.hidden = false; err.textContent = 'Files can’t be uploaded in this view. Open the dashboard from its claude.ai link (live database) with an account that can edit it.'; return; }
      for (const file of files) {
        if (!/^application\/pdf$|^image\//.test(file.type)) { msgs.push(file.name + ': only PDF or image files (JPG, PNG) can be attached.'); continue; }
        if (file.size > 20 * 1048576) { msgs.push(file.name + ': file is larger than 20 MB.'); continue; }
        busy++; drawAtt();
        try { const r = await store.upload(file); fileObj[r.id] = file; atts.push({ id: r.id, url: r.url, name: file.name, size: r.sizeBytes || file.size, type: r.contentType || file.type, at: Date.now(), by: M.S.me.id }); }
        catch (x) { msgs.push(file.name + ': upload failed — ' + (x && (x.message || x.code) || 'try again')); }
        busy--; drawAtt();
      }
      if (msgs.length) { err.hidden = false; err.innerHTML = msgs.map(E).join('<br>'); }
      // automatic: fill the penalty clause from the first uploaded work order when the box is still empty
      const fresh = atts.filter(a => fileObj[a.id]); if (fresh.length && !form.penaltyClause.value.trim()) readTerms(fresh[fresh.length - 1], false);
    };
    const del = $('#woDel', d);
    if (del) del.onclick = async () => {
      const has = (C.idx[w.id] || []).length + items.reduce((n, it) => n + (C.idx[w.id + '~' + it.id] || []).length, 0);
      if (has) { M.toast('This work order has ' + has + ' daily entries. Set its status to Completed or On Hold to keep history.', 'bad'); return; }
      if (await M.confirmBox('Delete work order?', 'Delete <b>' + E(w.woNo) + '</b> permanently? It has no daily entries. This cannot be undone.', 'Delete', true)) { await M.DB.deleteWO(before); M.toast('Work order deleted', 'ok'); }
    };
    $('#woSave', d).onclick = async () => {
      const g = n => form[n].value.trim();
      ['woNo', 'name', 'desc', 'status', 'start', 'end', 'location', 'inchargeName', 'inchargePhone', 'penaltyClause'].forEach(k => w[k] = g(k));
      w.client = g('clientSel') === '__manual' ? g('client').replace(/\s+/g, ' ') : g('clientSel');
      w.uom = g('uomSel') === '__manual' ? g('uom') : g('uomSel');
      ['rate', 'qty', 'mgmtTarget', 'minTarget'].forEach(k => w[k] = g(k) === '' ? '' : M.num(g(k)));
      if (busy) { const box0 = $('#woErr', d); box0.hidden = false; box0.textContent = 'Please wait — a file is still uploading.'; return; }
      w.attachments = atts;
      if (isAdmin) { w.pmIds = $$('#pmBox input:checked', d).map(i => i.value); w.siteIds = $$('#siteBox input:checked', d).map(i => i.value); }
      const errs = [];
      $$('.fld', d).forEach(x => x.classList.remove('err'));
      const bad = (k, m) => { errs.push(m); const el = form[k]; if (el) el.closest('.fld').classList.add('err'); };
      if (!w.woNo) bad('woNo', 'Work order number is required');
      if (w.woNo && Object.values(M.S.woRaw).some(x => x.id !== w.id && String(x.woNo).toLowerCase() === w.woNo.toLowerCase())) bad('woNo', 'Work order number ' + w.woNo + ' already exists');
      if (!w.name) bad('name', 'Work order name is required');
      if (g('clientSel') === '__manual' && !w.client) bad('client', 'Enter the client / management name, or choose one from the list');
      if (!w.start) bad('start', 'Starting date is required');
      if (!w.end) bad('end', 'Completion date is required');
      if (w.start && w.end && w.end < w.start) bad('end', 'Completion date is before the starting date');
      if (!w.uom) bad(g('uomSel') === '__manual' ? 'uom' : 'uomSel', g('uomSel') === '__manual' ? 'Sl. No. 1: enter the UOM manually' : 'Sl. No. 1: UOM is required');
      if (!(M.num(w.qty) > 0)) bad('qty', 'Sl. No. 1: work order quantity must be more than zero');
      if (w.rate === '' || M.num(w.rate) < 0) bad('rate', 'Sl. No. 1: enter the work order rate');
      if (w.mgmtTarget !== '' && w.minTarget !== '' && M.num(w.minTarget) > M.num(w.mgmtTarget)) bad('minTarget', 'Sl. No. 1: monthly minimum is higher than the management target — check both figures');
      items.forEach((it, i) => {
        const card = $$('[data-item]', d)[i], mark = sel => { const el = card && $(sel, card); if (el) el.closest('.fld').classList.add('err'); }, n = 'Sl. No. ' + (i + 2) + ': ';
        it.desc = (it.desc || '').trim(); it.uom = (it.uom || '').trim();
        if (!it.uom) { errs.push(n + 'UOM is required'); mark('[data-iuom]'); }
        if (!(M.num(it.qty) > 0)) { errs.push(n + 'work order quantity must be more than zero'); mark('[data-ik=qty]'); }
        if (it.rate === '' || it.rate == null || M.num(it.rate) < 0) { errs.push(n + 'enter the work order rate'); mark('[data-ik=rate]'); }
        if (it.mgmtTarget !== '' && it.minTarget !== '' && M.num(it.minTarget) > M.num(it.mgmtTarget)) { errs.push(n + 'monthly minimum is higher than the management target'); mark('[data-ik=minTarget]'); }
      });
      const box = $('#woErr', d);
      if (errs.length) { box.hidden = false; box.innerHTML = errs.map(E).join('<br>'); return; }
      w.items = items.map(it => Object.assign({ penaltyRule: { type: 'none' } }, it));
      const btn = $('#woSave', d); btn.disabled = true; btn.textContent = 'Saving…';
      try { await M.DB.saveWO(w, before); M.closeModal(); M.toast('Work order ' + w.woNo + ' saved' + (items.length ? ' with ' + (items.length + 1) + ' items' : ''), 'ok'); }
      catch (e) { btn.disabled = false; btn.textContent = 'Save work order'; box.hidden = false; box.textContent = 'Could not save: ' + (e && (e.message || e.code)) + (e && e.code === 'invalid_argument' ? ' — your sharing level may not allow edits.' : ''); }
    };
  }
  M.woForm = woForm;

  // ===================== MONTHLY MONITORING =====================
  P_.monthly = {
    title: 'Monthly Target & Production Monitoring', render(main) {
      const rep = R.monthly();
      main.innerHTML = '<div class="card"><div class="hd"><div><h2>Work order-wise monthly monitoring — ' + E(rep.period) + '</h2><p>Management target and minimum production are separate. A month can override the master targets. Green: target achieved · Yellow: below target, above minimum · Red: below minimum · Blue: running month on track / not due.</p></div>' + M.exportBtns('m') + '</div>' +
        M.table(rep, { cls: 'sticky1', cell: (c, r) => c.k === 'ov' ? (M.can('monthTarget', r._r.wo) ? '<button class="btn sm" data-ov="' + E(r._r.wo.id) + '|' + r._r.ym + '" type="button">' + (r.ov ? 'Edit override' : 'Override') + '</button>' : E(r.ov)) : c.k === 'variance' ? '<span style="color:' + (r.variance < 0 ? 'var(--R)' : 'var(--G)') + '">' + M.signed(r.variance) + '</span>' : null }) + '</div>';
      M.bindExport(main, { m: R.monthly });
      $$('[data-ov]', main).forEach(b => b.onclick = () => { const [id, ym] = b.dataset.ov.split('|'); overrideForm(M.S.wo[id], ym); });
    }
  };
  function overrideForm(w, ym) {
    const sh = M.S.sheets[M.sheetId(w.id, ym)] || {};
    const d = M.modal('<header><h3>Targets for ' + E(M.woRef(w)) + ' · ' + M.ml(ym) + '</h3></header><div class="body"><p class="muted" style="margin-top:0">Leave blank to use the master values (target ' + M.fq(M.num(w.mgmtTarget)) + ', minimum ' + M.fq(M.num(w.minTarget)) + ' ' + E(w.uom || '') + ').</p><div class="form"><label class="fld">Management monthly target<input id="ovM" type="number" step="any" min="0" value="' + E(sh.mgmtTarget == null ? '' : sh.mgmtTarget) + '"></label><label class="fld">Monthly minimum production<input id="ovN" type="number" step="any" min="0" value="' + E(sh.minTarget == null ? '' : sh.minTarget) + '"></label><label class="fld full">Reason / note<input id="ovR" value="' + E(sh.targetNote || '') + '"></label></div></div><footer><button class="btn" id="c" type="button">Cancel</button><button class="btn pri" id="s" type="button">Save</button></footer>', 'sm');
    $('#c', d).onclick = M.closeModal;
    $('#s', d).onclick = async () => { const v = id => $(id, d).value.trim(); try { await M.DB.saveMonth(w.id, ym, { mgmtTarget: v('#ovM') === '' ? '' : M.num(v('#ovM')), minTarget: v('#ovN') === '' ? '' : M.num(v('#ovN')), targetNote: v('#ovR') }); M.closeModal(); M.toast('Monthly targets saved', 'ok'); } catch (e) { M.toast('Could not save: ' + (e.message || e.code), 'bad'); } };
  }

  // ===================== DAILY PRODUCTION REGISTER =====================
  M.S.reg = { prodStatus: '', cert: '' };
  P_.register = {
    title: 'Daily Production Entry Register', render(main) {
      const rf = M.S.reg, rep = R.production(rf), all = R.production({});
      const cnt = s => all.rows.filter(r => r.st === s).length;
      main.innerHTML = '<div class="kpis" style="margin-bottom:14px">' + ['Updated', 'Partially Updated', 'Awaiting Certification', 'Pending'].map(s => kpi(M.DAYST[s], 'list', s, String(cnt(s)), s === 'Pending' ? 'Missing daily entries highlighted in red' : '&nbsp;')).join('') + '</div>' +
        '<div class="card"><div class="hd"><div><h2>Date-wise register — ' + E(rep.period) + '</h2><p>Every expected working day for each work order. Select a row to open that day’s entry.</p></div><label class="f">Production status<select id="rS"><option value="">All</option>' + ['Updated', 'Partially Updated', 'Awaiting Certification', 'Pending', 'No work day'].map(s => '<option' + (rf.prodStatus === s ? ' selected' : '') + '>' + s + '</option>').join('') + '</select></label><label class="f">Certification status<select id="rC"><option value="">All</option><option value="pending"' + (rf.cert === 'pending' ? ' selected' : '') + '>Pending certification</option><option value="certified"' + (rf.cert === 'certified' ? ' selected' : '') + '>Fully certified</option></select></label>' + M.exportBtns('p') + '</div>' +
        M.table(rep, { rowAttr: r => 'class="click ' + (r.st === 'Pending' ? 'miss' : '') + '" data-go="' + E(r._x.w.id) + '|' + r.date + '"', emptyText: 'No days to show. Work orders need a start date and Active status to expect daily entries.' }) + '</div>';
      $('#rS', main).onchange = e => { rf.prodStatus = e.target.value; M.render(); };
      $('#rC', main).onchange = e => { rf.cert = e.target.value; M.render(); };
      M.bindExport(main, { p: () => R.production(rf) });
      $$('[data-go]', main).forEach(tr => tr.onclick = () => { const [id, d] = tr.dataset.go.split('|'); M.entryTarget = { wo: id, date: d }; M.go('entry'); });
    }
  };

  // ===================== SITE OPERATIONAL REGISTER =====================
  M.S.siteTab = 'resources';
  P_.site = {
    title: 'Daily Resource & Site Operational Register', render(main) {
      const tabs = [['resources', 'Daily summary', R.resources], ['diesel', 'A. Diesel issued', R.diesel], ['equipment', 'Equipment status', R.equipment], ['manpower', 'B. Manpower deployment', R.manpower], ['overtime', 'Overtime (from manpower)', R.overtime]];
      const cur = tabs.find(t => t[0] === M.S.siteTab) || tabs[0], rep = cur[2]();
      main.innerHTML = '<div class="card"><div class="etab" role="tablist">' + tabs.map(t => '<button type="button" role="tab" data-tab="' + t[0] + '" class="' + (t === cur ? 'on' : '') + '">' + t[1] + '</button>').join('') + '</div><div class="hd"><div><h2>' + E(rep.title) + ' — ' + E(rep.period) + '</h2><p>Entries are made on the Daily Entry screen, one form per work order and date. C. Additional description and custom fields appear in the daily summary. Equipment status comes from the diesel register.</p></div>' + M.exportBtns('s') + '</div>' + M.table(rep) + '</div>';
      $$('[data-tab]', main).forEach(b => b.onclick = () => { M.S.siteTab = b.dataset.tab; M.render(); });
      M.bindExport(main, { s: cur[2] });
    }
  };

  // ===================== PENDING DATA =====================
  P_.pending = {
    title: 'Pending Data Report', render(main) {
      const rep = R.pendingData();
      const byWo = {}; rep.rows.forEach(r => { const k = r._x.w.id; byWo[k] = byWo[k] || { w: r._x.w, P: 0, A: 0, Pa: 0 }; if (r.st === 'Pending') byWo[k].P++; else if (r.st === 'Awaiting Certification') byWo[k].A++; else byWo[k].Pa++; });
      main.innerHTML = '<div class="card"><div class="hd"><div><h2>Which work orders have not updated — ' + E(rep.period) + '</h2><p>Count of outstanding days per work order.</p></div></div>' +
        (Object.keys(byWo).length ? '<div class="tw"><table><thead><tr><th>Work order</th><th>Site in-charge</th><th class="n">Missing entries</th><th class="n">Partially updated</th><th class="n">Awaiting certification</th></tr></thead><tbody>' + Object.values(byWo).sort((a, b) => b.P - a.P).map(x => '<tr><td><b>' + E(M.woRef(x.w)) + '</b> ' + E(x.w.name) + '</td><td>' + E(x.w.inchargeName || '') + (x.w.inchargePhone ? ' · ' + E(x.w.inchargePhone) : '') + '</td><td class="n">' + (x.P ? '<b style="color:var(--R)">' + x.P + '</b>' : 0) + '</td><td class="n">' + x.Pa + '</td><td class="n">' + x.A + '</td></tr>').join('') + '</tbody></table></div>' : '<div class="note G">Every expected entry in this period is complete and certified.</div>') + '</div>' +
        '<div class="card" style="margin-top:14px"><div class="hd"><div><h2>Outstanding items (' + rep.rows.length + ')</h2><p>Select a row to complete the entry.</p></div>' + M.exportBtns('pd') + '</div>' + M.table(rep, { rowAttr: r => 'class="click ' + (r.st === 'Pending' ? 'miss' : '') + '" data-go="' + E(r._x.w.id) + '|' + r.date + '"', emptyTitle: 'Nothing pending' }) + '</div>';
      M.bindExport(main, { pd: R.pendingData });
      $$('[data-go]', main).forEach(tr => tr.onclick = () => { const [id, d] = tr.dataset.go.split('|'); M.entryTarget = { wo: id, date: d }; M.go('entry'); });
    }
  };

  // ===================== CONSOLIDATED MIS =====================
  M.S.misGroup = 'period';
  P_.mis = {
    title: 'Work Order-wise Consolidated MIS', render(main) {
      const g = M.S.misGroup, rep = R.consolidated(g);
      main.innerHTML = '<div class="card"><div class="hd"><div><h2>' + E(rep.title) + '</h2><p>' + E(rep.period) + ' · ' + E(rep.note) + '</p></div><div class="seg" id="misG">' + [['period', 'Selected period'], ['day', 'Daily'], ['month', 'Monthly'], ['quarter', 'Quarterly'], ['cum', 'Cumulative']].map(([k, l]) => '<button type="button" data-g="' + k + '" class="' + (g === k ? 'on' : '') + '">' + l + '</button>').join('') + '</div>' + M.exportBtns('c') + '</div>' + M.table(rep, { cls: 'sticky1' }) + '</div>';
      $$('#misG button', main).forEach(b => b.onclick = () => { M.S.misGroup = b.dataset.g; M.render(); });
      M.bindExport(main, { c: () => R.consolidated(M.S.misGroup) });
    }
  };

  // ===================== PENALTY =====================
  P_.penalty = {
    title: 'Penalty & Contract Monitoring', render(main) {
      const wos = M.woList(), rep = R.penalty();
      main.innerHTML = '<div class="banner B">A penalty amount is only estimated after the contract rule for that work order has been configured <b>and approved by the Administrator</b>. Nothing is imposed automatically; the actual penalty is entered manually.</div>' +
        '<div class="card"><div class="hd"><div><h2>Penalty rules by work order</h2><p>Rules are configured separately for each work order.</p></div></div>' +
        (wos.length ? '<div class="tw"><table><thead><tr><th>Work order</th><th>Penalty clause (contract text)</th><th>Monthly minimum</th><th>Configured rule</th><th>Approval</th><th></th></tr></thead><tbody>' + wos.map(w => { const r = w.penaltyRule || {}; const conf = r.type && r.type !== 'none'; return '<tr><td><b>' + E(w.woNo) + '</b><span class="sub">' + E(w.name) + '</span></td><td style="max-width:360px;white-space:pre-wrap">' + E(w.penaltyClause || '—') + '</td><td class="n">' + M.fq(M.num(w.minTarget)) + ' ' + E(w.uom || '') + '</td><td>' + E(C.ruleText(r, w)) + '</td><td>' + (conf ? (r.approved ? M.chip('G', 'Approved') + '<span class="sub">' + E(M.nameOf(r.approvedBy)) + ' · ' + M.fdt(r.approvedAt) + '</span>' : M.chip('Y', 'Awaiting approval')) : M.chip('N', 'Not configured')) + '</td><td class="nw">' + (M.can('penaltyRule', w) ? '<button class="btn sm" data-rule="' + E(w.id) + '" type="button">Configure</button> ' : '') + (conf && !r.approved && M.can('approvePenalty') ? '<button class="btn sm pri" data-appr="' + E(w.id) + '" type="button">Approve</button>' : '') + (conf && r.approved && M.can('approvePenalty') ? '<button class="btn sm" data-unappr="' + E(w.id) + '" type="button">Withdraw approval</button>' : '') + '</td></tr>'; }).join('') + '</tbody></table></div>' : noWO()) + '</div>' +
        '<div class="card" style="margin-top:14px"><div class="hd"><div><h2>Monthly penalty monitoring — ' + E(rep.period) + '</h2><p>Shortfall = minimum requirement − actual (projected to month end for the running month).</p></div>' + M.exportBtns('pn') + '</div>' +
        M.table(rep, { cell: (c, r) => c.k === 'act' && M.can('actualPenalty', r._r.wo) ? '<button class="btn sm" data-act="' + E(r._r.wo.id) + '|' + r._r.ym + '" type="button">' + (r.act == null ? 'Enter' : M.fm(r.act)) + '</button>' : c.k === 'short' && r.short > 0 ? '<b style="color:var(--R)">' + M.fq(r.short) + '</b>' : null }) + '</div>';
      M.bindExport(main, { pn: R.penalty });
      $$('[data-rule]', main).forEach(b => b.onclick = () => ruleForm(M.S.wo[b.dataset.rule]));
      $$('[data-appr]', main).forEach(b => b.onclick = async () => { const w = M.clone(M.S.wo[b.dataset.appr]); const before = M.clone(w); if (!await M.confirmBox('Approve penalty rule?', 'Approve <b>' + E(C.ruleText(Object.assign({}, w.penaltyRule, { approved: true }), w)) + '</b> for ' + E(M.woRef(w)) + '? Potential penalty will then be estimated for shortfalls.', 'Approve')) return; w.penaltyRule = Object.assign({}, w.penaltyRule, { approved: true, approvedBy: M.S.me.id, approvedAt: Date.now() }); await M.DB.saveWO(w, before); M.toast('Penalty rule approved', 'ok'); });
      $$('[data-unappr]', main).forEach(b => b.onclick = async () => { const w = M.clone(M.S.wo[b.dataset.unappr]); const before = M.clone(w); w.penaltyRule = Object.assign({}, w.penaltyRule, { approved: false, approvedBy: '', approvedAt: '' }); await M.DB.saveWO(w, before); M.toast('Approval withdrawn', 'ok'); });
      $$('[data-act]', main).forEach(b => b.onclick = () => { const [id, ym] = b.dataset.act.split('|'); actualPenaltyForm(M.S.wo[id], ym); });
    }
  };
  function ruleForm(w) {
    const r = Object.assign({ type: 'none' }, w.penaltyRule);
    const d = M.modal('<header><h3>Penalty rule · ' + E(M.woRef(w)) + '</h3></header><div class="body"><p class="muted" style="margin-top:0">Contract clause: ' + E(w.penaltyClause || 'not entered in the Work Order Master') + '</p><div class="form"><label class="fld full">Calculation method<select id="pt">' + Object.entries(C.PENALTY_TYPES).map(([k, l]) => '<option value="' + k + '"' + (r.type === k ? ' selected' : '') + '>' + E(l) + '</option>').join('') + '</select></label><label class="fld">Rate per unit of shortfall (₹/' + E(w.uom || 'unit') + ')<input id="pr" type="number" step="any" min="0" value="' + E(r.rate || '') + '"></label><label class="fld">% of shortfall value<input id="pp" type="number" step="any" min="0" value="' + E(r.pct || '') + '"></label><label class="fld">Fixed amount per month (₹)<input id="pf" type="number" step="any" min="0" value="' + E(r.fixed || '') + '"></label><label class="fld">Maximum per month (₹, optional)<input id="pc" type="number" step="any" min="0" value="' + E(r.cap || '') + '"></label><label class="fld full">Note / clause reference<input id="pn" value="' + E(r.note || '') + '"></label></div><div class="note Y" style="margin-top:12px">Saving a change resets approval. The Administrator must approve the rule before any penalty is estimated.</div></div><footer><button class="btn" id="c" type="button">Cancel</button><button class="btn pri" id="s" type="button">Save rule</button></footer>', 'sm');
    $('#c', d).onclick = M.closeModal;
    $('#s', d).onclick = async () => {
      const v = id => $(id, d).value.trim();
      const nr = { type: v('#pt'), rate: M.num(v('#pr')), pct: M.num(v('#pp')), fixed: M.num(v('#pf')), cap: M.num(v('#pc')), note: v('#pn'), approved: false, approvedBy: '', approvedAt: '', setBy: M.S.me.id, setAt: Date.now() };
      if (nr.type === 'unit' && !nr.rate || nr.type === 'pctval' && !nr.pct || nr.type === 'fixed' && !nr.fixed) { M.toast('Enter the value for the selected method', 'bad'); return; }
      const ww = M.clone(w), before = M.clone(w); ww.penaltyRule = nr;
      try { await M.DB.saveWO(ww, before); M.closeModal(); M.toast('Penalty rule saved — awaiting approval', 'ok'); } catch (e) { M.toast('Could not save: ' + (e.message || e.code), 'bad'); }
    };
  }
  function actualPenaltyForm(w, ym) {
    const sh = M.S.sheets[M.sheetId(w.id, ym)] || {};
    const d = M.modal('<header><h3>Actual penalty · ' + E(M.woRef(w)) + ' · ' + M.ml(ym) + '</h3></header><div class="body"><div class="form"><label class="fld">Actual penalty amount (₹)<input id="ap" type="number" step="any" min="0" value="' + E(sh.actualPenalty == null ? '' : sh.actualPenalty) + '"></label><label class="fld full">Remarks<textarea id="ar">' + E(sh.penaltyRemarks || '') + '</textarea></label></div></div><footer><button class="btn" id="c" type="button">Cancel</button><button class="btn pri" id="s" type="button">Save</button></footer>', 'sm');
    $('#c', d).onclick = M.closeModal;
    $('#s', d).onclick = async () => { const a = $('#ap', d).value.trim(); try { await M.DB.saveMonth(w.id, ym, { actualPenalty: a === '' ? '' : M.num(a), penaltyRemarks: $('#ar', d).value.trim() }); M.closeModal(); M.toast('Saved', 'ok'); } catch (e) { M.toast('Could not save: ' + (e.message || e.code), 'bad'); } };
  }

  // ===================== ANALYTICS =====================
  P_.analytics = {
    title: 'Visual Analytics', render(main) {
      const { P, wos, mode, S, t } = M.dashData();
      if (!Object.keys(M.S.wo).length) { main.innerHTML = noWO(); return; }
      const f = mfmt(mode, wos), today = M.today(), cats = wos.map(M.woRef);
      const card = (id, h, p, cls) => '<div class="card"><h2>' + h + '</h2><p class="muted">' + p + '</p><div class="fig ' + (cls || '') + '" id="' + id + '"></div></div>';
      main.innerHTML = '<div class="row" style="margin-bottom:12px"><p class="muted" style="margin:0">' + E(P.label) + ' · ' + (mode === 'val' ? 'values in ₹ (work orders use different UOMs)' : 'quantities' + (wos[0] ? ' in ' + E(wos[0].uom || '') : '')) + '. Hover or tap any mark for the figure.</p><span class="sp"></span>' + measureSeg(wos) + '</div>' +
        '<div class="grid g2">' + card('a1', 'Management target vs minimum production vs actual', 'Per work order for the period') + card('a2', 'Actual production vs certified quantity', 'Per work order') +
        card('a3', 'Work order-wise production comparison', 'Ranked by actual production', 'tall') + card('a4', 'Monthly production trend', 'Actual, certified and management target by month', 'tall') +
        card('a5', 'Daily production trend', 'Up to the last 92 days of the period') + card('a6', 'Pending certification analysis', 'Uncertified production per work order') +
        card('a7', 'Equipment running vs breakdown vs idle vs scrap', 'Latest reported day per work order') + card('a8', 'Manpower deployment trend', 'Total manpower per day, all selected work orders') +
        card('a9', 'Diesel consumption trend', 'Litres issued per day') + card('a10', 'Overtime hours', 'Total OT hours per day') +
        card('a11', 'Overtime hours by work order', 'Period total (hours)') + card('a12', 'Penalty risk analysis', 'Potential penalty from approved rules (₹)') +
        '</div><div class="grid g2" style="margin-top:14px"><div class="card"><h2>Work order completion progress</h2><p class="muted">Green: quantity complete · grey: time elapsed</p><div id="a13" style="max-height:420px;overflow:auto"></div></div><div class="card"><h2>Daily production heat map</h2><p class="muted" id="hmSub"></p><div id="hm"></div></div></div>';
      bindMeasure(main);
      CH.bar('a1', { cats, series: [{ name: 'Mgmt target', color: 'var(--s1)', vals: S.map(s => mv(mode, s.wo, s.mgmt)) }, { name: 'Min target', color: 'var(--s4)', vals: S.map(s => mv(mode, s.wo, s.min)) }, { name: 'Actual', color: 'var(--s3)', vals: S.map(s => mv(mode, s.wo, s.ag.prod)) }], fmt: f });
      CH.bar('a2', { cats, series: [{ name: 'Actual', color: 'var(--s1)', vals: S.map(s => mv(mode, s.wo, s.ag.prod)) }, { name: 'Certified', color: 'var(--s3)', vals: S.map(s => mv(mode, s.wo, s.ag.cert)) }], fmt: f });
      const rk = S.slice().sort((a, b) => mv(mode, b.wo, b.ag.prod) - mv(mode, a.wo, a.ag.prod)).slice(0, 15);
      CH.hbar('a3', { cats: rk.map(s => M.woRef(s.wo) + ' ' + s.wo.name), series: [{ name: 'Actual', color: 'var(--s1)', vals: rk.map(s => mv(mode, s.wo, s.ag.prod)) }], fmt: f, lab: mode === 'val' ? M.fmc : CH.short });
      // monthly trend
      let months = M.monthsIn(P.from, P.to < today ? P.to : today); if (months.length < 2) { const end = months[0] || M.ym(today); months = []; for (let i = 11; i >= 0; i--) months.push(M.addMonths(end, -i)); }
      months = months.slice(-24);
      const ma = months.map(ym => wos.reduce((s, w) => s + mv(mode, w, C.agg(w.id, ym + '-01', M.monthEnd(ym)).prod), 0));
      const mc = months.map(ym => wos.reduce((s, w) => s + mv(mode, w, C.agg(w.id, ym + '-01', M.monthEnd(ym)).cert), 0));
      const mt = months.map(ym => wos.reduce((s, w) => s + (C.woMonths(w, ym + '-01', M.monthEnd(ym)).length ? mv(mode, w, C.targets(w, ym).mgmt) : 0), 0));
      CH.line('a4', { cats: months.map(M.ml), xl: months.map(M.mls), series: [{ name: 'Actual', color: 'var(--s1)', vals: ma }, { name: 'Certified', color: 'var(--s3)', vals: mc }, { name: 'Mgmt target', color: 'var(--s2)', vals: mt }], fmt: f });
      dailyTrend('a5', wos, mode, P, f);
      CH.hbar('a6', { cats: S.map(s => M.woRef(s.wo) + ' ' + s.wo.name), series: [{ name: 'Pending', color: 'var(--s2)', vals: S.map(s => mv(mode, s.wo, Math.max(0, s.ag.pend))) }], fmt: f, lab: mode === 'val' ? M.fmc : CH.short, emptyText: 'No pending certification' });
      CH.bar('a7', { cats, stacked: true, series: [{ name: 'Running', color: 'var(--s3)', vals: S.map(s => s.ag.run) }, { name: 'Breakdown', color: 'var(--s6)', vals: S.map(s => s.ag.bd) }, { name: 'Idle', color: 'var(--s4)', vals: S.map(s => s.ag.idle) }, { name: 'Scrap', color: 'var(--s5)', vals: S.map(s => s.ag.scrap) }], fmt: v => M.fq(v, 0), emptyText: 'No equipment reported' });
      let from = P.from, to = P.to < today ? P.to : today; if (M.diffDays(from, to) > 92) from = M.addDays(to, -91);
      const dates = from <= to ? M.datesIn(from, to) : [];
      const daily = k => { const v = dates.map(() => 0); wos.forEach(w => C.days(w.id, from, to).forEach(r => { v[M.diffDays(from, r.date)] += r.a[k]; })); return v; };
      const xl = dates.map(d => d.slice(8) + '/' + d.slice(5, 7));
      const mpDaily = dates.map(() => 0); wos.forEach(w => C.mpDays(w.id, from, to).forEach(x => { mpDaily[M.diffDays(from, x.date)] += C.dayAgg({ manpower: x.lines }).mp; }));
      CH.line('a8', { cats: dates.map(M.fd), xl, series: [{ name: 'Manpower', color: 'var(--s5)', vals: mpDaily }], fmt: v => M.fq(v, 0), area: true, emptyText: 'No manpower reported' });
      CH.bar('a9', { cats: dates.map(M.fd), series: [{ name: 'Diesel (L)', color: 'var(--s2)', vals: daily('dieselL') }], xl, fmt: v => M.fq(v) + ' L', emptyText: 'No diesel issued' });
      CH.bar('a10', { cats: dates.map(M.fd), series: [{ name: 'OT hours', color: 'var(--s4)', vals: daily('otHours') }], xl, fmt: v => M.fq(v) + ' h', emptyText: 'No overtime' });
      CH.hbar('a11', { cats: S.map(s => M.woRef(s.wo) + ' ' + s.wo.name), series: [{ name: 'OT hours', color: 'var(--s4)', vals: S.map(s => s.ag.otHours) }], fmt: v => M.fq(v) + ' h', lab: v => M.fq(v) + ' h', emptyText: 'No overtime' });
      CH.hbar('a12', { cats: S.map(s => M.woRef(s.wo) + ' ' + s.wo.name), series: [{ name: 'Potential penalty', color: 'var(--s6)', vals: S.map(s => s.pot) }], fmt: M.fm, lab: M.fmc, emptyText: t.unconf > 0 ? 'Shortfall exists but no approved penalty rule' : 'No penalty exposure' });
      $('#a13', main).innerHTML = progressList(S);
      heatmap(wos);
    }
  };
  function heatmap(wos) {
    const P = M.period(), today = M.today();
    let to = P.to < today ? P.to : today, from = M.addDays(to, -30); if (from < P.from) from = P.from;
    const dates = from <= to ? M.datesIn(from, to) : [];
    $('#hmSub').textContent = 'Daily production as % of daily management target (monthly target ÷ days in month), ' + M.fd(from) + ' to ' + M.fd(to) + '. Red cells: entry missing.';
    if (!dates.length || !wos.length) { $('#hm').innerHTML = '<div class="empty">No days in range</div>'; return; }
    const ramp = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e'];
    const cell = p => { const i = Math.min(ramp.length - 1, Math.floor(p / 100 * (ramp.length - 1))); return ramp[Math.max(0, i)]; };
    let h = '<div class="heat" style="grid-template-columns:110px repeat(' + dates.length + ',minmax(18px,1fr))"><div></div>' + dates.map(d => '<div class="hh">' + d.slice(8) + '</div>').join('');
    wos.slice(0, 30).forEach(w => {
      h += '<div class="hl" title="' + E(w.name) + '">' + E(M.woRef(w)) + '</div>';
      const exp = new Set(C.expectedDates(w, from, to));
      dates.forEach(d => {
        const day = C.dayOf(w.id, d), a = C.dayAgg(day), tgt = C.targets(w, M.ym(d)).mgmt / M.dim(M.ym(d));
        if (!day && exp.has(d) && d < today) h += '<div class="hc" style="background:var(--Rb);color:var(--R)" data-tip="' + E(M.woRef(w) + ' · ' + M.fd(d) + '\nNo entry') + '">✕</div>';
        else if (!day || a.nowork) h += '<div class="hc" style="background:var(--line2)" data-tip="' + E(M.woRef(w) + ' · ' + M.fd(d) + (a.nowork ? '\nNo work day' : '\nNot expected')) + '"></div>';
        else { const p = tgt ? a.prod / tgt * 100 : 0; h += '<div class="hc" style="background:' + cell(p) + ';color:' + (p > 55 ? '#fff' : '#0b1f3a') + '" data-tip="' + E(M.woRef(w) + ' · ' + M.fd(d) + '\n' + M.fq(a.prod) + ' ' + (w.uom || '') + (tgt ? ' (' + M.fp(p) + ' of daily target)' : '')) + '"></div>'; }
      });
    });
    h += '</div><div class="scale">0%' + ramp.map(c => '<i style="background:' + c + '"></i>').join('') + '≥100% of daily target <span style="margin-left:12px"><i style="background:var(--Rb)"></i> missing</span></div>';
    $('#hm').innerHTML = h;
  }

  // ===================== REPORTS & EXPORT =====================
  P_.reports = {
    title: 'Report Generation & Export', render(main) {
      const P = M.period();
      main.innerHTML = '<div class="banner B">Reports use the current reporting period (<b>' + E(P.label) + '</b>) and filters. Each file carries the company name, reporting period, generation date and page numbers. ' + (M.can('export') ? '' : 'Your role can view but not export.') + '</div>' +
        (M.can('export') ? '<div class="card" style="margin-bottom:14px"><div class="row"><div><h2>Complete MIS workbook</h2><p class="muted" style="margin:0">All reports below as separate sheets in one Excel file.</p></div><span class="sp"></span><button class="btn pri" id="allX" type="button">Download full workbook (.xlsx)</button></div></div>' : '') +
        '<div class="repgrid">' + R.CATALOG.map(([k, t, d]) => { let n = 0; try { n = R.build(k).rows.length; } catch (e) { } return '<div class="card rep"><h2>' + E(t) + '</h2><p>' + E(d) + '</p><div class="muted" style="font-size:12.5px">' + n + ' row(s) for this period</div>' + M.exportBtns(k) + '</div>'; }).join('') + '</div>';
      const map = {}; R.CATALOG.forEach(([k]) => map[k] = () => R.build(k));
      M.bindExport(main, map);
      const ax = $('#allX', main); if (ax) ax.onclick = () => { const reps = R.CATALOG.map(([k]) => R.build(k)); M.xport.save('MIS_Workbook_' + P.label.replace(/[^A-Za-z0-9]+/g, '-') + '.xlsx', M.xport.xlsx(reps)); };
    }
  };
})(window.M);
