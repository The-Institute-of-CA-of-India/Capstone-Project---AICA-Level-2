// Test double for the claude.ai runtime: db (Firestore-like), user, downloads
(function () {
  const store = {}; const subs = [];
  const cfg = window.__MOCK || { uid: 'owner1', owner: true };
  const deep = (a, b) => { const o = Object.assign({}, a); for (const k in b) { const v = b[k]; if (v && typeof v === 'object' && !Array.isArray(v) && o[k] && typeof o[k] === 'object' && !Array.isArray(o[k])) o[k] = deep(o[k], v); else o[k] = v; } return o; };
  const clone = o => JSON.parse(JSON.stringify(o));
  const segs = p => p.split('/');
  const emit = () => setTimeout(() => subs.forEach(f => f()), 5);
  const snapDoc = (id, d) => ({ id, exists: !!d, data: () => d ? clone(d) : undefined, metadata: { fromCache: false, hasPendingWrites: false } });
  function docRef(path) {
    if (segs(path).length % 2) throw new TypeError('doc path parity ' + path);
    return {
      id: segs(path).pop(), path,
      async get() { return snapDoc(this.id, store[path]); },
      async set(d) { if (JSON.stringify(d).length > 262144) throw { code: 'invalid_argument', message: 'too big' }; store[path] = clone(d); emit(); },
      async update(d) { if (!store[path]) throw { code: 'invalid_argument', message: 'no doc' }; store[path] = deep(store[path], clone(d)); emit(); },
      async delete() { delete store[path]; emit(); },
      onSnapshot(next) { const f = () => next(snapDoc(this.id, store[path])); subs.push(f); setTimeout(f, 10); return () => { }; },
      collection(c) { return collRef(path + '/' + c); }
    };
  }
  function collRef(path, q) {
    q = q || {};
    const list = () => { let r = Object.keys(store).filter(p => p.startsWith(path + '/') && segs(p).length === segs(path).length + 1).map(p => snapDoc(segs(p).pop(), store[p])); if (q.ob) r.sort((a, b) => (a.data()[q.ob] > b.data()[q.ob] ? 1 : -1) * (q.dir === 'desc' ? -1 : 1)); if (q.lim) r = r.slice(0, q.lim); return r; };
    const qs = () => { const docs = list(); return { docs, size: docs.length, empty: !docs.length, docChanges: () => [], metadata: { fromCache: false, hasPendingWrites: false } }; };
    return {
      path, doc: id => docRef(path + '/' + (id || Math.random().toString(36).slice(2))),
      orderBy: (f, d) => collRef(path, Object.assign({}, q, { ob: f, dir: d })), limit: n => collRef(path, Object.assign({}, q, { lim: n })), where: () => collRef(path, q),
      async get() { return qs(); },
      onSnapshot(next) { const f = () => next(qs()); subs.push(f); setTimeout(f, 10); return () => { }; }
    };
  }
  window.__store = store;
  window.__downloads = [];
  const db = { doc: docRef, collection: collRef };
  const user = { id: async () => cfg.uid, isOwner: async () => cfg.owner, can: async () => true, me: async () => ({ id: cfg.uid, name: cfg.name || 'Test Owner' }), profiles: async ids => Object.fromEntries(ids.map(i => [i, { name: 'Person ' + i }])), search: async q => [{ id: 'u-site', name: 'Ravi Site' }, { id: 'u-pm', name: 'Priya PM' }] };
  const downloads = { save: async ({ filename, data }) => { const b = data instanceof Blob ? data : new Blob([data]); const buf = await b.arrayBuffer(); let s = ''; const u = new Uint8Array(buf); for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]); window.__downloads.push({ filename, b64: btoa(s) }); return { status: 'saved' }; } };
  const sample = async (input) => { window.__lastSample = input; return { text: '• Cl. 20 – Poor housekeeping: penalty up to 2% of the total bill amount.\n• GTC 3.0 – LD 0.5% per week, maximum 5% of total order value.', truncated: false }; };
  let assetN = 0; const assets = { upload: async blob => { assetN++; return { id: 'asset' + assetN, url: URL.createObjectURL(blob), sizeBytes: blob.size, contentType: blob.type }; }, list: async () => ({ assets: [], usage: {} }), delete: async () => {} };
  window.claude = { use: async n => n === 'db' ? db : n === 'user' ? user : n === 'downloads' ? downloads : n === 'assets' ? assets : n === 'sample' ? sample : null };
})();
