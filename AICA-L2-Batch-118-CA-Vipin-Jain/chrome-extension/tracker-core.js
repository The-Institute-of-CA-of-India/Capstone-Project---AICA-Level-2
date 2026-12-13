// Shared tracker logic: periods, due dates, status, portal-table parsing.
// Used by tracker.html, popup.html and the background worker.
(function (root) {
  const RETURNS = ["GSTR1", "GSTR3B"];
  const RET_LABEL = { GSTR1: "GSTR-1", GSTR3B: "GSTR-3B" };
  const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  // QRMP GSTR-3B: 22nd for these state codes (Specified States-I), 24th for all others.
  const GROUP_A_STATES = new Set(["22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37"]);

  // Known notified extensions (editable in the tracker). applies: ALL | M | Q | QA | QB
  const DEFAULT_OVERRIDES = [
    { ret: "GSTR3B", period: "2026-03", applies: "M", date: "2026-04-21", note: "N/N 01/2026-CT dt 21.04.2026" }
  ];
  const DEFAULT_SETTINGS = { warnDays: 5, trackFrom: "" }; // trackFrom '' => start of current FY

  // ---------- date helpers (all dates are 'YYYY-MM-DD' strings) ----------
  const pad = (n) => String(n).padStart(2, "0");
  const ymd = (y, m, d) => `${y}-${pad(m)}-${pad(d)}`;
  function todayStr() {
    const d = new Date();
    return ymd(d.getFullYear(), d.getMonth() + 1, d.getDate());
  }
  function daysBetween(a, b) {
    // b - a in days
    const [ay, am, ad] = a.split("-").map(Number);
    const [by, bm, bd] = b.split("-").map(Number);
    return Math.round((Date.UTC(by, bm - 1, bd) - Date.UTC(ay, am - 1, ad)) / 86400000);
  }
  function addYears(dateStr, n) {
    const [y, m, d] = dateStr.split("-").map(Number);
    return ymd(y + n, m, d);
  }
  function fmtDate(s) {
    if (!s) return "";
    const [y, m, d] = s.split("-");
    return `${d}/${m}/${y}`;
  }

  // ---------- period helpers (period key = 'YYYY-MM'; quarterly returns use the quarter-end month) ----------
  const keyParts = (k) => k.split("-").map(Number);
  function nextMonth(k) {
    let [y, m] = keyParts(k);
    m++;
    if (m > 12) { m = 1; y++; }
    return [y, m];
  }
  const fyOfKey = (k) => { const [y, m] = keyParts(k); return m >= 4 ? y : y - 1; };
  const fyLabel = (fy) => `${fy}-${String(fy + 1).slice(2)}`;
  function fyMonths(fy) {
    const out = [];
    for (let i = 0; i < 12; i++) {
      const m = ((3 + i) % 12) + 1;
      out.push(`${m >= 4 ? fy : fy + 1}-${pad(m)}`);
    }
    return out;
  }
  const isQuarterEnd = (k) => [3, 6, 9, 12].includes(keyParts(k)[1]);
  function quarterEnd(k) {
    const [y, m] = keyParts(k);
    return `${y}-${pad(Math.ceil(m / 3) * 3)}`;
  }
  function quarterId(k) {
    const [, m] = keyParts(k);
    const q = m >= 4 ? Math.floor((m - 4) / 3) + 1 : 4;
    return `${fyLabel(fyOfKey(k))}-Q${q}`;
  }
  const QUARTER_NAMES = { 6: "Apr–Jun", 9: "Jul–Sep", 12: "Oct–Dec", 3: "Jan–Mar" };
  function periodLabel(k, freq) {
    const [y, m] = keyParts(k);
    if (freq === "Q") return `${QUARTER_NAMES[m]} ${y}`;
    return `${MONTH_NAMES[m - 1]} ${y}`;
  }
  function currentFY() { return fyOfKey(todayStr().slice(0, 7)); }

  // ---------- client helpers ----------
  const stateGroup = (c) => c.group || (GROUP_A_STATES.has(String(c.gstin).slice(0, 2)) ? "A" : "B");
  function effFreq(c, k) {
    return (c.qfreq && c.qfreq[quarterId(k)]) || c.freq || "";
  }

  // ---------- due dates ----------
  function dueDate(c, ret, k, overrides) {
    const freq = effFreq(c, k);
    if (!freq) return null;
    if (freq === "Q" && !isQuarterEnd(k)) return null; // QRMP months 1-2: no GSTR-1/3B return
    const grp = stateGroup(c);
    const ov = (overrides || []).find(
      (o) =>
        o.ret === ret && o.period === k &&
        (o.applies === "ALL" || o.applies === freq ||
          (o.applies === "QA" && freq === "Q" && grp === "A") ||
          (o.applies === "QB" && freq === "Q" && grp === "B"))
    );
    if (ov && ov.date) return ov.date;
    const [ny, nm] = nextMonth(k);
    let day;
    if (ret === "GSTR1") day = freq === "Q" ? 13 : 11;
    else day = freq === "Q" ? (grp === "A" ? 22 : 24) : 20;
    return ymd(ny, nm, day);
  }

  // ---------- status of one cell ----------
  // codes: na | nofreq | future | filed | late | pending | soon | overdue
  function cellState(c, ret, k, data, today) {
    today = today || todayStr();
    const settings = Object.assign({}, DEFAULT_SETTINGS, data.settings || {});
    if (k < trackFrom(data)) return { code: "na", untracked: true };
    if (c.from && k < c.from) return { code: "na" };
    const freq = effFreq(c, k);
    if (!freq) {
      const [fy, fm] = nextMonth(k);
      return today < ymd(fy, fm, 1) ? { code: "na" } : { code: "nofreq" };
    }
    const due = dueDate(c, ret, k, data.overrides || DEFAULT_OVERRIDES);
    if (!due) return { code: "na", freq };
    const rec = ((data.status || {})[c.gstin] || {})[ret]?.[k];
    if (rec && rec.filed) {
      const late = rec.date && rec.date > due;
      return { code: late ? "late" : "filed", due, rec, freq, lateBy: late ? daysBetween(due, rec.date) : 0 };
    }
    const [ny, nm] = nextMonth(k);
    if (today < ymd(ny, nm, 1)) return { code: "future", due, freq };
    const days = daysBetween(today, due);
    const out = { due, days, freq, rec };
    if (days < 0) {
      // Red only when a portal check made after the due date covered this period and did not show it filed
      const chk = (((data.checks || {})[c.gstin] || {})[ret] || {})[fyLabel(fyOfKey(k))];
      const verified = chk && chk.at > due && chk.minKey && chk.minKey <= k;
      out.code = verified ? "overdue" : "unverified";
      out.checkedAt = chk ? chk.at : "";
      // From July 2025 tax periods, returns cannot be filed after 3 years from the due date
      if (k >= "2025-07") {
        const bar = addYears(due, 3);
        out.timeBar = bar;
        out.timeBarDays = daysBetween(today, bar);
      }
    } else out.code = days <= settings.warnDays ? "soon" : "pending";
    return out;
  }

  function trackFrom(data) {
    const t = data && data.settings && data.settings.trackFrom;
    return t || `${currentFY()}-04`;
  }
  function monthsFrom(start, endKey) {
    const out = [];
    let k = start;
    for (let i = 0; i < 60 && k <= endKey; i++) {
      out.push(k);
      const [y, m] = nextMonth(k);
      k = `${y}-${pad(m)}`;
    }
    return out;
  }

  // All open items (overdue / due soon / pending / frequency missing) for the action list
  function alertsFor(data, today, opts) {
    today = today || todayStr();
    const keys = monthsFrom(trackFrom(data), today.slice(0, 7));
    const items = [];
    for (const c of data.clients || []) {
      if (c.inactive) continue;
      if (!c.freq) {
        items.push({ client: c, code: "nofreq", ret: "", key: "", sort: -99999 });
        continue;
      }
      for (const k of keys) {
        for (const ret of RETURNS) {
          const s = cellState(c, ret, k, data, today);
          if (["overdue", "unverified", "soon"].includes(s.code) || (opts && opts.includePending && s.code === "pending")) {
            items.push({ client: c, ret, key: k, ...s, sort: s.days });
          }
        }
      }
    }
    items.sort((a, b) => a.sort - b.sort);
    return items;
  }

  function counts(data, today) {
    const a = alertsFor(data, today, { includePending: true });
    return {
      overdue: a.filter((x) => x.code === "overdue").length,
      unverified: a.filter((x) => x.code === "unverified").length,
      soon: a.filter((x) => x.code === "soon").length,
      pending: a.filter((x) => x.code === "pending").length,
      nofreq: a.filter((x) => x.code === "nofreq").length
    };
  }

  // ---------- parsing filing tables copied from the GST portal ----------
  const MONTH_MAP = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12,
    january: 1, february: 2, march: 3, april: 4, june: 6, july: 7, august: 8, september: 9, october: 10, november: 11, december: 12 };

  function normRet(s) {
    const t = String(s || "").toUpperCase().replace(/[\s_]/g, "");
    if (/GSTR-?3B/.test(t)) return "GSTR3B";
    if (/GSTR-?1(?![0-9A-Z])/.test(t) || /GSTR-?1\/IFF|IFF/.test(t)) return "GSTR1";
    return null;
  }

  function parseDate(s) {
    s = String(s || "").trim();
    let m = s.match(/(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})/);
    if (m) return ymd(+m[3], +m[2], +m[1]);
    m = s.match(/(\d{1,2})[\s\-\/]([A-Za-z]{3,9})[\s\-\/,]*(\d{4})/);
    if (m && MONTH_MAP[m[2].toLowerCase()]) return ymd(+m[3], MONTH_MAP[m[2].toLowerCase()], +m[1]);
    m = s.match(/(\d{4})-(\d{2})-(\d{2})/);
    if (m) return ymd(+m[1], +m[2], +m[3]);
    return "";
  }

  // Returns 'YYYY-MM' (quarter ranges -> quarter-end month)
  function parsePeriod(periodText, fyText) {
    const t = String(periodText || "").trim();
    const fyRe = /(20\d{2})\s*[-–\/]\s*(20\d{2}|\d{2})(?!\d)/;
    const fyCol = String(fyText || "").match(fyRe);
    const fyIn = t.match(fyRe);
    const fyStart = fyCol ? +fyCol[1] : fyIn ? +fyIn[1] : null;
    const low = (fyIn ? t.replace(fyIn[0], " ") : t).toLowerCase();
    const yearFor = (m) => (fyStart ? (m >= 4 ? fyStart : fyStart + 1) : null);

    // MMYYYY e.g. 102025
    let m = t.match(/^(\d{2})(\d{4})$/);
    if (m) return `${m[2]}-${m[1]}`;
    // YYYY-MM or MM/YYYY
    m = t.match(/^(\d{4})-(\d{2})$/);
    if (m) return `${m[1]}-${m[2]}`;
    m = t.match(/^(\d{1,2})[\/\-](\d{4})$/);
    if (m) return `${m[2]}-${pad(+m[1])}`;

    // explicit quarter "Q3"
    m = low.match(/\bq\s*([1-4])\b/);
    if (m && fyStart) {
      const endM = [6, 9, 12, 3][+m[1] - 1];
      return `${yearFor(endM)}-${pad(endM)}`;
    }
    // month names (one, or a range like Jul-Sep / October - December 2025)
    const names = [...low.matchAll(/[a-z]+/g)].map((x) => x[0]).filter((w) => MONTH_MAP[w]);
    if (!names.length) return null;
    const endM = MONTH_MAP[names[names.length - 1]];
    const ys = low.match(/\b(20\d{2})\b/g);
    const y = ys ? +ys[ys.length - 1] : yearFor(endM);
    if (!y) return null;
    return `${y}-${pad(endM)}`;
  }

  // tables: [{title, rows:[[...]]}] as produced by the popup's page extractor
  function parseFilingTables(tables) {
    const entries = [];
    for (const tb of tables || []) {
      const rows = tb.rows || [];
      let h = -1;
      for (let i = 0; i < Math.min(rows.length, 4); i++) {
        const r = rows[i].map((x) => x.toLowerCase());
        if (r.some((x) => /period|month|quarter/.test(x)) && r.some((x) => /status|date of filing|filing date|filed/.test(x))) { h = i; break; }
      }
      if (h < 0) continue;
      const head = rows[h].map((x) => x.toLowerCase());
      const col = (re, not) => head.findIndex((x) => re.test(x) && !(not && not.test(x)));
      const cRet = col(/return\s*type|^return$|form/);
      const cFy = col(/financial\s*year|^f\.?y/);
      const cPer = col(/tax\s*period|return\s*period|period|month|quarter/, /financial/);
      const cDate = col(/date\s*of\s*filing|filing\s*date|filed\s*on|date/);
      const cStat = col(/status/);
      const cArn = col(/\barn\b/);
      const titleRet = normRet(tb.title);
      for (const r of rows.slice(h + 1)) {
        const ret = (cRet >= 0 && normRet(r[cRet])) || titleRet;
        if (!ret || cPer < 0) continue;
        const key = parsePeriod(r[cPer], cFy >= 0 ? r[cFy] : "");
        if (!key) continue;
        const st = cStat >= 0 ? r[cStat] : "";
        const date = cDate >= 0 ? parseDate(r[cDate]) : "";
        let filed;
        if (st) filed = /filed/i.test(st) && !/not\s*filed|submitted/i.test(st);
        else filed = !!date;
        entries.push({ ret, key, filed, date, arn: cArn >= 0 ? r[cArn] : "", statusText: st });
      }
    }
    return entries;
  }

  // Merge parsed entries into data.status for one GSTIN. Returns number of changed cells.
  function applyEntries(data, gstin, entries, src) {
    data.status = data.status || {};
    const s = (data.status[gstin] = data.status[gstin] || {});
    let n = 0;
    if (src !== "manual") {
      data.checks = data.checks || {};
      const ck = (data.checks[gstin] = data.checks[gstin] || {});
      ck.last = todayStr();
      for (const e of entries) {
        const fy = fyLabel(fyOfKey(e.key));
        ck[e.ret] = ck[e.ret] || {};
        const cur = ck[e.ret][fy];
        if (!cur || cur.at !== todayStr()) ck[e.ret][fy] = { at: todayStr(), minKey: e.key };
        else if (e.key < cur.minKey) cur.minKey = e.key;
      }
    }
    for (const e of entries) {
      if (!e.filed) continue; // never un-file from a scrape
      s[e.ret] = s[e.ret] || {};
      const old = s[e.ret][e.key];
      if (old && old.filed && old.date === e.date) continue;
      s[e.ret][e.key] = { filed: true, date: e.date || (old && old.date) || "", arn: e.arn || (old && old.arn) || "", src: src || "portal", at: todayStr() };
      n++;
    }
    return n;
  }

  // Guess filing frequency from filed GSTR-3B (or GSTR-1) periods: any non-quarter-end month => Monthly
  function inferFreq(entries) {
    const pick = (ret) => [...new Set(entries.filter((e) => e.filed && e.ret === ret).map((e) => e.key))];
    let keys = pick("GSTR3B");
    if (keys.length < 2) keys = pick("GSTR1");
    if (!keys.length) return null;
    const recent = keys.sort().slice(-6);
    if (recent.some((k) => !isQuarterEnd(k))) return "M";
    return recent.length >= 2 ? "Q" : null;
  }

  // "SHOW RETURN FILING FREQUENCY" table -> { "2026-27-Q3": "M" | "Q", ... }
  function parseFreqTables(tables) {
    const out = {};
    for (const tb of tables || []) {
      let fyCtx = (String(tb.title || "").match(/(20\d{2})\s*-\s*(?:20)?\d{2}/) || [])[1];
      for (const r of tb.rows || []) {
        const line = r.join(" | ");
        const fyM = line.match(/(20\d{2})\s*-\s*(?:20)?\d{2}/);
        if (fyM) fyCtx = fyM[1];
        const fm = line.match(/\b(monthly|quarterly)\b/i);
        if (!fm || !fyCtx) continue;
        let q = null;
        let m = line.match(/\bq(?:uarter)?\s*[-:]?\s*([1-4])\b/i);
        if (m) q = +m[1];
        else if ((m = line.match(/\b(apr|jul|oct|jan)[a-z]*\b/i))) q = { apr: 1, jul: 2, oct: 3, jan: 4 }[m[1].toLowerCase()];
        if (!q) continue;
        out[`${fyLabel(+fyCtx)}-Q${q}`] = /^m/i.test(fm[1]) ? "M" : "Q";
      }
    }
    return out;
  }
  // Apply portal frequency: latest quarter becomes the default, other quarters kept as exceptions
  function applyFreqMap(c, map) {
    const ids = Object.keys(map).sort();
    if (!ids.length) return false;
    const latest = map[ids[ids.length - 1]];
    c.freq = latest;
    c.qfreq = c.qfreq || {};
    for (const id of ids) {
      if (map[id] !== latest) c.qfreq[id] = map[id];
      else delete c.qfreq[id];
    }
    c.freqSource = "portal";
    return true;
  }

  // ---------- storage ----------
  async function load() {
    const d = await chrome.storage.local.get(["clients", "status", "overrides", "settings", "checks"]);
    return {
      clients: d.clients || [],
      status: d.status || {},
      checks: d.checks || {},
      overrides: d.overrides || DEFAULT_OVERRIDES.slice(),
      settings: Object.assign({}, DEFAULT_SETTINGS, d.settings || {})
    };
  }
  async function save(data) {
    await chrome.storage.local.set({ clients: data.clients, status: data.status, checks: data.checks || {}, overrides: data.overrides, settings: data.settings });
  }

  root.TC = {
    RETURNS, RET_LABEL, MONTH_NAMES, DEFAULT_OVERRIDES, DEFAULT_SETTINGS,
    todayStr, daysBetween, fmtDate, fyMonths, fyLabel, fyOfKey, currentFY, isQuarterEnd, quarterEnd, quarterId,
    periodLabel, stateGroup, trackFrom, effFreq, dueDate, cellState, alertsFor, counts,
    normRet, parseDate, parsePeriod, parseFilingTables, applyEntries, inferFreq, parseFreqTables, applyFreqMap, load, save
  };
})(typeof self !== "undefined" ? self : globalThis);
if (typeof module !== "undefined") module.exports = globalThis.TC;
