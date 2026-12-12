// FinTote. Copyright (c) 2026 Kavitha Rao D B (Mys). MIT License, see LICENSE.
/* FinTote v1: everything runs on the phone; data is kept in localStorage. */
(function () {
  "use strict";
  var KEY = "fintote.v1";
  var $ = function (id) { return document.getElementById(id); };
  var CURRENCIES = [
    ["INR", "INR Indian Rupee"], ["USD", "USD US Dollar"], ["EUR", "EUR Euro"], ["GBP", "GBP British Pound"],
    ["AED", "AED UAE Dirham"], ["SGD", "SGD Singapore Dollar"], ["AUD", "AUD Australian Dollar"],
    ["CAD", "CAD Canadian Dollar"], ["MYR", "MYR Malaysian Ringgit"], ["SAR", "SAR Saudi Riyal"],
    ["JPY", "JPY Japanese Yen"], ["LKR", "LKR Sri Lankan Rupee"], ["NPR", "NPR Nepalese Rupee"], ["BDT", "BDT Bangladeshi Taka"]
  ];
  // Words shown first when they match what is typed.
  var PRI = ["food","food order","fuel","fruits","fees","groceries","gas","gift","milk","medicine","movie","rent","recharge",
    "salary","sip","vegetables","electricity","eating out","doctor","dining","clothes","taxi","auto","tea",
    "travel","internet","water","petrol","shoes","books","bus","bread","bank charges","cab","coffee","dal",
    "emi","eggs","haircut","insurance premium","jewellery","kids","lunch out","maid","netflix","oil","parking",
    "rice","snacks","school fees","toll","tuition","uniform","vegetables","wifi","yoga class","zoo"];

  /* ---------- state ---------- */
  var S = load();
  function load() {
    try { var s = JSON.parse(localStorage.getItem(KEY)); if (s && s.entries) return s; } catch (e) {}
    return { cur: null, entries: [], learned: {}, use: {}, rec: [] };
  }
  function save() { localStorage.setItem(KEY, JSON.stringify(S)); }

  /* ---------- word index ---------- */
  // Levels: Class (E/O/L) > Broad > Category > Item (what the user types)
  var WORDS = {}, CATS = {}, BROADS = Object.keys(DICT); // CATS: category -> { b: broad, k: kind }
  BROADS.forEach(function (b) {
    var B = DICT[b];
    Object.keys(B.cats).forEach(function (cat) {
      var c = B.cats[cat]; CATS[cat] = { b: b, k: B.k };
      ["E", "O", "L"].forEach(function (t) {
        if (!c[t]) return;
        c[t].split(",").forEach(function (w) {
          w = norm(w); if (w && !WORDS[w]) WORDS[w] = { cat: cat, k: B.k, t: B.k === "expense" ? t : "" };
        });
      });
    });
  });
  function broadOf(cat) { return CATS[cat] ? CATS[cat].b : "Others"; }
  function norm(s) { return String(s || "").toLowerCase().replace(/\s+/g, " ").trim(); }
  function lookup(w) {
    if (S.learned[w]) { var l = S.learned[w]; return { cat: l.cat, k: CATS[l.cat] ? CATS[l.cat].k : "expense", t: l.t }; }
    return WORDS[w] || null;
  }
  function classify(text) {
    var w = norm(text);
    var hit = lookup(w) || (w.slice(-1) === "s" && lookup(w.slice(0, -1))) || lookup(w + "s");
    if (hit) return hit;
    // longest known word or phrase inside the text, e.g. "petrol for car" -> petrol
    var best = null, padded = " " + w + " ";
    var all = Object.keys(WORDS).concat(Object.keys(S.learned));
    for (var i = 0; i < all.length; i++) {
      var k = all[i];
      if (k.length > 2 && padded.indexOf(" " + k + " ") >= 0 && (!best || k.length > best.length)) best = k;
    }
    if (best) return lookup(best);
    // start of a known word, e.g. "veg" -> vegetables
    if (w.length >= 3) {
      var s = suggest(w, 1)[0];
      if (s && s.indexOf(w) === 0) return lookup(s);
    }
    return { cat: "Others", k: "expense", t: "E" };
  }
  function suggest(q, max, only) {
    q = norm(q); if (!q) return [];
    var pool = Object.keys(WORDS).concat(Object.keys(S.learned).filter(function (k) { return !WORDS[k]; }));
    if (only) pool = pool.filter(function (w) { var c = lookup(w); return c && c.k === only; });
    var res = [];
    pool.forEach(function (w) {
      var r;
      if (w.indexOf(q) === 0) r = 0;
      else if (w.indexOf(" " + q) > 0) r = 1;
      else return;
      var p = PRI.indexOf(w);
      res.push([w, r, -(S.use[w] || 0), p < 0 ? 999 : p, w.length]);
    });
    res.sort(function (a, b) { return a[2] - b[2] || a[1] - b[1] || a[3] - b[3] || a[4] - b[4] || (a[0] < b[0] ? -1 : 1); });
    return res.slice(0, max || 5).map(function (x) { return x[0]; });
  }

  /* ---------- helpers ---------- */
  var TAGS = { E: "Essential", O: "Optional", L: "Luxury" };
  function today() { var d = new Date(); return iso(d); }
  function iso(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  var ACR = /^(fd|rd|sip|mf|ppf|epf|vpf|nps|nsc|kvp|ssy|emi|elss|etf|ipo|sgb|lpg|png|cng|puc|ac|tv|dth|ott|gst|tds|ro|ev|ecg|mri|ngo|lic|atm|pg|ca)$/;
  function cap(s) { return s.split(" ").map(function (w, i) { return ACR.test(w) ? w.toUpperCase() : i === 0 ? w.charAt(0).toUpperCase() + w.slice(1) : w; }).join(" "); }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function money(n) {
    var code = S.cur || "INR";
    try { return new Intl.NumberFormat(code === "INR" ? "en-IN" : undefined, { style: "currency", currency: code, currencyDisplay: "code", maximumFractionDigits: 2, minimumFractionDigits: n % 1 ? 2 : 0 }).format(n); }
    catch (e) { return code + " " + Math.round(n * 100) / 100; }
  }
  function curSymbol() { return S.cur || "INR"; }

  var MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  // dd-mmm-yyyy, e.g. 10-Dec-2026
  function niceDate(d) { var p = d.split("-"); return p[2] + "-" + MONTHS[+p[1] - 1] + "-" + p[0]; }
  function parseDate(s) { // accepts 2026-12-10 or 10-Dec-2026
    s = String(s).trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    var m = s.match(/^(\d{1,2})[-\s\/]([A-Za-z]{3})[A-Za-z]*[-\s\/](\d{4})$/);
    if (!m) return null;
    var mi = MONTHS.map(function (x) { return x.toLowerCase(); }).indexOf(m[2].toLowerCase());
    return mi < 0 ? null : m[3] + "-" + pad(mi + 1) + "-" + pad(+m[1]);
  }
  function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }

  /* ---------- add screen ---------- */
  var what = $("what"), amount = $("amount"), sugg = $("sugg"), dateIn = $("date");
  // Paid by: one-tap buttons
  function payGet(id) { var b = $(id).querySelector(".on"); return b ? b.dataset.m : "UPI"; }
  function paySet(id, m) { [].forEach.call($(id).children, function (b) { b.classList.toggle("on", b.dataset.m === m); }); }
  ["mode", "rMode"].forEach(function (id) { $(id).addEventListener("click", function (e) { var b = e.target.closest("button"); if (b) paySet(id, b.dataset.m); }); });
  var dateTouched = false, K = "expense";
  dateIn.value = today();
  function showDate() { $("dateTxt").innerHTML = niceDate(dateIn.value) + (dateIn.value === today() ? "<small>today</small>" : ""); }
  showDate();
  // Laptops: clicking the box should open the calendar (the real date field is invisible on top)
  function openPicker(inp) { if (inp.showPicker) { try { inp.showPicker(); } catch (e) {} } }
  dateIn.addEventListener("click", function () { openPicker(dateIn); });
  dateIn.addEventListener("change", function () { if (!dateIn.value) dateIn.value = today(); dateTouched = dateIn.value !== today(); showDate(); });
  function setKind(k) {
    K = k;
    [].forEach.call($("kind").children, function (b) { b.classList.toggle("on", b.dataset.k === k); });
  }
  $("kind").addEventListener("click", function (e) { var b = e.target.closest("button"); if (b) { setKind(b.dataset.k); renderSugg(); autoTag(); } });
  // Essential / Optional / Luxury: set automatically from the item, can be changed by tapping
  var T = "E", tagTouched = false, autoT = "E";
  function setTag(t) { T = t; [].forEach.call($("tagSel").children, function (b) { b.classList.toggle("on", b.dataset.t === t); }); }
  function autoTag() {
    var text = what.value.replace(/\s+\d[\d,]*\.?\d*$/, "").trim();
    var c = text ? classify(text) : null;
    var isExp = K === "expense" && (!c || c.k === "expense");
    $("tagSel").hidden = !isExp;
    autoT = c && c.t ? c.t : "E";
    if (!tagTouched) setTag(autoT);
  }
  $("tagSel").addEventListener("click", function (e) { var b = e.target.closest("button"); if (b) { tagTouched = true; setTag(b.dataset.t); } });
  what.addEventListener("input", autoTag);

  var hi = -1, items = [];
  function renderSugg() {
    var q = what.value.replace(/[\d.,\s]+$/, "");
    items = suggest(q, 5, K === "earning" ? "earning" : null); hi = -1;
    if (!items.length || (items.length === 1 && items[0] === norm(q))) { sugg.hidden = true; return; }
    sugg.innerHTML = items.map(function (w, i) {
      var c = lookup(w);
      return '<li data-i="' + i + '"><span>' + esc(cap(w)) + "</span><small>" + esc(c.cat) + "</small></li>";
    }).join("");
    sugg.hidden = false;
  }
  what.addEventListener("input", renderSugg);
  what.addEventListener("keydown", function (e) {
    if (sugg.hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      hi = (hi + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length;
      [].forEach.call(sugg.children, function (li, i) { li.classList.toggle("hi", i === hi); });
    } else if (e.key === "Enter" && hi >= 0) { e.preventDefault(); pick(items[hi]); }
  });
  sugg.addEventListener("mousedown", function (e) { e.preventDefault(); });
  sugg.addEventListener("click", function (e) {
    var li = e.target.closest("li"); if (li) pick(items[+li.dataset.i]);
  });
  function pick(w) {
    var num = (what.value.match(/(\d[\d,]*\.?\d*)\s*$/) || [])[1];
    what.value = cap(w); sugg.hidden = true;
    var c = lookup(w); if (c && c.k === "earning") setKind("earning");
    autoTag();
    if (num && !amount.value) amount.value = num.replace(/,/g, "");
    amount.focus();
  }
  what.addEventListener("blur", function () { setTimeout(function () { sugg.hidden = true; }, 150); });

  $("box").addEventListener("submit", function (e) {
    e.preventDefault();
    var text = what.value.trim(), a = amount.value;
    var m = text.match(/^(.*?)\s+(\d[\d,]*\.?\d*)$/); // "food 250" typed in the item box
    if (m && !a) { text = m[1]; a = m[2].replace(/,/g, ""); }
    if (!text) { what.focus(); return; }
    var n = parseFloat(a);
    if (!(n > 0)) { if (document.activeElement === what) { amount.focus(); } else { amount.focus(); flash("Enter the amount", true); } return; }
    var c = classify(text);
    if (K === "earning" && c.k !== "earning") {
      c = { cat: "Other Income", k: "earning", t: "" };
    }
    if (c.k === "expense") {
      if (T !== c.t) S.learned[norm(text)] = { cat: c.cat, t: T }; // remember the user's choice for this word
      c = { cat: c.cat, k: c.k, t: T };
    }
    var e2 = { id: uid(), d: dateIn.value || today(), item: cap(norm(text)), cat: c.cat, k: c.k, t: c.t, a: Math.round(n * 100) / 100 };
    e2.mode = payGet("mode");
    S.entries.push(e2);
    var key = norm(text); S.use[key] = (S.use[key] || 0) + 1;
    save();
    flash("Saved " + e2.item + " " + money(n) + " · " + c.cat + (c.t ? " · " + TAGS[c.t] : "") + " · " + e2.mode);
    renderBackup();
    what.value = ""; amount.value = ""; sugg.hidden = true; paySet("mode", "UPI"); setKind("expense"); tagTouched = false; autoTag(); what.focus();
  });
  what.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && (sugg.hidden || hi < 0)) {
      e.preventDefault();
      if (/\s\d[\d,]*\.?\d*$/.test(what.value) && !amount.value) $("go").click(); else amount.focus();
    }
  });

  /* ---------- recurring entries ---------- */
  function addPeriod(d, rep, startDay) {
    var p = d.split("-").map(Number), y = p[0], m = p[1] - 1;
    if (rep === "W") return iso(new Date(y, m, p[2] + 7));
    if (rep === "M") m += 1; else if (rep === "Q") m += 3; else y += 1;
    var last = new Date(y, m + 1, 0).getDate(); // keep the original day, capped at month end (e.g. 31st -> 30th)
    var dt = new Date(y, m, Math.min(startDay, last));
    return iso(dt);
  }
  function runRecurring() {
    if (!S.rec || !S.rec.length) return 0;
    var t = today(), added = 0;
    S.rec.forEach(function (r) {
      var day = +r.start.slice(8), next = r.last ? addPeriod(r.last, r.rep, day) : r.start, guard = 0;
      while (next <= t && guard++ < 1000) {
        S.entries.push({ id: uid(), d: next, item: r.item, cat: r.cat, k: r.k, t: r.t, a: r.a, rec: r.id, rep: r.rep, mode: r.mode || "UPI" });
        r.last = next; added++;
        next = addPeriod(r.last, r.rep, day);
      }
    });
    if (added) save();
    return added;
  }
  function renderRec() {
    var list = S.rec || [];
    $("recList").innerHTML = list.map(function (r) {
      return "<li><div class='l'><div>" + esc(r.item) + " · " + money(r.a) + "</div><small>" + (REP[r.rep] || "") + " from " + niceDate(r.start) + " · " + esc(r.mode || "UPI") + " · " + esc(r.cat) + "</small></div><button class='ghost' style='width:auto;margin:0;padding:8px 12px' data-stop='" + r.id + "'>Stop</button></li>";
    }).join("");
    $("recNone").hidden = list.length > 0;
    [].forEach.call($("recList").querySelectorAll("[data-stop]"), function (b) {
      b.addEventListener("click", function () {
        if (!confirm("Stop repeating this? Past entries stay.")) return;
        S.rec = S.rec.filter(function (r) { return r.id !== b.dataset.stop; }); save(); renderRec();
      });
    });
  }
  // Recurring tab form
  var rDate = $("rDate"), RK = "expense";
  rDate.value = today();
  function showRDate() { $("rDateTxt").innerHTML = niceDate(rDate.value) + (rDate.value === today() ? "<small>today</small>" : ""); }
  showRDate();
  rDate.addEventListener("click", function () { openPicker(rDate); });
  rDate.addEventListener("change", function () { if (!rDate.value) rDate.value = today(); showRDate(); });
  function setRKind(k) { RK = k; [].forEach.call($("rKind").children, function (b) { b.classList.toggle("on", b.dataset.k === k); }); }
  $("rKind").addEventListener("click", function (e) { var b = e.target.closest("button"); if (b) setRKind(b.dataset.k); });
  $("rWhat").addEventListener("input", function () { var c = classify($("rWhat").value.trim() || "x"); if ($("rWhat").value.trim() && c.k === "earning") setRKind("earning"); });
  $("rbox").addEventListener("submit", function (e) {
    e.preventDefault();
    var text = $("rWhat").value.trim(), n = parseFloat($("rAmt").value), msg = $("rMsg");
    msg.style.color = "var(--bad)";
    if (!text) { msg.textContent = "Enter the item"; $("rWhat").focus(); return; }
    if (!(n > 0)) { msg.textContent = "Enter the amount"; $("rAmt").focus(); return; }
    var c = classify(text);
    if (RK === "earning" && c.k !== "earning") c = { cat: "Other Income", k: "earning", t: "" };
    if (RK === "expense" && c.k === "earning") c = { cat: "Others", k: "expense", t: "E" };
    var r = { id: uid(), item: cap(norm(text)), cat: c.cat, k: c.k, t: c.k === "expense" ? (c.t || "E") : "", a: Math.round(n * 100) / 100,
      start: rDate.value || today(), rep: $("rFreq").value, mode: payGet("rMode"), last: null };
    S.rec = S.rec || []; S.rec.push(r); save();
    var added = runRecurring();
    msg.style.color = "";
    msg.textContent = "Saved " + r.item + " " + money(r.a) + " · " + REP[r.rep] + (added ? " · " + added + " entr" + (added > 1 ? "ies" : "y") + " added up to today" : " · first on " + niceDate(r.start));
    $("rWhat").value = ""; $("rAmt").value = ""; $("rFreq").value = "M"; paySet("rMode", "UPI"); setRKind("expense");
    rDate.value = today(); showRDate(); renderRec(); renderBackup();
  });
  var ft;
  function flash(msg, warn) {
    var f = $("flash"); f.textContent = msg; f.style.color = warn ? "var(--bad)" : ""; f.style.opacity = 1;
    clearTimeout(ft); ft = setTimeout(function () { f.style.opacity = 0; }, 3500);
  }

  /* ---------- navigation ---------- */
  [].forEach.call(document.querySelectorAll(".bottom button"), function (b) {
    b.addEventListener("click", function () { go(b.dataset.v); });
  });
  function go(v) {
    [].forEach.call(document.querySelectorAll(".bottom button"), function (b) { b.classList.toggle("on", b.dataset.v === v); });
    [].forEach.call(document.querySelectorAll(".view"), function (s) { s.classList.toggle("active", s.id === "view-" + v); });
    if (v === "sum") renderReport();
    if (v === "add") { $("cur").textContent = curSymbol(); }
    if (v === "set") { renderBackup(); renderPinState(); }
    if (v === "rec") { $("rCur").textContent = curSymbol(); $("rMsg").textContent = ""; renderRec(); }
    if (v === "add") renderBackup();
    window.scrollTo(0, 0);
  }

  /* ---------- report ---------- */
  var P = { p: "month", day: today(), month: today().slice(0, 7), year: new Date().getFullYear(), mid: 5, long: 10 };
  [].forEach.call(document.querySelectorAll("#sumTabs button"), function (b) {
    b.addEventListener("click", function () {
      P.p = b.dataset.p;
      [].forEach.call(document.querySelectorAll("#sumTabs button"), function (x) { x.classList.toggle("on", x === b); });
      renderReport();
    });
  });
  function range() {
    var y = new Date().getFullYear();
    if (P.p === "day") return [P.day, P.day];
    if (P.p === "month") return [P.month + "-01", P.month + "-31"];
    if (P.p === "year") return [P.year + "-01-01", P.year + "-12-31"];
    var n = P.p === "mid" ? P.mid : P.long;
    return [(y - n + 1) + "-01-01", y + "-12-31"];
  }
  function label() {
    var y = new Date().getFullYear();
    if (P.p === "day") return niceDate(P.day);
    if (P.p === "month") { var p = P.month.split("-"); return MONTHS[+p[1] - 1] + " " + p[0]; }
    if (P.p === "year") return String(P.year);
    var n = P.p === "mid" ? P.mid : P.long;
    return (P.p === "mid" ? "Mid Term" : "Long Term") + ", " + n + " years (" + (y - n + 1) + "–" + y + ")";
  }
  function inRange() { var r = range(); return S.entries.filter(function (e) { return e.d >= r[0] && e.d <= r[1]; }); }
  function totals(list) {
    var t = { earn: 0, ess: 0, opt: 0, lux: 0, inv: 0 };
    list.forEach(function (e) {
      if (e.k === "earning") t.earn += e.a; else if (e.k === "investment") t.inv += e.a;
      else if (e.t === "O") t.opt += e.a; else if (e.t === "L") t.lux += e.a; else t.ess += e.a;
    });
    t.spend = t.ess + t.opt + t.lux; t.left = t.earn - t.spend - t.inv;
    return t;
  }
  function renderPick() {
    var el = $("sumPick"), h = "";
    if (P.p === "day") h = '<button data-s="-1">‹</button><label class="dpick">' + niceDate(P.day) + '<input type="date" id="pv" value="' + P.day + '"></label><button data-s="1">›</button>';
    else if (P.p === "month") h = '<button data-s="-1">‹</button><input type="month" id="pv" value="' + P.month + '"><button data-s="1">›</button>';
    else if (P.p === "year") h = '<button data-s="-1">‹</button><b style="min-width:70px;text-align:center">' + P.year + '</b><button data-s="1">›</button>';
    else {
      var opts = P.p === "mid" ? [3, 4, 5] : [5, 6, 7, 8, 9, 10], cur = P.p === "mid" ? P.mid : P.long;
      h = "<span class='muted'>Last</span><select id='pv'>" + opts.map(function (o) { return "<option" + (o === cur ? " selected" : "") + ">" + o + "</option>"; }).join("") + "</select><span class='muted'>years</span>";
    }
    el.innerHTML = h;
    var pv = $("pv");
    if (pv && pv.type === "date") pv.addEventListener("click", function () { openPicker(pv); });
    if (pv) pv.addEventListener("change", function () {
      if (P.p === "day" && pv.value) P.day = pv.value;
      else if (P.p === "month" && pv.value) P.month = pv.value;
      else if (P.p === "mid") P.mid = +pv.value; else if (P.p === "long") P.long = +pv.value;
      renderReport();
    });
    [].forEach.call(el.querySelectorAll("button"), function (b) {
      b.addEventListener("click", function () { step(+b.dataset.s); });
    });
  }
  function step(s) {
    if (P.p === "day") { var d = new Date(P.day + "T12:00:00"); d.setDate(d.getDate() + s); P.day = iso(d); }
    else if (P.p === "month") { var p = P.month.split("-"), m = new Date(+p[0], +p[1] - 1 + s, 1); P.month = m.getFullYear() + "-" + pad(m.getMonth() + 1); }
    else if (P.p === "year") P.year += s;
    renderReport();
  }
  function renderReport() {
    renderPick();
    var list = inRange(), t = totals(list);
    $("stats").innerHTML =
      stat("Earnings", t.earn, "inc") + stat("Spent", t.spend) +
      stat("Essential", t.ess, "tagE") + stat("Optional", t.opt, "tagO") +
      stat("Luxury", t.lux, "tagL") + stat("Investment", t.inv) +
      stat("Surplus / Deficit", t.left, t.left >= 0 ? "pos" : "neg", true);
    // by broad, then category
    var by = {};
    list.forEach(function (e) {
      var b = broadOf(e.cat);
      by[b] = by[b] || { a: 0, k: e.k, c: {} }; by[b].a += e.a;
      by[b].c[e.cat] = (by[b].c[e.cat] || 0) + e.a;
    });
    var cats = Object.keys(by).sort(function (a, b) { return order(by[a].k) - order(by[b].k) || by[b].a - by[a].a; });
    var max = Math.max.apply(null, cats.map(function (c) { return by[c].k === "expense" ? by[c].a : 0; }).concat([1]));
    var rows = "";
    // by month / by year for longer periods
    if (P.p === "year" || P.p === "mid" || P.p === "long") {
      var groups = {}, keys = [];
      if (P.p === "year") for (var i = 1; i <= 12; i++) keys.push(P.year + "-" + pad(i));
      else { var r = range(); for (var y = +r[0].slice(0, 4); y <= +r[1].slice(0, 4); y++) keys.push(String(y)); }
      keys.forEach(function (k) { groups[k] = []; });
      list.forEach(function (e) { var k = P.p === "year" ? e.d.slice(0, 7) : e.d.slice(0, 4); if (groups[k]) groups[k].push(e); });
      rows += keys.map(function (k) {
        var g = totals(groups[k]);
        var name = P.p === "year" ? MONTHS[+k.slice(5) - 1] : k;
        return "<li><div class='l'><div>" + name + "</div><small>Earned " + money(g.earn) + " · Invested " + money(g.inv) + "</small></div><div style='text-align:right'><b>" + money(g.spend) + "</b><br><small class='" + (g.left >= 0 ? "pos" : "neg") + "'>" + money(g.left) + "</small></div></li>";
      }).join("");
      $("rowsTitle").textContent = (P.p === "year" ? "By month" : "By year") + " (spent / surplus)";
    } else $("rowsTitle").textContent = "";
    $("sumRows").innerHTML = rows;
    // category list (always)
    $("entTitle").textContent = cats.length ? "By category · tap to open" : "";
    var catHtml = cats.map(function (c, i) {
      var b = by[c], cls = b.k === "earning" ? "inc" : "";
      var bar = b.k === "expense" ? "<div class='bar'><i style='width:" + Math.round(b.a / max * 100) + "%'></i></div>" : "";
      var subs = Object.keys(b.c).sort(function (x, y) { return b.c[y] - b.c[x]; }).map(function (sc) {
        return "<li class='sub' data-g='" + i + "' hidden><span>" + esc(sc) + "</span><span>" + money(b.c[sc]) + "</span></li>";
      }).join("");
      return "<li class='broad' data-g='" + i + "'><div class='l' style='flex:1'><div><span class='caret'>›</span> " + esc(c) + "</div>" + bar + "</div><b class='" + cls + "'>" + money(b.a) + "</b></li>" + subs;
    }).join("");
    // entries for day / month
    var entHtml = "";
    if (P.p === "day" || P.p === "month") {
      var sorted = list.slice().sort(function (a, b) { return a.d < b.d ? 1 : a.d > b.d ? -1 : 0; });
      if (sorted.length) entHtml = "<li class='muted small' style='background:var(--bg)'>Entries · tap to edit</li>" + sorted.map(entryLi).join("");
    }
    $("entries").innerHTML = catHtml + entHtml || "";
    if (!list.length) $("entries").innerHTML = "<li class='muted'>No entries for " + esc(label()) + ".</li>";
    [].forEach.call($("entries").querySelectorAll("li[data-id]"), function (li) {
      li.addEventListener("click", function () { editEntry(li.dataset.id); });
    });
    [].forEach.call($("entries").querySelectorAll("li.broad"), function (li) {
      li.addEventListener("click", function () {
        var open = li.classList.toggle("open");
        [].forEach.call($("entries").querySelectorAll("li.sub[data-g='" + li.dataset.g + "']"), function (x) { x.hidden = !open; });
      });
    });
  }
  function order(k) { return k === "earning" ? 0 : k === "expense" ? 1 : 2; }
  function kindLabel(k) { return k === "earning" ? "income" : k === "investment" ? "investment" : ""; }
  function stat(n, v, cls, wide) { return "<div class='stat" + (wide ? " wide" : "") + "'><span>" + n + "</span><b class='" + (cls || "") + "'>" + money(v) + "</b></div>"; }
  function entryLi(e) {
    var tg = e.t || "E";
    var tag = e.k === "expense" ? "<span class='tag" + tg + "'>" + TAGS[tg] + "</span>" : kindLabel(e.k);
    return "<li data-id='" + e.id + "'><div class='l'><div>" + esc(e.item) + "</div><small>" + niceDate(e.d) + " · " + esc(e.cat) + " · " + tag + " · " + esc(e.mode || "UPI") + (e.rep ? " · " + REP[e.rep] : "") + "</small></div><b class='" + (e.k === "earning" ? "inc" : "") + "'>" + money(e.a) + "</b></li>";
  }

  /* ---------- edit sheet ---------- */
  function openSheet(html) { $("sheetBox").innerHTML = html; $("sheet").hidden = false; }
  function closeSheet() { $("sheet").hidden = true; }
  $("sheet").addEventListener("click", function (e) { if (e.target.id === "sheet" && S.cur) closeSheet(); });
  function catChips(sel) {
    return BROADS.map(function (b) {
      return "<div class='grp'>" + esc(b) + "</div><div class='chips'>" + Object.keys(CATS).filter(function (c) { return CATS[c].b === b; }).map(function (c) {
        return "<button type='button' data-cat='" + esc(c) + "'" + (c === sel ? " class='on'" : "") + ">" + esc(c) + "</button>";
      }).join("") + "</div>";
    }).join("");
  }
  function editEntry(id) {
    var e = S.entries.filter(function (x) { return x.id === id; })[0]; if (!e) return;
    var st = { cat: e.cat, t: e.t || "E" };
    openSheet(
      "<h3>Edit entry</h3>" +
      "<div class='row2' style='margin-top:12px'><label class='field'><span>Item</span><input id='eItem' value='" + esc(e.item) + "'></label>" +
      "<label class='field'><span>Amount</span><input id='eAmt' type='number' inputmode='decimal' step='0.01' value='" + e.a + "'></label></div>" +
      "<div class='row2' style='margin-top:10px'><label class='field'><span>Date</span><input id='eDate' type='date' value='" + e.d + "'></label>" +
      "<label class='field'><span>Paid by</span><select id='eMode'>" + MODES.map(function (m) { return "<option" + (m === (e.mode || "UPI") ? " selected" : "") + ">" + m + "</option>"; }).join("") + "</select></label></div>" +
      "<div id='eCats'>" + catChips(st.cat) + "</div>" +
      "<div id='eTag'><div class='grp'>Type</div><div class='chips'><button type='button' data-t='E'>Essential</button><button type='button' data-t='O'>Optional</button><button type='button' data-t='L'>Luxury</button></div></div>" +
      "<button class='primary' id='eSave' type='button'>Save</button>" +
      "<div class='row2'><button class='ghost' id='eCancel' type='button'>Cancel</button><button class='danger' id='eDel' type='button' style='margin:8px 0'>Delete</button></div>"
    );
    function paint() {
      [].forEach.call(document.querySelectorAll("#eCats button"), function (b) { b.classList.toggle("on", b.dataset.cat === st.cat); });
      [].forEach.call(document.querySelectorAll("#eTag button"), function (b) { b.classList.toggle("on", b.dataset.t === st.t); });
      $("eTag").style.display = CATS[st.cat].k === "expense" ? "" : "none";
    }
    paint();
    $("eCats").addEventListener("click", function (ev) { var b = ev.target.closest("button"); if (b) { st.cat = b.dataset.cat; paint(); } });
    $("eTag").addEventListener("click", function (ev) { var b = ev.target.closest("button"); if (b) { st.t = b.dataset.t; paint(); } });
    $("eCancel").onclick = closeSheet;
    $("eDel").onclick = function () {
      if (!confirm("Delete this entry?")) return;
      S.entries = S.entries.filter(function (x) { return x.id !== id; }); save(); closeSheet(); renderReport();
    };
    $("eSave").onclick = function () {
      var a = parseFloat($("eAmt").value), item = $("eItem").value.trim();
      if (!(a > 0) || !item) return;
      var k = CATS[st.cat].k, t = k === "expense" ? st.t : "";
      // remember the user's choice for this word if the category or type changed
      if (st.cat !== e.cat || t !== (e.t || "")) S.learned[norm(item)] = { cat: st.cat, t: t };
      e.item = cap(norm(item)); e.a = Math.round(a * 100) / 100; e.d = $("eDate").value || e.d; e.cat = st.cat; e.k = k; e.t = t; e.mode = $("eMode").value;
      save(); closeSheet(); renderReport();
    };
  }

  /* ---------- CSV, share, settings ---------- */
  var HEAD = ["Date", "Item", "Type", "Class", "Broad Category", "Category", "Currency", "Amount", "Paid by", "Recurrence"];
  var REP = { W: "Weekly", M: "Monthly", Q: "Quarterly", Y: "Yearly" };
  var MODES = ["UPI", "Net Banking", "Debit Card", "Credit Card", "Cash"];
  function csvCell(v) { v = String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }
  function rowsOf(list) {
    return list.slice().sort(function (a, b) { return a.d < b.d ? -1 : 1; }).map(function (e) {
      return [niceDate(e.d), e.item, e.k === "earning" ? "Income" : e.k === "investment" ? "Investment" : "Spend",
        e.k === "expense" ? TAGS[e.t || "E"] : "", broadOf(e.cat), e.cat, S.cur || "INR", e.a, e.mode || "UPI", REP[e.rep] || "One-off"];
    });
  }
  function toCSV(list) {
    return [HEAD].concat(rowsOf(list)).map(function (r) { return r.map(csvCell).join(","); }).join("\n");
  }
  function download(name, text) { saveBlob(name, new Blob(["\ufeff" + text], { type: "text/csv" })); }
  function saveBlob(name, blob) {
    var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  function reportText() {
    var list = inRange(), t = totals(list), by = {};
    list.forEach(function (e) {
      if (e.k !== "expense") return;
      var b = broadOf(e.cat); by[b] = by[b] || { a: 0, c: {} }; by[b].a += e.a; by[b].c[e.cat] = (by[b].c[e.cat] || 0) + e.a;
    });
    var lines = ["FinTote report: " + label(), "",
      "Earnings: " + money(t.earn), "Spent: " + money(t.spend), "  Essential: " + money(t.ess), "  Optional: " + money(t.opt), "  Luxury: " + money(t.lux),
      "Investment: " + money(t.inv), "Surplus / Deficit: " + money(t.left), ""];
    var bs = Object.keys(by).sort(function (a, b) { return by[b].a - by[a].a; });
    if (bs.length) {
      lines.push("Spending by category:");
      bs.forEach(function (b) {
        lines.push("  " + b + ": " + money(by[b].a));
        Object.keys(by[b].c).sort(function (x, y) { return by[b].c[y] - by[b].c[x]; }).forEach(function (c) { lines.push("    - " + c + ": " + money(by[b].c[c])); });
      });
    }
    return lines.join("\n");
  }
  // Phones: share menu (Gmail, WhatsApp, Drive...) with the summary and a CSV file.
  // Laptops: the system share panel is limited, so save the CSV and open a pre-filled email instead.
  var isPhone = window.matchMedia && matchMedia("(pointer: coarse)").matches;
  $("shareBtn").addEventListener("click", function () {
    var text = reportText(), list = inRange();
    var name = "FinTote-" + label().replace(/[^\w]+/g, "-").replace(/-+$/, "") + ".csv";
    var file = null;
    try { file = new File(["\ufeff" + toCSV(list)], name, { type: "text/csv" }); } catch (e) {}
    if (isPhone && file && navigator.canShare && navigator.canShare({ files: [file] })) {
      navigator.share({ title: "FinTote report", text: text, files: [file] }).catch(function () {});
      return;
    }
    if (isPhone && navigator.share) { navigator.share({ title: "FinTote report", text: text }).catch(function () {}); return; }
    download(name, toCSV(list));
    $("shareMsg").textContent = "Saved " + name + " to Downloads. Attach it to the email that opens.";
    setTimeout(function () {
      window.location.href = "mailto:?subject=" + encodeURIComponent("FinTote report: " + label()) +
        "&body=" + encodeURIComponent(text + "\n\n(Attach " + name + " from your Downloads folder for all entries.)");
    }, 400);
  });

  /* ---------- Excel (.xlsx) file: tiny writer, no library ---------- */
  var CRC = (function () { var t = [], c; for (var n = 0; n < 256; n++) { c = n; for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  function crc32(b) { var c = -1; for (var i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ -1) >>> 0; }
  function zip(files) { // stored (no compression) zip
    var enc = new TextEncoder(), parts = [], cen = [], off = 0;
    function u16(v) { return [v & 255, (v >>> 8) & 255]; }
    function u32(v) { return [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255]; }
    files.forEach(function (f) {
      var nm = enc.encode(f[0]), dt = enc.encode(f[1]), cr = crc32(dt);
      var common = [].concat(u16(20), u16(0x0800), u16(0), u16(0), u16(0x21), u32(cr), u32(dt.length), u32(dt.length), u16(nm.length));
      var lh = new Uint8Array([].concat(u32(0x04034b50), common, u16(0)));
      parts.push(lh, nm, dt);
      cen.push(new Uint8Array([].concat(u32(0x02014b50), u16(20), common, u16(0), u16(0), u16(0), u16(0), u32(0), u32(off))), nm);
      off += lh.length + nm.length + dt.length;
    });
    var csize = cen.reduce(function (s, x) { return s + x.length; }, 0);
    var end = new Uint8Array([].concat(u32(0x06054b50), u16(0), u16(0), u16(files.length), u16(files.length), u32(csize), u32(off), u16(0)));
    return new Blob(parts.concat(cen, [end]), { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
  }
  function xesc(v) { return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, ""); }
  function colName(i) { return String.fromCharCode(65 + i); }
  function toXLSX(list) {
    var rows = [HEAD].concat(rowsOf(list));
    var data = rows.map(function (r, ri) {
      return '<row r="' + (ri + 1) + '">' + r.map(function (v, ci) {
        var ref = colName(ci) + (ri + 1);
        if (typeof v === "number") return '<c r="' + ref + '"><v>' + v + "</v></c>";
        return '<c r="' + ref + '" t="inlineStr"' + (ri === 0 ? ' s="1"' : "") + "><is><t>" + xesc(v) + "</t></is></c>";
      }).join("") + "</row>";
    }).join("");
    var X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
    return zip([
      ["[Content_Types].xml", X + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>'],
      ["_rels/.rels", X + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'],
      ["xl/workbook.xml", X + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="FinTote" sheetId="1" r:id="rId1"/></sheets></workbook>'],
      ["xl/_rels/workbook.xml.rels", X + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'],
      ["xl/styles.xml", X + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'],
      ["xl/worksheets/sheet1.xml", X + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols><col min="1" max="1" width="13" customWidth="1"/><col min="2" max="2" width="20" customWidth="1"/><col min="3" max="10" width="14" customWidth="1"/></cols><sheetData>' + data + "</sheetData></worksheet>"]
    ]);
  }
  function fileBase() { return "FinTote-" + label().replace(/[^\w]+/g, "-").replace(/-+$/, ""); }
  $("csvBtn").addEventListener("click", function () {
    var list = inRange(); if (!list.length) { $("shareMsg").textContent = "No entries for " + label() + "."; return; }
    download(fileBase() + ".csv", toCSV(list));
    $("shareMsg").textContent = "Saved " + fileBase() + ".csv to Downloads.";
  });
  $("xlsxBtn").addEventListener("click", function () {
    var list = inRange(); if (!list.length) { $("shareMsg").textContent = "No entries for " + label() + "."; return; }
    saveBlob(fileBase() + ".xlsx", toXLSX(list));
    $("shareMsg").textContent = "Saved " + fileBase() + ".xlsx to Downloads. Opens in Excel or Google Sheets.";
  });

  var curSel = $("curSel");
  curSel.innerHTML = CURRENCIES.map(function (c) { return "<option value='" + c[0] + "'>" + c[1] + "</option>"; }).join("");
  curSel.addEventListener("change", function () { S.cur = curSel.value; save(); $("cur").textContent = curSymbol(); });
  /* ---------- backup ---------- */
  function daysSince(d) { return Math.floor((new Date(today() + "T12:00:00") - new Date(d + "T12:00:00")) / 864e5); }
  function markBackup() { S.lastBackup = today(); save(); renderBackup(); flash("Backup saved"); }
  function backupDownload() {
    if (!S.entries.length) { alert("Nothing to back up yet."); return; }
    download("FinTote-backup-" + today() + ".csv", toCSV(S.entries)); markBackup();
  }
  function backup() {
    if (!S.entries.length) { alert("Nothing to back up yet."); return; }
    var name = "FinTote-backup-" + today() + ".csv", text = toCSV(S.entries), file = null;
    try { file = new File(["\ufeff" + text], name, { type: "text/csv" }); } catch (e) {}
    var phone = window.matchMedia && matchMedia("(pointer: coarse)").matches;
    if (phone && file && navigator.canShare && navigator.canShare({ files: [file] })) {
      // phones: share sheet, so the file can go to Drive, email or WhatsApp
      navigator.share({ files: [file], title: "FinTote backup" }).then(markBackup).catch(function (e) {
        if (e && e.name !== "AbortError") { download(name, text); markBackup(); }
      });
    } else { download(name, text); markBackup(); }
  }
  function renderBackup() {
    var b = $("bkBanner"), last = S.lastBackup, n = S.entries.length;
    var due = n > 0 && (!last || daysSince(last) >= 7);
    b.hidden = !due;
    if (due) b.innerHTML = (last ? "Last backup " + daysSince(last) + " days ago." : "Your entries are not backed up yet.") + " <b>Back up now</b>";
    $("bkLast").textContent = last ? "Last backup: " + niceDate(last) + (daysSince(last) ? " (" + daysSince(last) + " days ago)" : " (today)") : "Not backed up yet.";
  }
  $("bkBanner").addEventListener("click", backup);
  $("backupBtn").addEventListener("click", backup);
  $("dlBtn").addEventListener("click", backupDownload);
  $("importFile").addEventListener("change", function () {
    var f = this.files[0]; if (!f) return;
    var rd = new FileReader();
    rd.onload = function () {
      var rows = parseCSV(String(rd.result).replace(/^﻿/, "")), added = [];
      var hdr = (rows[0] || []).map(function (h) { return h.trim(); });
      var newFmt = hdr.some(function (h) { return /broad/i.test(h); }); // older backups had no Broad column
      function col(name) { for (var i = 0; i < hdr.length; i++) if (hdr[i] === name || hdr[i].indexOf(name + " (") === 0) return i; return -1; }
      rows.slice(1).forEach(function (r) {
        var d = parseDate(r[0]); if (r.length < 6 || !d) return;
        // find columns by heading, so older backup layouts still restore
        var a = parseFloat(newFmt ? r[col("Amount")] : r[5]); if (!(a > 0)) return;
        var catIn = newFmt ? r[col("Category")] : r[3], cls = newFmt ? r[col("Class")] : r[4];
        var cat = CATS[catIn] ? catIn : classify(r[1]).cat, k = CATS[cat].k;
        var ne = { id: uid(), d: d, item: r[1], cat: cat, k: k, t: k === "expense" ? (cls === "Optional" ? "O" : cls === "Luxury" ? "L" : "E") : "", a: a };
        var rp = newFmt && col("Recurrence") >= 0 ? r[col("Recurrence")] : "";
        Object.keys(REP).forEach(function (k) { if (REP[k] === rp) ne.rep = k; });
        var md = newFmt && col("Paid by") >= 0 ? r[col("Paid by")] : "";
        if (md === "Bank") md = "Net Banking";
        ne.mode = MODES.indexOf(md) >= 0 ? md : "UPI";
        added.push(ne);
      });
      if (!added.length) { alert("No entries found in that file."); return; }
      if (!confirm("Replace your current data with " + added.length + " entries from this file?")) return;
      S.entries = added;
      // rebuild repeating entries so Monthly/Yearly items keep adding themselves after a restore
      var recs = {};
      added.forEach(function (e) {
        if (!e.rep) return;
        var key = e.item + "|" + e.rep + "|" + e.cat, r = recs[key];
        if (!r) r = recs[key] = { id: uid(), item: e.item, cat: e.cat, k: e.k, t: e.t, a: e.a, start: e.d, rep: e.rep, mode: e.mode, last: e.d };
        if (e.d < r.start) r.start = e.d;
        if (e.d >= r.last) { r.last = e.d; r.a = e.a; }
        e.rec = r.id;
      });
      S.rec = Object.keys(recs).map(function (k) { return recs[k]; });
      save(); runRecurring(); renderBackup(); alert("Restored " + added.length + " entries.");
    };
    rd.readAsText(f); this.value = "";
  });
  function parseCSV(s) {
    var rows = [], row = [], cell = "", q = false;
    for (var i = 0; i < s.length; i++) {
      var ch = s[i];
      if (q) { if (ch === '"') { if (s[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += ch; }
      else if (ch === '"') q = true;
      else if (ch === ",") { row.push(cell); cell = ""; }
      else if (ch === "\n" || ch === "\r") { if (ch === "\r" && s[i + 1] === "\n") i++; row.push(cell); rows.push(row); row = []; cell = ""; }
      else cell += ch;
    }
    if (cell || row.length) { row.push(cell); rows.push(row); }
    return rows;
  }
  $("clearBtn").addEventListener("click", function () {
    if (!confirm("Delete all entries and learned words? This cannot be undone. Export first if you want a backup.")) return;
    var cur = S.cur, pin = S.pin; S = { cur: cur, pin: pin, entries: [], learned: {}, use: {}, rec: [] }; save(); renderRec(); renderBackup(); alert("All data deleted.");
  });

  /* ---------- first-time setup: currency ---------- */
  function setup() {
    openSheet("<h3>Welcome to FinTote</h3><p class='muted'>Choose your currency. You can change it later in Settings.</p><div class='chips' id='curChips'>" +
      CURRENCIES.map(function (c) { return "<button type='button' data-c='" + c[0] + "'" + (c[0] === "INR" ? " class='on'" : "") + ">" + c[1] + "</button>"; }).join("") +
      "</div><button class='primary' id='curOk' type='button'>Start</button>");
    var chosen = "INR";
    $("curChips").addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b) return; chosen = b.dataset.c;
      [].forEach.call(this.children, function (x) { x.classList.toggle("on", x === b); });
    });
    $("curOk").onclick = function () {
      S.cur = chosen; save(); curSel.value = chosen; $("cur").textContent = curSymbol();
      pinSetup(true);
    };
  }

  /* ---------- PIN lock ---------- */
  // The PIN keeps others out of the app on this phone. It is stored only as a salted hash.
  function hashPin(pin, salt) {
    var str = salt + ":" + pin;
    if (window.crypto && crypto.subtle && window.TextEncoder) {
      return crypto.subtle.digest("SHA-256", new TextEncoder().encode(str)).then(function (buf) {
        return Array.prototype.map.call(new Uint8Array(buf), function (x) { return ("0" + x.toString(16)).slice(-2); }).join("");
      });
    }
    var h = 2166136261; // fallback where crypto.subtle is unavailable
    for (var i = 0; i < 2000; i++) for (var j = 0; j < str.length; j++) { h ^= str.charCodeAt(j) + i; h = Math.imul(h, 16777619) >>> 0; }
    return Promise.resolve("f" + h.toString(16));
  }
  function pinSetup(first) {
    openSheet("<h3>" + (first ? "Set a PIN" : (S.pin ? "Change PIN" : "Set a PIN")) + "</h3><p class='muted small'>4 digits. You will need it each time you open FinTote.</p>" +
      "<div style='display:flex;flex-direction:column;align-items:center;gap:10px;margin:14px 0'>" +
      "<input id='p1' class='pin' type='password' inputmode='numeric' pattern='[0-9]*' maxlength='4' placeholder='····' aria-label='New PIN'>" +
      "<input id='p2' class='pin' type='password' inputmode='numeric' pattern='[0-9]*' maxlength='4' placeholder='····' aria-label='Repeat PIN'>" +
      "<p id='pErr' class='small' style='color:var(--bad);min-height:18px;margin:0'></p></div>" +
      "<button class='primary' id='pOk' type='button'>Save PIN</button>" +
      "<button class='ghost' id='pSkip' type='button'>" + (first ? "Skip for now" : "Cancel") + "</button>");
    var p1 = $("p1"), p2 = $("p2");
    p1.focus();
    p1.addEventListener("input", function () { p1.value = p1.value.replace(/\D/g, ""); if (p1.value.length === 4) p2.focus(); });
    p2.addEventListener("input", function () { p2.value = p2.value.replace(/\D/g, ""); });
    $("pSkip").onclick = function () { closeSheet(); renderPinState(); what.focus(); };
    $("pOk").onclick = function () {
      if (!/^\d{4}$/.test(p1.value)) { $("pErr").textContent = "Enter 4 digits."; return; }
      if (p1.value !== p2.value) { $("pErr").textContent = "The two PINs do not match."; p2.value = ""; p2.focus(); return; }
      var salt = Math.random().toString(36).slice(2, 12);
      hashPin(p1.value, salt).then(function (h) { S.pin = { salt: salt, h: h }; save(); closeSheet(); renderPinState(); flash("PIN set"); });
    };
  }
  function renderPinState() {
    $("pinState").textContent = S.pin ? "PIN is on. The app asks for it when opened." : "No PIN. Anyone with your unlocked phone can open the app.";
    $("pinBtn").textContent = S.pin ? "Change PIN" : "Set a PIN";
    $("pinOff").hidden = !S.pin;
  }
  $("pinBtn").addEventListener("click", function () { pinSetup(false); });
  $("pinOff").addEventListener("click", function () {
    if (!confirm("Remove the PIN? Anyone with your phone could then open FinTote.")) return;
    delete S.pin; save(); renderPinState();
  });
  var locked = false, tries = 0;
  function lock() {
    if (!S.pin) return;
    locked = true; $("lock").hidden = false; $("pinMsg").textContent = "";
    var i = $("pinIn"); i.value = ""; setTimeout(function () { i.focus(); }, 50);
  }
  $("pinIn").addEventListener("input", function () {
    var i = this; i.value = i.value.replace(/\D/g, "");
    if (i.value.length < 4) return;
    hashPin(i.value, S.pin.salt).then(function (h) {
      if (h === S.pin.h) { locked = false; $("lock").hidden = true; i.value = ""; what.focus(); }
      else {
        // after 5 wrong tries, wait 30 seconds before the next try
        tries++; i.value = ""; i.classList.remove("shake"); void i.offsetWidth; i.classList.add("shake");
        if (tries >= 5) {
          tries = 0; i.disabled = true; $("pinMsg").textContent = "Too many wrong tries. Wait 30 seconds.";
          setTimeout(function () { i.disabled = false; $("pinMsg").textContent = ""; i.focus(); }, 30000);
        } else $("pinMsg").textContent = "Wrong PIN. Try again.";
      }
    });
  });
  $("forgot").addEventListener("click", function () {
    if (!confirm("A forgotten PIN cannot be recovered. You can delete all FinTote data on this phone and start again, then restore from a backup file if you have one. Delete everything?")) return;
    localStorage.removeItem(KEY); location.reload();
  });

  /* ---------- start ---------- */
  // Move data saved by earlier versions onto the current categories.
  (function migrate() {
    var changed = false;
    S.entries.forEach(function (e) {
      if (CATS[e.cat]) return;
      var c = classify(e.item); e.cat = c.cat; e.k = c.k; if (c.k !== "expense") e.t = ""; else if (!e.t) e.t = c.t;
      changed = true;
    });
    (S.rec || []).forEach(function (r) { if (!CATS[r.cat]) { var c = classify(r.item); r.cat = c.cat; r.k = c.k; changed = true; } });
    Object.keys(S.learned).forEach(function (w) { if (!CATS[S.learned[w].cat]) { delete S.learned[w]; changed = true; } });
    if (changed) save();
  })();
  runRecurring();
  if (S.cur) { curSel.value = S.cur; $("cur").textContent = curSymbol(); } else setup();
  renderPinState(); renderBackup(); lock();
  if ("serviceWorker" in navigator && location.protocol !== "file:") navigator.serviceWorker.register("sw.js").catch(function () {});
  // Keep the default date on today if the app stays open past midnight.
  // Lock again when the app has been in the background for more than a minute.
  var hiddenAt = 0;
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) { hiddenAt = Date.now(); return; }
    if (S.pin && !locked && hiddenAt && Date.now() - hiddenAt > 60000) lock();
    renderBackup();
    if (!dateTouched && dateIn.value !== today()) { dateIn.value = today(); showDate(); }
    runRecurring();
  });
})();
