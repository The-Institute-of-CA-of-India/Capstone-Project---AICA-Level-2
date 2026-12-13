/* Runs on GST portal pages. Activates on "Search Taxpayer → Search by GSTIN/UIN".
 * After login (no captcha): fully automatic — fills each client's GSTIN, searches, reads profile
 * (legal/trade name, status, jurisdiction, principal place of business), return filing frequency
 * and return-wise filing dates for every tracked FY, saves them, then moves to the next client.
 * Before login: fills the GSTIN; you type the captcha and press Search; the rest is automatic.
 * The extension never reads or fills a captcha. */
/* global TC, pageExtractor */
(function () {
  if (window.__gstHelperPortal) return;
  window.__gstHelperPortal = true;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const clean = (s) => String(s || "").replace(/\s+/g, " ").trim();
  const visible = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
  const PACE_MS = 4000; // pause between clients, to keep the load on the portal gentle
  let queue = null;
  let busy = false;
  let searching = false; // the extension itself is running a search (logged-in mode)
  let doneFor = "";
  let panel = null;

  // ---------- page helpers ----------
  function findGstinInput() {
    const ins = [...document.querySelectorAll("input")].filter((i) => visible(i) && (!i.type || i.type === "text") && !(panel && panel.contains(i)));
    return (
      ins.find((i) => /gstin|uin/i.test((i.placeholder || "") + (i.id || "") + (i.name || "") + (i.getAttribute("aria-label") || ""))) || null
    );
  }
  function findCaptchaInput() {
    return [...document.querySelectorAll("input")].find(
      (i) => visible(i) && /captcha|characters you see/i.test((i.id || "") + (i.name || "") + (i.placeholder || "") + (i.getAttribute("aria-label") || ""))
    );
  }
  function findButton(re, scope) {
    return [...(scope || document).querySelectorAll("button, a, input[type=button], input[type=submit], li[role=tab], [role=tab]")].find(
      (b) => visible(b) && !(panel && panel.contains(b)) && re.test(clean(b.innerText || b.value))
    );
  }
  function mainSearchButton() {
    const inp = findGstinInput();
    if (!inp) return null;
    // the SEARCH button closest to the GSTIN box
    for (let box = inp.parentElement, i = 0; box && i < 6; box = box.parentElement, i++) {
      const b = findButton(/^search$/i, box);
      if (b) return b;
    }
    return findButton(/^search$/i);
  }
  function resultGstin() {
    const m = document.body.innerText.match(/Search Result based on GSTIN\/UIN\s*:\s*([0-9]{2}[A-Z0-9]{13})/i);
    if (m) return m[1].toUpperCase();
    const d = pageExtractor("details");
    const m2 = String(d["GSTIN/UIN"] || "").toUpperCase().match(/[0-9]{2}[A-Z0-9]{13}/);
    return m2 ? m2[0] : "";
  }
  function allResultsAre(g) {
    const all = [...document.body.innerText.matchAll(/Search Result based on GSTIN\/UIN\s*:\s*([0-9]{2}[A-Z0-9]{13})/gi)].map((m) => m[1].toUpperCase());
    return all.length > 0 && all.every((x) => x === g);
  }
  const tablesSnap = () => JSON.stringify(pageExtractor("tables"));
  const isSearchPage = () => !!findGstinInput() && /search taxpayer/i.test(document.body.innerText.slice(0, 5000));
  const loggedIn = () => !findCaptchaInput();
  const readEntries = () => TC.parseFilingTables(pageExtractor("tables"));
  function setValue(input, value) {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    input.focus();
    setter.call(input, value);
    for (const ev of ["input", "change", "keyup", "blur"]) input.dispatchEvent(new Event(ev, { bubbles: true }));
  }
  async function waitFor(fn, ms) {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) {
      const v = fn();
      if (v) return v;
      await sleep(400);
    }
    return null;
  }
  function errorText() {
    const t = document.body.innerText;
    const m = t.match(/(invalid gstin[^\n]*|no records? found[^\n]*|gstin\/uin (?:entered )?(?:is )?(?:invalid|not found)[^\n]*|session (?:has )?expired[^\n]*)/i);
    return m ? clean(m[1]).slice(0, 120) : "";
  }

  // ---------- panel ----------
  function makePanel() {
    if (panel) return;
    panel = document.createElement("div");
    panel.id = "gst-helper-panel";
    panel.innerHTML = `<style>
      #gst-helper-panel{position:fixed;bottom:14px;right:14px;z-index:2147483647;width:340px;background:#0B1F3A;color:#F5EBD7;
        font:13px Arial,sans-serif;border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.35);border-top:4px solid #C9A25A}
      #gst-helper-panel .h{padding:8px 10px;font-weight:bold;color:#C9A25A;display:flex;justify-content:space-between}
      #gst-helper-panel .b{padding:0 10px 10px}
      #gst-helper-panel .msg{background:#fff;color:#0B1F3A;border-radius:5px;padding:7px 8px;margin:6px 0;line-height:1.4;max-height:180px;overflow:auto}
      #gst-helper-panel button{background:#C9A25A;color:#0B1F3A;border:0;border-radius:4px;padding:5px 9px;margin:2px 4px 0 0;cursor:pointer;font-weight:bold}
      #gst-helper-panel button.g{background:#fff}
      #gst-helper-panel .x{cursor:pointer;font-weight:normal}
      #gst-helper-panel .bar{height:5px;background:#24406b;border-radius:3px;margin-top:4px}
      #gst-helper-panel .bar i{display:block;height:5px;background:#C9A25A;border-radius:3px}
    </style>
    <div class="h"><span>GST Practice Helper</span><span class="x" title="Minimise">—</span></div>
    <div class="b"><div id="gh-who"></div><div class="msg" id="gh-msg">Ready.</div>
    <div><button id="gh-import">Save this result</button><button class="g" id="gh-pause">Pause</button><button class="g" id="gh-skip">Skip</button><button class="g" id="gh-stop">Stop</button></div></div>`;
    document.documentElement.appendChild(panel);
    panel.querySelector(".x").onclick = () => {
      const b = panel.querySelector(".b");
      b.style.display = b.style.display === "none" ? "" : "none";
    };
    $("gh-import").onclick = () => processResult(resultGstin(), false);
    $("gh-skip").onclick = () => next("skipped by you");
    $("gh-pause").onclick = async () => {
      if (!queue) return;
      queue.paused = !queue.paused;
      await saveQueue();
      $("gh-pause").textContent = queue.paused ? "Resume" : "Pause";
      if (!queue.paused) startClient();
      else say("Paused. Click Resume to continue.");
    };
    $("gh-stop").onclick = async () => {
      if (queue) { queue.active = false; await saveQueue(); queue = null; }
      say("Check list stopped.");
      showWho();
    };
  }
  const $ = (id) => panel.querySelector("#" + id);
  const say = (html) => panel && ($("gh-msg").innerHTML = html);

  // ---------- queue ----------
  async function loadQueue() {
    const { portalQueue } = await chrome.storage.local.get("portalQueue");
    queue = portalQueue && portalQueue.active ? portalQueue : null;
  }
  const saveQueue = () => chrome.storage.local.set({ portalQueue: queue || { active: false } });
  const currentGstin = () => (queue ? queue.list[queue.idx] : "");

  async function showWho() {
    if (!panel) return;
    if (!queue) {
      $("gh-who").innerHTML = `<small>No check list running. Any tracked client you search here is saved automatically.</small>`;
      for (const id of ["gh-skip", "gh-stop", "gh-pause"]) $(id).style.display = "none";
      return;
    }
    const data = await TC.load();
    const g = currentGstin();
    const c = data.clients.find((x) => x.gstin === g) || {};
    const pct = Math.round((queue.idx / queue.list.length) * 100);
    $("gh-who").innerHTML = `Client <b>${queue.idx + 1}</b> of ${queue.list.length} · ${loggedIn() ? "logged in — automatic" : "not logged in — captcha needed"}
      <br><b>${c.name || ""}</b> ${g}<div class="bar"><i style="width:${pct}%"></i></div>`;
    for (const id of ["gh-skip", "gh-stop", "gh-pause"]) $(id).style.display = "";
    $("gh-pause").textContent = queue.paused ? "Resume" : "Pause";
  }

  async function next(reason) {
    if (!queue) return;
    if (reason) {
      queue.failed = queue.failed || [];
      queue.failed.push({ gstin: currentGstin(), reason });
    }
    queue.idx++;
    if (queue.idx >= queue.list.length) {
      const failed = queue.failed || [];
      queue.active = false;
      await saveQueue();
      queue = null;
      say(`<b>All clients checked.</b>${failed.length ? `<br>${failed.length} not done:<br><small>${failed.map((f) => `${f.gstin} — ${f.reason}`).join("<br>")}</small>` : ""}<br>Open the tracker to see the result.`);
      showWho();
      return;
    }
    await saveQueue();
    await showWho();
    say(`Next client in ${Math.round(PACE_MS / 1000)} seconds…`);
    await sleep(PACE_MS + Math.random() * 1500);
    if (!queue || queue.paused) return;
    // Stay on this page (as you do by hand). Reloading makes the portal show the public page with a captcha.
    const prof = findButton(/^profile$/i);
    if (prof) prof.click();
    startClient();
  }

  // ---------- one client ----------
  async function startClient() {
    if (!queue || queue.paused || busy) return;
    const g = currentGstin();
    const inp = await waitFor(findGstinInput, 15000);
    if (!inp) return say("GSTIN box not found. Open <b>Search Taxpayer → Search by GSTIN/UIN</b>.");
    setValue(inp, g);
    if (!loggedIn()) {
      const cap = findCaptchaInput();
      if (cap) cap.focus();
      say(`GSTIN filled. <b>Type the captcha and press Search.</b><br><small>Tip: log in to the portal first — then no captcha is needed and the whole list runs by itself.</small>`);
      return; // the observer picks up the result
    }
    say(`Searching ${g}…`);
    await sleep(500);
    const btn = mainSearchButton();
    if (!btn) return say("SEARCH button not found.");
    const errBefore = errorText(); // a message left over from the previous client must not count
    searching = true;
    btn.click();
    try { await waitFor(() => resultGstin() === g || (errorText() && errorText() !== errBefore) || findCaptchaInput(), 20000); } finally { searching = false; }
    const okResult = () => resultGstin() === g; // first "Search Result based on" heading = the main result
    if (findCaptchaInput() && !okResult()) {
      return say(`The portal is now asking for a captcha. <b>Type it and press Search</b> — the rest continues automatically.<br><small>If this keeps happening, open Search Taxpayer from the portal menu (not a bookmark or new tab).</small>`);
    }
    if (!okResult()) {
      const err = errorText();
      if (/session/i.test(err)) {
        queue.paused = true;
        await saveQueue();
        return say("<b>Session expired.</b> Log in again and open Search Taxpayer → Search by GSTIN/UIN; the check resumes from this client.");
      }
      say(`Could not get a result for ${g}${err ? ` (${err})` : ""}. Moving on.`);
      return next(err || "no result");
    }
    await processResult(g, true);
  }

  // ---------- read everything for the GSTIN on screen ----------
  async function processResult(g, auto) {
    if (busy || !g) return;
    busy = true;
    try {
      if (resultGstin() !== g) return;
      const data = await TC.load();
      if (!data.clients.some((c) => c.gstin === g)) {
        if (!auto) say(`${g} is not in your tracker. Add it in the tracker first.`);
        return;
      }
      doneFor = g;
      await sleep(800);

      // 1. profile
      const d = pageExtractor("details");
      const adm = d["Administrative Office"] || "";
      const pick = (re) => ((adm.match(re) || [])[1] || "").trim();
      const profile = {
        legalName: d["Legal Name of Business"] || "",
        tradeName: d["Trade Name"] || "",
        status: d["GSTIN / UIN Status"] || "",
        constitution: d["Constitution of Business"] || "",
        taxpayerType: d["Taxpayer Type"] || "",
        regDate: d["Date of Registration"] || d["Effective Date of registration"] || "",
        cancelDate: d["Effective Date of Cancellation"] || d["Date of Cancellation"] || "",
        state: pick(/State\s*-\s*(.+?)(?=\s+(?:Range|District|Zone|Ward|Division|Commissionerate|Circle|Unit|Sector|Charge)\s*-|$)/i),
        district: pick(/District\s*-\s*(.+?)(?=\s+(?:Range|Ward|Zone|Division|Circle|Unit|Sector|Charge)\s*-|$)/i),
        jurisdiction: adm,
        coreActivity: d["Nature Of Core Business Activity"] || "",
        at: TC.todayStr()
      };
      say(`<b>${profile.tradeName || profile.legalName || g}</b><br>Reading return filing frequency…`);

      // 2. return filing frequency
      let freqMap = {};
      const fb = findButton(/show\s*return\s*filing\s*frequency/i);
      if (fb) {
        const snap0 = tablesSnap();
        fb.click();
        await waitFor(() => tablesSnap() !== snap0 && Object.keys(TC.parseFreqTables(pageExtractor("tables"))).length, 8000);
        await sleep(400);
        freqMap = TC.parseFreqTables(pageExtractor("tables"));
      }

      // 3. filing table, each tracked FY
      say(`<b>${profile.tradeName || profile.legalName || g}</b><br>Reading filing table…`);
      const all = [];
      const sb = findButton(/show\s*filing\s*table/i);
      const snap1 = tablesSnap();
      if (sb) sb.click();
      await waitFor(() => (tablesSnap() !== snap1 && readEntries().length) || (fySelect() && allResultsAre(g) && readEntries().length), 12000);
      await sleep(600);
      if (allResultsAre(g)) all.push(...readEntries());
      const sel = fySelect();
      if (sel) {
        const from = TC.fyOfKey(TC.trackFrom(data));
        for (let fy = TC.currentFY(); fy >= from; fy--) {
          const opt = [...sel.options].find((o) => +((o.text.match(/(20\d{2})\s*-/) || [])[1]) === fy);
          if (!opt) continue;
          if (sel.value === opt.value && all.some((e) => TC.fyOfKey(e.key) === fy)) continue;
          say(`<b>${profile.tradeName || profile.legalName || g}</b><br>Reading FY ${TC.fyLabel(fy)}…`);
          const before = JSON.stringify(pageExtractor("tables"));
          sel.value = opt.value;
          sel.dispatchEvent(new Event("change", { bubbles: true }));
          const go = yearSearchButton(sel);
          if (go) go.click();
          await waitFor(() => JSON.stringify(pageExtractor("tables")) !== before, 8000);
          await sleep(700);
          if (allResultsAre(g)) all.push(...readEntries());
        }
      }

      // 4. principal place of business (Place of Business tab)
      const tab = findButton(/^place of business$/i);
      if (tab) {
        tab.click();
        await waitFor(() => pageExtractor("details")["Principal Place of Business"], 5000);
        await sleep(300);
        const d2 = pageExtractor("details");
        profile.address = d2["Principal Place of Business"] || "";
        const prof = findButton(/^profile$/i);
        if (prof) prof.click();
      }

      // 5. save
      const fresh = await TC.load();
      const c = fresh.clients.find((x) => x.gstin === g);
      c.portal = Object.assign({}, c.portal || {}, profile);
      if (!c.name) {
        const L = profile.legalName, T = profile.tradeName;
        c.name = L && T && T.toUpperCase() !== L.toUpperCase() ? `${T} (${L})` : L || T || "";
      }
      if (/cancel|suspend/i.test(profile.status)) c.inactive = c.inactive || false; // keep visible; status shown in tracker
      let freqMsg = "";
      if (TC.applyFreqMap(c, freqMap)) freqMsg = `Frequency: <b>${c.freq === "M" ? "Monthly" : "Quarterly (QRMP)"}</b> (from portal)`;
      else if (!c.freq) {
        const f = TC.inferFreq(all);
        if (f) { c.freq = f; c.freqSource = "guessed"; freqMsg = `Frequency guessed: <b>${f === "M" ? "Monthly" : "QRMP"}</b>`; }
      }
      const n = TC.applyEntries(fresh, g, all, "portal");
      await TC.save(fresh);

      const filed = all.filter((e) => e.filed).sort((a, b) => (a.key < b.key ? 1 : -1));
      const last = (ret) => {
        const e = filed.find((x) => x.ret === ret);
        return e ? `${TC.RET_LABEL[ret]} ${TC.periodLabel(e.key, c.freq)} — filed ${TC.fmtDate(e.date)}` : `${TC.RET_LABEL[ret]}: no filing found`;
      };
      say(`<b>Saved: ${c.name || g}</b><br>${[profile.district, profile.state].filter(Boolean).join(", ")}${profile.status ? " · " + profile.status : ""}
        <br>${freqMsg}<br><small>${last("GSTR1")}<br>${last("GSTR3B")}<br>${filed.length} filed return(s) read, ${n} new</small>`);
      if (queue && g === currentGstin()) setTimeout(() => next(""), 0); // after this run is marked finished
    } finally {
      busy = false;
    }
  }

  function fySelect() {
    return [...document.querySelectorAll("select")].find((s) => visible(s) && [...s.options].some((o) => /20\d{2}\s*-\s*(20)?\d{2}/.test(o.text)));
  }
  function yearSearchButton(sel) {
    for (let box = sel.parentElement, i = 0; box && i < 4; box = box.parentElement, i++) {
      if (box.contains(findGstinInput()) || (findCaptchaInput() && box.contains(findCaptchaInput()))) break;
      const b = [...box.querySelectorAll("button, input[type=button], input[type=submit]")].find(
        (x) => visible(x) && /^(search|go|submit|view|show)$/i.test(clean(x.innerText || x.value)));
      if (b) return b;
    }
    return null;
  }

  // ---------- activate on the Search Taxpayer page ----------
  let started = false;
  async function activate() {
    if (started || !isSearchPage()) return;
    started = true;
    makePanel();
    await loadQueue();
    await showWho();
    if (queue && !queue.paused) {
      if (resultGstin() === currentGstin()) processResult(currentGstin(), true);
      else startClient();
    }
  }

  chrome.storage.onChanged.addListener(async (ch, area) => {
    if (area !== "local" || !ch.portalQueue || !started || busy) return;
    const wasRunning = !!queue;
    await loadQueue();
    await showWho();
    if (queue && !queue.paused && !wasRunning) {
      say("Check list received — starting…");
      await sleep(800);
      startClient();
    }
  });

  let timer = null;
  new MutationObserver(() => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!started) return activate();
      if (busy || searching) return;
      // a result for a tracked client is on screen (you searched it yourself, or typed the captcha)
      const g = resultGstin();
      if (!g || g === doneFor) return;
      if (queue && (queue.paused || g !== currentGstin())) return; // during a list, only the client being checked
      const data = await TC.load();
      if (data.clients.some((c) => c.gstin === g)) processResult(g, true);
    }, 1200);
  }).observe(document.documentElement, { childList: true, subtree: true });
  activate();
})();
