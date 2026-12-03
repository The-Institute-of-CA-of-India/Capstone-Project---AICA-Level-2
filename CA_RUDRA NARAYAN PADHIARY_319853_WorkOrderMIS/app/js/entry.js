/* WO MIS — Daily Entry: production + site operational registers for one work order and date */
'use strict';
(function (M) {
  const E = M.esc, C = M.C;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  const SHIFTS = ['A Shift', 'B Shift', 'C Shift', 'General'];
  const EQCAT = ['Earthmoving', 'Excavator', 'Loader', 'Dumper / Tipper', 'Crane / Lifting', 'Compactor / Roller', 'Batching / Plant', 'DG Set', 'Pump', 'Vehicle', 'Other'];
  // section definitions: key, label, fields [k, label, type, extra]
  const SECTIONS = [
    { key: 'prod', label: 'Production & certification', fields: [['item', 'Work order (Sl. No. & description)', 'woitem'], ['shift', 'Shift', 'shift'], ['qty', 'Daily production qty', 'num'], ['cert', 'Daily certified qty', 'num'], ['_pend', 'Pending certification', 'calc'], ['remarks', 'Daily remarks', 'text', 'w'], ['manual', 'Additional manual entry', 'text', 'w']] },
    { key: 'diesel', label: 'A. Diesel issued', fields: [['name', 'Equipment name', 'eqname'], ['number', 'Equipment number', 'eqno'], ['status', 'Status', 'eqst'], ['litres', 'Diesel issued (litres)', 'num'], ['remarks', 'Remarks', 'text', 'w']] },
    { key: 'manpower', label: 'B. Manpower deployment', fields: [['emp', 'Employee name', 'known'], ['pass', 'Safety pass number', 'known'], ['cat', 'Category of manpower', 'opts', C.MP_CATS], ['desig', 'Designation', 'pickman', C.DESIGS], ['att', 'Attendance', 'opts', C.ATT], ['ot', 'OT applicable', 'opts', ['No', 'Yes']], ['otCat', 'OT hours category', 'otcat', C.OT_CATS], ['remarks', 'Remarks', 'text', 'w']] },
    { key: 'notes', label: 'C. Additional description & custom fields' }
  ];
  const blankDay = () => ({ prod: [{ shift: 'General', qty: '', cert: '', remarks: '', manual: '', adjAuth: false, adjReason: '' }], trucks: [], diesel: [], equip: [], manpower: [], overtime: [], notes: '', custom: {}, nowork: false, noworkReason: '' });
  const ST = { tab: 'prod', woId: '', date: M.today(), day: null, loadedAt: null, exists: false, dirty: false };
  M.entryState = ST;

  function calc(sec, l) {
    const n = M.num;
    switch (sec) {
      case 'prod': return { _pend: M.fq(n(l.qty) - n(l.cert)) };
      case 'trucks': return { _cost: M.fm(n(l.count || 1) * n(l.rate) * n(l.units)) };
      case 'equip': {
        const s = n(l.running) + n(l.breakdown) + n(l.idle) + n(l.scrap), t = n(l.total);
        const chips = [n(l.running) ? M.chip('G', n(l.running) + ' run') : '', n(l.breakdown) ? M.chip('R', n(l.breakdown) + ' B/D') : '', n(l.idle) ? M.chip('Y', n(l.idle) + ' idle') : '', n(l.scrap) ? M.chip('N', n(l.scrap) + ' scrap') : ''].join(' ');
        return { _st: (t && s > t ? M.chip('R', 'Exceeds total') : t && s < t ? M.chip('Y', (t - s) + ' unaccounted') : '') + ' ' + chips };
      }
    }
    return {};
  }
  function newLine(sec) {
    const l = {}; (SECTIONS.find(s => s.key === sec).fields || []).forEach(f => { if (f[0][0] !== '_') l[f[0]] = f[2] === 'shift' ? 'General' : ''; });
    if (sec === 'prod') { l.adjAuth = false; l.adjReason = ''; l.item = ST.woId; }
    if (sec === 'manpower') { l.att = 'Present'; l.ot = 'No'; }
    return l;
  }
  const itemsOf = pid => Object.values(M.S.wo).filter(v => v.id === pid || v.parentId === pid).sort((a, b) => (a.itemNo || 1) - (b.itemNo || 1));
  M.entryItemLabel = v => v.woNo + ' · Sl. ' + (v.itemNo || 1) + ' — ' + ((v.itemNo || 1) === 1 ? (v.desc || v.name || '') : (v.itemDesc || v.desc || '')).slice(0, 60) + (v.uom ? ' (' + v.uom + ')' : '');
  function loadDay(woId, date) {
    if (woId && M.S.wo[woId] && M.S.wo[woId].parentId) woId = M.S.wo[woId].parentId; // daily entry is per work order; items are chosen per production line
    ST.woId = woId; ST.date = date;
    ST.items = woId ? itemsOf(woId) : [];
    const ex = woId ? C.dayOf(woId, date) : null;
    let itemDay = false;
    const prodAll = [];
    ST.items.forEach(v => { const dd = v.id === woId ? ex : C.dayOf(v.id, date); if (dd && v.id !== woId) itemDay = true; ((dd && dd.prod) || []).forEach(p => prodAll.push(Object.assign(M.clone(p), { item: v.id }))); });
    ST.exists = !!ex || itemDay; ST.loadedAt = ex ? ex.at : null;
    ST.day = ex ? Object.assign(blankDay(), M.clone(ex)) : blankDay();
    ST.day.prod = prodAll;
    // new day: carry the manpower list forward from the latest earlier entry of this work order, exactly as it was
    ST.mpFrom = null; ST.eqFrom = null; ST.dsFrom = null;
    // equipment list (name, number, status, remarks) carried forward from the latest earlier entry; litres are always entered manually
    if (woId && (!ex || (!C.eqNamed(ex).length && !ex.nowork))) {
      const pe = (C.idx[woId] || []).filter(r => r.date < date && !r.day.nowork && C.eqNamed(r.day).length).pop();
      if (pe) { ST.day.diesel = C.eqNamed(pe.day).map(e => ({ name: e.name || '', number: e.number || '', status: e.status || '', litres: '', remarks: e.remarks || '' })); ST.day.equip = []; ST.eqFrom = pe.date; }
    }
    // also for a saved day that has no crew of its own (e.g. saved before the crew was entered on an earlier date)
    if (woId && (!ex || (!C.mpLines(ex).length && !ex.nowork))) {
      const prev = (C.idx[woId] || []).filter(r => r.date < date && (r.day.manpower || []).some(C.isEmpLine)).pop();
      // employee name, safety pass number, category and designation carry forward (locked);
      // attendance, OT applicable, OT hours category and remarks start blank and are entered manually each day
      if (prev) { ST.day.manpower = prev.day.manpower.filter(C.isEmpLine).map(m => ({ emp: m.emp || '', pass: m.pass || '', cat: m.cat || '', desig: m.desig || '', att: '', ot: '', otCat: '', remarks: '', _lock: true })); ST.mpFrom = prev.date; }
    }
    if (!ST.day.prod.length) ST.day.prod.push(newLine('prod'));
    (ST.day.manpower || []).forEach(m => { if (C.isEmpLine(m) && !m.att && !ST.mpFrom) m.att = 'Present'; if (m.desig === 'Operators') m.desig = 'Operator'; if (m.desig === 'Supervisors') m.desig = 'Supervisor'; });
    const mp = ST.day.manpower || []; if (mp.some(m => !C.isEmpLine(m))) { ST.day.mpLegacy = (ST.day.mpLegacy || []).concat(mp.filter(m => !C.isEmpLine(m))); ST.day.manpower = mp.filter(C.isEmpLine); }
    (ST.day.diesel || []).forEach(l => { if (!l.name && l.equipment) l.name = l.equipment; if (l.status == null) l.status = ''; if (l.number == null) l.number = ''; });
    ST.dirty = false;
  }
  const editable = () => { const w = M.S.wo[ST.woId]; return !!w && M.can('editDay', w); };

  M.pages.entry = {
    title: 'Daily Entry', live: false,
    render(main) {
      const wos = M.woList({ all: true }).filter(w => !w.parentId && (M.can('editDay', w) || M.S.me.role === 'mgmt' || M.S.me.role === 'admin'));
      const h = (location.hash || '').replace('#', '');
      if (M.entryTarget) { loadDay(M.entryTarget.wo, M.entryTarget.date); M.entryTarget = null; }
      else if (h.startsWith('entry-') && M.S.wo[h.slice(6)] && (M.S.wo[h.slice(6)].parentId || h.slice(6)) !== ST.woId) loadDay(h.slice(6), ST.date || M.today());
      else if (!ST.woId || !M.S.wo[ST.woId]) loadDay((wos.find(w => w.status === 'Active') || wos[0] || {}).id || '', ST.date || M.today());
      else if (!ST.day) loadDay(ST.woId, ST.date);
      if (!wos.length) { main.innerHTML = '<div class="card empty"><b>No work orders available for entry</b>' + (M.S.me.role === 'site' || M.S.me.role === 'pm' ? 'Ask the Administrator to assign you to a work order.' : 'Add a work order in the Work Order Master first.') + '</div>'; return; }
      draw(main, wos);
    },
    onData() {
      const main = $('#main');
      const ex = C.dayOf(ST.woId, ST.date);
      const changedElsewhere = ex && ex.at !== ST.loadedAt;
      const b = $('#eRemote', main);
      if (changedElsewhere && b) { b.hidden = false; b.innerHTML = 'This entry was just saved by ' + E(M.nameOf(ex.by)) + ' at ' + M.fdt(ex.at) + '. <button class="btn sm" type="button" id="eReload">Load latest</button>'; $('#eReload', b).onclick = () => { loadDay(ST.woId, ST.date); M.render(); }; }
      if (!ST.dirty && !changedElsewhere) { /* keep form as is */ }
    }
  };

  // Work order picker for Daily Entry: type to search (WO no., name, client, site) and/or filter by status / client, then click one
  const PK = { q: '', st: '', cl: '' };
  function woPick(anchor, wos, onPick, opt) {
    opt = opt || { current: ST.woId, viewOnly: true }; const cur = opt.current || '';
    document.querySelectorAll('.wo-pick').forEach(x => x.remove());
    const clients = [...new Set(wos.map(x => String(x.client || '').trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    const sts = [...new Set(wos.map(x => x.status || 'Active'))];
    const selS = 'height:36px;border:1px solid var(--line);border-radius:8px;padding:0 8px;font-size:14px;background:var(--card);flex:1;min-width:0';
    const pop = document.createElement('div'); pop.className = 'wo-pick'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Choose work order');
    pop.style.cssText = 'position:fixed;z-index:60;background:var(--card,#fff);border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.18);width:max(460px,min(600px,'+Math.round(anchor.getBoundingClientRect().width)+'px));max-width:calc(100vw - 16px);padding:10px;display:flex;flex-direction:column;gap:8px';
    pop.innerHTML = '<input type="search" class="pk-q" placeholder="Search work order no., name, client, site…" autocomplete="off" value="' + E(PK.q) + '" style="height:40px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:16px">' +
      '<div style="display:flex;gap:8px"><select class="pk-st" style="' + selS + '" aria-label="Filter by status"><option value="">All statuses</option>' + ['Not Started', 'Active', 'On Hold', 'Completed'].filter(v => sts.includes(v)).map(v => '<option' + (PK.st === v ? ' selected' : '') + '>' + v + '</option>').join('') + '</select>' +
      (clients.length ? '<select class="pk-cl" style="' + selS + '" aria-label="Filter by client"><option value="">All clients</option>' + clients.map(c => '<option value="' + E(c) + '"' + (PK.cl === c ? ' selected' : '') + '>' + E(c) + '</option>').join('') + '</select>' : '') + '</div>' +
      '<div class="pk-list" role="listbox" style="max-height:330px;overflow:auto;display:flex;flex-direction:column;gap:2px">' + (opt.all ? '<button type="button" role="option" class="pk-it pk-allwo" data-id="" data-s="" data-st="" data-cl=""' + (!cur ? ' aria-selected="true"' : '') + '><span><b>' + E(opt.all) + '</b><span class="sub">Show every work order</span></span></button>' : '') + wos.map(x => '<button type="button" role="option" class="pk-it" data-id="' + E(x.id) + '" data-s="' + E([x.woNo, x.name, x.client, x.location, x.inchargeName].join(' ').toLowerCase()) + '" data-st="' + E(x.status || 'Active') + '" data-cl="' + E(String(x.client || '').trim()) + '"' + (x.id === cur ? ' aria-selected="true"' : '') + '><span><b>' + E(x.woNo) + '</b> — ' + E(x.name) + '<span class="sub">' + E([x.client, x.location].filter(Boolean).join(' · ')) + (!opt.viewOnly || M.can('editDay', x) ? '' : ' · view only') + '</span></span>' + M.woStChip(x.status) + '</button>').join('') + '</div>' +
      '<div class="pk-none muted" hidden style="font-size:13px;padding:6px 2px">No work order matches. <a href="#" class="pk-clr">Clear search &amp; filters</a></div>' +
      '<div class="muted pk-cnt" style="font-size:12.5px"></div>';
    document.body.appendChild(pop);
    const place = () => { const r = anchor.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight; pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px'; pop.style.top = (r.bottom + 6 + h > innerHeight && r.top - h - 6 > 0 ? r.top - h - 6 : Math.max(8, Math.min(r.bottom + 6, innerHeight - h - 8))) + 'px'; };
    const q = pop.querySelector('.pk-q'), st = pop.querySelector('.pk-st'), cl = pop.querySelector('.pk-cl'), its = [...pop.querySelectorAll('.pk-it')];
    let act = -1;
    const vis = () => its.filter(b => !b.hidden);
    const hi = i => { const v = vis(); its.forEach(b => b.classList.remove('act')); act = Math.max(0, Math.min(i, v.length - 1)); if (v[act]) { v[act].classList.add('act'); v[act].scrollIntoView({ block: 'nearest' }); } };
    const apply = () => {
      PK.q = q.value; PK.st = st.value; PK.cl = cl ? cl.value : '';
      const words = PK.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
      its.forEach(b => b.hidden = b.classList.contains('pk-allwo') ? !!(words.length || PK.st || PK.cl) : !(words.every(t => b.dataset.s.includes(t)) && (!PK.st || b.dataset.st === PK.st) && (!PK.cl || b.dataset.cl === PK.cl)));
      const n = vis().filter(b => !b.classList.contains('pk-allwo')).length; pop.querySelector('.pk-none').hidden = n > 0;
      pop.querySelector('.pk-cnt').textContent = n + ' of ' + wos.length + ' work order(s)' + (words.length || PK.st || PK.cl ? ' match' : '') + ' · ↑ ↓ to move, Enter to choose';
      hi(0); place();
    };
    q.addEventListener('input', apply); st.onchange = apply; if (cl) cl.onchange = apply;
    pop.querySelector('.pk-clr').onclick = e => { e.preventDefault(); q.value = ''; st.value = ''; if (cl) cl.value = ''; apply(); q.focus(); };
    const close = () => { pop.remove(); document.removeEventListener('mousedown', outside, true); document.removeEventListener('keydown', keys, true); };
    const choose = b => { close(); if (b.dataset.id !== cur) onPick(b.dataset.id); };
    its.forEach(b => b.onclick = () => choose(b));
    const outside = e => { if (!pop.contains(e.target) && !anchor.contains(e.target)) close(); };
    const keys = e => {
      if (e.key === 'Escape') { e.stopPropagation(); close(); anchor.focus(); }
      else if (e.key === 'ArrowDown' && pop.contains(e.target)) { e.preventDefault(); hi(act + 1); }
      else if (e.key === 'ArrowUp' && pop.contains(e.target)) { e.preventDefault(); hi(act - 1); }
      else if (e.key === 'Enter' && e.target === q) { e.preventDefault(); const v = vis()[act]; if (v) choose(v); }
    };
    setTimeout(() => { document.addEventListener('mousedown', outside, true); document.addEventListener('keydown', keys, true); }, 0);
    apply(); q.focus(); q.select();
  }

  M.woPicker = woPick;
  // A. Diesel issued: Excel-style filter in each column heading (tick values, with a search box). Only hides lines on screen; all lines are saved.
  // (also used for B. Manpower deployment)
  const DCOL = { diesel: { name: 1, number: 1, status: 1, litres: 1, remarks: 1 }, manpower: { emp: 1, pass: 1, cat: 1, desig: 1, att: 1, ot: 1, otCat: 1, remarks: 1 } }, DFS = { diesel: {}, manpower: {} };
  const dcVal = (l, k) => k === 'litres' ? (l.litres === '' || l.litres == null ? '' : String(M.num(l.litres))) : k === 'otCat' && l.ot !== 'Yes' && 'ot' in l ? '' : String(l[k] == null ? '' : l[k]).trim();
  function dcolWire(body, lines, skey) {
    const DF = DFS[skey], what = skey === 'manpower' ? 'employee' : 'equipment';
    Object.keys(DF).forEach(k => { const vals = new Set(lines.map(l => dcVal(l, k))); DF[k] = DF[k] && DF[k].filter(v => vals.has(v)); if (DF[k] && !DF[k].length) delete DF[k]; });
    const apply = () => {
      let n = 0;
      $$('tr[data-li]', body).forEach(tr => { const l = lines[+tr.dataset.li]; const show = !l || Object.keys(DF).every(k => DF[k].includes(dcVal(l, k))); tr.hidden = !show; if (show) n++; });
      $$('th[data-dcol]', body).forEach(th => th.classList.toggle('fon', !!DF[th.dataset.dcol]));
      const info = $('#dcInfo', body), on = Object.keys(DF).length;
      info.hidden = !on; info.innerHTML = on ? (n ? 'Showing ' + n + ' of ' + lines.length + ' ' + what + ' line(s) — hidden lines are still saved. ' : 'No ' + what + ' line matches the filter. ') + '<a href="#" id="dcClr">Clear all filters</a>' : '';
      const c = $('#dcClr', body); if (c) c.onclick = e => { e.preventDefault(); Object.keys(DF).forEach(k => delete DF[k]); apply(); };
    };
    $$('th[data-dcol] .thf', body).forEach(b => b.onclick = e => {
      e.stopPropagation(); const th = b.closest('th'), k = th.dataset.dcol, title = th.textContent.trim();
      const vals = [...new Set(lines.map(l => dcVal(l, k)))].sort((a, b2) => k === 'litres' ? (a === '' ? -1 : b2 === '' ? 1 : M.num(a) - M.num(b2)) : a ? b2 ? a.localeCompare(b2, undefined, { numeric: true }) : -1 : 1);
      colPick(b, title, vals, DF[k] || null, picked => { if (picked) DF[k] = picked; else delete DF[k]; apply(); });
    });
    apply();
  }
  function colPick(anchor, title, values, cur, done) {
    document.querySelectorAll('.wo-pick').forEach(x => x.remove());
    const curSet = new Set(cur || values);
    const pop = document.createElement('div'); pop.className = 'wo-pick'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Filter ' + title);
    pop.style.cssText = 'position:fixed;z-index:60;background:var(--card,#fff);border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.18);width:300px;max-width:calc(100vw - 16px);padding:10px;display:flex;flex-direction:column;gap:8px';
    pop.innerHTML = '<b style="font-size:14px">Filter: ' + E(title) + '</b>' +
      '<input type="search" class="pk-q" placeholder="Search…" autocomplete="off" style="height:38px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:16px">' +
      '<label style="display:flex;gap:8px;align-items:center;font-size:14px;font-weight:600;min-height:30px;border-bottom:1px solid var(--line);padding-bottom:6px"><input type="checkbox" class="pk-all" style="width:18px;height:18px"> <span class="pk-all-l">(Select all)</span></label>' +
      '<div class="pk-list" style="max-height:260px;overflow:auto;display:flex;flex-direction:column">' + values.map(v => '<label style="display:flex;gap:8px;align-items:center;font-size:14px;min-height:32px" data-v="' + E(v.toLowerCase()) + '"><input type="checkbox" value="' + E(v) + '"' + (curSet.has(v) ? ' checked' : '') + ' style="width:18px;height:18px">' + (v ? E(v) : '<i class="muted">(Blanks)</i>') + '</label>').join('') + '</div>' +
      '<div class="pk-none muted" hidden style="font-size:13px">No match</div>' +
      '<div style="display:flex;gap:8px;justify-content:space-between"><button type="button" class="btn sm pk-clear">Clear filter</button><span style="display:flex;gap:8px"><button type="button" class="btn sm pk-cancel">Cancel</button><button type="button" class="btn sm pri pk-ok">OK</button></span></div>';
    document.body.appendChild(pop);
    const r = anchor.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    pop.style.left = Math.max(8, Math.min(r.left - 10, innerWidth - w - 8)) + 'px';
    pop.style.top = (r.bottom + 6 + h > innerHeight && r.top - h - 6 > 0 ? r.top - h - 6 : Math.max(8, Math.min(r.bottom + 6, innerHeight - h - 8))) + 'px';
    const pq = pop.querySelector('.pk-q'), all = pop.querySelector('.pk-all'), rowsL = [...pop.querySelectorAll('.pk-list label')];
    const vis = () => rowsL.filter(l => !l.hidden);
    const syncAll = () => { const v = vis(), c = v.filter(l => l.querySelector('input').checked).length; all.checked = v.length > 0 && c === v.length; all.indeterminate = c > 0 && c < v.length; pop.querySelector('.pk-all-l').textContent = pq.value.trim() ? '(Select all search results)' : '(Select all)'; };
    pq.addEventListener('input', () => {
      const t = pq.value.trim().toLowerCase();
      rowsL.forEach(l => { l.hidden = !!t && !l.dataset.v.includes(t); l.querySelector('input').checked = t ? !l.hidden : curSet.has(l.querySelector('input').value); });
      pop.querySelector('.pk-none').hidden = vis().length > 0; syncAll();
    });
    all.onchange = () => vis().forEach(l => l.querySelector('input').checked = all.checked);
    rowsL.forEach(l => l.querySelector('input').onchange = syncAll);
    const close = () => { pop.remove(); document.removeEventListener('mousedown', outside, true); document.removeEventListener('keydown', keys, true); };
    const outside = e => { if (!pop.contains(e.target) && !anchor.contains(e.target)) close(); };
    const ok = () => {
      const picked = vis().filter(l => l.querySelector('input').checked).map(l => l.querySelector('input').value);
      if (!picked.length) { const nn = pop.querySelector('.pk-none'); nn.hidden = false; nn.textContent = 'Tick at least one value'; return; }
      close(); done(picked.length === values.length ? null : picked);
    };
    const keys = e => { if (e.key === 'Escape') { e.stopPropagation(); close(); anchor.focus(); } else if (e.key === 'Enter' && pop.contains(e.target)) { e.preventDefault(); ok(); } };
    pop.querySelector('.pk-ok').onclick = ok; pop.querySelector('.pk-cancel').onclick = close;
    pop.querySelector('.pk-clear').onclick = () => { close(); done(null); };
    setTimeout(() => { document.addEventListener('mousedown', outside, true); document.addEventListener('keydown', keys, true); }, 0);
    syncAll(); pq.focus();
  }
  function draw(main, wos) {
    const w = M.S.wo[ST.woId], ed = editable(), d = ST.day, today = M.today();
    const ex = C.dayOf(ST.woId, ST.date);
    const cnt = k => k === 'notes' ? ((d.notes ? 1 : 0) + Object.values(d.custom || {}).filter(v => v !== '' && v != null).length) : (d[k] || []).length;
    const outside = w && ((w.start && ST.date < w.start) || (w.end && ST.date > w.end));
    main.innerHTML = '<div class="card"><div class="row" style="align-items:end">' +
      '<div class="fld" style="flex:2;min-width:240px"><span>Work order</span><button type="button" id="eWoBtn" class="ewo-btn" aria-haspopup="listbox" title="Click to search or filter work orders"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><span class="ewo-t">' + (w ? '<b>' + E(w.woNo) + '</b> — ' + E(w.name) : 'Select work order') + '</span><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button>' +
      '<select id="eWo" hidden aria-hidden="true" tabindex="-1">' + wos.map(x => '<option value="' + E(x.id) + '"' + (x.id === ST.woId ? ' selected' : '') + '>' + E(x.woNo + ' — ' + x.name) + (M.can('editDay', x) ? '' : ' (view only)') + '</option>').join('') + '</select></div>' +
      '<label class="fld" style="min-width:160px">Date<input type="date" id="eDate" value="' + E(ST.date) + '" max="' + today + '"></label>' +
      '<div class="row"><button class="btn" id="ePrev" type="button" aria-label="Previous day">‹ Prev</button><button class="btn" id="eToday" type="button">Today</button><button class="btn" id="eNext" type="button" aria-label="Next day"' + (ST.date >= today ? ' disabled' : '') + '>Next ›</button></div></div>' +
      (w ? '<div class="row" style="margin-top:10px;font-size:13.5px;gap:16px"><span><b>Site in-charge:</b> ' + E(w.inchargeName || '—') + (w.inchargePhone ? ' · ' + E(w.inchargePhone) : '') + '</span>' + ST.items.map(v => '<span>' + (ST.items.length > 1 ? '<b>Sl. ' + v.itemNo + '</b> ' : '') + '<b>UOM:</b> ' + E(v.uom || '') + ' · <b>Daily target:</b> ' + M.fq(C.targets(v, M.ym(ST.date)).mgmt / M.dim(M.ym(ST.date))) + ' · <b>Cumulative:</b> ' + M.fq(C.cum(v.id, ST.date)) + ' of ' + M.fq(M.num(v.qty)) + '</span>').join('') + (ex ? M.dayChip(C.dayStatus(ex, C.dayAgg(ex))) : M.dayChip('Pending')) + '</div>' : '') +
      '<div id="eRemote" class="banner Y" style="margin:12px 0 0" hidden></div>' +
      (ST.mpFrom ? '<div class="banner G" style="margin:12px 0 0;background:var(--Gb)">Manpower deployment is carried forward automatically from <b>' + M.fd(ST.mpFrom) + '</b> (' + ST.day.manpower.length + ' employee' + (ST.day.manpower.length === 1 ? '' : 's') + '). <b>Employee name, safety pass number, category and designation stay unchanged</b> (locked). <b>Enter today’s attendance, OT applicable, OT hours category and remarks manually</b> in B. Manpower deployment, then save.</div>' : '') +
      (ST.eqFrom ? '<div class="banner G" style="margin:12px 0 0;background:var(--Gb)">Equipment in <b>A. Diesel issued</b> is carried forward automatically from <b>' + M.fd(ST.eqFrom) + '</b> (' + ST.day.diesel.length + ' equipment — name, number, status and remarks as they were). <b>Enter today’s diesel issued (litres) manually</b>; change the status if anything is different.</div>' : '') +
      (ST.exists ? '<div class="banner B" style="margin:12px 0 0">An entry already exists for this work order and date — you are editing it (last saved by ' + E(M.nameOf(ex && ex.by)) + ' at ' + M.fdt(ex && ex.at) + '). Changes are recorded in the audit trail.' + shiftSummary() + '</div>' : '<div class="banner B" style="margin:12px 0 0">New entry for ' + M.fd(ST.date) + '.</div>') +
      (outside ? '<div class="banner Y" style="margin:12px 0 0">This date is outside the work order duration (' + M.fd(w.start) + ' to ' + M.fd(w.end) + ').</div>' : '') +
      (!ed ? '<div class="banner Y" style="margin:12px 0 0">View only — your role cannot edit this work order’s daily data.</div>' : '') +
      '<label style="display:flex;gap:10px;align-items:center;margin-top:12px;font-size:14px"><input type="checkbox" id="eNowork" style="width:20px;height:20px"' + (d.nowork ? ' checked' : '') + (ed ? '' : ' disabled') + '> No work on this date (holiday, rain, stoppage) — counts as updated</label>' +
      (d.nowork ? '<label class="fld" style="margin-top:8px;max-width:520px">Reason<input id="eNoR" value="' + E(d.noworkReason || '') + '"' + (ed ? '' : ' disabled') + '></label>' : '') +
      '<div class="etab" role="tablist">' + SECTIONS.map(s => '<button type="button" role="tab" data-tab="' + s.key + '" class="' + (ST.tab === s.key ? 'on' : '') + '">' + E(s.label) + '<span class="cnt">' + cnt(s.key) + '</span></button>').join('') + '</div>' +
      '<div id="eBody"></div>' +
      '<div id="eErr" class="note R" style="margin-top:12px" hidden></div>' +
      '<div class="row" style="margin-top:16px">' + (ed ? '<button class="btn" id="eCopy" type="button" title="Copy equipment names, numbers and status, and manpower lines, from the latest earlier entry">Copy resources from last entry</button>' : '') + '<span class="sp"></span>' +
      (ed && ST.exists && ['admin', 'mis', 'pm'].includes(M.S.me.role) ? '<button class="btn dan" id="eDel" type="button">Delete entry</button>' : '') +
      (ed ? '<button class="btn" id="eReset" type="button">Discard changes</button><button class="btn pri" id="eSave" type="button">' + (ST.exists ? 'Update entry' : 'Save entry') + '</button>' : '') + '</div></div>';
    drawBody();
    const guard = async fn => { if (ST.dirty && !await M.confirmBox('Discard unsaved changes?', 'You have unsaved changes on this entry.', 'Discard', true)) return; fn(); M.render(); };
    $('#eWoBtn', main).onclick = () => woPick($('#eWoBtn', main), wos, id => { const sel = $('#eWo', main); sel.value = id; sel.dispatchEvent(new Event('change')); });
    $('#eWo', main).onchange = e => { const v = e.target.value; e.target.value = ST.woId; guard(() => loadDay(v, ST.date)); };
    $('#eDate', main).onchange = e => { let v = e.target.value; if (!v) return; if (v > today) { M.toast('Future dates cannot be entered', 'bad'); e.target.value = ST.date; return; } e.target.value = ST.date; guard(() => loadDay(ST.woId, v)); };
    $('#ePrev', main).onclick = () => guard(() => loadDay(ST.woId, M.addDays(ST.date, -1)));
    $('#eNext', main).onclick = () => guard(() => loadDay(ST.woId, M.addDays(ST.date, 1)));
    $('#eToday', main).onclick = () => guard(() => loadDay(ST.woId, today));
    $('#eNowork', main).onchange = e => { d.nowork = e.target.checked; ST.dirty = true; M.render(); };
    const nr = $('#eNoR', main); if (nr) nr.oninput = e => { d.noworkReason = e.target.value; ST.dirty = true; };
    $$('[data-tab]', main).forEach(b => b.onclick = () => { ST.tab = b.dataset.tab; $$('[data-tab]', main).forEach(x => x.classList.toggle('on', x === b)); drawBody(); });
    const cp = $('#eCopy', main); if (cp) cp.onclick = copyPrev;
    const rs = $('#eReset', main); if (rs) rs.onclick = () => guard(() => loadDay(ST.woId, ST.date));
    const sv = $('#eSave', main); if (sv) sv.onclick = save;
    const dl = $('#eDel', main); if (dl) dl.onclick = async () => { if (!await M.confirmBox('Delete this daily entry?', 'Delete the entry for <b>' + E(w.woNo) + '</b> on <b>' + M.fd(ST.date) + '</b>? The previous values stay in the audit trail.', 'Delete', true)) return; try { for (const v of ST.items) { if (C.dayOf(v.id, ST.date)) await M.DB.saveDay(v.id, ST.date, null); } loadDay(ST.woId, ST.date); M.toast('Entry deleted', 'ok'); M.render(); } catch (e) { M.toast('Could not delete: ' + (e.message || e.code), 'bad'); } };
  }

  function shiftSummary() {
    const parts = [];
    ST.items.forEach(v => {
      const dd = C.dayOf(v.id, ST.date), pr = ((dd && dd.prod) || []).filter(p => p.qty !== '' && p.qty != null);
      if (!pr.length) return;
      const tq = pr.reduce((a, p) => a + M.num(p.qty), 0), tc = pr.reduce((a, p) => a + M.num(p.cert), 0);
      parts.push((ST.items.length > 1 ? '<b>Sl. ' + v.itemNo + '</b>: ' : '') + pr.map(p => E(p.shift || 'General') + ' ' + M.fq(M.num(p.qty))).join(' · ') + ' — <b>total ' + M.fq(tq) + ' ' + E(v.uom || '') + '</b> (certified ' + M.fq(tc) + ', pending ' + M.fq(tq - tc) + ')');
    });
    return parts.length ? '<div style="margin-top:6px"><b>Saved production:</b> ' + parts.join('<br>') + '. To add another shift or Sl. No., select “+ Add shift”.</div>' : '';
  }
  function drawBody() {
    const body = $('#eBody'), d = ST.day, ed = editable(), w = M.S.wo[ST.woId] || {};
    const sec = SECTIONS.find(s => s.key === ST.tab);
    const dis = ed ? '' : ' disabled';
    if (sec.key === 'notes') {
      const cfs = M.S.settings.customFields || [];
      body.innerHTML = '<div class="form"><label class="fld full">Additional manual description<small>Any extra daily activity, expense, operational information or management instruction</small><textarea id="eNotes" rows="4"' + dis + '>' + E(d.notes || '') + '</textarea></label>' +
        cfs.map(f => '<label class="fld">' + E(f.label) + ' <small>' + (f.area === 'production' ? 'production register' : 'site register') + '</small><input data-cf="' + E(f.key) + '" type="' + (f.type === 'number' ? 'number' : f.type === 'date' ? 'date' : 'text') + '" step="any" value="' + E((d.custom || {})[f.key] == null ? '' : d.custom[f.key]) + '"' + dis + '></label>').join('') + '</div>' +
        (cfs.length ? '' : '<p class="muted">The Administrator can add custom fields in Users & Settings; they appear here and in the reports.</p>');
      const n = $('#eNotes', body); n.oninput = () => { d.notes = n.value; ST.dirty = true; };
      $$('[data-cf]', body).forEach(i => i.oninput = () => { d.custom = d.custom || {}; d.custom[i.dataset.cf] = i.type === 'number' ? (i.value === '' ? '' : M.num(i.value)) : i.value; ST.dirty = true; });
      return;
    }
    const lines = d[sec.key] = d[sec.key] || [];
    const multi = true;
    const eqNames = [...new Set((C.idx[ST.woId] || []).flatMap(r => C.eqLines(r.day).map(e => e.name)).filter(Boolean))];
    // equipment numbers already used (this work order first, then all others), with their latest equipment name
    const eqKnown = new Map();
    const addKnown = rows => rows.forEach(r => C.eqLines(r.day).forEach(e => { const n = String(e.number || '').trim(); if (n) eqKnown.set(n, e.name || eqKnown.get(n) || ''); }));
    Object.keys(C.idx).filter(id => id !== ST.woId).forEach(id => addKnown(C.idx[id])); addKnown(C.idx[ST.woId] || []);
    const eqNos = [...eqKnown.keys()].sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
    const nameSet = new Set();
    Object.values(C.idx).forEach(rows => rows.forEach(r => C.eqLines(r.day).forEach(e => { const n = String(e.name || '').trim(); if (n) nameSet.add(n); })));
    const eqNamesAll = [...nameSet].sort((a, b) => a.localeCompare(b));
    // employees already entered on any work order: pick by name or safety pass number
    const byName = new Map(), byPass = new Map();
    Object.values(C.idx).forEach(rows => rows.forEach(r => (r.day.manpower || []).filter(C.isEmpLine).forEach(m => {
      const rec = { emp: (m.emp || '').trim(), pass: (m.pass || '').trim(), cat: m.cat || '', desig: m.desig || '' };
      if (rec.emp) byName.set(rec.emp, rec); if (rec.pass) byPass.set(rec.pass, rec);
    })));
    const known = { emp: [...byName.keys()].sort((a, b) => a.localeCompare(b)), pass: [...byPass.keys()].sort((a, b) => a.localeCompare(b, undefined, { numeric: true })) };
    const knownLabel = (k, v) => v; // each list shows only its own value (names in the name list, pass numbers in the pass list)
    const input = (f, l, i) => {
      const [k, , t, x] = f, v = l[k] == null ? '' : l[k];
      if (t === 'calc') return '<td class="calc" data-c="' + k + '">' + (calc(sec.key, l)[k] || '') + '</td>';
      if (t === 'shift') { const opts = SHIFTS.includes(v) || !v ? SHIFTS : SHIFTS.concat([v]); return '<td><select class="cell" data-i="' + i + '" data-k="' + k + '"' + dis + ' aria-label="Shift">' + opts.map(s => '<option' + (s === (v || 'General') ? ' selected' : '') + '>' + E(s) + '</option>').join('') + '</select></td>'; }
      if (l._lock && sec.key === 'manpower' && ['emp', 'pass', 'cat', 'desig'].includes(k)) return '<td class="mp-lock" title="Carried forward — cannot be changed. Remove the line and add a new one if this employee has changed."><span>' + E(v || '—') + '</span><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-label="locked"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg></td>';
      if (t === 'known') {
        const list = known[k], manual = l['_m_' + k] || (v !== '' && !list.includes(v));
        return '<td><div style="display:flex;flex-direction:column;gap:4px;min-width:190px"><select class="cell" data-kn="' + i + '|' + k + '"' + dis + ' aria-label="' + E(f[1]) + '"><option value="">Select</option>' + list.map(o => '<option value="' + E(o) + '"' + (!manual && o === v ? ' selected' : '') + '>' + E(knownLabel(k, o)) + '</option>').join('') + '<option value="__manual"' + (manual ? ' selected' : '') + '>' + (list.length ? 'Other — enter manually' : 'Enter manually') + '</option></select>' +
          '<input class="cell" type="text" data-i="' + i + '" data-k="' + k + '" value="' + E(v) + '" placeholder="Type ' + E(f[1].toLowerCase()) + '" aria-label="' + E(f[1]) + ' (manual)"' + dis + (manual ? '' : ' hidden') + '></div></td>';
      }
      if (t === 'woitem') return '<td><select class="cell" style="min-width:230px" data-i="' + i + '" data-k="' + k + '"' + dis + ' aria-label="Work order Sl. No.">' + ST.items.map(v => '<option value="' + E(v.id) + '"' + ((v || 0) && (v.id === (l.item || ST.woId)) ? ' selected' : '') + '>' + E(M.entryItemLabel(v)) + '</option>').join('') + '</select></td>';
      if (t === 'opts') return '<td><select class="cell" style="min-width:' + (k === 'ot' ? 80 : k === 'att' ? 115 : 140) + 'px" data-i="' + i + '" data-k="' + k + '"' + dis + ' aria-label="' + E(f[1]) + '">' + ((k === 'ot' || k === 'att') && v !== '' ? '' : '<option value="">Select</option>') + x.map(o => '<option' + (o === v ? ' selected' : '') + '>' + E(o) + '</option>').join('') + '</select></td>';
      if (t === 'pickman' || t === 'otcat') {
        const off = t === 'otcat' && l.ot !== 'Yes';
        if (off) return '<td class="muted" style="padding:10px 8px;font-size:13px">Not applicable</td>';
        const manual = l['_m_' + k] || (v !== '' && !x.includes(v));
        return '<td><div style="display:flex;flex-direction:column;gap:4px;min-width:150px"><select class="cell" data-pk="' + i + '|' + k + '"' + dis + ' aria-label="' + E(f[1]) + '"><option value="">Select</option>' + x.map(o => '<option' + (!manual && o === v ? ' selected' : '') + '>' + E(o) + '</option>').join('') + '<option value="__manual"' + (manual ? ' selected' : '') + '>Other — enter manually</option></select>' +
          '<input class="cell" type="text" data-i="' + i + '" data-k="' + k + '" value="' + E(v) + '" placeholder="Type ' + E(f[1].toLowerCase()) + '" aria-label="' + E(f[1]) + ' (manual)"' + dis + (manual ? '' : ' hidden') + '></div></td>';
      }
      if (t === 'eqname') {
        const manual = l._manName || (v !== '' && !nameSet.has(v));
        return '<td><div style="display:flex;flex-direction:column;gap:4px;min-width:170px"><select class="cell" data-eqname="' + i + '"' + dis + ' aria-label="Equipment name"><option value="">Select</option>' + eqNamesAll.map(n => '<option value="' + E(n) + '"' + (!manual && n === v ? ' selected' : '') + '>' + E(n) + '</option>').join('') + '<option value="__manual"' + (manual ? ' selected' : '') + '>Other — enter manually</option></select>' +
          '<input class="cell" type="text" data-i="' + i + '" data-k="' + k + '" value="' + E(v) + '" placeholder="Type equipment name" aria-label="Equipment name (manual)"' + dis + (manual ? '' : ' hidden') + '></div></td>';
      }
      if (t === 'eqno') {
        const manual = l._manual || (v !== '' && !eqKnown.has(v));
        return '<td><div style="display:flex;flex-direction:column;gap:4px;min-width:170px"><select class="cell" data-eqno="' + i + '"' + dis + ' aria-label="Equipment number"><option value="">Select</option>' + eqNos.map(n => '<option value="' + E(n) + '"' + (!manual && n === v ? ' selected' : '') + '>' + E(n) + (eqKnown.get(n) ? ' — ' + E(eqKnown.get(n)) : '') + '</option>').join('') + '<option value="__manual"' + (manual ? ' selected' : '') + '>Other — enter manually</option></select>' +
          '<input class="cell" type="text" data-i="' + i + '" data-k="' + k + '" value="' + E(v) + '" placeholder="Type equipment number" aria-label="Equipment number (manual)"' + dis + (manual ? '' : ' hidden') + '></div></td>';
      }
      if (t === 'eqst') return '<td><select class="cell" data-i="' + i + '" data-k="' + k + '"' + dis + ' aria-label="Status"><option value="">Select</option>' + C.EQUIP_STATUS.map(x => '<option' + (x === v ? ' selected' : '') + '>' + x + '</option>').join('') + '</select></td>';
      if (t === 'cat') return '<td><input class="cell" list="eqCat" data-i="' + i + '" data-k="' + k + '" value="' + E(v) + '"' + dis + '></td>';
      return '<td><input class="cell ' + (x || '') + '" ' + (t === 'num' ? 'type="number" step="any" min="0" inputmode="decimal"' : 'type="text"') + (k === 'name' && sec.key === 'diesel' ? ' list="eqNames"' : '') + ' data-i="' + i + '" data-k="' + k + '" value="' + E(v) + '"' + dis + ' aria-label="' + E(f[1]) + '"></td>';
    };
    body.innerHTML = '<datalist id="eqCat">' + EQCAT.map(c => '<option value="' + c + '">').join('') + '</datalist><datalist id="eqNames">' + eqNames.map(c => '<option value="' + E(c) + '">').join('') + '</datalist>' +
      (sec.key === 'prod' ? '<p class="muted" style="margin:0 0 8px">Daily pending certification = daily production − daily certified. Certified quantity cannot exceed production unless an authorised adjustment is recorded.' + ' For each line choose the work order Sl. No. (item) and the shift (A Shift, B Shift, C Shift or General). Use “+ Add shift” for another shift or another Sl. No. — totals per Sl. No. are shown below the lines.' + '</p>' : '') +
      (sec.key === 'manpower' ? '<p class="muted" style="margin:0 0 8px">One line per employee. Choose an employee by name or safety pass number — the other details fill in; for someone new choose “Other — enter manually”. Attendance: Present counts 1, Half day 0.5, Absent 0 in total manpower. When OT applicable is Yes, choose the OT hours category (P+1 = 1 OT hour … P+8 = 8 OT hours).' + (d.mpLegacy && d.mpLegacy.length ? ' This day also has ' + d.mpLegacy.length + ' older head-count line(s), still counted in totals.' : '') + '</p>' : '') +
      (sec.key === 'diesel' ? '<p class="muted" style="margin:0 0 8px">One line per equipment or vehicle. The equipment list carries forward from the last entry; diesel issued (litres) must be entered every day. The equipment list carries forward to the next day automatically; diesel issued (litres) must be entered every day (0 if none). Its status (Running, Idle, Breakdown or Scrap) gives the equipment deployment figures on the dashboard and in reports.</p>' : '') +
      '<div class="tw lines" style="max-height:none"><table><thead><tr>' + sec.fields.map(f => '<th class="wrap' + (DCOL[sec.key] && DCOL[sec.key][f[0]] && lines.length ? ' nw" data-dcol="' + f[0] : '') + '">' + (DCOL[sec.key] && DCOL[sec.key][f[0]] && lines.length ? (f[1].lastIndexOf(' ') > 0 ? E(f[1].slice(0, f[1].lastIndexOf(' ') + 1)) : '') + '<span style="white-space:nowrap">' + E(f[1].slice(f[1].lastIndexOf(' ') + 1)) : E(f[1])) + (DCOL[sec.key] && DCOL[sec.key][f[0]] && lines.length ? '<button type="button" class="thf" style="margin-left:6px" title="Filter / search ' + E(f[1].toLowerCase()) + '" aria-label="Filter ' + E(f[1]) + '"><svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 5h18l-7 8v6l-4 2v-8z"/></svg></button></span>' : '') + '</th>').join('') + (ed && multi ? '<th></th>' : '') + '</tr></thead><tbody>' +
      (lines.length ? lines.map((l, i) => '<tr data-li="' + i + '">' + sec.fields.map(f => input(f, l, i)).join('') + (ed && multi ? '<td><button class="xbtn" data-del="' + i + '" type="button" aria-label="Remove line">×</button></td>' : '') + '</tr>' +
        (sec.key === 'prod' && M.num(l.cert) > M.num(l.qty) ? '<tr><td colspan="' + (sec.fields.length + 1) + '"><div class="note ' + (l.adjAuth ? 'Y' : 'R') + '" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">Certified quantity is higher than production.' + (M.can('certAdj', w) ? '<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" data-adj="' + i + '"' + (l.adjAuth ? ' checked' : '') + ' style="width:18px;height:18px"> Authorised adjustment</label><input class="cell w" style="flex:1;min-width:200px" placeholder="Reason / client certification reference" data-adjr="' + i + '" value="' + E(l.adjReason || '') + '">' : ' Only an Administrator, Project Manager or MIS Executive can record an authorised adjustment.') + '</div></td></tr>' : '')).join('') : '<tr><td colspan="' + (sec.fields.length + 1) + '" class="muted" style="padding:14px">No lines yet.</td></tr>') +
      (sec.key === 'prod' ? '<tr class="tot" id="eTot"></tr>' : '') + 
      '</tbody></table></div>' + (DCOL[sec.key] && lines.length ? '<div id="dcInfo" class="muted" hidden style="font-size:13px;margin-top:6px"></div>' : '') + (ed && multi ? '<button class="btn sm" id="eAdd" type="button" style="margin-top:8px">' + (sec.key === 'prod' ? '+ Add shift' : '+ Add line') + '</button>' : '');
    const updTot = () => {
      const tr = $('#eTot', body); if (!tr) return;
      const G = ST.items.map(v => { const L = lines.filter(l => (l.item || ST.woId) === v.id); return { v, n: L.length, q: L.reduce((a, l) => a + M.num(l.qty), 0), c: L.reduce((a, l) => a + M.num(l.cert), 0) }; }).filter(g => g.n);
      const one = G.length <= 1, lab = g => one ? '' : 'Sl. ' + g.v.itemNo + ': ';
      tr.innerHTML = '<td class="nw" colspan="2">Day total (' + lines.length + ' line' + (lines.length === 1 ? '' : 's') + ')</td><td class="n">' + G.map(g => lab(g) + M.fq(g.q) + ' ' + E(g.v.uom || '')).join('<br>') + '</td><td class="n">' + G.map(g => lab(g) + M.fq(g.c)).join('<br>') + '</td><td class="calc">' + G.map(g => lab(g) + M.fq(g.q - g.c)).join('<br>') + '</td><td colspan="' + (sec.fields.length - 4) + '"></td>';
      const add = $('#eAdd', body); if (add) { add.disabled = ST.items.every(v => SHIFTS.every(x => lines.some(l => (l.item || ST.woId) === v.id && l.shift === x))); add.title = add.disabled ? 'Every shift is already entered for every Sl. No. today' : ''; }
    };
    if (sec.key === 'prod') setTimeout(updTot);
    $$('[data-k]', body).forEach(inp => inp.addEventListener('input', () => {
      const l = lines[+inp.dataset.i], k = inp.dataset.k;
      l[k] = inp.type === 'number' ? (inp.value === '' ? '' : M.num(inp.value)) : inp.value;
      ST.dirty = true;
      if (sec.key === 'prod') updTot();
      const tr = inp.closest('tr'), c = calc(sec.key, l);
      $$('[data-c]', tr).forEach(td => td.innerHTML = c[td.dataset.c] || '');
      if (sec.key === 'prod' && (k === 'qty' || k === 'cert')) { const over = M.num(l.cert) > M.num(l.qty), shown = !!tr.nextElementSibling && tr.nextElementSibling.querySelector('[data-adjr]') || (tr.nextElementSibling && tr.nextElementSibling.querySelector('.note')); if (over !== !!shown) { const pos = inp.dataset.k; drawBody(); const again = $('[data-i="' + inp.dataset.i + '"][data-k="' + pos + '"]', body); if (again) { again.focus(); try { again.setSelectionRange(99, 99); } catch (e) { } } } }
      if (sec.key === 'prod' && k === 'shift') { /* uniqueness checked on save */ }
    }));
    $$('[data-k]', body).forEach(inp => { if (inp.tagName === 'SELECT') inp.addEventListener('change', () => { const l = lines[+inp.dataset.i]; l[inp.dataset.k] = inp.value; ST.dirty = true; if (sec.key === 'prod') updTot(); if (inp.dataset.k === 'att' && inp.value === 'Absent' && l.ot !== 'No') { l.ot = 'No'; l.otCat = ''; l._m_otCat = false; drawBody(); } if (inp.dataset.k === 'ot') { if (inp.value !== 'Yes') { l.otCat = ''; l._m_otCat = false; } drawBody(); } }); });
    $$('[data-kn]', body).forEach(sel => sel.addEventListener('change', () => {
      const [i, k] = sel.dataset.kn.split('|'), l = lines[+i], inp = sel.parentNode.querySelector('input');
      ST.dirty = true;
      if (sel.value === '__manual') { l['_m_' + k] = true; l[k] = ''; inp.value = ''; inp.hidden = false; inp.focus(); return; }
      l['_m_' + k] = false; l[k] = sel.value;
      const rec = sel.value ? (k === 'emp' ? byName.get(sel.value) : byPass.get(sel.value)) : null;
      if (rec) ['emp', 'pass', 'cat', 'desig'].forEach(x => { if (x !== k && !(l[x] || '').trim() && rec[x]) { l[x] = rec[x]; l['_m_' + x] = false; } });
      drawBody();
    }));
    $$('[data-pk]', body).forEach(sel => sel.addEventListener('change', () => {
      const [i, k] = sel.dataset.pk.split('|'), l = lines[+i], inp = sel.parentNode.querySelector('input');
      if (sel.value === '__manual') { l['_m_' + k] = true; l[k] = ''; inp.value = ''; inp.hidden = false; inp.focus(); }
      else { l['_m_' + k] = false; l[k] = sel.value; inp.value = sel.value; inp.hidden = true; }
      ST.dirty = true;
    }));
    $$('[data-eqname]', body).forEach(sel => sel.addEventListener('change', () => {
      const l = lines[+sel.dataset.eqname], inp = sel.parentNode.querySelector('input');
      if (sel.value === '__manual') { l._manName = true; l.name = ''; inp.value = ''; inp.hidden = false; inp.focus(); }
      else { l._manName = false; l.name = sel.value; inp.value = sel.value; inp.hidden = true; }
      ST.dirty = true;
    }));
    $$('[data-eqno]', body).forEach(sel => sel.addEventListener('change', () => {
      const i = +sel.dataset.eqno, l = lines[i], inp = sel.parentNode.querySelector('input');
      if (sel.value === '__manual') { l._manual = true; l.number = ''; inp.value = ''; inp.hidden = false; inp.focus(); }
      else {
        l._manual = false; l.number = sel.value; inp.value = sel.value; inp.hidden = true;
        const nm = eqKnown.get(sel.value);
        if (nm && !(l.name || '').trim()) {
          l.name = nm; const tr = sel.closest('tr'), ni = tr.querySelector('input[data-k=name]'), ns = tr.querySelector('[data-eqname]');
          if (ni) ni.value = nm;
          if (ns) { if (nameSet.has(nm)) { ns.value = nm; if (ni) ni.hidden = true; l._manName = false; } else { ns.value = '__manual'; if (ni) ni.hidden = false; l._manName = true; } }
        }
      }
      ST.dirty = true;
    }));
    $$('[data-adj]', body).forEach(c => c.onchange = () => { lines[+c.dataset.adj].adjAuth = c.checked; ST.dirty = true; drawBody(); });
    $$('[data-adjr]', body).forEach(c => c.oninput = () => { lines[+c.dataset.adjr].adjReason = c.value; ST.dirty = true; });
    if (DCOL[sec.key] && lines.length) dcolWire(body, lines, sec.key);
    $$('[data-del]', body).forEach(b => b.onclick = () => { lines.splice(+b.dataset.del, 1); ST.dirty = true; drawBody(); updCounts(); });
    const add = $('#eAdd', body); if (add) add.onclick = () => { const nl = newLine(sec.key); if (sec.key === 'prod') { const lastItem = lines.length ? (lines[lines.length - 1].item || ST.woId) : ST.woId; const order = [lastItem].concat(ST.items.map(v => v.id).filter(x => x !== lastItem)); for (const it of order) { const used = lines.filter(l => (l.item || ST.woId) === it).map(l => l.shift), free = SHIFTS.find(x => !used.includes(x)); if (free) { nl.item = it; nl.shift = free; break; } } } if (sec.key === 'diesel' && lines.length) nl.rate = lines[lines.length - 1].rate; lines.push(nl); ST.dirty = true; drawBody(); updCounts(); const f = $$('tbody tr:last-child input', body)[0]; if (f) f.focus(); };
  }
  function updCounts() { $$('[data-tab]').forEach(b => { const k = b.dataset.tab, d = ST.day; const n = k === 'notes' ? ((d.notes ? 1 : 0) + Object.values(d.custom || {}).filter(v => v !== '' && v != null).length) : (d[k] || []).length; const c = b.querySelector('.cnt'); if (c) c.textContent = n; }); }

  function copyPrev() {
    const prev = (C.idx[ST.woId] || []).filter(r => r.date < ST.date && (C.eqLines(r.day).length || (r.day.manpower || []).some(C.isEmpLine))).pop();
    if (!prev) { M.toast('No earlier entry with equipment or manpower to copy', 'info'); return; }
    const d = ST.day;
    if (!(d.diesel || []).some(l => l.name || l.litres)) d.diesel = C.eqLines(prev.day).map(e => ({ name: e.name, number: e.number, status: e.status, litres: '', remarks: '' }));
    if (!(d.manpower || []).some(m => m.emp)) d.manpower = (prev.day.manpower || []).filter(C.isEmpLine).map(m => ({ emp: m.emp || '', pass: m.pass || '', cat: m.cat || '', desig: m.desig || '', att: '', ot: '', otCat: '', remarks: '', _lock: true }));
    ST.dirty = true; M.toast('Copied equipment and manpower lines from ' + M.fd(prev.date) + ' — check and adjust before saving', 'ok');
    updCounts(); drawBody();
  }

  const isBlank = (sec, l) => Object.keys(l).every(k => k === 'shift' || k === 'item' || k[0] === '_' || (k === 'ot' && l[k] !== 'Yes') || k === 'att' || k === 'adjAuth' || k === 'adjReason' || l[k] === '' || l[k] == null || (sec === 'trucks' && k === 'count' && false));
  async function save() {
    const w = M.S.wo[ST.woId], d = M.clone(ST.day), errs = [], warns = [];
    if (!w) return;
    if (ST.date > M.today()) errs.push('Future dates cannot be entered.');
    ['diesel', 'manpower'].forEach(k => (d[k] || []).forEach(l => Object.keys(l).forEach(x => { if (x[0] === '_') delete l[x]; })));
    ['diesel', 'manpower'].forEach(k => d[k] = (d[k] || []).filter(l => !isBlank(k, l)));
    d.prod = (d.prod || []).filter(l => !isBlank('prod', l));
    const shifts = d.prod.map(p => (p.item || ST.woId) + '|' + p.shift);
    if (new Set(shifts).size !== shifts.length) errs.push('Each shift can only be entered once per day for the same Sl. No.');
    d.prod.forEach(p => {
      const q = M.num(p.qty), c = M.num(p.cert);
      if (q < 0 || c < 0) errs.push('Quantities cannot be negative.');
      if (p.cert !== '' && p.qty === '') errs.push('Enter the daily production quantity before the certified quantity.');
      if (c > q) {
        if (!p.adjAuth) errs.push((p.shift || 'Production') + ': certified quantity (' + M.fq(c) + ') exceeds production (' + M.fq(q) + '). Correct it or record an authorised adjustment.');
        else if (!M.can('certAdj', w)) errs.push('Your role cannot authorise a certification adjustment.');
        else if (!(p.adjReason || '').trim()) errs.push('Give a reason for the authorised adjustment.');
      } else { p.adjAuth = false; p.adjReason = ''; }
    });
    d.diesel.forEach((l, i) => { delete l.equipment; delete l.rate; delete l.issuedBy; if (l.litres === '' || l.litres == null) errs.push((l.name || 'Diesel line ' + (i + 1)) + (l.number ? ' ' + l.number : '') + ': enter diesel issued (litres) — enter 0 if none was issued.'); if (!(l.name || '').trim()) errs.push('Diesel line ' + (i + 1) + ': enter the equipment name.'); if (!l.status) errs.push((l.name || 'Diesel line ' + (i + 1)) + ': select the status (Running, Idle, Breakdown or Scrap).'); if (l.status === 'Breakdown' && !(l.remarks || '').trim()) warns.push((l.name || 'Equipment') + ' is under breakdown — add the reason in Remarks.'); });
    d.equip = []; // equipment now lives in the diesel register (an empty list replaces any older separate equipment lines)
    d.manpower.forEach((m, i) => {
      const n = (m.emp || '').trim() || 'Manpower line ' + (i + 1);
      if (!(m.emp || '').trim()) errs.push('Manpower line ' + (i + 1) + ': enter the employee name.');
      if (!m.cat) errs.push(n + ': select the category of manpower.');
      if (!(m.desig || '').trim()) errs.push(n + ': select or enter the designation.');
      if (m.att === 'Absent' && !m.ot) m.ot = 'No';
      if (!['Yes', 'No'].includes(m.ot)) errs.push(n + ': select OT applicable (Yes or No).');
      if (m.ot === 'Yes' && !(m.otCat || '').trim()) errs.push(n + ': OT applicable is Yes — select or enter the OT hours category.');
      if (!C.ATT.includes(m.att)) errs.push(n + ': select attendance (Present, Absent or Half day).');
      if (m.att === 'Absent' && m.ot === 'Yes') errs.push(n + ': is marked Absent, so OT cannot apply.');
      if (m.ot !== 'Yes') { m.ot = 'No'; m.otCat = ''; }
    });
    d.mpNone = !d.manpower.length && !(d.mpLegacy || []).length;
    const passes = d.manpower.map(m => (m.pass || '').trim().toLowerCase()).filter(Boolean);
    if (new Set(passes).size !== passes.length) errs.push('The same safety pass number is entered twice for this day.');
    if (!d.nowork && !d.prod.some(p => p.qty !== '' && p.qty != null)) warns.push('No production quantity entered — the day will show as Pending.');
    if ((w.start && ST.date < w.start) || (w.end && ST.date > w.end)) warns.push('The date is outside the work order duration.');
    const box = $('#eErr');
    if (errs.length) { box.hidden = false; box.className = 'note R'; box.innerHTML = [...new Set(errs)].map(E).join('<br>'); return; }
    if (warns.length && !await M.confirmBox('Save with warnings?', [...new Set(warns)].map(E).join('<br>'), 'Save anyway')) return;
    box.hidden = true;
    // a concurrent save by someone else since this form was loaded
    const ex = C.dayOf(ST.woId, ST.date);
    if (ex && ex.at !== ST.loadedAt && !await M.confirmBox('Entry changed by someone else', E(M.nameOf(ex.by)) + ' saved this entry at ' + M.fdt(ex.at) + ' after you opened it. Overwrite with your version?', 'Overwrite', true)) return;
    const btn = $('#eSave'); btn.disabled = true; btn.textContent = 'Saving…';
    try {
      const byItem = {}; d.prod.forEach(p => { const it = p.item || ST.woId; const c = Object.assign({}, p); delete c.item; (byItem[it] = byItem[it] || []).push(c); });
      d.prod = byItem[ST.woId] || [];
      await M.DB.saveDay(ST.woId, ST.date, d);
      for (const v of ST.items) {
        if (v.id === ST.woId) continue;
        const L = byItem[v.id] || [], ex2 = C.dayOf(v.id, ST.date);
        if (!L.length && !ex2 && !d.nowork) continue;
        await M.DB.saveDay(v.id, ST.date, Object.assign(ex2 ? M.clone(ex2) : {}, { prod: L, nowork: !!d.nowork, noworkReason: d.noworkReason || '' }));
      }
      M.toast('Daily entry saved for ' + w.woNo + ' · ' + M.fd(ST.date), 'ok');
      await new Promise(r => setTimeout(r, 120));
      M.C.reindex(); loadDay(ST.woId, ST.date); M.render();
    } catch (e) {
      btn.disabled = false; btn.textContent = 'Save entry';
      box.hidden = false; box.textContent = 'Could not save: ' + (e && (e.message || e.code)) + (e && e.code === 'invalid_argument' ? ' — your sharing level may be view-only.' : e && e.code === 'quota_exceeded' ? ' — the database is full; ask the Administrator to archive old data.' : '');
    }
  }
})(window.M);
