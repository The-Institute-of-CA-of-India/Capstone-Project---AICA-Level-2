/* WO MIS — shell: navigation, filters, routing, modal/toast, boot */
'use strict';
(function (M) {
  const E = M.esc, $ = s => document.querySelector(s);
  const I = {
    dash: 'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z',
    bell: 'M6 16V11a6 6 0 1112 0v5l2 2H4zM10 20a2 2 0 004 0',
    wo: 'M7 3h10l3 3v15H4V3zM8 9h8M8 13h8M8 17h5',
    cal: 'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5',
    edit: 'M4 20h4L19 9l-4-4L4 16zM14 6l4 4',
    list: 'M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01',
    truck: 'M3 6h11v10H3zM14 10h4l3 3v3h-7M7 19a2 2 0 100-4 2 2 0 000 4zM17 19a2 2 0 100-4 2 2 0 000 4z',
    pend: 'M12 7v5l3 3M12 21a9 9 0 110-18 9 9 0 010 18z',
    mis: 'M4 4h16v16H4zM4 9h16M9 9v11',
    chart: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
    rep: 'M12 3v12M7 10l5 5 5-5M4 19h16',
    pen: 'M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z',
    audit: 'M9 4h6M9 4a2 2 0 00-2 2v0H5v15h14V6h-2a2 2 0 00-2-2M8 12h8M8 16h5',
    gear: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l2-1-1-3-2 .2-1.3-1.5.3-2-3-1-1 2h-2l-1-2-3 1 .3 2L5 8.2 3 8l-1 3 2 1v0l-2 1 1 3 2-.2 1.3 1.5-.3 2 3 1 1-2h2l1 2 3-1-.3-2 1.3-1.5 2 .2 1-3z',
    help: 'M12 21a9 9 0 110-18 9 9 0 010 18zM9.5 9a2.5 2.5 0 115 .5c0 1.5-2.5 2-2.5 3.5M12 17h.01'
  };
  M.icon = (k, s) => '<svg viewBox="0 0 24 24" width="' + (s || 19) + '" height="' + (s || 19) + '" aria-hidden="true"><path d="' + I[k] + '" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const NAV = [
    ['Overview', [['dashboard', 'Dashboard', 'dash'], ['alerts', 'Alerts & Exceptions', 'bell'], ['analytics', 'Visual Analytics', 'chart']]],
    ['Work orders', [['workorders', 'Work Order Master', 'wo'], ['monthly', 'Monthly Monitoring', 'cal'], ['penalty', 'Penalty & Contract', 'pen']]],
    ['Daily data', [['entry', 'Daily Entry', 'edit'], ['register', 'Daily Production Register', 'list'], ['site', 'Site Operational Register', 'truck'], ['pending', 'Pending Data Report', 'pend']]],
    ['Reports', [['mis', 'Consolidated MIS', 'mis'], ['reports', 'Reports & Export', 'rep']]],
    ['Administration', [['audit', 'Audit Trail', 'audit'], ['setup', 'Users & Settings', 'gear'], ['help', 'Help & User Manual', 'help']]]
  ];
  const HIDE = { site: ['monthly', 'penalty', 'mis', 'reports', 'audit', 'setup', 'analytics'], mgmt: ['entry', 'setup'], mis: ['setup'], pm: ['setup'] };
  M.pages = M.pages || {};
  // ---------- linked search boxes: Work order, Site location, Site in-charge, WO status ----------
  // Type straight into a box (or click it) to search; picking a value fills the other three from the Work Order Master
  // wherever only one value fits. Values filled automatically are re-worked out on every pick; values you chose stay.
  const LINKED = [
    { id: 'fWo', key: 'wo', label: 'Work order', ph: 'Search work order…', all: 'All work orders', wide: true, of: w => w.id, show: v => { const w = M.S.wo[v]; return w ? w.woNo + ' — ' + w.name : v; }, sub: w => [w.location, w.inchargeName, w.status].filter(Boolean).join(' · '), hay: w => [w.woNo, w.name, w.client, w.location, w.inchargeName].join(' ') },
    { id: 'fLoc', key: 'loc', label: 'Site location', ph: 'Search site location…', all: 'All sites', of: w => w.location || '' },
    { id: 'fInch', key: 'inch', label: 'Site in-charge', ph: 'Search site in-charge…', all: 'All in-charges', of: w => w.inchargeName || '' },
    { id: 'fStatus', key: 'status', label: 'WO status', ph: 'Search WO status…', all: 'All statuses', of: w => w.status || '' }
  ];
  const matchWO = (w, f, skip) => LINKED.every(F => F.key === skip || !f[F.key] || F.of(w) === f[F.key]);
  M.linkFilters = function (key, val, parents) {
    const f = M.S.filter; f._man = f._man || {};
    f[key] = val; if (val) f._man[key] = true; else delete f._man[key];
    // a value you chose earlier that no longer fits with the new pick is dropped
    Object.keys(f._man).forEach(k => { if (k !== key && !parents.some(w => LINKED.every(F => !(F.key === key || F.key === k) || !f[F.key] || F.of(w) === f[F.key]))) { delete f._man[k]; f[k] = ''; } });
    // the others are filled automatically when only one value fits
    LINKED.forEach(F => { if (!f._man[F.key]) f[F.key] = ''; });
    const fit = parents.filter(w => LINKED.every(F => !f._man[F.key] || F.of(w) === f[F.key]));
    LINKED.forEach(F => { if (f._man[F.key]) return; const vals = [...new Set(fit.map(F.of))]; if (fit.length && vals.length === 1 && vals[0]) f[F.key] = vals[0]; });
  };
  const comboHtml = (F, f) => '<label class="f' + (F.wide ? ' wide' : '') + '">' + E(F.label) + '<span class="fcombo' + (f[F.key] ? ' has' : '') + '"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>' +
    '<input id="' + F.id + '" type="text" autocomplete="off" role="combobox" aria-expanded="false" placeholder="' + E(F.ph) + '" value="' + E(f[F.key] ? (F.show ? F.show(f[F.key]) : f[F.key]) : '') + '" title="' + E(f[F.key] ? (F.show ? F.show(f[F.key]) : f[F.key]) : F.all) + '">' +
    (f[F.key] ? '<button type="button" class="fcombo-x" data-x="' + F.id + '" title="Show ' + E(F.all.toLowerCase()) + '" aria-label="Clear ' + E(F.label) + '">×</button>' : '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>') + '</span></label>';
  function comboWire(F, parentsNow) {
    const inp = document.getElementById(F.id); if (!inp) return;
    const f = M.S.filter, shown = inp.value;
    const pick = v => { M.linkFilters(F.key, v, parentsNow()); refresh(); };
    const x = document.querySelector('[data-x="' + F.id + '"]'); if (x) x.onclick = e => { e.preventDefault(); e.stopPropagation(); pick(''); };
    let pop = null, act = 0, items = [];
    const options = () => {
      // values that fit the boxes you chose yourself (automatic ones are ignored so you can change them)
      const man = f._man || {}, fit = parentsNow().filter(w => LINKED.every(G => G.key === F.key || !man[G.key] || G.of(w) === f[G.key]));
      if (F.key === 'wo') return fit.map(w => ({ v: w.id, t: w.woNo + ' — ' + w.name, s: F.sub(w), h: F.hay(w).toLowerCase() }));
      const set = [...new Set(fit.map(F.of).filter(Boolean))].sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
      if (F.key === 'status') set.sort((a, b) => ['Not Started', 'Active', 'On Hold', 'Completed'].indexOf(a) - ['Not Started', 'Active', 'On Hold', 'Completed'].indexOf(b));
      return set.map(v => { const n = fit.filter(w => F.of(w) === v).length; return { v, t: v, s: n + ' work order' + (n === 1 ? '' : 's'), h: v.toLowerCase() }; });
    };
    const draw = () => {
      const t = inp.value === shown && f[F.key] ? '' : inp.value.trim().toLowerCase(), words = t.split(/\s+/).filter(Boolean);
      items = [{ v: '', t: F.all, s: '', h: '' }].concat(options().filter(o => words.every(w => o.h.includes(w))));
      if (words.length) items.shift();
      pop.innerHTML = items.length ? items.map((o, i) => '<button type="button" role="option" class="pk-it' + (i === act ? ' act' : '') + '" data-i="' + i + '"' + (o.v === (f[F.key] || '') ? ' aria-selected="true"' : '') + '><span>' + (o.v ? E(o.t) : '<b>' + E(o.t) + '</b>') + (o.s ? '<span class="sub">' + E(o.s) + '</span>' : '') + '</span></button>').join('') : '<div class="muted" style="padding:10px;font-size:13px">No match for “' + E(inp.value.trim()) + '”</div>';
      pop.querySelectorAll('.pk-it').forEach(b => b.onmousedown = e => { e.preventDefault(); choose(+b.dataset.i); });
      const r = inp.closest('.fcombo').getBoundingClientRect(), h = pop.offsetHeight;
      pop.style.left = Math.max(8, Math.min(r.left, innerWidth - pop.offsetWidth - 8)) + 'px'; pop.style.minWidth = Math.max(260, r.width) + 'px';
      pop.style.top = (r.bottom + 4 + h > innerHeight && r.top - h - 4 > 0 ? r.top - h - 4 : r.bottom + 4) + 'px';
      const a = pop.querySelector('.pk-it.act'); if (a) a.scrollIntoView({ block: 'nearest' });
    };
    const open = () => {
      if (pop) return; document.querySelectorAll('.wo-pick').forEach(p => p.remove());
      pop = document.createElement('div'); pop.className = 'wo-pick fcombo-pop'; pop.setAttribute('role', 'listbox');
      pop.style.cssText = 'position:fixed;z-index:60;background:var(--card,#fff);border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.18);max-width:min(560px,calc(100vw - 16px));max-height:340px;overflow:auto;padding:6px;display:flex;flex-direction:column;gap:2px';
      document.body.appendChild(pop); inp.setAttribute('aria-expanded', 'true');
      act = 0; draw();
    };
    const close = () => { if (pop) { pop.remove(); pop = null; } inp.setAttribute('aria-expanded', 'false'); };
    const choose = i => { const o = items[i]; if (!o) return; close(); if (o.v !== (f[F.key] || '') || (o.v && !(f._man || {})[F.key])) pick(o.v); else inp.value = shown; };
    inp.addEventListener('focus', () => { inp.select(); open(); });
    inp.addEventListener('click', () => open());
    inp.addEventListener('input', () => { open(); act = 0; draw(); });
    inp.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown') { e.preventDefault(); open(); act = Math.min(act + 1, items.length - 1); draw(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); act = Math.max(act - 1, 0); if (pop) draw(); }
      else if (e.key === 'Enter') { e.preventDefault(); if (pop) choose(act); }
      else if (e.key === 'Escape') { close(); inp.value = shown; inp.blur(); }
    });
    inp.addEventListener('blur', () => setTimeout(() => { close(); if (document.activeElement !== inp) inp.value = shown; }, 120));
  }
  // filter-bar box that opens a searchable list (hidden select keeps the value)
  const pickF = (id, label, allL, vals, cur) => '<div class="f">' + E(label) + '<button type="button" id="' + id + 'Btn" class="ewo-btn fwo-btn fopt-btn" aria-haspopup="listbox" title="Click to search or choose"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><span class="ewo-t">' + E(cur || allL) + '</span><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button></div>' +
    '<select id="' + id + '" hidden aria-hidden="true" tabindex="-1"><option value="">' + E(allL) + '</option>' + vals.map(v => '<option value="' + E(v) + '"' + (v === cur ? ' selected' : '') + '>' + E(v) + '</option>').join('') + '</select>';
  M.optPicker = function (anchor, title, allL, vals, cur, onPick) {
    document.querySelectorAll('.wo-pick').forEach(x => x.remove());
    const pop = document.createElement('div'); pop.className = 'wo-pick'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Choose ' + title);
    pop.style.cssText = 'position:fixed;z-index:60;background:var(--card,#fff);border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.18);width:300px;max-width:calc(100vw - 16px);padding:10px;display:flex;flex-direction:column;gap:8px';
    const items = [['', allL]].concat(vals.map(v => [v, v]));
    pop.innerHTML = '<input type="search" class="pk-q" placeholder="Search ' + E(title.toLowerCase()) + '…" autocomplete="off" style="height:40px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:16px">' +
      '<div class="pk-list" role="listbox" style="max-height:300px;overflow:auto;display:flex;flex-direction:column;gap:2px">' + items.map(([v, t]) => '<button type="button" role="option" class="pk-it" data-v="' + E(v) + '" data-s="' + E(String(t).toLowerCase()) + '"' + (v === (cur || '') ? ' aria-selected="true"' : '') + '><span>' + (v ? E(t) : '<b>' + E(t) + '</b>') + '</span></button>').join('') + '</div>' +
      '<div class="pk-none muted" hidden style="font-size:13px;padding:4px 2px">No match</div>';
    document.body.appendChild(pop);
    const r = anchor.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px';
    pop.style.top = (r.bottom + 6 + h > innerHeight && r.top - h - 6 > 0 ? r.top - h - 6 : Math.max(8, Math.min(r.bottom + 6, innerHeight - h - 8))) + 'px';
    const q = pop.querySelector('.pk-q'), its = [...pop.querySelectorAll('.pk-it')]; let act = 0;
    const vis = () => its.filter(b => !b.hidden);
    const hi = i => { const v = vis(); its.forEach(b => b.classList.remove('act')); act = Math.max(0, Math.min(i, v.length - 1)); if (v[act]) { v[act].classList.add('act'); v[act].scrollIntoView({ block: 'nearest' }); } };
    q.addEventListener('input', () => { const t = q.value.trim().toLowerCase(); its.forEach(b => b.hidden = !!t && (!b.dataset.v || !b.dataset.s.includes(t))); pop.querySelector('.pk-none').hidden = vis().length > 0; hi(0); });
    const close = () => { pop.remove(); document.removeEventListener('mousedown', outside, true); document.removeEventListener('keydown', keys, true); };
    const choose = b => { close(); if (b.dataset.v !== (cur || '')) onPick(b.dataset.v); };
    its.forEach(b => b.onclick = () => choose(b));
    const outside = e => { if (!pop.contains(e.target) && !anchor.contains(e.target)) close(); };
    const keys = e => { if (e.key === 'Escape') { e.stopPropagation(); close(); anchor.focus(); } else if (e.key === 'ArrowDown' && pop.contains(e.target)) { e.preventDefault(); hi(act + 1); } else if (e.key === 'ArrowUp' && pop.contains(e.target)) { e.preventDefault(); hi(act - 1); } else if (e.key === 'Enter' && e.target === q) { e.preventDefault(); const v = vis()[act]; if (v) choose(v); } };
    setTimeout(() => { document.addEventListener('mousedown', outside, true); document.addEventListener('keydown', keys, true); }, 0);
    hi(Math.max(0, its.findIndex(b => b.getAttribute('aria-selected')))); q.focus();
  };
  M.NAV = NAV; M.ROLE_HIDE = HIDE;
  M.roleAllows = (role, p) => !(HIDE[role] || []).includes(p);
  // role rights first; a user ID can be narrowed further to selected screens (Users & Settings → Screen access)
  M.allowedPage = p => {
    const r = M.S.me.role; if (r === 'none' || r === 'locked') return false;
    if (!M.roleAllows(r, p)) return false;
    const a = M.S.me.login;
    if (a && !a.super && Array.isArray(a.pages) && p !== 'help' && !a.pages.includes(p)) return false;
    return true;
  };
  M.current = 'dashboard';

  function renderNav() {
    const alerts = M.alertsCount ? M.alertsCount() : 0;
    if (M.desktopBadge) M.desktopBadge(M.S.me.role === 'locked' ? 0 : alerts);
    $('#nav').innerHTML = NAV.map(([g, items]) => {
      const vis = items.filter(i => M.allowedPage(i[0]));
      if (!vis.length) return '';
      return '<div class="ng">' + g + '</div>' + vis.map(([k, l, ic]) => '<a href="#' + k + '" class="' + (M.current === k ? 'on' : '') + '" title="' + E(l) + '">' + M.icon(ic) + '<span>' + E(l) + '</span>' + (k === 'alerts' && alerts ? '<em class="badge">' + alerts + '</em>' : '') + '</a>').join('');
    }).join('');
    $('#brandName').textContent = M.S.settings.companyName && M.S.settings.companyName !== M.DEFAULT_SETTINGS.companyName ? M.S.settings.companyName : 'WO MIS';
  }
  M.renderNav = renderNav;

  function renderMe() {
    const me = M.S.me, nm = M.nameOf(me.id);
    $('#meChip').onclick = () => { if (!M.auth.current()) return; const acc = M.auth.current(); const d = M.modal('<header><h3>' + E(acc.name || acc.userId) + '</h3></header><div class="body"><dl class="kv"><dt>User ID</dt><dd>' + E(acc.userId) + '</dd><dt>Role</dt><dd>' + E(M.ROLES[acc.role] || acc.role) + (acc.super ? ' (Super Admin)' : '') + '</dd></dl></div><footer><button class="btn" id="mCp" type="button">Change password</button><button class="btn pri" id="mOut" type="button">Sign out</button></footer>', 'sm'); $('#mCp', d).onclick = () => { M.closeModal(); M.changePassword(false); }; $('#mOut', d).onclick = () => { M.closeModal(); M.auth.logout(); M.toast('Signed out', 'info'); }; };
    $('#meChip').style.cursor = M.auth.current() ? 'pointer' : '';
    $('#meChip').innerHTML = '<span class="av">' + E((nm || '?').trim().charAt(0).toUpperCase()) + '</span><div>' + E(nm) + '<small>' + E(M.ROLES[me.role] || '') + (M.S.me.canWrite ? '' : ' · read-only') + '</small></div>';
  }

  // ---------- filters ----------
  M.renderFilters = function () {
    const f = M.S.filter, s = M.S.settings, wos = M.woList({ all: true });
    const uniq = k => [...new Set(wos.map(w => w[k]).filter(Boolean))].sort();
    const yNow = +M.today().slice(0, 4), years = []; for (let y = yNow + 1; y >= Math.min(yNow - 8, ...wos.map(w => +String(w.start || yNow).slice(0, 4))); y--) years.push(y);
    const opt = (v, l, sel) => '<option value="' + E(v) + '"' + (String(sel) === String(v) ? ' selected' : '') + '>' + E(l) + '</option>';
    let per = '';
    if (f.mode === 'month') per = '<label class="f">Month<input type="month" id="fMonth" value="' + E(f.month) + '"></label>';
    if (f.mode === 'fy') per = '<label class="f">Financial year<select id="fFy">' + years.map(y => opt(y, M.fyLabel(y), f.fy)).join('') + '</select></label>';
    if (f.mode === 'cy') per = '<label class="f">Calendar year<select id="fCy">' + years.map(y => opt(y, y, f.cy)).join('') + '</select></label>';
    if (f.mode === 'range') per = '<label class="f">From<input type="date" id="fFrom" value="' + E(f.from) + '"></label><label class="f">To<input type="date" id="fTo" value="' + E(f.to) + '"></label>';
    $('#filters').innerHTML =
      '<div class="f">Reporting period<div class="seg" id="fMode">' + [['month', 'Month'], ['fy', 'FY'], ['cy', 'Year'], ['range', 'Date range'], ['all', 'Cumulative']].map(([k, l]) => '<button type="button" data-m="' + k + '" class="' + (f.mode === k ? 'on' : '') + '">' + l + '</button>').join('') + '</div></div>' + per +
      LINKED.map(F => comboHtml(F, f)).join('') +
      ((f.wo || f.loc || f.inch || f.status || f.q) ? '<button class="clear" id="fClear" type="button">Clear filters</button>' : '');
    const P = M.period(); $('#periodLabel').textContent = P.label + ' · ' + M.fd(P.from) + ' to ' + M.fd(P.to);
    const on = (id, ev, fn) => { const el = document.getElementById(id); if (el) el.addEventListener(ev, fn); };
    document.querySelectorAll('#fMode button').forEach(b => b.onclick = () => { f.mode = b.dataset.m; refresh(); });
    on('fMonth', 'change', e => { if (e.target.value) { f.month = e.target.value; refresh(); } });
    on('fFy', 'change', e => { f.fy = +e.target.value; refresh(); });
    on('fCy', 'change', e => { f.cy = +e.target.value; refresh(); });
    on('fFrom', 'change', e => { f.from = e.target.value; refresh(); });
    on('fTo', 'change', e => { f.to = e.target.value; refresh(); });
    LINKED.forEach(F => comboWire(F, () => M.woList({ all: true }).filter(w => !w.parentId)));
    on('fClear', 'click', () => { f.wo = f.loc = f.inch = f.status = f.q = ''; f._man = {}; $('#q').value = ''; refresh(); });
    try { localStorage.setItem('womis-filter', JSON.stringify(f)); } catch (e) { }
  };
  function refresh() { M.renderFilters(); render(); }
  M.refresh = refresh;

  // ---------- routing ----------
  function render() {
    if (M.S.me.role !== 'locked' && !M.allowedPage(M.current)) M.current = ['dashboard', 'entry', 'register', 'workorders', 'reports', 'help'].find(M.allowedPage) || 'help';
    const p = M.pages[M.current] ? M.current : 'dashboard';
    M.chart.reset();
    const pg = M.pages[p];
    $('#pageTitle').textContent = pg.title;
    document.title = pg.title + ' · Work Order MIS';
    renderNav();
    const main = $('#main');
    $('#app').classList.toggle('locked', M.S.me.role === 'locked');
    renderMe();
    if (M.S.me.role === 'locked') { $('#pageTitle').textContent = 'Sign in'; document.title = 'Sign in · Work Order MIS'; loginScreen(main); return; }
    if (M.S.me.role === 'none' && p !== 'help') { main.innerHTML = noAccess(); return; }
    const acct = M.auth.current();
    if (acct && acct.mustChange && M._pwPrompted !== acct.key) { M._pwPrompted = acct.key; setTimeout(() => { if ($('#modal').hidden) M.changePassword(true); }, 250); }
    try { pg.render(main); } catch (e) { console.error(e); main.innerHTML = '<div class="banner R">This screen hit an error: ' + E(e.message) + '. Your data is safe — try another screen or reload.</div>'; }
  }
  M.render = render;
  // ---------- login screen ----------
  function loginScreen(main) {
    const A = M.auth, company = M.S.settings.companyName && M.S.settings.companyName !== M.DEFAULT_SETTINGS.companyName ? M.S.settings.companyName : 'Work Order MIS';
    const canSetup = M.S.mode === 'local' || M.S.me.isOwner;
    const shell = inner => '<div class="login-wrap"><div class="card login-card"><div class="login-brand"><svg viewBox="0 0 32 32" width="34" height="34" aria-hidden="true"><rect x="2" y="2" width="28" height="28" rx="7" fill="#0f2a4a"/><path d="M8 22V14M13 22V9M18 22v-6M23 22V11" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/></svg><div><b>' + E(company) + '</b><span>Work Order MIS Dashboard</span></div></div>' + inner + '</div></div>';
    if (!M.S.loginsLoaded) { main.innerHTML = shell('<p class="muted">Loading…</p>'); return; }
    if (!A.hasAny()) {
      if (!canSetup) { main.innerHTML = shell('<h2>Sign-in is not set up yet</h2><p class="muted">The owner of this app must first create the Super Admin ID. Please try again later.</p>'); return; }
      main.innerHTML = shell('<h2>Create your Super Admin ID</h2><p class="muted" style="margin-top:4px">This is the master login with full rights. You will use it to create User IDs and passwords for everyone else. Keep it safe — it cannot be recovered if lost.</p><form id="suF" class="form" style="grid-template-columns:1fr" novalidate><label class="fld">Super Admin User ID<input name="uid" autocomplete="username" placeholder="e.g. superadmin"></label><label class="fld">Your full name<input name="name" autocomplete="name"></label><label class="fld">Password<input name="pw" type="password" autocomplete="new-password"><small>At least 8 characters with letters and numbers</small></label><label class="fld">Confirm password<input name="pw2" type="password" autocomplete="new-password"></label><div id="suErr" class="note R" hidden></div><button class="btn pri" type="submit" style="justify-content:center">Create Super Admin and sign in</button></form>');
      $('#suF').onsubmit = async e => {
        e.preventDefault(); const f = e.target, err = $('#suErr'), v = k => f[k].value;
        const msg = A.validateId(v('uid')) || (!v('name').trim() ? 'Enter your name.' : '') || A.validatePw(v('pw')) || (v('pw') !== v('pw2') ? 'The two passwords do not match.' : '');
        if (msg) { err.hidden = false; err.textContent = msg; return; }
        const btn = f.querySelector('button'); btn.disabled = true; btn.textContent = 'Creating…';
        try { const acc = await A.makeAccount(v('uid'), v('name'), 'admin', v('pw'), { super: true }); await A.save(acc, 'Created'); A.start(acc); M.toast('Super Admin created — you are signed in', 'ok'); refresh(); }
        catch (x) { btn.disabled = false; btn.textContent = 'Create Super Admin and sign in'; err.hidden = false; err.textContent = 'Could not create: ' + (x.message || x.code); }
      };
      return;
    }
    main.innerHTML = shell('<h2>Sign in</h2><form id="liF" class="form" style="grid-template-columns:1fr;margin-top:10px" novalidate><label class="fld">User ID<input name="uid" autocomplete="username" autocapitalize="none" spellcheck="false"></label><label class="fld">Password<input name="pw" type="password" autocomplete="current-password"></label><div id="liErr" class="note R" hidden></div><button class="btn pri" type="submit" style="justify-content:center">Sign in</button></form><p class="muted" style="font-size:13px;margin:12px 0 0">Forgot your password? Ask the Super Admin to reset it.</p>' + (canSetup ? '<p style="font-size:13px;margin:8px 0 0"><button type="button" id="ownRst" style="border:0;background:none;color:var(--accent);cursor:pointer;padding:0;font:inherit;text-decoration:underline">Super Admin forgot the password? Reset it as the app owner</button></p>' : ''));
    const or = $('#ownRst');
    if (or) or.onclick = () => {
      const supers = Object.values(A.accounts()).filter(a => a.super);
      main.querySelector('.login-card').innerHTML = '<h2>Reset Super Admin password</h2><p class="muted" style="margin-top:4px">Only the owner of this app (signed in to claude.ai as the owner) can do this.</p><form id="orF" class="form" style="grid-template-columns:1fr" novalidate><label class="fld">Super Admin User ID<select name="uid">' + supers.map(a => '<option value="' + E(a.key) + '">' + E(a.userId) + ' — ' + E(a.name || '') + '</option>').join('') + '</select></label><label class="fld">New password<input name="pw" type="password" autocomplete="new-password"><small>At least 8 characters with letters and numbers</small></label><label class="fld">Confirm new password<input name="pw2" type="password" autocomplete="new-password"></label><div id="orErr" class="note R" hidden></div><button class="btn pri" type="submit" style="justify-content:center">Reset password and sign in</button><button class="btn" type="button" id="orX" style="justify-content:center">Back to sign in</button></form>';
      $('#orX').onclick = () => loginScreen(main);
      $('#orF').onsubmit = async e => {
        e.preventDefault(); const f = e.target, err = $('#orErr');
        if (!(M.S.mode === 'local' || M.S.me.isOwner)) { err.hidden = false; err.textContent = 'Only the app owner can reset the Super Admin password.'; return; }
        const msg = A.validatePw(f.pw.value) || (f.pw.value !== f.pw2.value ? 'The two passwords do not match.' : '');
        if (msg) { err.hidden = false; err.textContent = msg; return; }
        const acc = A.accounts()[f.uid.value]; if (!acc) return;
        try { const n = await A.setPassword(acc, f.pw.value, false); A.fails = 0; A.lockUntil = 0; A.start(n); M.toast('Super Admin password reset — you are signed in', 'ok'); refresh(); }
        catch (x) { err.hidden = false; err.textContent = 'Could not reset: ' + (x.message || x.code); }
      };
    };
    $('#liF [name=uid]').focus();
    $('#liF').onsubmit = async e => {
      e.preventDefault(); const f = e.target, err = $('#liErr'), btn = f.querySelector('button');
      if (!f.uid.value.trim() || !f.pw.value) { err.hidden = false; err.textContent = 'Enter your User ID and password.'; return; }
      btn.disabled = true; btn.textContent = 'Signing in…';
      try { const acc = await A.login(f.uid.value, f.pw.value); M.toast('Welcome, ' + (acc.name || acc.userId), 'ok'); refresh(); }
      catch (x) { btn.disabled = false; btn.textContent = 'Sign in'; err.hidden = false; err.textContent = x.message || 'Could not sign in.'; f.pw.value = ''; f.pw.focus(); }
    };
  }
  M.changePassword = function (forced) {
    const A = M.auth, acc = A.current(); if (!acc) return;
    const d = M.modal('<header><h3>' + (forced ? 'Set your own password' : 'Change password') + '</h3></header><form class="body" id="cpF" novalidate>' + (forced ? '<p class="muted" style="margin-top:0">Your password was set by the Super Admin. Please choose your own password now.</p>' : '') + '<div class="form" style="grid-template-columns:1fr"><label class="fld">Current password<input name="old" type="password" autocomplete="current-password"></label><label class="fld">New password<input name="pw" type="password" autocomplete="new-password"><small>At least 8 characters with letters and numbers</small></label><label class="fld">Confirm new password<input name="pw2" type="password" autocomplete="new-password"></label></div><div id="cpErr" class="note R" style="margin-top:10px" hidden></div></form><footer><button class="btn" id="cpX" type="button">' + (forced ? 'Later' : 'Cancel') + '</button><button class="btn pri" id="cpS" type="button">Save password</button></footer>', 'sm');
    $('#cpX', d).onclick = M.closeModal;
    $('#cpS', d).onclick = async () => {
      const f = $('#cpF', d), err = $('#cpErr', d);
      if ((await A.hash(f.old.value, acc.salt, acc.iter)) !== acc.hash) { err.hidden = false; err.textContent = 'Current password is wrong.'; return; }
      const msg = A.validatePw(f.pw.value) || (f.pw.value !== f.pw2.value ? 'The two new passwords do not match.' : '') || (f.pw.value === f.old.value ? 'Choose a password different from the current one.' : '');
      if (msg) { err.hidden = false; err.textContent = msg; return; }
      try { await A.setPassword(acc, f.pw.value, false); M.closeModal(); M.toast('Password changed', 'ok'); }
      catch (x) { err.hidden = false; err.textContent = 'Could not save: ' + (x.message || x.code) + (x.code === 'invalid_argument' ? ' — your sharing level is view-only; ask the Super Admin to reset your password.' : ''); }
    };
  };
  function noAccess() {
    return '<div class="card" style="max-width:620px"><h2>Access pending</h2><p class="muted">You are signed in, but the Administrator has not assigned you a role in this MIS yet.</p><dl class="kv"><dt>Your name</dt><dd>' + E(M.nameOf(M.S.me.id)) + '</dd><dt>Your user ID</dt><dd>' + E(M.S.me.id) + '</dd></dl><p>Send your name to the Administrator. They can add you from <b>Users & Settings</b> by searching your name, or by pasting the user ID above.</p></div>';
  }
  function route() {
    const h = (location.hash || '').replace('#', '');
    const key = h.split('-')[0] === 'entry' ? 'entry' : h;
    // before sign-in nothing is allowed yet: keep the page asked for (or the dashboard); render() re-checks after sign-in
    M.current = M.S.me.role === 'locked' ? (M.pages[key] ? key : 'dashboard') : M.pages[key] && M.allowedPage(key) ? key : (['dashboard', 'entry', 'register', 'workorders', 'reports', 'help'].find(k => M.allowedPage(k)) || 'help');
    document.getElementById('app').classList.remove('open');
    render();
    window.scrollTo(0, 0);
  }
  M.go = (p) => { if (location.hash === '#' + p) route(); else location.hash = p; };

  // ---------- toast & modal ----------
  M.toast = function (msg, kind) {
    const t = document.createElement('div'); t.className = kind || ''; t.textContent = msg;
    $('#toast').appendChild(t); setTimeout(() => t.remove(), kind === 'bad' ? 6000 : 3200);
  };
  M.modal = function (html, cls) {
    const m = $('#modal'); m.innerHTML = '<div class="dlg ' + (cls || '') + '" role="dialog" aria-modal="true">' + html + '</div>'; m.hidden = false;
    m.onclick = e => { if (e.target === m && !m.dataset.lock) M.closeModal(); };
    const f = m.querySelector('input,select,textarea,button'); if (f) setTimeout(() => f.focus(), 30);
    return m.firstElementChild;
  };
  M.closeModal = () => { const m = $('#modal'); m.hidden = true; m.innerHTML = ''; delete m.dataset.lock; };
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#modal').hidden) M.closeModal(); });
  M.confirmBox = (title, msg, ok, danger) => new Promise(res => {
    const d = M.modal('<header><h3>' + E(title) + '</h3></header><div class="body"><p style="margin:0">' + msg + '</p></div><footer><button class="btn" data-x="0" type="button">Cancel</button><button class="btn ' + (danger ? 'dan' : 'pri') + '" data-x="1" type="button">' + E(ok || 'Confirm') + '</button></footer>', 'sm');
    d.querySelectorAll('[data-x]').forEach(b => b.onclick = () => { M.closeModal(); res(b.dataset.x === '1'); });
  });

  // ---------- boot ----------
  async function boot() {
    M.chart.initTips();
    try { const sv = JSON.parse(localStorage.getItem('womis-filter') || 'null'); if (sv) Object.assign(M.S.filter, sv, { q: '' }); } catch (e) { }
    try { if (localStorage.getItem('womis-mini') === '1') $('#app').classList.add('mini'); } catch (e) { }
    $('#collapseBtn').onclick = () => { const a = $('#app'); a.classList.toggle('mini'); try { localStorage.setItem('womis-mini', a.classList.contains('mini') ? '1' : '0'); } catch (e) { } };
    $('#fTog').onclick = () => { const a = $('#app'); a.classList.toggle('fopen'); $('#fTog').setAttribute('aria-expanded', a.classList.contains('fopen')); };
    $('#menuBtn').onclick = () => $('#app').classList.add('open');
    $('#scrim').onclick = () => $('#app').classList.remove('open');
    let qt; $('#q').addEventListener('input', e => { clearTimeout(qt); qt = setTimeout(() => { M.S.filter.q = e.target.value; if (!['dashboard', 'workorders', 'monthly', 'mis', 'register', 'site', 'pending', 'penalty', 'analytics', 'alerts'].includes(M.current)) { M.go('workorders'); } else refresh(); }, 250); });
    M.onConn = (s, e) => {
      const c = $('#conn');
      if (s === 'ok') { c.className = 'conn ok'; c.querySelector('span').textContent = 'Live database'; }
      else if (s === 'slow') { c.className = 'conn'; c.querySelector('span').textContent = 'Reaching database…'; }
      else { c.className = 'conn bad'; c.querySelector('span').textContent = 'Database unavailable'; if (e && e.code !== 'unavailable') M.toast('Database: ' + (e.message || e.code), 'bad'); }
    };
    let first = true;
    M.onData = () => {
      if (first) { first = false; M.renderFilters(); route(); M.names(Object.keys(M.S.roles.users).concat(Object.values(M.S.wo).flatMap(w => (w.pmIds || []).concat(w.siteIds || [])))).then(() => { renderMe(); }); renderMe(); return; }
      renderMe();
      const pg = M.pages[M.current];
      if (pg && pg.live === false) { pg.onData && pg.onData(); renderNav(); return; }
      if (!$('#modal').hidden && $('#modal').dataset.lock) { renderNav(); return; }
      M.renderFilters(); render();
    };
    window.addEventListener('hashchange', route);
    await M.DB.start();
    setupDesktop();
    if (M.S.mode === 'local') { const c = $('#conn'); c.className = 'conn'; c.querySelector('span').textContent = window.WOMIS_DEMO ? 'Demo mode' : 'Browser-only mode'; c.title = 'The shared database is not available in this view; data is kept in this browser only.'; }
    renderMe();
  }
  // ---------- desktop app (Claude desktop app: Install as app) ----------
  function appIcon() {
    const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d');
    const r = 56; g.fillStyle = '#0f2a4a'; g.beginPath(); g.moveTo(r, 0); g.arcTo(256, 0, 256, 256, r); g.arcTo(256, 256, 0, 256, r); g.arcTo(0, 256, 0, 0, r); g.arcTo(0, 0, 256, 0, r); g.fill();
    g.strokeStyle = '#ffffff'; g.lineCap = 'round'; g.lineWidth = 24;
    [[68, 176, 120], [112, 176, 76], [156, 176, 132], [200, 176, 92]].forEach(([x, y1, y2]) => { g.beginPath(); g.moveTo(x, y1); g.lineTo(x, y2); g.stroke(); });
    g.fillStyle = '#2fbf71'; g.beginPath(); g.arc(200, 60, 18, 0, Math.PI * 2); g.fill();
    return c.toDataURL('image/png');
  }
  async function setupDesktop() {
    let d = null;
    try { if (window.claude && window.claude.use) d = await window.claude.use('desktop'); } catch (e) { d = null; }
    if (!d) return;
    M.desktop = d;
    if (d.window && d.app) { // running as the installed desktop app
      d.app.dock.setIcon(appIcon()).catch(() => { });
      d.window.setOptions({ width: 1360, height: 860, minWidth: 960, minHeight: 620 }).catch(() => { });
      return;
    }
    try {
      const st = await d.install.state(), b = $('#instBtn');
      if (st !== 'available') return;
      b.hidden = false;
      b.onclick = async () => {
        try { const r = await d.install.request(); if (r === 'installed') { M.toast('Installing the desktop app — find “Work Order MIS” in your apps', 'ok'); b.hidden = true; } else if (r === 'failed') M.toast('The desktop app could not be installed', 'bad'); }
        catch (e) { M.toast('Install is not available here', 'bad'); }
      };
    } catch (e) { }
  }
  M.desktopBadge = n => { const d = M.desktop; if (d && d.app && d.app.dock) d.app.dock.setBadge(n ? String(n) : '').catch(() => { }); };
  document.addEventListener('DOMContentLoaded', boot);
})(window.M);
