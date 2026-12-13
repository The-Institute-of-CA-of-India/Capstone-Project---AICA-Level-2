// ---------- Defaults ----------
const DEFAULT_LINKS = [
  { name: "GST Portal", url: "https://www.gst.gov.in" },
  { name: "Search Taxpayer", url: "https://services.gst.gov.in/services/searchtp" },
  { name: "GST Login", url: "https://services.gst.gov.in/services/login" },
  { name: "E-Way Bill", url: "https://ewaybillgst.gov.in" },
  { name: "E-Invoice (IRP)", url: "https://einvoice1.gst.gov.in" },
  { name: "GSTAT Website", url: "https://www.gstat.gov.in" },
  { name: "GSTAT e-Filing", url: "https://efiling.gstat.gov.in" },
  { name: "CBIC GST", url: "https://cbic-gst.gov.in" },
  { name: "CBIC", url: "https://www.cbic.gov.in" },
  { name: "Income Tax e-Filing", url: "https://www.incometax.gov.in" },
  { name: "MCA", url: "https://www.mca.gov.in" },
  { name: "TaxGuru", url: "https://taxguru.in" }
];
const SEARCH_TP_URL = "https://services.gst.gov.in/services/searchtp";

// Datasets currently shown, used by copy / CSV buttons: { headers:[], rows:[[]], name:"" }
const current = { gstin: null, extract: null };
let extractTables = [];

// ---------- Utilities ----------
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 1600);
}

function toTSV(ds) {
  const clean = (v) => String(v ?? "").replace(/[\t\r\n]+/g, " ");
  return [ds.headers, ...ds.rows].map((r) => r.map(clean).join("\t")).join("\n");
}

function toCSV(ds) {
  const q = (v) => {
    const s = String(v ?? "");
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [ds.headers, ...ds.rows].map((r) => r.map(q).join(",")).join("\r\n");
}

function downloadCSV(ds) {
  const blob = new Blob(["﻿" + toCSV(ds)], { type: "text/csv;charset=utf-8" }); // BOM so Excel reads ₹ etc.
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-");
  a.download = `${(ds.name || "export").replace(/[^\w-]+/g, "_")}_${stamp}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

function renderGrid(ds, cellClass) {
  if (!ds || !ds.rows.length) return `<div class="empty">Nothing found.</div>`;
  const head = `<tr>${ds.headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr>`;
  const body = ds.rows
    .map((r, ri) => `<tr>${r.map((c, ci) => `<td class="${cellClass ? cellClass(ri, ci, c) : ""}">${esc(c)}</td>`).join("")}</tr>`)
    .join("");
  return `<table>${head}${body}</table>`;
}

// ---------- Tabs ----------
document.querySelectorAll(".tab").forEach((b) =>
  b.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === b));
    document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + b.dataset.tab));
    chrome.storage.local.set({ lastTab: b.dataset.tab });
  })
);

// ---------- Quick links ----------
async function getLinks() {
  const { links } = await chrome.storage.sync.get("links");
  return Array.isArray(links) && links.length ? links : DEFAULT_LINKS;
}

async function renderLinks() {
  const links = await getLinks();
  $("#linkGrid").innerHTML = links
    .map((l) => `<a href="${esc(l.url)}" target="_blank" title="${esc(l.url)}">${esc(l.name)}</a>`)
    .join("");
}

function linkRow(l = { name: "", url: "" }) {
  const div = document.createElement("div");
  div.className = "link-row";
  div.innerHTML = `<input class="name" placeholder="Name" value="${esc(l.name)}">
    <input class="url" placeholder="https://..." value="${esc(l.url)}">
    <button title="Remove">✕</button>`;
  div.querySelector("button").onclick = () => div.remove();
  return div;
}

$("#editLinks").onclick = async () => {
  const editing = $("#linkEditor").classList.toggle("hidden") === false;
  $("#linkGrid").classList.toggle("hidden", editing);
  $("#editLinks").textContent = editing ? "Cancel" : "Edit links";
  if (editing) {
    const rows = $("#linkRows");
    rows.innerHTML = "";
    (await getLinks()).forEach((l) => rows.appendChild(linkRow(l)));
  }
};
$("#addLink").onclick = () => $("#linkRows").appendChild(linkRow());
$("#resetLinks").onclick = () => {
  const rows = $("#linkRows");
  rows.innerHTML = "";
  DEFAULT_LINKS.forEach((l) => rows.appendChild(linkRow(l)));
};
$("#saveLinks").onclick = async () => {
  const links = [...document.querySelectorAll(".link-row")]
    .map((r) => {
      const name = r.querySelector(".name").value.trim();
      let url = r.querySelector(".url").value.trim();
      if (url && !/^https?:\/\//i.test(url)) url = "https://" + url;
      return { name, url };
    })
    .filter((l) => l.name && l.url);
  await chrome.storage.sync.set({ links });
  $("#editLinks").click();
  renderLinks();
  toast("Links saved");
};

// ---------- GSTIN check ----------
function parseGstins(text) {
  return [...new Set(String(text).toUpperCase().split(/[^0-9A-Z]+/).filter((t) => t.length >= 10))];
}

function runGstinCheck(text) {
  const list = parseGstins(text);
  if (!list.length) {
    $("#gstinResult").innerHTML = `<div class="empty">Enter at least one GSTIN.</div>`;
    $("#gstinSummary").textContent = "";
    $("#gstinExports").classList.add("hidden");
    return;
  }
  const res = list.map(validateGSTIN);
  const ds = {
    name: "GSTIN_check",
    headers: ["GSTIN", "Valid", "State", "PAN", "PAN type", "Remarks"],
    rows: res.map((r) => [r.gstin, r.valid ? "Yes" : "No", r.state, r.pan, r.entity, r.remarks])
  };
  current.gstin = ds;
  const okCount = res.filter((r) => r.valid).length;
  $("#gstinSummary").textContent = `${res.length} checked — ${okCount} valid, ${res.length - okCount} invalid. (Format and check-digit only; registration status needs the portal.)`;
  $("#gstinResult").innerHTML = renderGrid(ds, (ri, ci, c) => (ci === 0 ? "mono" : ci === 1 ? (c === "Yes" ? "ok" : "bad") : ""));
  $("#gstinExports").classList.remove("hidden");
}

$("#checkGstin").onclick = () => {
  const text = $("#gstinInput").value;
  chrome.storage.local.set({ gstinText: text });
  runGstinCheck(text);
};
$("#clearGstin").onclick = () => {
  $("#gstinInput").value = "";
  $("#gstinResult").innerHTML = "";
  $("#gstinSummary").textContent = "";
  $("#gstinExports").classList.add("hidden");
  chrome.storage.local.remove("gstinText");
};
$("#searchPortal").onclick = async () => {
  const first = parseGstins($("#gstinInput").value)[0];
  if (first) {
    await navigator.clipboard.writeText(first);
    toast("GSTIN copied — paste it on the portal");
  }
  chrome.tabs.create({ url: SEARCH_TP_URL });
};

async function extract(mode) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || /^(chrome|edge|about|chrome-extension):/i.test(tab.url || "")) {
    $("#extractResult").innerHTML = `<div class="empty">This page can't be read. Open the web page first.</div>`;
    return;
  }
  let results;
  try {
    results = await chrome.scripting.executeScript({
      target: { tabId: tab.id, allFrames: true },
      func: pageExtractor,
      args: [mode]
    });
  } catch (e) {
    $("#extractResult").innerHTML = `<div class="empty">Could not read the page: ${esc(e.message)}</div>`;
    return;
  }
  const parts = results.map((r) => r.result).filter(Boolean);
  const pageTitle = tab.title || "";
  const when = new Date().toLocaleString("en-IN");
  let payload;

  if (mode === "tables") {
    const tables = parts.flat();
    payload = { mode, pageTitle, when, tables };
  } else if (mode === "gstins") {
    const list = [...new Set(parts.flat())];
    payload = { mode, pageTitle, when, list };
  } else {
    const details = Object.assign({}, ...parts.reverse()); // top frame wins
    payload = { mode, pageTitle, when, details, url: tab.url };
  }
  await chrome.storage.local.set({ lastExtract: payload });
  renderExtract(payload);
}

function showExtractDS(ds, cellClass) {
  current.extract = ds;
  $("#extractResult").innerHTML = renderGrid(ds, cellClass);
  $("#extractExports").classList.toggle("hidden", !ds.rows.length);
}

function renderExtract(p) {
  $("#tablePicker").classList.add("hidden");
  $("#extractMeta").textContent = `${p.pageTitle} — extracted ${p.when}`;

  if (p.mode === "details") {
    const entries = Object.entries(p.details || {});
    if (!entries.length) {
      current.extract = null;
      $("#extractExports").classList.add("hidden");
      $("#extractResult").innerHTML = `<div class="empty">No GSTIN details found. Use this on the Search Taxpayer result page, or try "Tables on page".</div>`;
      return;
    }
    const ds = { name: "GSTIN_details", headers: ["Field", "Value"], rows: entries };
    current.extract = ds;
    $("#extractResult").innerHTML =
      `<table class="kv">${entries.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join("")}</table>`;
    $("#extractExports").classList.remove("hidden");
    return;
  }

  if (p.mode === "gstins") {
    const res = (p.list || []).map(validateGSTIN);
    showExtractDS(
      {
        name: "GSTINs_on_page",
        headers: ["GSTIN", "Valid", "State", "PAN type"],
        rows: res.map((r) => [r.gstin, r.valid ? "Yes" : "No", r.state, r.entity])
      },
      (ri, ci, c) => (ci === 0 ? "mono" : ci === 1 ? (c === "Yes" ? "ok" : "bad") : "")
    );
    $("#extractMeta").textContent += ` — ${res.length} GSTIN(s) found`;
    return;
  }

  // tables
  extractTables = p.tables || [];
  if (!extractTables.length) {
    current.extract = null;
    $("#extractExports").classList.add("hidden");
    $("#extractResult").innerHTML = `<div class="empty">No data tables visible on this page. On the GST portal, click "Show Filing Table" first.</div>`;
    return;
  }
  const picker = $("#tablePicker");
  picker.innerHTML = extractTables
    .map((t, i) => `<option value="${i}">Table ${i + 1}: ${esc((t.title || "untitled").slice(0, 60))} (${t.rows.length - 1} rows)</option>`)
    .join("");
  picker.classList.toggle("hidden", extractTables.length < 2);
  showTable(0);
}

function showTable(i) {
  const t = extractTables[i];
  const width = Math.max(...t.rows.map((r) => r.length));
  const pad = (r) => [...r, ...Array(width - r.length).fill("")];
  showExtractDS({ name: t.title || `table_${i + 1}`, headers: pad(t.rows[0]), rows: t.rows.slice(1).map(pad) });
}

$("#tablePicker").onchange = (e) => showTable(+e.target.value);
document.querySelectorAll("[data-mode]").forEach((b) => (b.onclick = () => extract(b.dataset.mode)));

// ---------- Copy / CSV buttons ----------
document.querySelectorAll("[data-copy]").forEach(
  (b) =>
    (b.onclick = async () => {
      const ds = current[b.dataset.copy];
      if (!ds) return;
      await navigator.clipboard.writeText(toTSV(ds));
      toast("Copied — paste into Excel");
    })
);
document.querySelectorAll("[data-csv]").forEach(
  (b) =>
    (b.onclick = () => {
      const ds = current[b.dataset.csv];
      if (ds) downloadCSV(ds);
    })
);

// ---------- Return filing tracker tab ----------
const FREQ_TXT = { M: "Monthly", Q: "QRMP" };

async function renderTrackerTab() {
  const data = await TC.load();
  const cnt = TC.counts(data);
  $("#tOverdue").textContent = cnt.overdue;
  $("#tSoon").textContent = cnt.soon;
  $("#tUnver").textContent = cnt.unverified;
  $("#tNofreq").textContent = cnt.nofreq;
  if (!data.clients.length) {
    $("#urgentList").innerHTML = `<div class="empty">No clients yet. Click <b>Open full tracker</b> → <b>+ Add clients</b>.</div>`;
    return;
  }
  const items = TC.alertsFor(data).filter((x) => x.code !== "nofreq").slice(0, 12);
  if (!items.length) {
    $("#urgentList").innerHTML = `<div class="empty">Nothing overdue or due within ${data.settings.warnDays} days.</div>`;
    return;
  }
  $("#urgentList").innerHTML = `<table><tr><th>Client</th><th>Return</th><th>Period</th><th>Due</th><th>Status</th></tr>${items
    .map((x) => `<tr class="${x.code}"><td>${esc(x.client.name || x.client.gstin)}</td><td>${TC.RET_LABEL[x.ret]}</td><td>${TC.periodLabel(x.key, x.freq)}</td>
      <td>${TC.fmtDate(x.due)}</td><td class="d">${x.code === "overdue" ? -x.days + "d overdue" : x.code === "unverified" ? -x.days + "d past due – check" : x.days === 0 ? "today" : x.days + "d left"}</td></tr>`)
    .join("")}</table>`;
}

async function activeWebTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || /^(chrome|edge|about|chrome-extension):/i.test(tab.url || "")) return null;
  return tab;
}
async function readPage(tab, mode) {
  const res = await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: pageExtractor, args: [mode] });
  return res.map((r) => r.result).filter(Boolean);
}
async function readTaxpayer(tab) {
  const details = Object.assign({}, ...(await readPage(tab, "details")).reverse());
  const gstins = [...new Set((await readPage(tab, "gstins")).flat())];
  const m = String(details["GSTIN/UIN"] || "").toUpperCase().match(/[0-9]{2}[A-Z0-9]{13}/);
  const pageGstin = m ? m[0] : gstins.length === 1 ? gstins[0] : "";
  const legal = details["Legal Name of Business"] || "";
  const trade = details["Trade Name"] || "";
  const name = legal && trade && trade.toUpperCase() !== legal.toUpperCase() ? `${legal} (${trade})` : legal || trade;
  return { pageGstin, gstins, name };
}

async function doImport(gstin, entries, name) {
  const data = await TC.load();
  let c = data.clients.find((x) => x.gstin === gstin);
  if (!c) {
    c = { gstin, name: name || "", staff: "", freq: "", added: TC.todayStr() };
    data.clients.push(c);
  } else if (!c.name && name) c.name = name;
  const n = TC.applyEntries(data, gstin, entries, "portal");
  let freqMsg = "";
  if (!c.freq) {
    const f = TC.inferFreq(entries);
    if (f) { c.freq = f; freqMsg = ` Frequency set to <b>${FREQ_TXT[f]}</b> from filing pattern — check it in the tracker.`; }
    else freqMsg = " Could not detect frequency — set it in the tracker.";
  }
  await TC.save(data);
  const filed = entries.filter((e) => e.filed).length;
  const notFiled = entries.length - filed;
  $("#importBox").innerHTML = `<div class="importok"><b>${esc(c.name || gstin)}</b>: read ${filed} filed return(s)${notFiled ? `, ${notFiled} shown as not filed` : ""}; ${n} updated in tracker.${freqMsg}</div>`;
  renderTrackerTab();
}

$("#openTracker").onclick = () => chrome.tabs.create({ url: chrome.runtime.getURL("tracker.html") });

$("#updateFromPage").onclick = async () => {
  const box = $("#importBox");
  const tab = await activeWebTab();
  if (!tab) { box.innerHTML = `<div class="importwarn">Open the client's filing-status page first.</div>`; return; }
  let tables, tp;
  try {
    tables = (await readPage(tab, "tables")).flat();
    tp = await readTaxpayer(tab);
  } catch (e) {
    box.innerHTML = `<div class="importwarn">Could not read the page: ${esc(e.message)}</div>`;
    return;
  }
  const entries = TC.parseFilingTables(tables);
  if (!entries.length) {
    box.innerHTML = `<div class="importwarn">No filing-status table recognised on this page. On the portal use <b>Search Taxpayer → Show Filing Table</b>, or after login <b>Returns → Track Return Status</b>, then try again.</div>`;
    return;
  }
  const data = await TC.load();
  const tracked = new Set(data.clients.map((c) => c.gstin));
  const cands = [...new Set([tp.pageGstin, ...tp.gstins].filter(Boolean))];
  const trackedCands = cands.filter((g) => tracked.has(g));
  if (trackedCands.length === 1 && (!tp.pageGstin || tp.pageGstin === trackedCands[0])) return doImport(trackedCands[0], entries, tp.name);

  // Ask which client this page belongs to
  const newOpts = cands.filter((g) => !tracked.has(g)).map((g) => `<option value="${g}">➕ Add ${g}${g === tp.pageGstin && tp.name ? " — " + esc(tp.name) : ""}</option>`);
  const oldOpts = data.clients
    .slice()
    .sort((a, b) => (a.name || a.gstin).localeCompare(b.name || b.gstin))
    .map((c) => `<option value="${c.gstin}" ${c.gstin === (trackedCands[0] || tp.pageGstin) ? "selected" : ""}>${esc(c.name || "")} ${c.gstin}</option>`);
  box.innerHTML = `<div class="importwarn">Found ${entries.length} return row(s). Which client is this page for?
    <select id="impSel">${newOpts.join("")}${oldOpts.join("")}</select>
    <button class="btn small" id="impGo" style="margin-top:6px">Import</button></div>`;
  $("#impGo").onclick = () => {
    const g = $("#impSel").value;
    doImport(g, entries, g === tp.pageGstin ? tp.name : "");
  };
};

$("#addTaxpayer").onclick = async () => {
  const box = $("#importBox");
  const tab = await activeWebTab();
  if (!tab) { box.innerHTML = `<div class="importwarn">Open the Search Taxpayer result first.</div>`; return; }
  let tp;
  try { tp = await readTaxpayer(tab); } catch (e) { box.innerHTML = `<div class="importwarn">${esc(e.message)}</div>`; return; }
  if (!tp.pageGstin) { box.innerHTML = `<div class="importwarn">No GSTIN found on this page.</div>`; return; }
  const data = await TC.load();
  let c = data.clients.find((x) => x.gstin === tp.pageGstin);
  const isNew = !c;
  if (isNew) data.clients.push((c = { gstin: tp.pageGstin, name: tp.name, staff: "", freq: "", added: TC.todayStr() }));
  else if (tp.name) c.name = tp.name;
  await TC.save(data);
  box.innerHTML = `<div class="importok">${isNew ? "Added" : "Updated"} <b>${esc(c.name || c.gstin)}</b> (${c.gstin}).${c.freq ? "" : " Now click <b>Show Filing Table</b> on the portal and then <b>Update from this page</b> — the frequency will be detected."}</div>`;
  renderTrackerTab();
};

// ---------- Restore state on open ----------
(async () => {
  renderLinks();
  renderTrackerTab();
  const { lastTab, gstinText, lastExtract } = await chrome.storage.local.get(["lastTab", "gstinText", "lastExtract"]);
  if (gstinText) {
    $("#gstinInput").value = gstinText;
    runGstinCheck(gstinText);
  }
  if (lastExtract) renderExtract(lastExtract);
  if (lastTab) document.querySelector(`.tab[data-tab="${lastTab}"]`)?.click();
})();
