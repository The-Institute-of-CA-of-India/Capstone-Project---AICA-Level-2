/* WO MIS — app login: User ID + password accounts (Super Admin creates them), PBKDF2-hashed, per-tab session */
'use strict';
(function (M) {
  const A = M.auth = { session: null, fails: 0, lockUntil: 0, ITER: 150000 };
  const b64 = buf => { const u = new Uint8Array(buf); let s = ''; for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]); return btoa(s); };
  const ub64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  A.hash = async (pw, saltB64, iter) => {
    const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(String(pw)), 'PBKDF2', false, ['deriveBits']);
    const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: ub64(saltB64), iterations: iter || A.ITER }, key, 256);
    return b64(bits);
  };
  A.newSalt = () => b64(crypto.getRandomValues(new Uint8Array(16)));
  A.key = uid => String(uid || '').trim().toLowerCase();
  A.accounts = () => M.S.logins || {};
  A.find = uid => A.accounts()[A.key(uid)] || null;
  A.hasAny = () => Object.keys(A.accounts()).length > 0;
  A.validateId = uid => /^[A-Za-z0-9._@+-]{3,40}$/.test(String(uid || '').trim()) ? '' : 'User ID must be 3–40 characters: letters, numbers and . _ - @ + only (no spaces).';
  A.validatePw = pw => String(pw || '').length >= 8 && /[A-Za-z]/.test(pw) && /\d/.test(pw) ? '' : 'Password must be at least 8 characters and contain letters and numbers.';
  A.makeAccount = async (uid, name, role, pw, extra) => {
    const salt = A.newSalt();
    return Object.assign({ userId: String(uid).trim(), key: A.key(uid), name: String(name || uid).trim(), role, active: true, salt, iter: A.ITER, hash: await A.hash(pw, salt, A.ITER), createdAt: Date.now(), createdBy: M.S.me.id }, extra || {});
  };
  A.save = async (acc, note) => { await M.DB.be.set('logins/' + acc.key, acc); await M.audit(note || 'Modified', 'Login account', acc.userId, [{ f: 'account', b: '', a: acc.userId + ' (' + (M.ROLES[acc.role] || acc.role) + ')' + (acc.active === false ? ' inactive' : '') }]); };
  A.remove = async acc => { await M.DB.be.del('logins/' + acc.key); await M.audit('Deleted', 'Login account', acc.userId, [{ f: 'account', b: acc.userId, a: '' }]); };
  A.setPassword = async (acc, pw, mustChange) => {
    const salt = A.newSalt();
    const n = Object.assign({}, acc, { salt, iter: A.ITER, hash: await A.hash(pw, salt, A.ITER), mustChange: !!mustChange, pwAt: Date.now() });
    await M.DB.be.set('logins/' + acc.key, n);
    await M.audit('Modified', 'Login account', acc.userId, [{ f: 'password', b: '••••', a: mustChange ? 'reset by ' + M.nameOf(M.S.me.id) : 'changed by user' }]);
    return n;
  };
  // rename a User ID: the account moves to the new ID with the same password; work order assignments follow; old ID still resolves in history
  A.rename = async (acc, newUid) => {
    const msg = A.validateId(newUid); if (msg) throw new Error(msg);
    const nk = A.key(newUid);
    if (nk === acc.key) { if (String(newUid).trim() !== acc.userId) { const n = Object.assign({}, acc, { userId: String(newUid).trim() }); await M.DB.be.set('logins/' + acc.key, n); return n; } return acc; }
    if (A.accounts()[nk]) throw new Error('User ID ' + String(newUid).trim() + ' already exists.');
    const n = Object.assign({}, acc, { userId: String(newUid).trim(), key: nk, formerKeys: (acc.formerKeys || []).concat([acc.key]), renamedAt: Date.now() });
    await M.DB.be.set('logins/' + nk, n);
    if (A.session && A.session.key === acc.key) { M.S.logins = Object.assign({}, M.S.logins, { [nk]: n }); A.start(n); }
    for (const w of Object.values(M.S.woRaw || {})) {
      const o = 'login:' + acc.key, nn = 'login:' + nk;
      if ((w.pmIds || []).includes(o) || (w.siteIds || []).includes(o)) { const c = M.clone(w); c.pmIds = (c.pmIds || []).map(x => x === o ? nn : x); c.siteIds = (c.siteIds || []).map(x => x === o ? nn : x); await M.DB.saveWO(c, w); }
    }
    await M.DB.be.del('logins/' + acc.key);
    await M.audit('Modified', 'Login account', n.userId, [{ f: 'User ID', b: acc.userId, a: n.userId }]);
    return n;
  };
  A.login = async (uid, pw) => {
    if (Date.now() < A.lockUntil) throw new Error('Too many wrong attempts. Try again in ' + Math.ceil((A.lockUntil - Date.now()) / 60000) + ' minute(s).');
    const acc = A.find(uid);
    const ok = !!acc && (await A.hash(pw, acc.salt, acc.iter)) === acc.hash;
    if (!ok || acc.active === false) {
      if (!ok) { A.fails++; if (A.fails >= 5) { A.lockUntil = Date.now() + 5 * 60000; A.fails = 0; } }
      throw new Error(ok ? 'This user ID is deactivated. Contact the Super Admin.' : 'Wrong user ID or password.');
    }
    A.fails = 0; A.start(acc);
    M.audit('Signed in', 'Login', acc.userId, [{ f: 'login', b: '', a: 'signed in' }]);
    return acc;
  };
  A.start = acc => { A.session = { key: acc.key, at: Date.now() }; try { sessionStorage.setItem('womis-session', JSON.stringify(A.session)); } catch (e) { } M.resolveRole(); };
  A.logout = () => { A.session = null; try { sessionStorage.removeItem('womis-session'); } catch (e) { } M.resolveRole(); M.refresh(); };
  A.restore = () => { try { const s = JSON.parse(sessionStorage.getItem('womis-session') || 'null'); if (s && s.key && Date.now() - s.at < 12 * 3600e3) A.session = s; } catch (e) { } };
  A.current = () => { const a = A.session ? A.accounts()[A.session.key] : null; return a && a.active !== false ? a : null; };
  A.restore();
})(window.M);
