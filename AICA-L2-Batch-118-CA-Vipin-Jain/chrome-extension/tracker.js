/* global TC, validateGSTIN */
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const FREQ_LABEL = { M: "Monthly", Q: "QRMP", "": "Not set" };

let data = null;
const ui = { fy: TC.currentFY(), view: "all", ret: "both", staff: "", q: "", onlyOpen: false, alertFilter: "urgent" };
let editing = null; // {gstin} or {gstin, ret, key}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 1800);
}
const clientBy = (g) => data.clients.find((c) => c.gstin === g);
const retsShown = () => (ui.ret === "both" ? TC.RETURNS : [ui.ret]);

function pillText(s, ret) {
  const r = `<span class="r">${ret === "GSTR1" ? "R1" : "3B"}</span>`;
  switch (s.code) {
    case "filed":
    case "late": return r + (s.rec.date ? s.rec.date.slice(8, 10) + "/" + s.rec.date.slice(5, 7) + (s.rec.date.slice(0, 7) > s.due.slice(0, 7) ? "/" + s.rec.date.slice(2, 4) : "") : "✓");
    case "overdue": return r + "!" + Math.abs(s.days) + "d";
    case "unverified": return r + "?";
    case "soon": return r + (s.days === 0 ? "today" : s.days + "d");
    case "pending": return r + "•";
    case "future": return r + "&nbsp;";
    case "nofreq": return r + "?";
    default: return "";
  }
}
function pillTitle(c, ret, k, s) {
  const per = TC.periodLabel(k, s.freq);
  const base = `${c.name || c.gstin} — ${TC.RET_LABEL[ret]} ${per}`;
  if (s.code === "na") return s.untracked ? "Before tracking start" : "Not applicable";
  if (s.code === "nofreq") return base + " — set filing frequency";
  let t = `${base}\nDue: ${TC.fmtDate(s.due)}`;
  if (s.code === "filed" || s.code === "late") {
    t += `\nFiled: ${TC.fmtDate(s.rec.date) || "(date not recorded)"}${s.rec.arn ? "  ARN " + s.rec.arn : ""}`;
    if (s.code === "late") t += `\nLate by ${s.lateBy} day(s)`;
  } else if (s.code === "unverified") {
    t += `\nPast due by ${-s.days} day(s) — no filing found in tracker.\nNot yet confirmed on the portal${s.checkedAt ? " (last check " + TC.fmtDate(s.checkedAt) + " did not cover this period)" : ""}. Use "Check on GST portal".`;
  } else if (s.code === "overdue") {
    t += `\nNOT FILED as per portal check on ${TC.fmtDate(s.checkedAt)} — overdue by ${-s.days} day(s)`;
    if (s.timeBar) t += `\nCannot be filed after ${TC.fmtDate(s.timeBar)} (3-year limit)`;
  } else if (s.code === "soon") t += `\nNot filed — ${s.days} day(s) left`;
  else if (s.code === "pending") t += `\nNot filed — ${s.days} day(s) left`;
  if (s.rec && s.rec.note) t += `\nNote: ${s.rec.note}`;
  return t;
}

function locLine(c) {
  const p = c.portal;
  if (!p) return "";
  const loc = [p.district, p.state].filter(Boolean).join(", ");
  const st = p.status ? `<span class="badge ${/^active$/i.test(p.status) ? "ok" : "bad"}">${esc(p.status)}</span>` : "";
  const tip = [p.legalName && "Legal name: " + p.legalName, p.tradeName && "Trade name: " + p.tradeName, p.address && "Principal place: " + p.address,
    p.constitution && "Constitution: " + p.constitution, p.regDate && "Registered: " + p.regDate].filter(Boolean).join("\n");
  return `<div class="loc" title="${esc(tip)}">${esc(loc)}${st}</div>`;
}

// ---------- summary + action list ----------
function renderSummary() {
  const cnt = TC.counts(data);
  $("#cOverdue").textContent = cnt.overdue;
  $("#cUnver").textContent = cnt.unverified;
  $("#cSoon").textContent = cnt.soon;
  $("#cSoonLbl").textContent = `Due within ${data.settings.warnDays} days`;
  $("#cPending").textContent = cnt.pending;
  $("#cNofreq").textContent = cnt.nofreq;
  const act = data.clients.filter((c) => !c.inactive);
  $("#cClients").textContent = act.length;
  $("#cSplit").textContent = `clients — ${act.filter((c) => c.freq === "M").length} monthly, ${act.filter((c) => c.freq === "Q").length} QRMP`;
  document.querySelectorAll(".card[data-filter]").forEach((c) => c.classList.toggle("sel", c.dataset.filter === ui.alertFilter));
  $("#todayLine").textContent = `Today ${TC.fmtDate(TC.todayStr())} · tracking from ${TC.periodLabel(TC.trackFrom(data), "M")}`;
}

function currentAlerts() {
  let items = TC.alertsFor(data, null, { includePending: true });
  if (ui.alertFilter === "urgent") items = items.filter((x) => ["overdue", "unverified", "soon", "nofreq"].includes(x.code));
  else items = items.filter((x) => x.code === ui.alertFilter);
  return items;
}

function renderAlerts() {
  const items = currentAlerts();
  const titles = { urgent: "— overdue, not checked and due soon", overdue: "— overdue (confirmed)", unverified: "— past due, not yet checked on portal", soon: "— due soon", pending: "— pending", nofreq: "— frequency not set" };
  $("#alertTitle").textContent = titles[ui.alertFilter] || "";
  if (!data.clients.length) {
    $("#alertBox").innerHTML = `<div class="empty">No clients yet. Click <b>+ Add clients</b> and paste GSTINs from Excel.</div>`;
    return;
  }
  if (!items.length) {
    $("#alertBox").innerHTML = `<div class="empty">Nothing here — all clear.</div>`;
    return;
  }
  const rows = items.map((x, i) => {
    const c = x.client;
    if (x.code === "nofreq")
      return `<tr class="nofreq" data-i="${i}"><td>${esc(c.name || "—")}</td><td class="g">${esc(c.gstin)}</td><td>—</td><td colspan="3">Set monthly / quarterly to start tracking</td><td></td><td>${esc(c.staff || "")}</td></tr>`;
    const days = x.code === "overdue" ? `${-x.days} days overdue — not filed` : x.code === "unverified" ? `${-x.days} days past due — check portal` : x.days === 0 ? "due TODAY" : `${x.days} days left`;
    const tb = x.timeBar && x.timeBarDays < 180 ? `<div class="tb">time-bar ${TC.fmtDate(x.timeBar)}</div>` : "";
    return `<tr class="${x.code}" data-i="${i}"><td>${esc(c.name || "—")}</td><td class="g">${esc(c.gstin)}</td><td>${FREQ_LABEL[x.freq]}</td>
      <td>${TC.RET_LABEL[x.ret]}</td><td>${TC.periodLabel(x.key, x.freq)}</td><td>${TC.fmtDate(x.due)}</td><td class="days">${days}${tb}</td><td>${esc(c.staff || "")}</td></tr>`;
  });
  $("#alertBox").innerHTML = `<table class="alerts"><thead><tr><th>Client</th><th>GSTIN</th><th>Freq</th><th>Return</th><th>Period</th><th>Due date</th><th>Status</th><th>Staff</th></tr></thead><tbody>${rows.join("")}</tbody></table>`;
  $("#alertBox").querySelectorAll("tr[data-i]").forEach((tr) => {
    tr.onclick = () => {
      const x = items[+tr.dataset.i];
      if (x.code === "nofreq") openClient(x.client.gstin);
      else openCell(x.client.gstin, x.ret, x.key);
    };
  });
}

// ---------- grid ----------
function filteredClients() {
  const q = ui.q.toLowerCase();
  return data.clients.filter((c) => {
    if (ui.view === "M" && c.freq !== "M") return false;
    if (ui.view === "Q" && c.freq !== "Q") return false;
    if (ui.view === "none" && c.freq) return false;
    if (ui.staff && (c.staff || "") !== ui.staff) return false;
    if (q && !(c.gstin.toLowerCase().includes(q) || (c.name || "").toLowerCase().includes(q))) return false;
    if (ui.onlyOpen) {
      const open = TC.fyMonths(ui.fy).some((k) => TC.RETURNS.some((r) => ["overdue", "unverified", "soon", "pending", "nofreq"].includes(TC.cellState(c, r, k, data).code)));
      if (!open) return false;
    }
    return true;
  });
}

function renderGrid() {
  const months = TC.fyMonths(ui.fy);
  const nowKey = TC.todayStr().slice(0, 7);
  const head = `<thead><tr><th class="cl">Client</th>${months
    .map((k) => `<th class="${k === nowKey ? "curr" : ""}">${TC.MONTH_NAMES[+k.slice(5) - 1]}<br><span style="font-size:10px">${k.slice(0, 4)}</span></th>`)
    .join("")}</tr></thead>`;
  const list = filteredClients();
  const groups = [
    ["M", "Monthly filers"],
    ["Q", "Quarterly filers (QRMP) — returns shown in the quarter-end month"],
    ["", "Frequency not set"]
  ];
  let body = "";
  for (const [f, label] of groups) {
    const cs = list.filter((c) => (c.freq || "") === f).sort((a, b) => (a.name || a.gstin).localeCompare(b.name || b.gstin));
    if (!cs.length) continue;
    body += `<tr class="grp"><td colspan="${months.length + 1}">${label} (${cs.length})</td></tr>`;
    for (const c of cs) {
      const badge = `<span class="badge ${c.freq || "none"}">${FREQ_LABEL[c.freq || ""]}</span>`;
      const grp = c.freq === "Q" ? `<span class="badge">3B: ${TC.stateGroup(c) === "A" ? "22nd" : "24th"}</span>` : "";
      let row = `<tr${c.inactive ? ' style="opacity:.45"' : ""}><td class="cl"><div class="nm" data-g="${c.gstin}">${esc(c.name || "(no name)")}</div>
        <div class="g">${esc(c.gstin)}${badge}${grp}${c.staff ? ` <span class="badge">${esc(c.staff)}</span>` : ""}</div>
        ${locLine(c)}
        <div class="chk">${data.checks[c.gstin] && data.checks[c.gstin].last ? "Portal checked " + TC.fmtDate(data.checks[c.gstin].last) : "Not checked on portal yet"}</div></td>`;
      for (const k of months) {
        let cell = "";
        for (const ret of retsShown()) {
          const s = TC.cellState(c, ret, k, data);
          if (s.code === "na") continue;
          cell += `<span class="pill ${s.code}" data-g="${c.gstin}" data-r="${ret}" data-k="${k}" title="${esc(pillTitle(c, ret, k, s))}">${pillText(s, ret)}</span>`;
        }
        if (!cell && TC.effFreq(c, k) === "Q") cell = `<span class="pill na" title="QRMP — no GSTR-1 / 3B for this month (IFF / PMT-06 optional)">·</span>`;
        row += `<td>${cell}</td>`;
      }
      body += row + "</tr>";
    }
  }
  if (!body) body = `<tr><td class="cl" colspan="${months.length + 1}"><div class="empty">No clients match this view.</div></td></tr>`;
  $("#grid").innerHTML = head + `<tbody>${body}</tbody>`;
  $("#grid").querySelectorAll(".nm").forEach((el) => (el.onclick = () => openClient(el.dataset.g)));
  $("#grid").querySelectorAll(".pill[data-g]").forEach((el) => (el.onclick = () => openCell(el.dataset.g, el.dataset.r, el.dataset.k)));
}

function renderStaff() {
  const staff = [...new Set(data.clients.map((c) => c.staff).filter(Boolean))].sort();
  $("#staffSel").innerHTML = `<option value="">All staff</option>` + staff.map((s) => `<option ${s === ui.staff ? "selected" : ""}>${esc(s)}</option>`).join("");
  $("#staffList").innerHTML = staff.map((s) => `<option value="${esc(s)}">`).join("");
}

function renderFY() {
  const cur = TC.currentFY();
  const opts = [];
  for (let y = cur - 3; y <= cur + 1; y++) opts.push(`<option value="${y}" ${y === ui.fy ? "selected" : ""}>${TC.fyLabel(y)}</option>`);
  $("#fySel").innerHTML = opts.join("");
}

function renderAll() {
  renderSummary();
  renderAlerts();
  renderStaff();
  renderGrid();
}

async function persist(msg) {
  await TC.save(data);
  renderAll();
  if (msg) toast(msg);
}

// ---------- add clients ----------
function parseClientRows(text) {
  const out = [];
  const bad = [];
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const cols = (line.includes("\t") ? line.split("\t") : line.split(/,|;/)).map((s) => s.trim());
    const gi = cols.findIndex((x) => /^[0-9]{2}[A-Z0-9]{13}$/i.test(x.replace(/\s/g, "")));
    if (gi < 0) { bad.push(line.trim()); continue; }
    const rest = cols.filter((_, i) => i !== gi);
    const v = validateGSTIN(cols[gi]);
    let freq;
    const fi = rest.findIndex((x) => /^(m|monthly|q|quarterly|qrmp)$/i.test(x));
    if (fi >= 0) { freq = /^m/i.test(rest[fi]) ? "M" : "Q"; rest.splice(fi, 1); }
    out.push({ gstin: v.gstin, valid: v.valid, remarks: v.remarks, name: rest[0] || "", staff: rest[1] || "", freq });
  }
  return { out, bad };
}

$("#btnAdd").onclick = () => { $("#addText").value = ""; $("#addPreview").textContent = ""; $("#dlgAdd").showModal(); };
$("#addText").oninput = () => {
  const { out, bad } = parseClientRows($("#addText").value);
  const inv = out.filter((x) => !x.valid);
  $("#addPreview").innerHTML = `${out.length} GSTIN(s) read${inv.length ? `, <b style="color:#B3261E">${inv.length} fail the GSTIN check</b> (${inv.map((x) => esc(x.gstin)).join(", ")}) — they will still be added` : ""}${bad.length ? `, ${bad.length} line(s) without a GSTIN ignored` : ""}.`;
};
$("#addSave").onclick = async () => {
  const { out } = parseClientRows($("#addText").value);
  let added = 0, updated = 0;
  for (const r of out) {
    const ex = clientBy(r.gstin);
    if (ex) {
      if (r.name) ex.name = r.name;
      if (r.staff) ex.staff = r.staff;
      if (r.freq) ex.freq = r.freq;
      updated++;
    } else {
      data.clients.push({ gstin: r.gstin, name: r.name, staff: r.staff, freq: r.freq || "", added: TC.todayStr() });
      added++;
    }
  }
  $("#dlgAdd").close();
  await persist(`${added} added, ${updated} updated`);
};

// ---------- edit client ----------
function openClient(g) {
  const c = clientBy(g);
  if (!c) return;
  editing = { gstin: g };
  $("#clTitle").textContent = c.name || c.gstin;
  $("#clGstin").value = c.gstin;
  $("#clName").value = c.name || "";
  $("#clFreq").value = c.freq || "";
  $("#clGroup").value = c.group || "";
  $("#clStaff").value = c.staff || "";
  $("#clFrom").value = c.from || "";
  $("#clInactive").checked = !!c.inactive;
  $("#clFyLbl").textContent = "FY " + TC.fyLabel(ui.fy);
  const p = c.portal;
  $("#clPortal").innerHTML = p
    ? `<b>From GST portal (${TC.fmtDate(p.at)})</b><br>Legal name: ${esc(p.legalName)}${p.tradeName ? `<br>Trade name: ${esc(p.tradeName)}` : ""}
       <br>${esc([(p.status || "") + (p.cancelDate ? " (cancelled " + p.cancelDate + ")" : ""), p.constitution, p.taxpayerType, p.regDate && "Regd " + p.regDate].filter(Boolean).join(" · "))}
       <br>Location: ${esc([p.district, p.state].filter(Boolean).join(", "))}${p.address ? `<br>Principal place: ${esc(p.address)}` : ""}
       ${c.freqSource === "portal" ? "<br>Filing frequency taken from portal" : c.freqSource === "guessed" ? "<br>Filing frequency guessed from filing pattern — please confirm" : ""}`
    : `<span class="muted">Not yet checked on the GST portal.</span>`;
  const qs = [6, 9, 12, 3].map((m, i) => {
    const key = `${m === 3 ? ui.fy + 1 : ui.fy}-${String(m).padStart(2, "0")}`;
    const id = TC.quarterId(key);
    const v = (c.qfreq && c.qfreq[id]) || "";
    return `<label>Q${i + 1} (${["Apr–Jun", "Jul–Sep", "Oct–Dec", "Jan–Mar"][i]})
      <select data-q="${id}"><option value="">Default</option><option value="M" ${v === "M" ? "selected" : ""}>Monthly</option><option value="Q" ${v === "Q" ? "selected" : ""}>QRMP</option></select></label>`;
  });
  $("#clQ").innerHTML = qs.join("");
  $("#dlgClient").showModal();
}
$("#clSave").onclick = async () => {
  const c = clientBy(editing.gstin);
  c.name = $("#clName").value.trim();
  c.freq = $("#clFreq").value;
  c.group = $("#clGroup").value;
  c.staff = $("#clStaff").value.trim();
  c.from = $("#clFrom").value;
  c.inactive = $("#clInactive").checked;
  c.qfreq = c.qfreq || {};
  $("#clQ").querySelectorAll("select").forEach((s) => {
    if (s.value) c.qfreq[s.dataset.q] = s.value;
    else delete c.qfreq[s.dataset.q];
  });
  $("#dlgClient").close();
  await persist("Client saved");
};
$("#clDelete").onclick = async () => {
  if (!confirm("Delete this client and its filing history?")) return;
  data.clients = data.clients.filter((c) => c.gstin !== editing.gstin);
  delete data.status[editing.gstin];
  $("#dlgClient").close();
  await persist("Client deleted");
};

// ---------- cell ----------
function openCell(g, ret, k) {
  const c = clientBy(g);
  const s = TC.cellState(c, ret, k, data);
  editing = { gstin: g, ret, key: k };
  const rec = (data.status[g] && data.status[g][ret] && data.status[g][ret][k]) || {};
  $("#ceTitle").textContent = `${TC.RET_LABEL[ret]} — ${TC.periodLabel(k, s.freq)}`;
  $("#ceInfo").textContent = `${c.name || ""} (${g}) · Due ${TC.fmtDate(s.due)}${rec.src ? ` · last updated ${TC.fmtDate(rec.at)} from ${rec.src}` : ""}`;
  $("#ceFiled").checked = !!rec.filed;
  $("#ceDate").value = rec.date || "";
  $("#ceArn").value = rec.arn || "";
  $("#ceNote").value = rec.note || "";
  $("#dlgCell").showModal();
}
$("#ceToday").onclick = () => { $("#ceFiled").checked = true; $("#ceDate").value = TC.todayStr(); };
$("#ceDate").onchange = () => { if ($("#ceDate").value) $("#ceFiled").checked = true; };
$("#ceSave").onclick = async () => {
  const { gstin, ret, key } = editing;
  data.status[gstin] = data.status[gstin] || {};
  data.status[gstin][ret] = data.status[gstin][ret] || {};
  const filed = $("#ceFiled").checked;
  const note = $("#ceNote").value.trim();
  if (!filed && !note) delete data.status[gstin][ret][key];
  else data.status[gstin][ret][key] = { filed, date: filed ? $("#ceDate").value : "", arn: $("#ceArn").value.trim(), note, src: "manual", at: TC.todayStr() };
  $("#dlgCell").close();
  await persist("Saved");
};

// ---------- overrides ----------
function ovRow(o = { ret: "GSTR3B", period: "", applies: "ALL", date: "", note: "" }) {
  const tr = document.createElement("tr");
  tr.innerHTML = `<td><select class="r"><option value="GSTR1">GSTR-1</option><option value="GSTR3B">GSTR-3B</option></select></td>
    <td><input type="month" class="p" value="${esc(o.period)}"></td>
    <td><select class="a"><option value="ALL">All</option><option value="M">Monthly filers</option><option value="Q">QRMP (all states)</option><option value="QA">QRMP 22nd states</option><option value="QB">QRMP 24th states</option></select></td>
    <td><input type="date" class="d" value="${esc(o.date)}"></td><td><input class="n" value="${esc(o.note)}"></td><td><button class="btn small danger">✕</button></td>`;
  tr.querySelector(".r").value = o.ret;
  tr.querySelector(".a").value = o.applies;
  tr.querySelector("button").onclick = () => tr.remove();
  return tr;
}
$("#btnDue").onclick = () => {
  const b = $("#ovBody");
  b.innerHTML = "";
  data.overrides.forEach((o) => b.appendChild(ovRow(o)));
  $("#dlgDue").showModal();
};
$("#ovAdd").onclick = () => $("#ovBody").appendChild(ovRow());
$("#ovSave").onclick = async () => {
  data.overrides = [...$("#ovBody").querySelectorAll("tr")]
    .map((tr) => ({ ret: tr.querySelector(".r").value, period: tr.querySelector(".p").value, applies: tr.querySelector(".a").value, date: tr.querySelector(".d").value, note: tr.querySelector(".n").value.trim() }))
    .filter((o) => o.period && o.date);
  $("#dlgDue").close();
  await persist("Due dates saved");
};

// ---------- settings ----------
$("#btnSettings").onclick = () => {
  $("#stWarn").value = data.settings.warnDays;
  $("#stFrom").value = TC.trackFrom(data);
  $("#dlgSet").showModal();
};
$("#stSave").onclick = async () => {
  data.settings.warnDays = Math.max(1, Math.min(30, +$("#stWarn").value || 5));
  data.settings.trackFrom = $("#stFrom").value || "";
  $("#dlgSet").close();
  await persist("Settings saved");
};

// ---------- export / backup ----------
function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
const csvq = (v) => { const s = String(v ?? ""); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
const STATUS_TXT = { unverified: "Past due - not checked", filed: "Filed", late: "Filed late", overdue: "OVERDUE", soon: "Due soon", pending: "Pending", future: "", nofreq: "Freq not set" };

$("#btnCsv").onclick = () => {
  const months = TC.fyMonths(ui.fy);
  const head = ["Client", "GSTIN", "Legal name", "Trade name", "Location", "Principal place of business", "GSTIN status", "Frequency", "Staff"];
  months.forEach((k) => retsShown().forEach((r) => head.push(`${TC.RET_LABEL[r]} ${TC.MONTH_NAMES[+k.slice(5) - 1]}-${k.slice(2, 4)}`)));
  const rows = filteredClients().map((c) => {
    const p = c.portal || {};
    const row = [c.name, c.gstin, p.legalName, p.tradeName, [p.district, p.state].filter(Boolean).join(", "), p.address, p.status, FREQ_LABEL[c.freq || ""], c.staff];
    months.forEach((k) => retsShown().forEach((r) => {
      const s = TC.cellState(c, r, k, data);
      let t = STATUS_TXT[s.code] || "";
      if ((s.code === "filed" || s.code === "late") && s.rec.date) t += " " + TC.fmtDate(s.rec.date);
      row.push(t);
    }));
    return row;
  });
  download(`GST_filing_status_FY${TC.fyLabel(ui.fy)}.csv`, "﻿" + [head, ...rows].map((r) => r.map(csvq).join(",")).join("\r\n"), "text/csv");
};
$("#alertCsv").onclick = () => {
  const items = currentAlerts();
  const head = ["Client", "GSTIN", "Frequency", "Return", "Period", "Due date", "Status", "Days past due (-) / left", "Staff"];
  const rows = items.map((x) => [x.client.name, x.client.gstin, FREQ_LABEL[x.client.freq || ""], x.ret ? TC.RET_LABEL[x.ret] : "", x.key ? TC.periodLabel(x.key, x.freq) : "", TC.fmtDate(x.due), STATUS_TXT[x.code], x.days ?? "", x.client.staff]);
  download(`GST_action_list_${TC.todayStr()}.csv`, "﻿" + [head, ...rows].map((r) => r.map(csvq).join(",")).join("\r\n"), "text/csv");
};
$("#btnBackup").onclick = () => download(`GST_tracker_backup_${TC.todayStr()}.json`, JSON.stringify({ app: "gst-helper-tracker", v: 1, ...data }, null, 1), "application/json");
$("#btnRestore").onclick = () => $("#restoreFile").click();
$("#restoreFile").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    const j = JSON.parse(await f.text());
    if (!Array.isArray(j.clients)) throw new Error("Not a tracker backup file");
    if (!confirm(`Replace current data with backup (${j.clients.length} clients)?`)) return;
    data = { clients: j.clients, status: j.status || {}, checks: j.checks || {}, overrides: j.overrides || TC.DEFAULT_OVERRIDES, settings: Object.assign({}, TC.DEFAULT_SETTINGS, j.settings || {}) };
    await persist("Backup restored");
  } catch (err) {
    alert("Could not restore: " + err.message);
  } finally {
    e.target.value = "";
  }
};

// ---------- check on GST portal ----------
function openGstins() {
  return [...new Set(TC.alertsFor(data).filter((x) => x.code === "unverified" || x.code === "overdue").map((x) => x.client.gstin))];
}
$("#btnCheck").onclick = () => {
  $("#ckOpenN").textContent = openGstins().length;
  $("#ckViewN").textContent = filteredClients().filter((c) => !c.inactive).length;
  $("#ckNewN").textContent = data.clients.filter((c) => !c.inactive && !(data.checks[c.gstin] && data.checks[c.gstin].last)).length;
  $("#dlgCheck").showModal();
};
async function startQueue(openPublic) {
  const which = document.querySelector('input[name="ckWhich"]:checked').value;
  const list =
    which === "open" ? openGstins()
    : which === "nodata" ? data.clients.filter((c) => !c.inactive && !(data.checks[c.gstin] && data.checks[c.gstin].last)).map((c) => c.gstin)
    : filteredClients().filter((c) => !c.inactive).map((c) => c.gstin);
  if (!list.length) { toast("No clients to check"); return; }
  await chrome.storage.local.set({ portalQueue: { active: true, list, idx: 0, started: TC.todayStr(), failed: [] } });
  $("#dlgCheck").close();
  if (openPublic) chrome.tabs.create({ url: "https://services.gst.gov.in/services/searchtp" });
  else toast(`${list.length} client(s) queued — now open Search Taxpayer → Search by GSTIN/UIN in your logged-in GST tab`);
}
$("#ckStart").onclick = () => startQueue(false);
$("#ckOpenPublic").onclick = () => startQueue(true);

// ---------- filters & wiring ----------
$("#fySel").onchange = (e) => { ui.fy = +e.target.value; renderGrid(); };
$("#viewSeg").querySelectorAll("button").forEach((b) => (b.onclick = () => {
  ui.view = b.dataset.view;
  $("#viewSeg").querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
  renderGrid();
}));
$("#retSel").onchange = (e) => { ui.ret = e.target.value; renderGrid(); };
$("#staffSel").onchange = (e) => { ui.staff = e.target.value; renderGrid(); };
$("#search").oninput = (e) => { ui.q = e.target.value; renderGrid(); };
$("#onlyOpen").onchange = (e) => { ui.onlyOpen = e.target.checked; renderGrid(); };
document.querySelectorAll(".card[data-filter]").forEach((c) => (c.onclick = () => { ui.alertFilter = c.dataset.filter; renderSummary(); renderAlerts(); }));
$("#alertAll").onclick = () => { ui.alertFilter = "urgent"; renderSummary(); renderAlerts(); };
document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));

// refresh when the popup imports new data
chrome.storage.onChanged.addListener(async (ch, area) => {
  if (area === "local" && (ch.status || ch.clients || ch.overrides || ch.settings || ch.checks)) {
    if (document.querySelector("dialog[open]")) return;
    data = await TC.load();
    renderAll();
  }
});

(async () => {
  data = await TC.load();
  const p = new URLSearchParams(location.search);
  if (p.get("view")) ui.view = p.get("view");
  renderFY();
  renderAll();
  if (p.get("add")) $("#btnAdd").click();
})();
