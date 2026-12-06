(() => {
  'use strict';
  if (window !== top) return;
  const KEY = 'cpxJob', TICK = 800, STALL = 45000;
  const SEL = {
    maskPan: '#chkPanMask',
    filters: 'input.width98',            // CodeNo, Name, Father, PAN, Status
    panFilterIndex: 3,
    returnLink: 'a[url="NT7GTRT/FrmNt.aspx"]',
    userId: '#txtUsId',
    password: '#txtpwd',
    greenExit: '#Button1.exitStyle'
  };
  const norm = s => (s || '').replace(/ /g, ' ').trim().toUpperCase();
  const $ = s => document.querySelector(s);
  const visible = e => !!(e && e.offsetParent);
  // also true for position:fixed pop-ups
  const shown = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  let job = null, busy = false;
  let mem = {};                           // per page load only

  /* ---------- CSV ---------- */
  function parseCSV(text) {
    const rows = []; let row = [], cell = '', q = false;
    text = text.replace(/^﻿/, '');
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; }
        else cell += c;
      } else if (c === '"') q = true;
      else if (c === ',') { row.push(cell); cell = ''; }
      else if (c === '\n' || c === '\r') {
        if (c === '\r' && text[i + 1] === '\n') i++;
        row.push(cell); rows.push(row); row = []; cell = '';
      } else cell += c;
    }
    if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
    return rows;
  }
  const toCSV = rows => rows.map(r => r.map(v => /[",\r\n]|^\s|\s$/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v).join(',')).join('\r\n') + '\r\n';

  /* ---------- state ---------- */
  const save = () => chrome.storage.local.set({ [KEY]: job });
  const load = async () => (await chrome.storage.local.get(KEY))[KEY] || null;
  const mine = () => job && sessionStorage.getItem('cpxJobId') === job.id;
  const pending = r => norm(r[2]) && !(r[3] || '').trim() && !(r[4] || '').trim();
  const currentIndex = () => job.rows.findIndex((r, i) => i > 0 && pending(r));
  const setKey = (k, on) => on ? sessionStorage.setItem(k, '1') : sessionStorage.removeItem(k);
  const flag = (running, acceptOK = false) => { setKey('cpxRunning', running); setKey('cpxAcceptOK', running && acceptOK); };
  const confirmLog = () => { try { return JSON.parse(sessionStorage.getItem('cpxConfirms') || '[]'); } catch (e) { return []; } };
  const logConfirm = msg => sessionStorage.setItem('cpxConfirms', JSON.stringify([...confirmLog(), msg]));

  // Pop-ups drawn inside the page: press OK only where OK and Cancel sit together
  const caption = e => norm(e.tagName === 'INPUT' ? e.value : e.textContent);
  function pressPageOK() {
    const buttons = [...document.querySelectorAll('button, input[type=button], input[type=submit], a')].filter(shown);
    for (const ok of buttons.filter(b => caption(b) === 'OK')) {
      let a = ok.parentElement;
      for (let d = 0; a && a !== document.body && d < 4; d++, a = a.parentElement) {
        if (!buttons.some(b => caption(b) === 'CANCEL' && a.contains(b))) continue;
        if (mem.okAt && Date.now() - mem.okAt < 3000) return true;
        mem.okAt = Date.now();
        // widen until the text includes the question, not just the button captions
        const words = e => (e.innerText || '').replace(/\s+/g, ' ').trim();
        let t = a;
        while (t.parentElement && t.parentElement !== document.body && /^(\s|ok|cancel)*$/i.test(words(t))) t = t.parentElement;
        logConfirm(words(t).slice(0, 150));
        ok.click();
        return true;
      }
    }
    return false;
  }

  async function pause(msg) {
    job.running = false; job.message = msg; flag(false); await save(); render();
  }
  async function progress(msg) {
    job.message = msg; job.lastProgress = Date.now(); await save(); render();
  }

  /* ---------- page actions ---------- */
  function typeInto(el, value) {
    el.focus();
    el.value = value;
    const last = value.slice(-1), code = last.toUpperCase().charCodeAt(0) || 0;
    const k = { key: last, keyCode: code, which: code, bubbles: true };
    el.dispatchEvent(new KeyboardEvent('keydown', k));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new KeyboardEvent('keyup', k));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }
  const mouse = (el, type) => el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
  function doubleClick(el) {
    ['mousedown', 'mouseup', 'click', 'mousedown', 'mouseup', 'click', 'dblclick'].forEach(t => mouse(el, t));
  }
  function pressEnter(el) {
    const k = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true };
    ['keydown', 'keypress', 'keyup'].forEach(t => el.dispatchEvent(new KeyboardEvent(t, k)));
  }
  // rows now shown in the party grid (SlickGrid); PAN is column l3
  const gridCells = () => [...document.querySelectorAll('#dvGrid .grid-canvas .slick-row .slick-cell.l3')].filter(visible);

  /* ---------- one step per tick ---------- */
  async function step() {
    const i = currentIndex();
    const pwdBox = $(SEL.password), idBox = $(SEL.userId), link = $(SEL.returnLink);
    const now = Date.now();

    // OK/Cancel pop-up after opening a client, before the password is read
    if (!job.exitFrom && ((pwdBox && idBox) || visible(link)) && pressPageOK()) return;

    // Return Form page
    if (pwdBox && idBox) {
      const shownPan = norm(idBox.value);
      const prev = job.exitFrom;
      if (prev && prev.pan === shownPan) { // captured, leaving
        if (!mem.exitAt || now - mem.exitAt > 8000) {
          const x = $(SEL.greenExit);
          if (visible(x)) { mem.exitAt = now; x.click(); }
        }
        return;
      }
      if (i < 0) return finish();
      if (!shownPan) return;
      const r = job.rows[i];
      if (shownPan !== norm(r[2]))
        return pause(`Stopped: screen shows a different client than CSV row ${i + 1}. Nothing saved.`);
      mem.seenAt = mem.seenAt || now;
      if (now - mem.seenAt < 1500) return;               // let the page settle
      const value = pwdBox.value;
      if (!value && now - mem.seenAt < 5000) return;
      if (value) r[3] = value;
      r[4] = (value ? 'Done' : 'No password saved') + (job.matches > 1 ? ` (${job.matches} records for this PAN)` : '');
      job.exitFrom = { pan: shownPan };
      flag(true, false);                                  // stop answering OK before Exit
      const oks = confirmLog();
      if (oks.length) r[4] += ` | OK pressed on: ${[...new Set(oks)].join(' / ')}`;
      sessionStorage.removeItem('cpxConfirms');
      job.matches = 0;
      job.opened = null;
      mem = {};
      return progress(`Row ${i + 1}: ${r[4]}`);
    }

    if (i < 0) return finish();
    const r = job.rows[i], pan = norm(r[2]);

    // Computation page
    if (visible(link)) {
      if (mem.linkRow !== i) { mem.linkRow = i; mem.linkAt = now; return; }
      if (!mem.linkClicked && now - mem.linkAt > 1000) {
        mem.linkClicked = true; await progress(`Row ${i + 1}: opening Return Form`); link.click();
      }
      return;
    }

    // Party selection page
    if (visible($(SEL.maskPan))) {
      job.exitFrom = null;
      if ($(SEL.maskPan).checked) return pause('Untick "Mask PAN Search", then press Resume.');
      const box = [...document.querySelectorAll(SEL.filters)].filter(visible)[SEL.panFilterIndex];
      if (!box) return;
      if (mem.row !== i) {
        sessionStorage.removeItem('cpxConfirms');
        mem = { row: i, typedAt: now };
        typeInto(box, pan);
        return progress(`Row ${i + 1}: searching`);
      }
      const cells = gridCells();
      const filtered = cells.length > 0 && cells.every(c => norm(c.textContent) === pan);
      if (!filtered) {
        mem.readyAt = 0;
        if (now - mem.typedAt > 15000)
          return pause(`Stopped: the list did not filter to the PAN in CSV row ${i + 1}. Check the PAN and the selected year.`);
        return;
      }
      mem.readyAt = mem.readyAt || now;
      const waited = now - mem.readyAt;
      if (job.matches !== cells.length) { job.matches = cells.length; await save(); }
      if (!mem.try1 && waited > 1000) {                  // Enter in the PAN box
        mem.try1 = true; box.focus(); pressEnter(box);
      } else if (mem.try1 && !mem.try2 && waited > 4000) { // select the row, then Enter
        mem.try2 = true; mouse(cells[0], 'click'); pressEnter(cells[0]);
      } else if (mem.try2 && !mem.try3 && waited > 7000) { // double-click the row
        mem.try3 = true; doubleClick(cells[0]);
      }
    }
  }

  async function finish() { return pause('Run complete. Download the CSV, then press Clear data.'); }

  async function tick() {
    if (busy) return; busy = true;
    try {
      job = await load(); render();
      if (!mine()) { flag(false); return; }
      if (!job.running) { flag(false); return; }
      flag(true, !job.exitFrom);
      if (Date.now() - job.lastProgress > STALL)
        await pause('Stopped: no progress for 45 seconds. Check the screen (login, pop-up), then press Resume.');
      else await step();
    } catch (e) {
      if (job) await pause('Stopped on error: ' + e.message);
    } finally { busy = false; }
  }

  /* ---------- panel ---------- */
  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;right:10px;bottom:10px;z-index:2147483647';
  const ui = host.attachShadow({ mode: 'closed' });
  ui.innerHTML = `<style>
    div.box{font:12px Arial;background:#fff;color:#111;border:2px solid #1d5fa8;border-radius:6px;padding:8px;width:270px;box-shadow:0 2px 10px #0004}
    button{margin:4px 3px 0 0;padding:3px 8px;cursor:pointer} input{width:100%;font-size:11px}
    b{cursor:pointer;display:block} #body.off{display:none} #msg{margin-top:6px}</style>
    <div class="box"><b id="head">Password Extractor ▾</b><div id="body">
    <input type="file" id="file" accept=".csv">
    <button type="button" id="start">Start / Resume</button><button type="button" id="pause">Pause</button><button type="button" id="skip">Skip row</button><br>
    <button type="button" id="dl">Download CSV</button><button type="button" id="clear">Clear data</button>
    <div id="count"></div><div id="msg"></div></div></div>`;
  const q = id => ui.getElementById(id);
  function render() {
    if (!job) { q('count').textContent = 'No CSV loaded.'; q('msg').textContent = ''; return; }
    const data = job.rows.slice(1).filter(r => norm(r[2]));
    q('count').textContent = `${data.filter(r => !pending(r)).length} of ${data.length} rows complete${job.running ? ' (running)' : ''}`;
    q('msg').textContent = job.message || '';
  }
  q('head').onclick = () => q('body').classList.toggle('off');
  q('file').onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    job = await load();
    if (job && !confirm('Replace the loaded data? Download first if you need it.')) { e.target.value = ''; return; }
    const rows = parseCSV(await f.text());
    if (rows.length < 2 || norm(rows[0][2]).replace(/\./g, '') !== 'PAN') { alert('Column C header must be P.A.N.'); return; }
    rows.forEach(r => { while (r.length < 5) r.push(''); });
    if (!rows[0][4].trim()) rows[0][4] = 'Status';
    job = { id: String(Date.now()), rows, running: false, message: 'CSV loaded. Open the party list and press Start.', lastProgress: 0, exitFrom: null };
    flag(false); await save(); render(); e.target.value = '';
  };
  q('start').onclick = async () => {
    job = await load(); if (!job) return;
    sessionStorage.setItem('cpxJobId', job.id);
    mem = {}; job.running = true; await progress('Running…');
  };
  q('pause').onclick = async () => { job = await load(); if (job) await pause('Paused.'); };
  q('skip').onclick = async () => {
    job = await load(); if (!job) return;
    if (job.running) { job.message = 'Press Pause before Skip.'; await save(); return render(); }
    const i = currentIndex(); if (i < 0) return;
    job.rows[i][4] = 'Skipped'; mem = {}; await pause(`Row ${i + 1} skipped. Return to the party list and press Resume.`);
  };
  q('dl').onclick = async () => {
    job = await load(); if (!job) return;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['﻿' + toCSV(job.rows)], { type: 'text/csv' }));
    a.download = 'computax_output.csv'; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
  q('clear').onclick = async () => {
    if (!confirm('Delete the loaded CSV and captured passwords from the extension?')) return;
    await chrome.storage.local.remove(KEY); job = null; flag(false); sessionStorage.removeItem('cpxJobId'); render();
  };
  document.body.appendChild(host);
  setInterval(tick, TICK);
  tick();
})();
