// Runs inside the GST login page itself (MAIN world) only to NOTE what the portal answers to a login attempt,
// so the side panel can show it (e.g. "AUTH_xxxx Invalid username or password"). Never reads or stores any password.
(() => {
  const K = '__maaNet';
  const clean = (s) => String(s || '').replace(/\s+/g, ' ').slice(0, 160);
  const push = (s) => {
    try {
      const a = JSON.parse(sessionStorage.getItem(K) || '[]');
      a.push(new Date().toTimeString().slice(0, 8) + ' ' + s);
      sessionStorage.setItem(K, JSON.stringify(a.slice(-14)));
    } catch { /* ignore */ }
  };
  const watched = (u) => /authenticate|captcha|login/i.test(u);
  const info = (text) => {
    try { const j = JSON.parse(text); return ` code=${j.errorCode || j.successCode || ''} msg=${clean(j.message || j.errorMsg || j.error || '')}`; } catch { return ''; }
  };
  const O = XMLHttpRequest.prototype.open, S = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this.__maaU = String(u).split('?')[0]; this.__maaM = m; return O.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () {
    this.addEventListener('loadend', () => {
      if (watched(this.__maaU || '')) push(`${this.__maaM} ${this.__maaU} -> ${this.status}${/authenticate|login/i.test(this.__maaU) ? info(this.responseText) : ''}`);
    });
    return S.apply(this, arguments);
  };
  const F = window.fetch;
  if (F) window.fetch = function (input, init) {
    const u = String((input && input.url) || input).split('?')[0];
    const p = F.apply(this, arguments);
    if (watched(u)) p.then((r) => r.clone().text().then((t) => push(`${(init && init.method) || 'GET'} ${u} -> ${r.status}${/authenticate|login/i.test(u) ? info(t) : ''}`)).catch(() => {})).catch(() => {});
    return p;
  };
  window.addEventListener('beforeunload', () => push('page unloading'));
  const nav = performance.getEntriesByType('navigation')[0];
  push(`page load (${nav ? nav.type : '?'}) ${location.pathname} from ${(document.referrer || '').replace(/^https?:\/\/[^/]+/, '').replace(/[?#].*/, '') || '-'}`);
})();
