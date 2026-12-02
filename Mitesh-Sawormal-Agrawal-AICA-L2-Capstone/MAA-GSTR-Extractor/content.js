// Runs inside every *.gst.gov.in page. Stateless command handler: the dashboard
// (orchestrator) drives the flow step by step, so page navigations are harmless.
// The portal's markup changes now and then; all text/selector guesses live in
// the SEL block below so they are easy to recalibrate.
(() => {
  if (window.__gstExtLoaded) return;
  window.__gstExtLoaded = true;

  const SEL = {
    username: ['input[name="user_name"]', 'input[name="username"]', '#username'],
    password: ['input[name="user_pass"]', '#user_pass', 'input[type="password"]'],
    captcha: ['input[name="captcha"]', '#captcha'],
    fin: ['select[name="fin"]'],
    quarter: ['select[name="quarter"]'],
    mon: ['select[name="mon"]'],
    searchBtn: /^\s*search\s*$/i,
    tile: { '2B': /GSTR[\s-]*2B/i, '2A': /GSTR[\s-]*2A/i, '1': /GSTR[\s-]*1(?!\d)/i, '3B': /GSTR[\s-]*3B/i },
    // Real portal: GSTR-2B tile -> VIEW -> summary page with "DOWNLOAD GSTR-2B DETAILS (EXCEL)".
    tileBtn: { '2B': /^\s*view\s*$/i, '2A': /^\s*download\s*$/i, '1': /^\s*view\s*$/i, '3B': /^\s*view\s*gstr[-\s]?3b\s*$/i },
    // The 3B card also holds an "Auto Drafted details (For view only)" section with a plain VIEW button — that one opens
    // gstr2/preview, NOT the 3B return. Only used if the specific "VIEW GSTR3B" button does not exist.
    tileBtnAlt: { '3B': /^\s*view\s*$/i },
    // GSTR-1 / GSTR-3B: VIEW -> the return page -> a PDF download button (first pattern that exists wins)
    primary: {
      '1': [/download.*filed.*gstr/i, /download.*gstr.?1.*(pdf|summary)/i, /download.*summary/i, /download.*pdf/i, /\bpdf\b/i],
      '3B': [/download.*filed.*gstr/i, /download.*gstr.?3b/i, /download.*pdf/i, /\bpdf\b/i],
      gen: /generate.*(summary|pdf)/i,
      CL: [/^\s*download\s*(\(?pdf\)?)?\s*$/i, /download.*pdf/i, /download/i],
      CASH: [/^\s*download\s*(\(?pdf\)?)?\s*$/i, /download.*pdf/i, /download/i],
    },
    ledgerLink: { CL: /electronic\s+credit\s+ledger/i, CASH: /electronic\s+cash\s+ledger/i },
    goBtn: /^\s*(go|search|view|submit|show)\s*$/i,
    gen2a: /generate.*excel/i,
    link2a: /click\s*here.*download|download\s*-?\s*excel|excel.*file\s*\d*\s*$/i,
    // never click these when looking for the PDF of GSTR-1 / GSTR-3B (e.g. "Download details from e-invoices (Excel)")
    deny: /excel|xls|csv|json|offline|\btool\b|zip|e-?invoice/i,
    primaryDownload: [/download.*\bdetails\b.*\bexcel\b/i, /download.*\bexcel\b/i],
    notReady: /could not be generated|not (been )?generated|no records|not available/i,
    backBtns: [/^\s*back to dashboard\s*$/i, /^\s*back\s*$/i],
    goDash: /^\s*return dashboard\s*$/i,
    logout: /^\s*logout\s*$/i,
    loginBtn: /^\s*login\s*$/i,
  };

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const norm = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const visible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
  // first match, preferring a visible element (the login page has a hidden duplicate password input)
  const q = (list) => {
    let any = null;
    for (const s of list) for (const e of document.querySelectorAll(s)) { if (visible(e)) return e; any = any || e; }
    return any;
  };

  async function waitFor(fn, timeout = 30000, step = 300) {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
      const v = fn();
      if (v) return v;
      await sleep(step);
    }
    return null;
  }

  const clickables = () => [...document.querySelectorAll(
    'button, a, input[type="button"], input[type="submit"], [role="button"]')].filter(visible);
  const labelOf = (el) => norm(el.innerText || el.value || el.textContent);
  const findClickable = (re, root) =>
    (root ? [...root.querySelectorAll('button, a, input[type="button"], [role="button"]')].filter(visible) : clickables())
      .find((el) => re.test(labelOf(el)));

  function setValue(el, val) {
    const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, val);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new Event('blur', { bubbles: true }));
  }

  const squash = (s) => norm(s).toLowerCase().replace(/\s+/g, '');
  function pickOption(sel, test) {
    const opt = [...sel.options].find((o) => test(norm(o.text), o.value));
    if (!opt) return false;
    setValue(sel, opt.value);
    return true;
  }

  function b64(buf) {
    const bytes = new Uint8Array(buf);
    let s = '';
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }

  // ---------- login page helpers ----------
  function loginFields() {
    const inputs = [...document.querySelectorAll('input')].filter((i) =>
      visible(i) && !['hidden', 'checkbox', 'radio', 'button', 'submit', 'image'].includes((i.type || 'text').toLowerCase()));
    const attr = (i) => `${i.name} ${i.id} ${i.placeholder} ${i.getAttribute('aria-label') || ''}`.toLowerCase();
    const pw = q(SEL.password) && visible(q(SEL.password)) ? q(SEL.password) : inputs.find((i) => i.type === 'password');
    let cap = (q(SEL.captcha) && visible(q(SEL.captcha))) ? q(SEL.captcha)
      : inputs.find((i) => i !== pw && /captcha|letters|characters/.test(attr(i)));
    const texts = inputs.filter((i) => i !== pw && i !== cap && i.type !== 'password');
    const before = (a, b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);   // a before b
    let user = (q(SEL.username) && visible(q(SEL.username))) ? q(SEL.username)
      : texts.find((i) => /user|login|gstin/.test(attr(i))) || texts.find((i) => (pw ? before(i, pw) : true));
    if (!cap && pw) cap = texts.find((i) => i !== user && before(pw, i));
    return { user, pw, cap };
  }

  function showBanner(text) {
    let b = document.getElementById('maa-gstr-banner');
    if (!b) {
      b = document.createElement('div');
      b.id = 'maa-gstr-banner';
      b.style.cssText = 'position:fixed;top:12px;right:12px;z-index:2147483647;background:#3a4521;color:#f8f6f2;' +
        'font:13px/1.5 Inter,system-ui,sans-serif;padding:10px 14px;border-radius:10px;border-left:4px solid #c69e39;' +
        'white-space:pre-line;box-shadow:0 4px 14px rgba(0,0,0,.25);max-width:320px';
      document.body.appendChild(b);
    }
    b.textContent = text;
  }


  async function selectPeriodImpl({ fy, quarterLabel, monthName }) {
    const sels = await waitFor(() => {
      const all = [...document.querySelectorAll('select')].filter(visible);
      return all.length >= 3 ? all : null;
    }, 30000);
    if (!sels) return { ok: false, error: 'Return period selectors not found' };
    const fin = q(SEL.fin) || sels[0];
    if (!pickOption(fin, (t) => t.includes(fy))) return { ok: false, error: `FY ${fy} not in list` };
    await sleep(600);
    const qs = q(SEL.quarter) || sels[1];
    if (!pickOption(qs, (t) => squash(t).includes(squash(quarterLabel)))) return { ok: false, error: `Quarter ${quarterLabel} not in list` };
    await sleep(600);
    const ms = q(SEL.mon) || sels[2];
    if (!pickOption(ms, (t) => t.toLowerCase().startsWith(monthName.toLowerCase()))) return { ok: false, error: `Month ${monthName} not in list (the portal lists only months that have started)` };
    await sleep(500);
    const btn = await waitFor(() => findClickable(SEL.searchBtn), 8000);
    if (!btn) return { ok: false, error: 'Search button not found' };
    btn.click();
    const tile = await waitFor(() => /GSTR[\s-]*2[AB]/i.test(document.body.innerText), 20000);
    return tile ? { ok: true } : { ok: false, error: 'Return tiles did not load (period may not be available yet)' };
  }

  async function openTileImpl(which) {
    const re = SEL.tile[which];
    // A "card" = the smallest ancestor that contains this return's title AND exactly one matching button.
    // (Tiles sit side by side, so grabbing the first VIEW button near the title can pick a neighbour's.)
    const find = () => {
     for (const btnRe of [SEL.tileBtn[which], SEL.tileBtnAlt && SEL.tileBtnAlt[which]].filter(Boolean)) {
      const matching = (root) => [...root.querySelectorAll('button, a, input[type="button"], [role="button"]')].filter(visible).filter((e) => btnRe.test(labelOf(e)));
      for (const b of clickables().filter((e) => btnRe.test(labelOf(e)))) {
        let node = b.parentElement;
        for (let i = 0; i < 10 && node; i++, node = node.parentElement) {
          if (matching(node).length > 1) break;                     // grew into a container holding several cards
          if (re.test(norm(node.innerText))) return { b, card: node };
        }
      }
     }
      return null;
    };
    const hit = await waitFor(find, 15000);
    if (!hit) return { ok: false, error: `${which === '2A' ? 'DOWNLOAD' : which === '3B' ? 'VIEW GSTR3B' : 'VIEW'} button for ${which} not found on its dashboard tile (return may not be generated yet)` };
    hit.b.click();
    return { ok: true, card: norm(hit.card.innerText).slice(0, 90) };
  }

  // ---------- portal messages (login errors etc.) ----------
  function portalMessages() {
    const sel = '.alert, .alert-danger, .text-danger, .help-block, [role="alert"], .toast, .error, .errorMsg';
    const out = new Set();
    for (const e of document.querySelectorAll(sel)) {
      if (!visible(e)) continue;
      const t = norm(e.innerText);
      if (t.length >= 3 && t.length <= 160 && !/first time login|username\s+password/i.test(t)) out.add(t);
    }
    return [...out].slice(0, 5);
  }
  const netLog = () => { try { return JSON.parse(sessionStorage.getItem('__maaNet') || '[]'); } catch { return []; } };
  // rejected logins so far (the portal answers /authenticate with an errorCode; RSK_1000 = OTP step, not a rejection)
  const loginFailures = () => netLog().filter((l) => /authenticate|login/i.test(l) && /code=\S/.test(l) && !/code=RSK_1000/.test(l)).length;
  // remember when the form was really submitted (by us or by the person) so we never submit twice
  document.addEventListener('submit', () => { window.__gstSubmitAt = Date.now(); }, true);
  document.addEventListener('click', (e) => { const b = e.target && e.target.closest && e.target.closest('button, input[type="submit"]'); if (b && SEL.loginBtn.test(labelOf(b))) window.__gstSubmitAt = Date.now(); }, true);
  document.addEventListener('keydown', (e) => { if (e.key === 'Enter') window.__gstSubmitAt = Date.now(); }, true);

  // ---------- commands ----------
  const commands = {
    ping: async () => ({ ok: true, url: location.href }),

    loginMsg: async () => ({ ok: true, url: location.href, msgs: portalMessages(), active: !!window.__gstFillActive, net: netLog(), fails: loginFailures() }),

    // stop touching the login page (used when the portal keeps rejecting the login)
    stopFill: async () => { window.__gstStop = true; clearInterval(window.__gstFillTimer); showBanner('MAA GSTR Extractor\nStopped: the portal rejected the login.\nCheck the username/password, then log in by hand.'); return { ok: true }; },

    state: async () => {
      const text = document.body ? document.body.innerText : '';
      const gstins = [...new Set(text.match(/\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b/g) || [])];
      return { ok: true, url: location.href, loggedIn: /\/auth\//.test(location.pathname), gstins };
    },

    // Fills username + password from your Excel list and keeps them filled (the portal re-renders the
    // form after errors). The captcha is left to you: once 6 characters are typed, Login is clicked.
    fillLogin: async ({ username, password, label = '', autoSubmit = false, refill = false }) => {
      window.__gstFillActive = true;
      const first = await waitFor(() => { const f = loginFields(); return (f.user || f.pw) ? f : null; }, 30000);
      if (!first) return { ok: false, error: 'Login form not found on the page' };
      await sleep(800);                       // let the page finish its own initialisation
      const apply = (force) => {
        const f = loginFields();
        if (f.user && username && (force || !f.user.value)) setValue(f.user, username);
        if (f.pw && password && (force || !f.pw.value)) setValue(f.pw, password);
        if (f.cap && autoSubmit && password && !f.cap.__gstWatch) {
          f.cap.__gstWatch = true;
          let t = null;
          f.cap.addEventListener('input', () => {
            clearTimeout(t);
            if (f.cap.value.trim().length !== 6) return;
            // wait a moment: if the person presses Enter / clicks LOGIN themselves, do NOT submit a second time
            // (a double submit makes the portal drop the session and show the login page again)
            const typedAt = Date.now();
            t = setTimeout(() => {
              if (window.__gstStop || loginFailures() >= 1) return;     // after a rejection the person submits by hand (avoid account lockout)
              if ((window.__gstSubmitAt || 0) > typedAt - 200) return;
              if (f.cap.value.trim().length !== 6) return;
              const b = findClickable(SEL.loginBtn); if (b) b.click();
            }, 900);
          });
        }
        return f;
      };
      let f = apply(true);
      await sleep(600);
      f = apply(false);
      clearInterval(window.__gstFillTimer);
      const t0 = Date.now();
      // The cursor is put in the captcha box for you (and put back if the page re-renders / steals focus),
      // unless you have just typed something.
      document.addEventListener('keydown', () => { window.__gstLastKey = Date.now(); }, true);
      const bannerText = (cap) => `MAA GSTR Extractor${label ? ' · ' + label : ''}\nUsername ✓  Password ${password ? '✓' : '(none in Excel)'}\n` +
        (cap ? `Type the CAPTCHA (cursor is in the box),\nthen press Enter or click LOGIN${autoSubmit && password ? '' : ''}` : 'Waiting for the captcha box to load…\n(if the portal asks for none, click LOGIN)');
      const focusCap = (g) => {
        if (g.cap && !window.__gstCapShown) { window.__gstCapShown = true; showBanner(bannerText(true)); }
        if (!g.cap || document.activeElement === g.cap) { if (g.cap) window.__gstCapEl = g.cap; return; }
        const replaced = g.cap !== window.__gstCapEl;          // page rebuilt the form (e.g. after a wrong captcha)
        if (replaced || (!g.cap.value && Date.now() - (window.__gstLastKey || 0) > 2500)) {
          window.__gstCapEl = g.cap;
          try { g.cap.focus({ preventScroll: true }); } catch { /* ignore */ }
        }
      };
      focusCap(f);
      let ticks = 0;
      const fast = setInterval(() => { if (++ticks > 40) clearInterval(fast); else if (!window.__gstStop) focusCap(apply(false)); }, 250);
      window.__gstFillTimer = setInterval(() => {
        if (/\/auth\//.test(location.pathname) || Date.now() - t0 > 10 * 60 * 1000) { clearInterval(window.__gstFillTimer); return; }
        if (window.__gstStop) return;
        focusCap(apply(false));
      }, 1500);
      if (!f.cap && f.pw && !password) f.pw.focus();
      const found = { user: !!f.user, pw: !!f.pw, cap: !!f.cap };
      const filled = { user: !!(f.user && f.user.value === username), pw: !!(f.pw && password && f.pw.value === password) };
      window.__gstCapShown = !!f.cap;
      showBanner(bannerText(!!f.cap));
      return { ok: true, found, filled };
    },

    selectPeriod: async (p) => selectPeriodImpl(p),

    openTile: async ({ which }) => openTileImpl(which),

    // Click the first visible button/link whose label matches (used for the extra step "VIEW SUMMARY" on GSTR-1).
    clickLabel: async ({ pattern }) => {
      const re = new RegExp(pattern, 'i');
      const el = await waitFor(() => clickables().find((e) => re.test(labelOf(e))), 20000);
      if (!el) return { ok: false, error: `Button "${pattern}" not found on this page` };
      el.click();
      return { ok: true };
    },

    // Real portal: after login the welcome page has a RETURN DASHBOARD button. The dashboard must be reached by
    // clicking it (typing the dashboard URL gives "Access Denied" and ends the session).
    goDashboard: async () => {
      const b = await waitFor(() => findClickable(SEL.goDash), 20000);
      if (!b) return { ok: false, error: 'RETURN DASHBOARD button not found on the welcome page' };
      b.click();
      return { ok: true };
    },

    // Ledgers live under Services > Ledgers (a hover menu): click its link even while the menu is collapsed.
    openLedger: async ({ which }) => {
      const re = SEL.ledgerLink[which];
      const link = await waitFor(() => [...document.querySelectorAll('a')].find((e) => re.test(norm(e.textContent))), 12000);
      if (!link) return { ok: false, error: `The "${which === 'CL' ? 'Electronic Credit Ledger' : 'Electronic Cash Ledger'}" menu link was not found on this page` };
      link.click();
      return { ok: true };
    },

    // Back to the returns dashboard from a return page, using the portal's own buttons / breadcrumb.
    toDashboard: async () => {
      if (/\/returns\/auth\/dashboard/.test(location.href)) return { ok: true, already: true };
      for (const re of SEL.backBtns) { const b = findClickable(re); if (b) { b.click(); return { ok: true, via: 'button' }; } }
      const crumb = clickables().find((e) => e.tagName === 'A' && /^\s*returns\s*$/i.test(labelOf(e)));
      if (crumb) { crumb.click(); return { ok: true, via: 'breadcrumb' }; }
      const rd = clickables().find((e) => /returns dashboard/i.test(labelOf(e)));
      if (rd) { rd.click(); return { ok: true, via: 'link' }; }
      const hidden = [...document.querySelectorAll('a')].find((e) => /^\s*(returns\s+dashboard|return\s+dashboard)\s*$/i.test(norm(e.textContent)));
      if (hidden) { hidden.click(); return { ok: true, via: 'menu' }; }
      return { ok: false, error: 'No way back to the returns dashboard found on this page' };
    },

    // Starts a background loop on the GSTR-2B page: click "DOWNLOAD GSTR-2B DETAILS (EXCEL)".
    // The side panel watches chrome.downloads for the resulting file.
    download: async ({ which, range, label } = {}) => {
      window.__gstCancel = false;
      window.__gstGenClicked = false;
      window.__gstNoButton = false;
      window.__gstFinalAt = 0;
      window.__gstError = '';
      if (which === '2A') {
        (async () => {
          const t0 = Date.now();
          let genClicked = false, clicked = false;
          while (!window.__gstCancel && Date.now() - t0 < 24 * 60 * 1000) {
            const link = clickables().find((e) => { const l = labelOf(e) || norm(e.textContent); return !SEL.gen2a.test(l) && SEL.link2a.test(l) && !/json/i.test(l) && !/summary|pdf/i.test(l); });
            if (link && !clicked) { window.__gstFinalAt = Date.now(); window.__gstClickedLabel = labelOf(link); link.click(); clicked = true; return; }
            const gen = findClickable(SEL.gen2a);
            if (gen && !genClicked) { gen.click(); genClicked = true; await sleep(3000); continue; }
            const txt = norm(document.body ? document.body.innerText : '');
            if (!genClicked && /not available|no records|could not be generated|temporarily unavailable/i.test(txt) && Date.now() - t0 > 6000) { window.__gstError = 'The portal says GSTR-2A is not available for this period'; return; }
            if (!genClicked && Date.now() - t0 > 45000) { window.__gstNoButton = true; return; }
            await sleep(2000);
          }
          if (!clicked && !window.__gstCancel) window.__gstError = 'The portal did not offer the GSTR-2A Excel download link within 24 minutes';
        })();
        return { ok: true };
      }
      if (which === 'CL' || which === 'CASH') {
        (async () => {
          const t0 = Date.now();
          let went = false, clicked = false;
          const attrs = (el) => `${el.name} ${el.id} ${el.placeholder} ${el.getAttribute('aria-label') || ''} ${el.getAttribute('ng-model') || ''} ${el.getAttribute('data-ng-model') || ''}`.toLowerCase();
          const dateInput = (word) => [...document.querySelectorAll('input')].filter(visible).find((el) => /^(text|date|)$/.test(el.type) && new RegExp(word).test(attrs(el)));
          while (!window.__gstCancel && Date.now() - t0 < 3 * 60 * 1000) {
            const dl = SEL.primary[which].map((re) => clickables().find((e) => re.test(labelOf(e)) && !SEL.goBtn.test(labelOf(e)))).find(Boolean);
            if (dl && went && !clicked) { window.__gstFinalAt = Date.now(); window.__gstClickedLabel = labelOf(dl); dl.click(); clicked = true; return; }
            if (!went) {
              const f = dateInput('from'), t = dateInput('to(?!tal)');
              if (f && t && range) {
                for (const [el, v] of [[f, range.from], [t, range.to]]) {
                  el.removeAttribute('readonly'); el.focus(); setValue(el, v);
                  el.dispatchEvent(new Event('change', { bubbles: true })); el.dispatchEvent(new Event('blur', { bubbles: true }));
                }
                await sleep(600);
                const go = findClickable(SEL.goBtn);
                if (go) { go.click(); went = true; await sleep(2500); continue; }
              }
            }
            if (!went && Date.now() - t0 > 40000) { window.__gstError = `Could not find the From/To dates and GO button on the ${label || which} page — the portal layout may differ`; return; }
            if (went && Date.now() - t0 > 90000 && !clicked) { window.__gstNoButton = true; return; }
            await sleep(1000);
          }
        })();
        return { ok: true };
      }
      (async () => {
        const t0 = Date.now();
        let primaryClicks = 0, lastPrimary = 0;
        while (!window.__gstCancel && Date.now() - t0 < 4 * 60 * 1000) {
          const prim = (which === '1' || which === '3B')
            ? SEL.primary[which].map((re) => clickables().find((e) => { const l = labelOf(e); return re.test(l) && !SEL.deny.test(l); })).find(Boolean)
            : (SEL.primary[which] || SEL.primaryDownload).map((re) => findClickable(re)).find(Boolean);
          if (!prim && (which === '1' || which === '3B') && !window.__gstGenClicked) { const g = clickables().find((e) => SEL.primary.gen.test(labelOf(e)) && !SEL.deny.test(labelOf(e))); if (g) { window.__gstGenClicked = true; g.click(); await sleep(4000); continue; } }
          if (prim && primaryClicks < 2 && Date.now() - lastPrimary > 25000) { window.__gstFinalAt = Date.now(); window.__gstClickedLabel = labelOf(prim); prim.click(); primaryClicks++; lastPrimary = Date.now(); await sleep(3000); continue; }
          if (!prim && !primaryClicks) {
            const txt = norm(document.body ? document.body.innerText : '');
            if (SEL.notReady.test(txt) && Date.now() - t0 > 6000) { window.__gstError = `The portal says ${label || 'GSTR-2B'} is not available for this period yet (it is generated by the portal after the month ends / return filed)`; return; }
            if (Date.now() - t0 > 45000) { window.__gstNoButton = true; return; }
          }
          await sleep(1000);
        }
      })();
      return { ok: true };
    },

    snapshot: async () => {
      const all = clickables().map(labelOf).filter(Boolean);
      const key = all.filter((l) => /download|pdf|summary|generate|print|preview|view|file|submit|back|filed|e-?invoice/i.test(l));
      const text = norm(document.body ? document.body.innerText : '');
      return { ok: true, url: location.href, title: document.title, text: text.slice(0, 150) + ' … ' + text.slice(-350),
        buttons: [...new Set(key)].slice(0, 40), total: all.length };
    },

    dlState: async () => ({ ok: true, clicked: window.__gstClickedLabel || '', finalAt: window.__gstFinalAt || 0, noButton: !!window.__gstNoButton, error: window.__gstError || '' }),

    cancel: async () => { window.__gstCancel = true; return { ok: true }; },

    fetchUrl: async ({ url }) => {
      try {
        const r = await fetch(url, { credentials: 'include' });
        if (!r.ok) return { ok: false, error: `HTTP ${r.status}` };
        return { ok: true, b64: b64(await r.arrayBuffer()) };
      } catch (e) { return { ok: false, error: String(e) }; }
    },

    logout: async () => {
      const b = [...document.querySelectorAll('a, button')].find((e) => SEL.logout.test(labelOf(e) || norm(e.textContent)));
      if (!b) return { ok: false, error: 'Logout link not found' };
      b.click();
      await sleep(1200);
      const yes = findClickable(/^\s*(yes|ok|logout)\s*$/i);
      if (yes) yes.click();
      return { ok: true };
    },
  };

  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    const fn = msg && commands[msg.cmd];
    if (!fn) return false;
    fn(msg).then(reply, (e) => reply({ ok: false, error: String(e) }));
    return true;
  });
})();
