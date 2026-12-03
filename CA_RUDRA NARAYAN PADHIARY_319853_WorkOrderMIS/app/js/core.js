/* WO MIS — core: utilities, storage layer, calculation engine, permissions, audit */
'use strict';
window.M = window.M || {};
(function (M) {
  // ---------- utilities ----------
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  M.esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ESC[c]);
  M.num = v => { const n = typeof v === 'number' ? v : parseFloat(String(v == null ? '' : v).replace(/,/g, '')); return isFinite(n) ? n : 0; };
  M.r2 = n => Math.round((n + Number.EPSILON) * 100) / 100;
  M.uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  M.clone = o => JSON.parse(JSON.stringify(o == null ? null : o));
  const nf = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });
  const nf0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
  M.fq = (n, d) => (d === 0 ? nf0 : nf).format(M.r2(n || 0));
  M.fm = n => '₹' + nf0.format(Math.round(n || 0));
  M.fmc = n => { // compact money, Indian units
    const a = Math.abs(n || 0), s = n < 0 ? '−' : '';
    if (a >= 1e7) return s + '₹' + (a / 1e7).toFixed(2) + ' Cr';
    if (a >= 1e5) return s + '₹' + (a / 1e5).toFixed(2) + ' L';
    return s + '₹' + nf0.format(a);
  };
  M.fp = n => (n == null || !isFinite(n)) ? '—' : (Math.round(n * 10) / 10).toFixed(1) + '%';
  M.signed = (n, f) => (n > 0 ? '+' : n < 0 ? '−' : '') + (f || M.fq)(Math.abs(n));

  // dates as ISO strings 'YYYY-MM-DD', computed in UTC to avoid timezone drift
  const p2 = n => String(n).padStart(2, '0');
  M.today = () => { const d = new Date(); return d.getFullYear() + '-' + p2(d.getMonth() + 1) + '-' + p2(d.getDate()); };
  M.toUTC = iso => { const [y, m, d] = iso.split('-').map(Number); return Date.UTC(y, m - 1, d || 1); };
  M.fromUTC = t => { const d = new Date(t); return d.getUTCFullYear() + '-' + p2(d.getUTCMonth() + 1) + '-' + p2(d.getUTCDate()); };
  M.addDays = (iso, n) => M.fromUTC(M.toUTC(iso) + n * 864e5);
  M.diffDays = (a, b) => Math.round((M.toUTC(b) - M.toUTC(a)) / 864e5); // b - a
  M.ym = iso => iso.slice(0, 7);
  M.dim = ym => { const [y, m] = ym.split('-').map(Number); return new Date(Date.UTC(y, m, 0)).getUTCDate(); };
  M.monthStart = ym => ym + '-01';
  M.monthEnd = ym => ym + '-' + p2(M.dim(ym));
  M.addMonths = (ym, n) => { let [y, m] = ym.split('-').map(Number); m += n; while (m > 12) { m -= 12; y++; } while (m < 1) { m += 12; y--; } return y + '-' + p2(m); };
  M.monthsIn = (from, to) => { const out = []; let c = M.ym(from); const e = M.ym(to); let g = 0; while (c <= e && g++ < 600) { out.push(c); c = M.addMonths(c, 1); } return out; };
  M.datesIn = (from, to) => { const out = []; let c = from, g = 0; while (c <= to && g++ < 4000) { out.push(c); c = M.addDays(c, 1); } return out; };
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  M.ml = ym => MON[+ym.slice(5, 7) - 1] + ' ' + ym.slice(0, 4);
  M.mls = ym => MON[+ym.slice(5, 7) - 1] + " '" + ym.slice(2, 4);
  M.fd = iso => iso ? iso.slice(8, 10) + '-' + iso.slice(5, 7) + '-' + iso.slice(0, 4) : '';
  M.fdt = t => { if (!t) return ''; const d = new Date(t); return p2(d.getDate()) + '-' + p2(d.getMonth() + 1) + '-' + d.getFullYear() + ' ' + p2(d.getHours()) + ':' + p2(d.getMinutes()); };
  M.weekday = iso => new Date(M.toUTC(iso)).getUTCDay();
  M.fyOf = (iso, startM) => { const y = +iso.slice(0, 4), m = +iso.slice(5, 7); return m >= startM ? y : y - 1; };
  M.fyLabel = y => 'FY ' + y + '-' + String(y + 1).slice(2);
  M.quarterOf = (ym, startM) => { const m = +ym.slice(5, 7); const idx = ((m - startM + 12) % 12); const fy = M.fyOf(ym + '-01', startM); return { fy, q: Math.floor(idx / 3) + 1, key: fy + '-Q' + (Math.floor(idx / 3) + 1), label: 'Q' + (Math.floor(idx / 3) + 1) + ' ' + M.fyLabel(fy) }; };

  M.pages = {};
  M.STD_UOMS = ['Cum', 'MT', 'SFT', 'Sqm', 'Rmt', 'Nos', 'Trips', 'KL', 'Hours', 'Days', 'LS'];
  // every UOM offered in dropdowns: standard list + the UOM master (Users & Settings) + any unit already used on a work order
  M.uomList = () => { const seen = new Set(), out = []; M.STD_UOMS.concat(M.S.settings.uoms || [], Object.values(M.S.wo).map(w => w.uom)).forEach(u => { u = String(u || '').trim(); if (u && !seen.has(u.toLowerCase())) { seen.add(u.toLowerCase()); out.push(u); } }); return out; };
  // A work order can hold extra items, each with its own UOM, rate, quantity, targets and penalty clause.
  // Each extra item behaves like its own work order line everywhere (id "<woId>~<itemId>", same WO number, Sl. No. 2, 3 …),
  // sharing the parent's dates, site, in-charge, status and assigned users. Item 1 is the work order's own fields.
  M.ITEM_FIELDS = ['desc', 'uom', 'rate', 'qty', 'mgmtTarget', 'minTarget', 'penaltyClause', 'penaltyRule'];
  M.expandWO = function (raw) {
    const out = {};
    Object.values(raw || {}).forEach(w => {
      if (!w || !w.id) return;
      const n = 1 + (Array.isArray(w.items) ? w.items.length : 0);
      out[w.id] = Object.assign({}, w, { itemNo: 1, itemCount: n, itemDesc: '' });
      (w.items || []).forEach((it, i) => {
        const v = Object.assign({}, w, {
          id: w.id + '~' + it.id, parentId: w.id, itemId: it.id, itemNo: i + 2, itemCount: n,
          woNo: w.woNo, name: w.name, itemDesc: it.desc || '',
          desc: it.desc || w.desc, uom: it.uom, rate: it.rate, qty: it.qty, value: M.r2(M.num(it.qty) * M.num(it.rate)),
          mgmtTarget: it.mgmtTarget, minTarget: it.minTarget, penaltyClause: it.penaltyClause, penaltyRule: it.penaltyRule || { type: 'none' }
        });
        delete v.items; out[v.id] = v;
      });
    });
    return out;
  };
  // how a work order line is named on screen: the work order number, plus its Sl. No. when the work order has several items
  M.woRef = w => w ? w.woNo + (w.itemCount > 1 ? ' (Sl. ' + w.itemNo + ')' : '') : '';
  M.parentOf = w => w ? (M.S.woRaw[w.parentId || w.id] || null) : null;
  // ---------- state ----------
  M.DEFAULT_SETTINGS = {
    companyName: 'Your Company Name',
    fyStart: 4,
    offDays: [],
    customFields: [],
    uoms: [],
    normalOtHours: 0,
    thresholds: { idlePct: 30, otHoursPerPerson: 4, dieselRisePct: 20, nearEndDays: 30, missingDays: 2 }
  };
  M.S = {
    wo: {}, woRaw: {}, sheets: {}, settings: M.clone(M.DEFAULT_SETTINGS), roles: { users: {} },
    me: { id: 'local', role: 'admin', isOwner: true, canWrite: true }, mode: 'loading',
    filter: { mode: 'month', month: M.ym(M.today()), fy: null, cy: +M.today().slice(0, 4), from: M.addDays(M.today(), -29), to: M.today(), wo: '', loc: '', inch: '', status: '', q: '' },
    names: {}
  };

  // ---------- storage backends ----------
  // Backend contract: subColl(name, cb(docsMap)), subDoc(path, cb(dataOrNull)), set(path, data), update(path, data), del(path), query(coll, {orderBy, dir, limit})
  function deepMerge(a, b) {
    const out = (a && typeof a === 'object' && !Array.isArray(a)) ? Object.assign({}, a) : {};
    for (const k of Object.keys(b)) {
      const v = b[k];
      if (v && typeof v === 'object' && !Array.isArray(v) && out[k] && typeof out[k] === 'object' && !Array.isArray(out[k])) out[k] = deepMerge(out[k], v);
      else out[k] = v;
    }
    return out;
  }
  M.deepMerge = deepMerge;

  function cloudBackend(db, onStatus) {
    const queues = {};
    const enqueue = (path, fn) => { const q = (queues[path] || Promise.resolve()).catch(() => {}).then(fn); queues[path] = q; return q; };
    const retry = async fn => { try { return await fn(); } catch (e) { if (e && e.code === 'unavailable') { await new Promise(r => setTimeout(r, 400 + Math.random() * 600)); return fn(); } throw e; } };
    return {
      kind: 'db',
      subColl(name, cb) {
        let timer = setTimeout(() => onStatus('slow'), 10000);
        return db.collection(name).onSnapshot(snap => {
          if (!snap.metadata.fromCache) { clearTimeout(timer); onStatus('ok'); }
          const map = {}; snap.docs.forEach(d => { if (d.exists) map[d.id] = d.data(); });
          cb(map);
        }, e => { clearTimeout(timer); onStatus('error', e); });
      },
      subDoc(path, cb) {
        return db.doc(path).onSnapshot(s => cb(s.exists ? s.data() : null), e => onStatus('error', e));
      },
      set: (path, data) => enqueue(path, () => retry(() => db.doc(path).set(data))),
      update: (path, data) => enqueue(path, () => retry(() => db.doc(path).update(data))),
      del: path => enqueue(path, () => retry(() => db.doc(path).delete())),
      get: async path => { const s = await db.doc(path).get(); return s.exists ? s.data() : null; },
      async query(coll, o) {
        let q = db.collection(coll); if (o && o.orderBy) q = q.orderBy(o.orderBy, o.dir || 'asc'); if (o && o.limit) q = q.limit(o.limit);
        const s = await q.get(); return s.docs.map(d => Object.assign({ _id: d.id }, d.data()));
      }
    };
  }

  function localBackend() {
    const KEY = window.__WOMIS_KEY || 'womis-local-v1';
    let store = {};
    try { store = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { store = {}; }
    const subs = [];
    const save = () => { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { M.toast && M.toast('Browser storage full or blocked — data kept for this visit only', 'bad'); } };
    const emit = () => subs.forEach(s => s());
    const collOf = path => path.split('/').slice(0, -1).join('/');
    return {
      kind: 'local',
      subColl(name, cb) { const f = () => { const map = {}; Object.keys(store).forEach(p => { if (collOf(p) === name) map[p.split('/').pop()] = store[p]; }); cb(map); }; subs.push(f); f(); return () => {}; },
      subDoc(path, cb) { const f = () => cb(store[path] ? M.clone(store[path]) : null); subs.push(f); f(); return () => {}; },
      async set(path, data) { store[path] = M.clone(data); save(); emit(); },
      async update(path, data) { if (!store[path]) throw { code: 'invalid_argument', message: 'missing' }; store[path] = deepMerge(store[path], M.clone(data)); save(); emit(); },
      async del(path) { delete store[path]; save(); emit(); },
      async get(path) { return store[path] ? M.clone(store[path]) : null; },
      async query(coll, o) {
        let rows = Object.keys(store).filter(p => collOf(p) === coll).map(p => Object.assign({ _id: p.split('/').pop() }, M.clone(store[p])));
        if (o && o.orderBy) rows.sort((a, b) => (a[o.orderBy] > b[o.orderBy] ? 1 : -1) * (o.dir === 'desc' ? -1 : 1));
        if (o && o.limit) rows = rows.slice(0, o.limit);
        return rows;
      }
    };
  }

  // ---------- data access API ----------
  const DB = M.DB = { be: null };
  let changeTimer = null;
  const seen = new Set(); let gateOpen = false;
  setTimeout(() => { gateOpen = true; changed(); }, 10000);
  const changed = (src) => {
    if (src) seen.add(src);
    if (!gateOpen && seen.size < 5) return; // wait until every subscription has answered once
    gateOpen = true;
    clearTimeout(changeTimer); changeTimer = setTimeout(() => { M.C.reindex(); M.onData && M.onData(); }, 60);
  };

  DB.start = async function () {
    let db = null, user = null;
    try {
      if (window.claude && window.claude.use) {
        [db, user] = await Promise.all([window.claude.use('db'), window.claude.use('user')]);
      }
    } catch (e) { db = null; }
    const status = (s, e) => { M.onConn && M.onConn(s, e); };
    if (db) { DB.be = cloudBackend(db, status); M.S.mode = 'db'; } else { DB.be = localBackend(); M.S.mode = 'local'; }
    DB.user = user;
    if (user) {
      try {
        const [id, owner, w] = await Promise.all([user.id(), user.isOwner(), user.can ? user.can('data.write') : null]);
        M.S.me.id = id || 'anon'; M.S.me.claudeId = M.S.me.id; M.S.me.isOwner = !!owner; M.S.me.canWrite = w !== false;
        try { const me = await user.me(); if (me && me.name) M.S.names[M.S.me.id] = me.name; } catch (e) { }
      } catch (e) { }
    } else { M.S.me.isOwner = true; }
    DB.be.subColl('wo', m => { M.S.woRaw = m; M.S.wo = M.expandWO(m); changed('wo'); });
    DB.be.subColl('sheet', m => { M.S.sheets = m; changed('sheet'); });
    DB.be.subDoc('config/settings', d => { M.S.settings = Object.assign(M.clone(M.DEFAULT_SETTINGS), d || {}); M.S.settings.thresholds = Object.assign({}, M.DEFAULT_SETTINGS.thresholds, (d && d.thresholds) || {}); changed('settings'); });
    DB.be.subDoc('config/roles', d => { M.S.roles = d && d.users ? d : { users: {} }; M.resolveRole(); changed('roles'); });
    DB.be.subColl('logins', m => { M.S.logins = m; M.S.loginsLoaded = true; M.resolveRole(); changed('logins'); });
  };

  // Everyone signs in with a User ID and password created in this app (Users & Settings). The Super Admin is created once.
  M.resolveRole = function () {
    const me = M.S.me, acc = M.auth && M.auth.current();
    if (!me.claudeId) me.claudeId = me.id;
    if (acc) { me.id = 'login:' + acc.key; me.role = acc.role; me.login = acc; me.isSuper = !!acc.super; }
    else { me.id = me.claudeId; me.role = 'locked'; me.login = null; me.isSuper = false; }
  };

  M.names = async function (ids) {
    ids = [...new Set(ids.filter(i => i && !(i in M.S.names)))];
    if (!ids.length || !DB.user || !DB.user.profiles) return;
    try { const ps = await DB.user.profiles(ids); ids.forEach(i => { M.S.names[i] = (ps[i] && ps[i].name) || ''; }); } catch (e) { }
  };
  M.nameOf = id => {
    if (!id) return '';
    if (id === 'local') return 'Local user';
    if (String(id).startsWith('login:')) { const k = String(id).slice(6), L = M.S.logins || {}; const a = L[k] || Object.values(L).find(x => (x.formerKeys || []).includes(k)); return a ? (a.name || a.userId) : k; }
    return M.S.names[id] || (M.S.roles.users[id] && M.S.roles.users[id].label) || ('User ' + String(id).slice(0, 6));
  };

  // write helpers with audit
  const sheetId = (woId, ym) => woId + '_' + ym;
  M.sheetId = sheetId;

  // merge into an existing month sheet; create it only when it does not exist yet (never overwrite other days)
  async function upsert(path, patch, full) {
    try { await DB.be.update(path, patch); }
    catch (e) {
      if (!e || e.code !== 'invalid_argument') throw e;
      const cur = await DB.be.get(path);
      if (cur) throw e; // exists, so the refusal was about access, not absence
      await DB.be.set(path, full);
    }
  }
  DB.saveWO = async function (wo, before) {
    if (wo.parentId) { // an extra item: write its fields back into the parent work order
      const raw = M.S.woRaw[wo.parentId]; if (!raw) throw { code: 'invalid_argument', message: 'Parent work order not found' };
      const p = M.clone(raw), it = (p.items || []).find(i => i.id === wo.itemId);
      if (!it) throw { code: 'invalid_argument', message: 'Item not found' };
      M.ITEM_FIELDS.forEach(k => { if (k === 'desc') { if ('itemDesc' in wo) it.desc = wo.itemDesc; } else if (k in wo) it[k] = wo[k]; });
      return DB.saveWO(p, raw);
    }
    const isNew = !wo.id; if (isNew) wo.id = M.uid(); // the caller's object receives the new id
    wo = Object.assign({}, wo); ['itemNo', 'itemCount', 'parentId', 'itemId', 'itemDesc'].forEach(k => delete wo[k]);
    if (Array.isArray(wo.items)) wo.items = wo.items.map(it => Object.assign({}, it, { value: M.r2(M.num(it.qty) * M.num(it.rate)) }));
    if (before) { before = Object.assign({}, before); ['itemNo', 'itemCount', 'itemDesc'].forEach(k => delete before[k]); }
    const now = Date.now(), me = M.S.me.id;
    if (isNew) { wo.createdBy = me; wo.createdAt = now; }
    wo.updatedBy = me; wo.updatedAt = now;
    wo.value = M.r2(M.num(wo.qty) * M.num(wo.rate));
    await DB.be.set('wo/' + wo.id, wo);
    await M.audit(before ? 'Modified' : 'Created', 'Work Order', wo.woNo, M.diff(before || {}, wo, ['updatedAt', 'updatedBy', 'createdAt', 'createdBy']));
  };
  DB.deleteWO = async function (wo) {
    await DB.be.del('wo/' + wo.id);
    await M.audit('Deleted', 'Work Order', wo.woNo, [{ f: 'record', b: wo.woNo + ' ' + wo.name, a: '' }]);
  };
  DB.saveDay = async function (woId, date, day) {
    const ym = M.ym(date), id = sheetId(woId, ym), ex = M.S.sheets[id];
    const before = ex && ex.days && ex.days[date] || null;
    if (day) { day.by = M.S.me.id; day.at = Date.now(); }
    await upsert('sheet/' + id, { days: { [date]: day } }, { woId, month: ym, days: { [date]: day } });
    const wo = M.S.wo[woId];
    await M.audit(before ? (day ? 'Modified' : 'Deleted') : 'Created', 'Daily Entry', (wo ? wo.woNo : woId) + ' · ' + M.fd(date), M.diff(before || {}, day || {}, ['by', 'at']));
  };
  DB.saveMonth = async function (woId, ym, meta) {
    const id = sheetId(woId, ym), ex = M.S.sheets[id];
    const before = {}; if (ex) Object.keys(meta).forEach(k => before[k] = ex[k]);
    await upsert('sheet/' + id, meta, Object.assign({ woId, month: ym, days: {} }, meta));
    const wo = M.S.wo[woId];
    await M.audit('Modified', 'Monthly Data', (wo ? wo.woNo : woId) + ' · ' + M.ml(ym), M.diff(before, meta, []));
  };
  DB.saveSettings = async function (s) {
    const before = M.clone(M.S.settings);
    await DB.be.set('config/settings', s);
    await M.audit('Modified', 'Settings', 'Settings', M.diff(before, s, []));
  };
  DB.saveRoles = async function (r, note) {
    await DB.be.set('config/roles', r);
    await M.audit('Modified', 'User Access', note || 'Roles', []);
  };

  // ---------- audit trail ----------
  M.diff = function (a, b, skip) {
    const out = [], keys = new Set([...Object.keys(a || {}), ...Object.keys(b || {})]);
    keys.forEach(k => {
      if (skip && skip.includes(k)) return;
      const va = a ? a[k] : undefined, vb = b ? b[k] : undefined;
      const sa = va == null ? '' : typeof va === 'object' ? JSON.stringify(va) : String(va);
      const sb = vb == null ? '' : typeof vb === 'object' ? JSON.stringify(vb) : String(vb);
      if (sa !== sb) out.push({ f: k, b: sa.slice(0, 400), a: sb.slice(0, 400) });
    });
    return out;
  };
  let auditCache = null; // {path, data}
  M.audit = async function (action, entity, key, changes) {
    if (!changes.length && action === 'Modified') return;
    try {
      const date = M.today(), me = M.S.me.id;
      const path = 'audit/' + date + '_' + me;
      if (!auditCache || auditCache.path !== path) {
        const ex = await DB.be.get(path);
        auditCache = { path, data: ex || { date, by: me, entries: [] } };
      }
      const d = auditCache.data;
      d.entries.push({ at: Date.now(), by: me, action, entity, key, ch: changes.slice(0, 40) });
      if (JSON.stringify(d).length > 230000) d.entries = d.entries.slice(-300);
      await DB.be.set(path, d);
    } catch (e) { console.warn('audit failed', e); }
  };

  // ---------- permissions ----------
  M.ROLES = { locked: 'Not signed in', admin: 'Administrator', mgmt: 'Management', pm: 'Project Manager', site: 'Site In-charge', mis: 'MIS Executive', none: 'No access' };
  // work order access set on the user's ID (Users & Settings): 'all' (or not set) or a list of work order ids
  M.accessList = () => { const a = M.S.me.login; return a && !a.super && Array.isArray(a.woAccess) ? a.woAccess : null; };
  M.inAccess = wo => { const L = M.accessList(); return !L || !wo || L.includes(wo.parentId || wo.id); };
  const assigned = (wo, key) => !!wo && ((Array.isArray(wo[key]) && wo[key].includes(M.S.me.id)) || (Array.isArray(M.S.woRaw[wo.parentId || '']?.[key]) && M.S.woRaw[wo.parentId][key].includes(M.S.me.id)) || (!!M.accessList() && M.inAccess(wo)));
  M.can = function (action, wo) {
    const r = M.S.me.role;
    if (r === 'none' || r === 'locked') return false;
    if (!M.S.me.canWrite && !['view', 'export'].includes(action)) return false;
    if (wo && action !== 'createWO' && !M.inAccess(wo)) return false; // outside this user's work order access
    if (action === 'export' && M.S.me.login && !M.S.me.login.super && M.S.me.login.canExport === false) return false;
    if (r === 'admin') return true;
    switch (action) {
      case 'view': return true;
      case 'export': return r !== 'site' && !(M.S.me.login && M.S.me.login.canExport === false);
      case 'createWO': return r === 'pm';
      case 'editWO': case 'penaltyRule': case 'monthTarget': return r === 'pm' && assigned(wo, 'pmIds');
      case 'editDay': return r === 'mis' || (r === 'pm' && assigned(wo, 'pmIds')) || (r === 'site' && assigned(wo, 'siteIds'));
      case 'certAdj': return r === 'mis' || (r === 'pm' && assigned(wo, 'pmIds'));
      case 'actualPenalty': return r === 'mis' || (r === 'pm' && assigned(wo, 'pmIds'));
      default: return false; // approvePenalty, settings, users, restore, deleteWO
    }
  };
  // uploaded files (work order copies): stored with the artifact's asset store; null when this view cannot upload
  M.assetStore = async function () {
    if (M._assets !== undefined) return M._assets;
    try { M._assets = window.claude && window.claude.use ? await window.claude.use('assets') : null; } catch (e) { M._assets = null; }
    return M._assets;
  };
  M.attUrl = a => a && a.id ? (a.url && /^(https:\/\/|\/_blob\/|blob:)/.test(a.url) ? a.url : '/_blob/' + a.id) : '#';
  M.visibleWO = function (wo) {
    const r = M.S.me.role;
    if (!M.inAccess(wo)) return false;
    if (r === 'pm') return assigned(wo, 'pmIds');
    if (r === 'site') return assigned(wo, 'siteIds');
    return r !== 'none' && r !== 'locked';
  };

  // ---------- calculation engine ----------
  const C = M.C = { idx: {} };
  C.EQUIP_STATUS = ['Running', 'Idle', 'Breakdown', 'Scrap'];
  C.EQST = { Running: 'run', Idle: 'idle', Breakdown: 'bd', Scrap: 'scrap' };
  // manpower: one line per employee
  C.MP_CATS = ['Unskilled', 'Skilled', 'Semi Skilled', 'High Skilled'];
  C.MP_CATK = { 'Unskilled': 'unskilled', 'Skilled': 'skilled', 'Semi Skilled': 'semiSkilled', 'High Skilled': 'highSkilled' };
  C.DESIGS = ['Operator', 'Supervisor', 'Drivers', 'Helper', 'Manager'];
  C.DESIGK = { Operator: 'operators', Supervisor: 'supervisors', Operators: 'operators', Supervisors: 'supervisors', Drivers: 'drivers', Helper: 'helpers', Manager: 'managers' };
  C.ATT = ['Present', 'Absent', 'Half day'];
  C.OT_CATS = ['Normal OT', 'P+1', 'P+2', 'P+3', 'P+4', 'P+5', 'P+6', 'P+7', 'P+8'];
  C.isEmpLine = m => !!m && ('emp' in m || 'desig' in m || 'pass' in m);
  // OT hours from the OT category: "P+n" = n hours; "Normal OT" = hours set in Users & Settings (default 0); other manual text: first number found
  C.otHours = cat => {
    const s = String(cat || '').trim(); if (!s) return 0;
    const m = s.match(/^p\s*\+\s*(\d+(?:\.\d+)?)/i); if (m) return +m[1];
    if (/^normal\s*ot$/i.test(s)) return M.num(M.S.settings.normalOtHours);
    const n = s.match(/(\d+(?:\.\d+)?)/); return n ? +n[1] : 0;
  };
  // equipment lines of a day: from the diesel register, or from older separate equipment entries
  C.eqLines = day => {
    if (!day) return [];
    if ((day.equip || []).length) return day.equip.map(e => ({ name: e.name, number: e.number, status: M.num(e.breakdown) ? 'Breakdown' : M.num(e.running) ? 'Running' : M.num(e.idle) ? 'Idle' : M.num(e.scrap) ? 'Scrap' : '', remarks: e.reason || e.remarks || '' }));
    return (day.diesel || []).map(d => ({ name: d.name || d.equipment || '', number: d.number || '', status: d.status || '', litres: M.num(d.litres), remarks: d.remarks || '' }));
  };
  C.dayAgg = function (day) {
    const a = { prod: 0, cert: 0, pend: 0, trucks: 0, truckCost: 0, dieselL: 0, dieselCost: 0, eqTotal: 0, run: 0, bd: 0, idle: 0, scrap: 0, eqHours: 0, mp: 0, skilled: 0, unskilled: 0, semiSkilled: 0, highSkilled: 0, present: 0, absent: 0, halfDay: 0, attPending: 0, operators: 0, supervisors: 0, drivers: 0, helpers: 0, managers: 0, otPersons: 0, otHours: 0, otLegP: 0, otLegH: 0, otCost: 0, hasProd: false, hasEq: false, hasMp: false, nowork: false };
    if (!day) return a;
    a.nowork = !!day.nowork;
    (day.prod || []).forEach(p => { if (p.qty !== '' && p.qty != null) a.hasProd = true; a.prod += M.num(p.qty); a.cert += M.num(p.cert); });
    a.pend = a.prod - a.cert;
    (day.trucks || []).forEach(t => { a.trucks += M.num(t.count); a.truckCost += M.num(t.count || 1) * M.num(t.rate) * M.num(t.units); });
    const fromDiesel = !(day.equip || []).length; // equipment status now comes from the diesel register (one line per equipment)
    (day.diesel || []).forEach(d => {
      a.dieselL += M.num(d.litres); a.dieselCost += M.num(d.litres) * M.num(d.rate);
      const k = C.EQST[d.status];
      if (fromDiesel && (k || d.name || d.equipment)) { a.hasEq = true; a.eqTotal++; if (k) a[k]++; }
    });
    (day.equip || []).forEach(e => { a.hasEq = true; a.eqTotal += M.num(e.total); a.run += M.num(e.running); a.bd += M.num(e.breakdown); a.idle += M.num(e.idle); a.scrap += M.num(e.scrap); a.eqHours += M.num(e.hours); });
    (day.manpower || []).concat(day.mpLegacy || []).forEach(m => {
      a.hasMp = true;
      if (C.isEmpLine(m)) { // one line per employee; manpower counts attendance (Present 1, Half day 0.5, Absent 0)
        if (m._carried) { a.attPending++; const ck0 = C.MP_CATK[m.cat]; if (ck0) a[ck0]++; const dk0 = C.DESIGK[m.desig]; if (dk0) a[dk0]++; return; } // carried forward, attendance not yet entered
        const att = m.att || 'Present';
        if (att === 'Absent') { a.absent++; return; }
        if (att === 'Half day') { a.halfDay++; a.mp += 0.5; } else { a.present++; a.mp += 1; }
        const ck = C.MP_CATK[m.cat]; if (ck) a[ck]++;
        const dk = C.DESIGK[m.desig]; if (dk) a[dk]++;
        if (m.ot === 'Yes') { a.otPersons += 1; a.otHours += C.otHours(m.otCat); }
      } else { // older entries: head counts by category
        const v = ['skilled', 'unskilled', 'operators', 'supervisors', 'drivers'].map(k => { a[k] += M.num(m[k]); return M.num(m[k]); });
        a.mp += v.reduce((x, y) => x + y, 0);
      }
    });
    (day.overtime || []).forEach(o => { const p = M.num(o.persons), h = p * M.num(o.hours); a.otPersons += p; a.otHours += h; a.otLegP += p; a.otLegH += h; a.otCost += h * M.num(o.rate); });
    return a;
  };
  C.mpLines = day => day ? (day.manpower || []).concat(day.mpLegacy || []) : [];
  // Manpower for every day of a work order: a day uses its own saved employee list; a day without one (saved or not)
  // automatically shows the latest earlier saved list, exactly as it was, until someone saves a change.
  // Not carried into "no work" days, days saved with an empty list, off days, or beyond today / the completion date.
  C.mpDays = function (woId, from, to) {
    const w = M.S.wo[woId]; if (!w || !w.start) return [];
    const today = M.today(); from = from && from > w.start ? from : w.start; to = !to || to > today ? today : to; if (w.end && w.end < to) to = w.end;
    if (from > to) return [];
    const saved = C.idx[woId] || [], byDate = {}; saved.forEach(r => byDate[r.date] = r);
    const src = saved.filter(r => !r.day.nowork && C.mpLines(r.day).length);
    const dates = new Set(C.expectedDates(w, from, to)); saved.forEach(r => { if (r.date >= from && r.date <= to) dates.add(r.date); });
    const out = []; let k = -1;
    [...dates].sort().forEach(d => {
      while (k + 1 < src.length && src[k + 1].date <= d) k++;
      const own = byDate[d];
      if (own && own.day.nowork) return; // a saved day without employees also gets the crew carried forward
      if (own && C.mpLines(own.day).length) { out.push({ date: d, lines: C.mpLines(own.day), from: null }); return; }
      // carried forward: employee name, safety pass, category and designation stay; attendance, OT and remarks are entered manually each day
      if (k >= 0) out.push({ date: d, lines: C.mpLines(src[k].day).map(m => C.isEmpLine(m) ? { emp: m.emp || '', pass: m.pass || '', cat: m.cat || '', desig: m.desig || '', att: '', ot: '', otCat: '', remarks: '', _carried: true } : m), from: src[k].date });
    });
    return out;
  };
  C.mpOn = (woId, date) => C.mpDays(woId, date, date)[0] || null;
  // Equipment (diesel register lines) is carried forward the same way: name, number, status and remarks stay as last saved
  // on every later day until changed. Diesel litres are never carried — they are entered manually each day.
  C.eqNamed = day => C.eqLines(day).filter(e => (e.name || '').trim() || (e.number || '').trim());
  C.eqDays = function (woId, from, to) {
    const w = M.S.wo[woId]; if (!w || !w.start) return [];
    const today = M.today(); from = from && from > w.start ? from : w.start; to = !to || to > today ? today : to; if (w.end && w.end < to) to = w.end;
    if (from > to) return [];
    const saved = C.idx[woId] || [], byDate = {}; saved.forEach(r => byDate[r.date] = r);
    const src = saved.filter(r => !r.day.nowork && C.eqNamed(r.day).length);
    const dates = new Set(C.expectedDates(w, from, to)); saved.forEach(r => { if (r.date >= from && r.date <= to) dates.add(r.date); });
    const out = []; let k = -1;
    [...dates].sort().forEach(d => {
      while (k + 1 < src.length && src[k + 1].date <= d) k++;
      const own = byDate[d];
      if (own && own.day.nowork) return;
      if (own && C.eqNamed(own.day).length) { out.push({ date: d, lines: C.eqNamed(own.day), from: null }); return; }
      if (k >= 0) out.push({ date: d, lines: C.eqNamed(src[k].day).map(e => Object.assign({}, e, { litres: 0 })), from: src[k].date });
    });
    return out;
  };
  C.eqCount = L => ({ total: L.length, run: L.filter(e => e.status === 'Running').length, idle: L.filter(e => e.status === 'Idle').length, bd: L.filter(e => e.status === 'Breakdown').length, scrap: L.filter(e => e.status === 'Scrap').length });
  C.eqOn = (woId, date) => C.eqDays(woId, date, date)[0] || null;
  C.dayStatus = function (day, a) {
    if (!day) return 'Pending';
    if (a.nowork) return 'Updated';
    if (!a.hasProd) return 'Pending';
    if (a.cert < a.prod - 1e-9) return 'Awaiting Certification';
    if (!a.hasEq || !a.hasMp) return 'Partially Updated';
    return 'Updated';
  };
  C.reindex = function () {
    const idx = {};
    Object.keys(M.S.wo).forEach(id => idx[id] = []);
    Object.values(M.S.sheets).forEach(sh => {
      if (!sh || !idx[sh.woId] || !sh.days) return;
      Object.keys(sh.days).forEach(date => {
        const day = sh.days[date]; if (!day) return;
        const a = C.dayAgg(day);
        idx[sh.woId].push({ date, day, a, st: C.dayStatus(day, a) });
      });
    });
    Object.values(idx).forEach(arr => arr.sort((x, y) => x.date < y.date ? -1 : 1));
    C.idx = idx;
    Object.keys(idx).forEach(id => { let lastE = null; idx[id].forEach(r => { if (r.day.nowork) return; if (C.eqNamed(r.day).length) lastE = r; else if (lastE && !r.a.hasEq) { r.a.hasEq = true; r.a.eqCarried = lastE.date; r.st = C.dayStatus(r.day, r.a); } }); });
    Object.keys(idx).forEach(id => { let last = null; idx[id].forEach(r => { if (C.mpLines(r.day).length && !r.day.nowork) last = r; else if (last && !r.day.nowork && !r.day.mpNone && !r.a.hasMp) { r.a.hasMp = true; r.a.mpCarried = last.date; r.st = C.dayStatus(r.day, r.a); } }); });
  };
  C.days = (woId, from, to) => (C.idx[woId] || []).filter(r => (!from || r.date >= from) && (!to || r.date <= to));
  C.dayOf = (woId, date) => { const sh = M.S.sheets[sheetId(woId, M.ym(date))]; return sh && sh.days ? sh.days[date] || null : null; };
  const FLOW = ['prod', 'cert', 'pend', 'trucks', 'truckCost', 'dieselL', 'dieselCost', 'eqHours', 'otPersons', 'otHours', 'otCost'];
  C.agg = function (woId, from, to) {
    const rows = C.days(woId, from, to);
    const t = { days: rows.length, mpDays: 0, mpSum: 0, eqDays: 0, run: 0, bd: 0, idle: 0, scrap: 0, eqTotal: 0, mp: 0, runAvg: 0, bdAvg: 0, idleAvg: 0, scrapAvg: 0, mpAvg: 0, lastDate: null, notes: [] };
    FLOW.forEach(k => t[k] = 0);
    let lastEq = null, lastMp = null; const sums = { run: 0, bd: 0, idle: 0, scrap: 0 };
    rows.forEach(r => {
      FLOW.forEach(k => t[k] += r.a[k]);
      if (r.a.hasEq) { lastEq = r.a; t.eqDays++; sums.run += r.a.run; sums.bd += r.a.bd; sums.idle += r.a.idle; sums.scrap += r.a.scrap; }
      if (r.a.hasMp) { lastMp = r.a; t.mpDays++; t.mpSum += r.a.mp; }
      if (r.a.hasProd) t.lastDate = r.date;
      if (r.day.notes) t.notes.push(r.day.notes);
    });
    if (lastEq) { t.run = lastEq.run; t.bd = lastEq.bd; t.idle = lastEq.idle; t.scrap = lastEq.scrap; t.eqTotal = lastEq.eqTotal; }
    // equipment status includes days that carry the equipment list forward automatically
    const ed = C.eqDays(woId, from, to);
    if (ed.length) {
      t.eqDays = ed.length; sums.run = sums.bd = sums.idle = sums.scrap = 0;
      ed.forEach(x => { const c = C.eqCount(x.lines); sums.run += c.run; sums.bd += c.bd; sums.idle += c.idle; sums.scrap += c.scrap; });
      const c = C.eqCount(ed[ed.length - 1].lines); t.run = c.run; t.bd = c.bd; t.idle = c.idle; t.scrap = c.scrap; t.eqTotal = c.total;
    }
    // manpower and OT include days that carry the crew forward automatically
    const md = C.mpDays(woId, from, to);
    t.mpDays = md.length; t.mpSum = 0; t.otPersons = rows.reduce((x, r) => x + r.a.otLegP, 0); t.otHours = rows.reduce((x, r) => x + r.a.otLegH, 0);
    md.forEach(x => { const g = C.dayAgg({ manpower: x.lines }); t.mpSum += g.mp; t.otPersons += g.otPersons; t.otHours += g.otHours; });
    t.mp = md.length ? C.dayAgg({ manpower: md[md.length - 1].lines }).mp : (lastMp ? lastMp.mp : 0);
    if (t.eqDays) { t.runAvg = sums.run / t.eqDays; t.bdAvg = sums.bd / t.eqDays; t.idleAvg = sums.idle / t.eqDays; t.scrapAvg = sums.scrap / t.eqDays; }
    if (t.mpDays) t.mpAvg = t.mpSum / t.mpDays;
    return t;
  };
  C.cum = (woId, to) => C.days(woId, null, to).reduce((s, r) => s + r.a.prod, 0);
  C.cumCert = (woId, to) => C.days(woId, null, to).reduce((s, r) => s + r.a.cert, 0);
  C.targets = function (wo, ym) {
    const sh = M.S.sheets[sheetId(wo.id, ym)] || {};
    const has = v => v !== '' && v != null;
    return { mgmt: has(sh.mgmtTarget) ? M.num(sh.mgmtTarget) : M.num(wo.mgmtTarget), min: has(sh.minTarget) ? M.num(sh.minTarget) : M.num(wo.minTarget), overridden: has(sh.mgmtTarget) || has(sh.minTarget), sheet: sh };
  };
  C.woMonths = function (wo, from, to) { // months of the WO's duration within [from,to]
    if (!wo.start) return [];
    const f = from > wo.start ? from : wo.start;
    const e = wo.end && wo.end < to ? wo.end : to;
    return f <= e ? M.monthsIn(f, e) : [];
  };
  // status: G green, Y yellow, R red, B blue
  C.monthStatus = function (actual, t, ym) {
    const today = M.today(), cur = M.ym(today);
    if (!t.mgmt && !t.min) return { c: 'B', l: 'No target' };
    if (ym > cur) return { c: 'B', l: 'Not due' };
    if (ym === cur) {
      const f = M.num(today.slice(8)) / M.dim(ym);
      if (actual >= t.mgmt * f) return { c: 'G', l: 'On target' };
      if (actual >= t.min * f) return { c: 'B', l: 'On track' };
      return { c: 'Y', l: 'Needs attention' };
    }
    if (actual >= t.mgmt) return { c: 'G', l: 'Achieved' };
    if (actual >= t.min) return { c: 'Y', l: 'Below target' };
    return { c: 'R', l: 'Below minimum' };
  };
  C.PENALTY_TYPES = { none: 'Not configured', unit: 'Rate per unit of shortfall', pctval: '% of shortfall value (shortfall × WO rate)', fixed: 'Fixed amount per month below minimum' };
  C.penalty = function (wo, ym, actual, t) {
    const rule = wo.penaltyRule || { type: 'none' };
    const today = M.today(), cur = M.ym(today);
    let basis = actual, projected = false;
    if (ym === cur) { const el = M.num(today.slice(8)); basis = el ? actual / el * M.dim(ym) : 0; projected = true; }
    if (ym > cur) return { shortfall: 0, potential: 0, configured: rule.type !== 'none', approved: !!rule.approved, projected: false, formula: C.ruleText(rule, wo) };
    const shortfall = Math.max(0, t.min - basis);
    let potential = 0;
    const active = rule.type && rule.type !== 'none' && rule.approved;
    if (active && shortfall > 0) {
      if (rule.type === 'unit') potential = shortfall * M.num(rule.rate);
      else if (rule.type === 'pctval') potential = shortfall * M.num(wo.rate) * M.num(rule.pct) / 100;
      else if (rule.type === 'fixed') potential = M.num(rule.fixed);
      if (M.num(rule.cap) > 0) potential = Math.min(potential, M.num(rule.cap));
    }
    return { shortfall, potential, configured: rule.type && rule.type !== 'none', approved: !!rule.approved, projected, formula: C.ruleText(rule, wo) };
  };
  C.ruleText = function (r, wo) {
    if (!r || !r.type || r.type === 'none') return 'Not configured';
    let s = r.type === 'unit' ? 'Shortfall × ₹' + M.fq(M.num(r.rate)) + '/' + (wo.uom || 'unit')
      : r.type === 'pctval' ? 'Shortfall × WO rate × ' + M.fq(M.num(r.pct)) + '%'
        : '₹' + M.fq(M.num(r.fixed)) + ' per month below minimum';
    if (M.num(r.cap) > 0) s += ', capped at ₹' + M.fq(M.num(r.cap));
    return s + (r.approved ? '' : ' (awaiting approval)');
  };
  C.expectedDates = function (wo, from, to) {
    if (!wo.start || wo.status === 'Not Started') return [];
    const today = M.today();
    let f = from && from > wo.start ? from : wo.start;
    let e = to && to < today ? to : today;
    if (wo.end && wo.end < e) e = wo.end;
    if (f > e) return [];
    const off = M.S.settings.offDays || [];
    return M.datesIn(f, e).filter(d => !off.includes(M.weekday(d)));
  };

  // ---------- filters & period ----------
  M.period = function () {
    const f = M.S.filter, s = M.S.settings, today = M.today();
    if (f.fy == null) f.fy = M.fyOf(today, s.fyStart);
    switch (f.mode) {
      case 'fy': { const pm = String(s.fyStart).padStart(2, '0'); const from = f.fy + '-' + pm + '-01'; const to = M.addDays(M.addMonths(f.fy + '-' + pm, 12) + '-01', -1); return { from, to, label: M.fyLabel(f.fy) }; }
      case 'cy': return { from: f.cy + '-01-01', to: f.cy + '-12-31', label: 'Calendar year ' + f.cy };
      case 'range': { const a = f.from || today, b = f.to || today; return a <= b ? { from: a, to: b, label: M.fd(a) + ' to ' + M.fd(b) } : { from: b, to: a, label: M.fd(b) + ' to ' + M.fd(a) }; }
      case 'all': {
        let from = today, to = today;
        Object.values(M.S.wo).forEach(w => { if (w.start && w.start < from) from = w.start; if (w.end && w.end > to) to = w.end; });
        return { from, to, label: 'Inception to date' };
      }
      default: return { from: M.monthStart(f.month), to: M.monthEnd(f.month), label: M.ml(f.month) };
    }
  };
  M.woList = function (opts) {
    const f = M.S.filter, q = (f.q || '').trim().toLowerCase();
    return Object.values(M.S.wo).filter(w => {
      if (!M.visibleWO(w)) return false;
      if (opts && opts.all) return true;
      if (f.wo && w.id !== f.wo && w.parentId !== f.wo) return false;
      if (f.loc && w.location !== f.loc) return false;
      if (f.inch && w.inchargeName !== f.inch) return false;
      if (f.status && w.status !== f.status) return false;
      if (q && ![w.woNo, w.name, w.desc, w.location, w.inchargeName, w.client].join(' ').toLowerCase().includes(q)) return false;
      return true;
    }).sort((a, b) => String(a.woNo).localeCompare(String(b.woNo), undefined, { numeric: true }) || (a.itemNo || 1) - (b.itemNo || 1));
  };

  // ---------- rollups used by dashboard / reports ----------
  M.woSummary = function (wo, P) {
    const ag = C.agg(wo.id, P.from, P.to);
    const months = C.woMonths(wo, P.from, P.to);
    let mgmt = 0, min = 0, pot = 0, shortfallUnconfigured = 0;
    const today = M.today();
    months.forEach(ym => {
      const t = C.targets(wo, ym); mgmt += t.mgmt; min += t.min;
      const act = C.agg(wo.id, M.monthStart(ym), M.monthEnd(ym)).prod;
      const pn = C.penalty(wo, ym, act, t);
      if (pn.approved && pn.configured) pot += pn.potential; else if (pn.shortfall > 0) shortfallUnconfigured += pn.shortfall;
    });
    const cumTo = P.to < today ? P.to : today;
    const cum = C.cum(wo.id, cumTo), cumCert = C.cumCert(wo.id, cumTo);
    const qty = M.num(wo.qty), rate = M.num(wo.rate);
    const exp = C.expectedDates(wo, P.from, P.to);
    const missing = exp.filter(d => d < today && !C.dayOf(wo.id, d)).length;
    // targets due so far: full for closed months, pro-rata for the running month, none for future months
    const cur = M.ym(today); let mDue = 0, nDue = 0, open = false;
    months.forEach(ym => {
      const t = C.targets(wo, ym);
      if (ym < cur) { mDue += t.mgmt; nDue += t.min; }
      else if (ym === cur) { const fr = M.num(today.slice(8)) / M.dim(ym); mDue += t.mgmt * fr; nDue += t.min * fr; open = true; }
      else open = true;
    });
    let st;
    if (!months.length) st = { c: 'B', l: 'Not in period' };
    else if (!mDue && !nDue) st = { c: 'B', l: mgmt || min ? 'Not due' : 'No target' };
    else if (ag.prod >= mDue) st = { c: 'G', l: open ? 'On target' : 'Achieved' };
    else if (ag.prod >= nDue) st = open ? { c: 'B', l: 'On track' } : { c: 'Y', l: 'Below target' };
    else st = open ? { c: 'Y', l: 'Needs attention' } : { c: 'R', l: 'Below minimum' };
    if (wo.status === 'On Hold') st = { c: 'Y', l: 'On hold' };
    const remDays = wo.end ? M.diffDays(today, wo.end) : null;
    const elapsedPct = wo.start && wo.end ? Math.min(100, Math.max(0, M.diffDays(wo.start, today) / Math.max(1, M.diffDays(wo.start, wo.end)) * 100)) : null;
    return { wo, ag, mgmt, min, mDue, nDue, pot, shortfallUnconfigured, cum, cumCert, balance: qty - cum, progress: qty ? cum / qty * 100 : 0, elapsedPct, remDays, value: qty * rate, rate, missing, expected: exp.length, st, tPct: mgmt ? ag.prod / mgmt * 100 : null, mPct: min ? ag.prod / min * 100 : null };
  };

  M.monthRows = function (wos, P) {
    const rows = [];
    wos.forEach(wo => {
      C.woMonths(wo, P.from, P.to).forEach(ym => {
        const t = C.targets(wo, ym);
        const ag = C.agg(wo.id, M.monthStart(ym), M.monthEnd(ym));
        const cum = C.cum(wo.id, M.monthEnd(ym));
        const st = C.monthStatus(ag.prod, t, ym);
        const pn = C.penalty(wo, ym, ag.prod, t);
        rows.push({ wo, ym, t, ag, actual: ag.prod, cert: ag.cert, uncert: ag.prod - ag.cert, variance: ag.prod - t.mgmt, minVar: ag.prod - t.min, tPct: t.mgmt ? ag.prod / t.mgmt * 100 : null, mPct: t.min ? ag.prod / t.min * 100 : null, cum, balance: M.num(wo.qty) - cum, st, pn });
      });
    });
    return rows;
  };
})(window.M);
