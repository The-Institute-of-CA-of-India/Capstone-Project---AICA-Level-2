/* Tally Insight - accounting engine (no DOM). Builds every report from the cached Tally dataset.
   Convention: every amount is Debit-positive (Dr > 0, Cr < 0). */
'use strict';
(function (root) {
  const RESERVED = { // [isDebit, isRevenue, affectsGP]
    'Capital Account': [0, 0, 0], 'Loans (Liability)': [0, 0, 0], 'Current Liabilities': [0, 0, 0],
    'Fixed Assets': [1, 0, 0], 'Investments': [1, 0, 0], 'Current Assets': [1, 0, 0],
    'Branch / Divisions': [0, 0, 0], 'Misc. Expenses (ASSET)': [1, 0, 0], 'Suspense A/c': [0, 0, 0],
    'Sales Accounts': [0, 1, 1], 'Purchase Accounts': [1, 1, 1], 'Direct Incomes': [0, 1, 1],
    'Direct Expenses': [1, 1, 1], 'Indirect Incomes': [0, 1, 0], 'Indirect Expenses': [1, 1, 0]
  };
  const BASE_TYPES = ['Sales', 'Purchase', 'Receipt', 'Payment', 'Journal', 'Contra', 'Credit Note', 'Debit Note',
    'Sales Order', 'Purchase Order', 'Delivery Note', 'Receipt Note', 'Rejections In', 'Rejections Out',
    'Stock Journal', 'Physical Stock', 'Memorandum', 'Reversing Journal', 'Payroll', 'Attendance',
    'Material In', 'Material Out', 'Job Work In Order', 'Job Work Out Order'];
  const r2 = n => Math.round((n + Number.EPSILON) * 100) / 100;
  const isZero = n => Math.abs(n) < 0.005;
  const dayDiff = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 86400000);
  const normParent = p => { p = (p || '').replace(/^[\s\u0004]+/, '').trim(); return (!p || p === 'Primary') ? 'Primary' : p; };

  function build(D) {
    const E = { data: D, from: D.from, to: D.to, company: D.company };
    const G = new Map(), L = new Map();
    const mk = (name, parent, raw) => ({ name, parent, raw: raw || null, children: [], ledgers: [], op: 0, dr: 0, cr: 0, cl: 0 });
    const ROOT = mk('Primary', null); ROOT.isRoot = true; G.set('Primary', ROOT);
    for (const n of Object.keys(RESERVED)) G.set(n, mk(n, 'Primary'));
    for (const g of D.groups || []) {
      if (!g.name || g.name === 'Primary') continue;
      const ex = G.get(g.name);
      const raw = (g.isDebit == null && g.isRevenue == null) ? null : g;
      if (ex) { ex.parent = normParent(g.parent); if (raw) ex.raw = raw; } else G.set(g.name, mk(g.name, normParent(g.parent), raw));
    }
    const ORPHAN = '(Ledgers not in masters)';
    for (const g of G.values()) {
      if (g.isRoot) continue;
      let p = G.get(g.parent);
      if (!p || p === g) p = ROOT;
      g.parentObj = p; p.children.push(g);
    }
    // cycle guard + primary + flags
    for (const g of G.values()) {
      if (g.isRoot) continue;
      let p = g, n = 0;
      while (p.parentObj && !p.parentObj.isRoot && n++ < 50) p = p.parentObj;
      if (n >= 50) { g.parentObj = ROOT; p = g; }
      g.primary = p;
    }
    const flagsOf = p => {
      if (p.raw && p.raw.isDebit != null) return { isDebit: !!p.raw.isDebit, isRevenue: !!p.raw.isRevenue, affectsGP: !!p.raw.affectsGP };
      const r = RESERVED[p.name];
      return r ? { isDebit: !!r[0], isRevenue: !!r[1], affectsGP: !!r[2] } : { isDebit: false, isRevenue: false, affectsGP: false };
    };
    for (const g of G.values()) if (!g.isRoot) g.f = flagsOf(g.primary);
    ROOT.f = { isDebit: false, isRevenue: false, affectsGP: false };

    function addLedger(name, parent, closing, extra) {
      let g = G.get(normParent(parent));
      if (!g) {
        if (!G.has(ORPHAN)) { const o = mk(ORPHAN, 'Suspense A/c'); o.parentObj = G.get('Suspense A/c'); o.parentObj.children.push(o); o.primary = o.parentObj; o.f = flagsOf(o.primary); G.set(ORPHAN, o); }
        g = G.get(ORPHAN);
      }
      const l = Object.assign({ name, group: g, closingRaw: closing, dr: 0, cr: 0, entries: [], isLedger: true }, extra || {});
      g.ledgers.push(l); L.set(name, l); return l;
    }
    for (const l of D.ledgers || []) if (l.name && !L.has(l.name)) addLedger(l.name, l.parent, l.closing, { open: l.open, tallyClosing: l.closing, masterOpening: l.masterOpening || 0, billwise: l.billwise, gstin: l.gstin, creditPeriod: l.creditPeriod });

    // voucher types -> base type
    const VT = new Map((D.vtypes || []).map(v => [v.name, normParent(v.parent)]));
    const baseOf = name => {
      let n = name, k = 0;
      while (n && k++ < 20) { if (BASE_TYPES.includes(n)) return n; const p = VT.get(n); if (!p || p === n || p === 'Primary') break; n = p; }
      const low = (name || '').toLowerCase();
      for (const b of BASE_TYPES) if (low.includes(b.toLowerCase())) return b;
      return name || 'Unknown';
    };

    const excluded = [];
    const V = [];
    for (const v of D.vouchers || []) { if (v.x) { excluded.push(v); continue; } V.push(v); }
    V.sort((a, b) => a.d < b.d ? -1 : a.d > b.d ? 1 : (+(a.m || 0) - +(b.m || 0)));
    V.forEach((v, i) => {
      v.i = i; v.bt = baseOf(v.t); v.amt = 0; v.diff = 0;
      for (const e of v.e) {
        let l = L.get(e.l); if (!l) l = addLedger(e.l, '?', null);
        e.L = l; l.entries.push({ v, e });
        if (e.a > 0) { l.dr += e.a; v.amt += e.a; } else l.cr -= e.a;
        v.diff += e.a;
      }
      v.amt = r2(v.amt); v.diff = r2(v.diff);
    });
    E.vById = new Map(V.map(v => [String(v.i), v]));
    for (const l of L.values()) {
      l.dr = r2(l.dr); l.cr = r2(l.cr);
      const mov = l.dr - l.cr;
      if (l.open != null) { l.op = r2(l.open); l.cl = r2(l.op + mov); }          // opening + vouchers (current loader)
      else { l.cl = r2(l.closingRaw == null ? (D.openingFromMaster ? (l.masterOpening || 0) + mov : mov) : l.closingRaw); l.op = r2(l.cl - mov); }
      l.primary = l.group.isRoot ? null : l.group.primary;
      l.f = l.group.f;
    }
    const agg = g => {
      let op = 0, dr = 0, cr = 0, cl = 0;
      for (const c of g.children) { agg(c); op += c.op; dr += c.dr; cr += c.cr; cl += c.cl; }
      for (const l of g.ledgers) { op += l.op; dr += l.dr; cr += l.cr; cl += l.cl; }
      g.op = r2(op); g.dr = r2(dr); g.cr = r2(cr); g.cl = r2(cl);
    };
    agg(ROOT);
    const under = (x, name) => { let g = x.isLedger ? x.group : x; let k = 0; while (g && k++ < 60) { if (g.name === name) return true; g = g.parentObj; } return false; };
    const ledgersUnder = names => [...L.values()].filter(l => names.some(n => under(l, n)));
    Object.assign(E, { G, L, ROOT, V, excluded, under, ledgersUnder, flagsOf });
    E.debtors = ledgersUnder(['Sundry Debtors']);
    E.creditors = ledgersUnder(['Sundry Creditors']);
    E.cash = ledgersUnder(['Cash-in-Hand']);
    E.bank = ledgersUnder(['Bank Accounts', 'Bank OD A/c', 'Bank OCC A/c']);
    E.cashBankSet = new Set([...E.cash, ...E.bank]);

    // stock
    const st = D.stock || {};
    const stockLedgers = ledgersUnder(['Stock-in-Hand']);
    if ((st.opening || st.closing) || !stockLedgers.some(l => !isZero(l.cl) || !isZero(l.op))) {
      E.stock = { opening: r2(st.opening || 0), closing: r2(st.closing || 0), inTB: false, source: 'Stock items (inventory values)' };
    } else {
      E.stock = { opening: r2(stockLedgers.reduce((s, l) => s + l.op, 0)), closing: r2(stockLedgers.reduce((s, l) => s + l.cl, 0)), inTB: true, source: 'Stock-in-Hand ledgers' };
    }
    E.fin = financials(E);
    E.months = monthsBetween(E.from, E.to);
    return E;
  }

  function monthsBetween(a, b) {
    const out = []; let y = +a.slice(0, 4), m = +a.slice(5, 7);
    const ey = +b.slice(0, 4), em = +b.slice(5, 7);
    while (y < ey || (y === ey && m <= em)) { out.push(`${y}-${String(m).padStart(2, '0')}`); m++; if (m > 12) { m = 1; y++; } }
    return out;
  }

  function financials(E) {
    const tr = { dr: [], cr: [] }, pl = { dr: [], cr: [] }, bs = { liab: [], asset: [] };
    for (const g of E.ROOT.children) {
      if (isZero(g.op) && isZero(g.dr) && isZero(g.cr) && isZero(g.cl)) continue;
      const f = g.f;
      if (f.isRevenue) {
        const amt = r2(f.isDebit ? g.dr - g.cr : g.cr - g.dr);
        (f.affectsGP ? tr : pl)[f.isDebit ? 'dr' : 'cr'].push({ g, amt });
      } else {
        const amt = r2(f.isDebit ? g.cl : -g.cl);
        bs[f.isDebit ? 'asset' : 'liab'].push({ g, amt });
      }
    }
    const sum = a => r2(a.reduce((s, x) => s + x.amt, 0));
    const S = E.stock;
    const trDr = sum(tr.dr), trCr = sum(tr.cr), plDr = sum(pl.dr), plCr = sum(pl.cr);
    const GP = r2(trCr + S.closing - trDr - S.opening);
    const NP = r2(GP + plCr - plDr);
    const rootLedgers = E.ROOT.ledgers;
    const plLedger = r2(-rootLedgers.reduce((s, l) => s + l.cl, 0));
    const revOpening = r2(-[...E.L.values()].filter(l => l.f && l.f.isRevenue).reduce((s, l) => s + l.op, 0));
    const assets = r2(sum(bs.asset) + (S.inTB ? 0 : S.closing));
    const liabEx = r2(sum(bs.liab));
    const bfTotal = r2(assets - liabEx - NP);           // what the P&L A/c opening must be for the books to balance
    const bfKnown = r2(plLedger + revOpening);          // P&L ledger + revenue balances brought into the period
    const residual = r2(bfTotal - bfKnown);             // prior-period profit not carried in ledgers / opening difference
    const tbDiff = r2([...E.L.values()].reduce((s, l) => s + l.cl, 0));
    return { tr, pl, bs, trDr, trCr, plDr, plCr, GP, NP, plLedger, revOpening, bfKnown, residual, assets,
      liabTotal: r2(liabEx + bfKnown + residual + NP), tbDiff,
      sales: r2(sumGroup(E, 'Sales Accounts', -1)), purchases: r2(sumGroup(E, 'Purchase Accounts', 1)) };
  }
  function sumGroup(E, name, sign) { const g = E.G.get(name); return g ? sign * (g.dr - g.cr) : 0; }

  /* ---------- ledger statement helpers ---------- */
  function balanceAt(l, date) { // closing balance at end of `date`
    let b = l.op; for (const x of l.entries) { if (x.v.d > date) break; b += x.e.a; } return r2(b);
  }
  function contraName(v, e) {
    const others = v.e.filter(x => x !== e && Math.sign(x.a) !== Math.sign(e.a) && !isZero(x.a));
    const pool = others.length ? others : v.e.filter(x => x !== e);
    if (!pool.length) return '(self)';
    const top = pool.slice().sort((a, b) => Math.abs(b.a) - Math.abs(a.a))[0];
    return top.l + (pool.length > 1 ? ` (+${pool.length - 1} more)` : '');
  }
  function monthly(E, entriesOwner) { // entriesOwner: ledger or list of ledgers
    const ls = Array.isArray(entriesOwner) ? entriesOwner : [entriesOwner];
    const m = new Map(E.months.map(k => [k, { month: k, dr: 0, cr: 0 }]));
    for (const l of ls) for (const x of l.entries) { const r = m.get(x.v.d.slice(0, 7)); if (!r) continue; if (x.e.a > 0) r.dr += x.e.a; else r.cr -= x.e.a; }
    let bal = ls.reduce((s, l) => s + l.op, 0);
    return [...m.values()].map(r => { bal += r.dr - r.cr; return { month: r.month, dr: r2(r.dr), cr: r2(r.cr), net: r2(r.dr - r.cr), cl: r2(bal) }; });
  }
  function groupLedgers(g) { const out = []; const walk = x => { out.push(...x.ledgers); x.children.forEach(walk); }; walk(g); return out; }

  /* ---------- ageing ---------- */
  const DEFAULT_BUCKETS = [30, 60, 90, 180, 365];
  function bucketLabels(b) { const out = []; let p = 0; for (const x of b) { out.push(`${p === 0 ? 0 : p + 1}-${x} days`); p = x; } out.push(`> ${p} days`); return out; }
  function bucketIndex(days, b) { for (let i = 0; i < b.length; i++) if (days <= b[i]) return i; return b.length; }

  function ageParty(E, l, kind, asOf, method, buckets) {
    const nat = kind === 'debtors' ? 1 : -1;
    const ents = l.entries.filter(x => x.v.d <= asOf);
    const bal = r2(l.op + ents.reduce((s, x) => s + x.e.a, 0));
    const res = { l, bal, outstanding: 0, advance: 0, items: [], buckets: new Array(buckets.length + 1).fill(0), method, lastDate: ents.length ? ents[ents.length - 1].v.d : '' };
    const push = (it) => { it.days = Math.max(0, dayDiff(it.date, asOf)); it.bi = bucketIndex(it.days, buckets); res.items.push(it); };
    const useBills = method === 'bill' && ents.some(x => x.e.b && x.e.b.length);
    if (useBills) {
      const bills = new Map(); let onAcc = 0; const onAccV = [];
      for (const x of ents) {
        if (!x.e.b || !x.e.b.length) { onAcc += x.e.a; onAccV.push(x.v); continue; }
        let alloc = 0;
        for (const b of x.e.b) {
          alloc += b.a;
          if ((b.t || '').toLowerCase() === 'on account' || !b.n) { onAcc += b.a; onAccV.push(x.v); continue; }
          let r = bills.get(b.n); if (!r) { r = { ref: b.n, date: x.v.d, amt: 0, vouchers: [], hasNew: false }; bills.set(b.n, r); }
          if ((/new ref|advance/i).test(b.t || '')) { r.hasNew = true; if (x.v.d < r.date) r.date = x.v.d; }
          r.amt += b.a; r.vouchers.push(x.v); if (!r.type || /new ref|advance/i.test(b.t || '')) r.type = b.t;
        }
        const rest = r2(x.e.a - alloc); if (!isZero(rest)) { onAcc += rest; onAccV.push(x.v); }
      }
      let billSum = 0;
      // bills raised before the loaded period (only 'Agst Ref' seen) settle the opening balance
      for (const r of bills.values()) { r.amt = r2(r.amt); if (!r.hasNew) continue; billSum += r.amt; if (!isZero(r.amt)) push({ date: r.date, ref: r.ref, type: r.type || 'Bill', amt: r2(r.amt * nat), vouchers: r.vouchers }); }
      const unalloc = r2(bal - billSum - onAcc);
      if (!isZero(onAcc)) push({ date: onAccV.length ? onAccV[onAccV.length - 1].d : E.from, ref: 'On Account', type: 'On Account', amt: r2(onAcc * nat), vouchers: onAccV });
      if (!isZero(unalloc)) push({ date: E.from, ref: 'Opening / not bill-wise', type: 'Opening', amt: r2(unalloc * nat), vouchers: [], opening: true });
    } else {
      let b = r2(bal * nat);
      if (b > 0.005) {
        for (let i = ents.length - 1; i >= 0 && b > 0.005; i--) {
          const x = ents[i], a = x.e.a * nat; if (a <= 0) continue;
          const take = Math.min(a, b); b = r2(b - take);
          push({ date: x.v.d, ref: x.v.n ? `${x.v.t} #${x.v.n}` : x.v.t, type: x.v.t, amt: r2(take), vouchers: [x.v] });
        }
        if (b > 0.005) push({ date: E.from, ref: 'Opening balance', type: 'Opening', amt: r2(b), vouchers: [], opening: true });
      } else if (b < -0.005) {
        push({ date: res.lastDate || E.from, ref: kind === 'debtors' ? 'Advance / credit balance' : 'Advance / debit balance', type: 'Advance', amt: r2(b), vouchers: [] });
      }
    }
    for (const it of res.items) { if (it.amt > 0) { res.outstanding += it.amt; res.buckets[it.bi] += it.amt; } else res.advance += -it.amt; }
    res.outstanding = r2(res.outstanding); res.advance = r2(res.advance); res.buckets = res.buckets.map(r2);
    res.items.sort((a, b) => a.date < b.date ? -1 : 1);
    return res;
  }
  function ageing(E, kind, asOf, method, buckets) {
    const list = kind === 'debtors' ? E.debtors : E.creditors;
    return list.map(l => ageParty(E, l, kind, asOf, method, buckets)).filter(r => !isZero(r.bal) || r.items.length);
  }

  /* ---------- cost centres ---------- */
  function costCentres(E) {
    const cc = new Map();
    const master = new Map((E.data.costCentres || []).map(c => [c.name, c]));
    let used = false;
    for (const v of E.V) for (const e of v.e) for (const c of (e.c || [])) {
      used = true;
      let r = cc.get(c.n);
      if (!r) { const m = master.get(c.n) || {}; r = { name: c.n, category: c.k || m.category || '', parent: (m.parent || '').replace(/^[\s\u0004]+/, ''), dr: 0, cr: 0, inc: 0, exp: 0, other: 0, ledgers: new Map() }; cc.set(c.n, r); }
      if (c.a > 0) r.dr += c.a; else r.cr -= c.a;
      const f = e.L.f || {};
      if (f.isRevenue) { if (f.isDebit) r.exp += c.a; else r.inc -= c.a; } else r.other += c.a;
      let lr = r.ledgers.get(e.l); if (!lr) { lr = { l: e.L, dr: 0, cr: 0, entries: [] }; r.ledgers.set(e.l, lr); }
      if (c.a > 0) lr.dr += c.a; else lr.cr -= c.a; lr.entries.push({ v, e, a: c.a });
    }
    for (const r of cc.values()) { ['dr', 'cr', 'inc', 'exp', 'other'].forEach(k => r[k] = r2(r[k])); r.net = r2(r.inc - r.exp); }
    return { used, list: [...cc.values()] };
  }

  /* ---------- insights / exceptions ---------- */
  const CAT = { debtorsCr: 'parties', creditorsDr: 'parties', old180: 'parties', dormant: 'parties', msmeOverdue: 'msme',
    gstElig: 'gst', gstPlace: 'gst', tdsRegister: 'tds', tdsRate: 'tds', tdsSummary: 'tds',
    cashNeg: 'cash', bankCr: 'cash', idleBank: 'cash', cash40A3: 'tax', cash269ST: 'tax', tdsPending: 'tds', tdsDebit: 'tds',
    expCr: 'control', incDr: 'control', suspense: 'control', ccMiss: 'control', tallyCheck: 'control', tbDiff: 'control' };
  function ledgerPeriod(l, from, to) {
    let op = l.op, dr = 0, cr = 0;
    for (const x of l.entries) { const d = x.v.d; if (d > to) break; if (d < from) op += x.e.a; else if (x.e.a > 0) dr += x.e.a; else cr -= x.e.a; }
    return { op: r2(op), dr: r2(dr), cr: r2(cr), cl: r2(op + dr - cr) };
  }
  function insights(E, P) {
    P = P || {}; const from = P.from && P.from > E.from ? P.from : E.from, to = P.to && P.to < E.to ? P.to : E.to;
    const inR = v => v.d >= from && v.d <= to;
    const VR = E.V.filter(inR);
    const out = [];
    const add = (key, title, severity, desc, cols, rows) => out.push({ key, title, severity, desc, cols, rows, cat: CAT[key] || 'vouchers' });
    const vr = v => ({ _v: v, date: v.d, type: v.t, no: v.n, party: v.p || (v.e[0] && v.e[0].l) || '', amount: v.amt, narration: v.r || '' });
    const vcols = ['date', 'type', 'no', 'party', 'amount', 'narration'];
    const LP = new Map(); const lp = l => { let x = LP.get(l); if (!x) { x = ledgerPeriod(l, from, to); LP.set(l, x); } return x; };
    const lr = l => { const x = lp(l); return { _l: l, ledger: l.name, group: l.group.name, opening: x.op, debit: x.dr, credit: x.cr, closing: x.cl }; };
    const lcols = ['ledger', 'group', 'opening', 'debit', 'credit', 'closing'];

    add('debtorsCr', 'Debtors with credit balance', 'high', 'Customer ledgers showing a credit balance - advances received, excess receipts, unadjusted credit notes or wrong postings. Reclassify as advances from customers (liability) in the Balance Sheet.', lcols, E.debtors.filter(l => lp(l).cl < -0.5).map(lr));
    add('creditorsDr', 'Creditors with debit balance', 'high', 'Supplier ledgers showing a debit balance - advances paid, excess payments or unadjusted debit notes. Reclassify as advances to suppliers (asset).', lcols, E.creditors.filter(l => lp(l).cl > 0.5).map(lr));
    const rev = [...E.L.values()].filter(l => l.f && l.f.isRevenue);
    add('expCr', 'Expense ledgers with credit balance', 'medium', 'Expense / purchase ledgers whose period movement is net credit - check for wrong postings or reversals.', lcols, rev.filter(l => l.f.isDebit && lp(l).dr - lp(l).cr < -0.5).map(lr));
    add('incDr', 'Income ledgers with debit balance', 'medium', 'Sales / income ledgers whose period movement is net debit - check for wrong postings or returns booked incorrectly.', lcols, rev.filter(l => !l.f.isDebit && lp(l).dr - lp(l).cr > 0.5).map(lr));

    const negCash = [];
    for (const l of E.cash) {
      let b = l.op; const byDay = new Map();
      for (const x of l.entries) { b += x.e.a; byDay.set(x.v.d, r2(b)); }
      for (const [d, bal] of byDay) if (bal < -0.5 && d >= from && d <= to) negCash.push({ _l: l, _d: d, ledger: l.name, date: d, balance: bal });
    }
    add('cashNeg', 'Negative cash balance', 'high', 'Days on which the cash-in-hand balance went below zero at day end - indicates unrecorded receipts, back-dated entries or posting errors.', ['ledger', 'date', 'balance'], negCash);

    const cash40 = [], cash269 = [];
    for (const v of VR) {
      const cashOut = -v.e.filter(e => E.cash.includes(e.L) && e.a < 0).reduce((s, e) => s + e.a, 0);
      const cashIn = v.e.filter(e => E.cash.includes(e.L) && e.a > 0).reduce((s, e) => s + e.a, 0);
      const nonCB = v.e.some(e => !E.cashBankSet.has(e.L));
      if (cashOut > 10000 && nonCB) cash40.push(Object.assign(vr(v), { amount: r2(cashOut) }));
      if (cashIn >= 200000 && nonCB) cash269.push(Object.assign(vr(v), { amount: r2(cashIn) }));
    }
    add('cash40A3', 'Cash payments above Rs 10,000 in a single voucher', 'medium', 'Possible disallowance under Section 40A(3) of the Income-tax Act (expenditure paid in cash above Rs 10,000 to a person in a day). Verify the exceptions under Rule 6DD.', vcols, cash40);
    add('cash269ST', 'Cash receipts of Rs 2,00,000 or more', 'high', 'Possible violation of Section 269ST (receipt of Rs 2 lakh or more in cash in a single transaction / day / event).', vcols, cash269);

    const dmap = new Map();
    for (const v of VR) { const k = [v.d, v.t, v.p || '', v.amt].join('|'); if (!dmap.has(k)) dmap.set(k, []); dmap.get(k).push(v); }
    add('dupAmt', 'Possible duplicate vouchers', 'high', 'Same date, voucher type, party and amount appear more than once.', vcols, [...dmap.values()].filter(a => a.length > 1 && a[0].amt > 0).flat().map(vr));
    const nmap = new Map();
    for (const v of VR) { if (!v.n) continue; const k = v.t + '|' + v.n; if (!nmap.has(k)) nmap.set(k, []); nmap.get(k).push(v); }
    add('dupNo', 'Duplicate voucher numbers', 'medium', 'The same voucher number is used more than once within a voucher type.', vcols, [...nmap.values()].filter(a => a.length > 1).flat().map(vr));

    const gaps = [];
    const byType = new Map();
    for (const v of VR) { const m = /^(.*?)(\d+)\D*$/.exec(v.n || ''); if (!m) continue; const k = v.t + '|' + m[1]; if (!byType.has(k)) byType.set(k, []); byType.get(k).push(+m[2]); }
    for (const [k, nums] of byType) {
      const s = [...new Set(nums)].sort((a, b) => a - b); if (s.length < 3) continue;
      const [t, pre] = k.split('|');
      for (let i = 1; i < s.length; i++) if (s[i] - s[i - 1] > 1 && s[i] - s[i - 1] < 50) gaps.push({ type: t, missingFrom: pre + (s[i - 1] + 1), missingTo: pre + (s[i] - 1), count: s[i] - s[i - 1] - 1 });
    }
    add('gaps', 'Gaps in voucher numbering', 'info', 'Missing voucher numbers within a series - may indicate deleted vouchers (check Tally edit log).', ['type', 'missingFrom', 'missingTo', 'count'], gaps);

    add('sunday', 'Vouchers dated on a Sunday', 'info', 'Entries dated on Sundays - confirm they are genuine.', vcols, VR.filter(v => new Date(v.d + 'T00:00:00').getDay() === 0).map(vr));
    add('noNarr', 'Vouchers without narration', 'info', 'Vouchers with an empty narration - weak audit trail.', vcols, VR.filter(v => !(v.r || '').trim()).map(vr));
    add('jvCash', 'Journal vouchers touching cash or bank', 'medium', 'Cash and bank movements should normally go through Payment / Receipt / Contra vouchers.', vcols, VR.filter(v => v.bt === 'Journal' && v.e.some(e => E.cashBankSet.has(e.L))).map(vr));
    add('unbal', 'Unbalanced vouchers', 'high', 'Debit and credit totals of the voucher do not match (as exported).', [...vcols, 'difference'], VR.filter(v => Math.abs(v.diff) > 0.01).map(v => Object.assign(vr(v), { difference: v.diff })));
    add('suspense', 'Balance in Suspense account', 'high', 'Suspense balances must be cleared before finalisation.', lcols, E.ledgersUnder(['Suspense A/c']).filter(l => !isZero(lp(l).cl)).map(lr));
    add('roundJV', 'Large round-sum journal entries', 'info', 'Journal vouchers of Rs 1,00,000 or more in exact thousands - typical audit sample for manual adjustments.', vcols, VR.filter(v => v.bt === 'Journal' && v.amt >= 100000 && v.amt % 1000 === 0).map(vr));
    const ye = to; const ye7 = new Date(Date.parse(ye) - 6 * 86400000).toISOString().slice(0, 10);
    add('yearEnd', 'Large entries in the last 7 days of the period', 'info', 'Journal / sales / purchase entries of Rs 1,00,000 or more passed in the closing week - cut-off review.', vcols, VR.filter(v => v.d >= ye7 && v.amt >= 100000 && ['Journal', 'Sales', 'Purchase', 'Credit Note', 'Debit Note'].includes(v.bt)).map(vr));

    const ag = ageing(E, 'debtors', to, 'fifo', DEFAULT_BUCKETS);
    add('old180', 'Debtors outstanding over 180 days', 'medium', 'Receivables older than 180 days (FIFO) - assess recoverability and provision for doubtful debts.', ['ledger', 'outstanding', 'over180'], ag.map(r => ({ _l: r.l, ledger: r.l.name, outstanding: r.outstanding, over180: r2(r.items.filter(i => i.days > 180 && i.amt > 0).reduce((s, i) => s + i.amt, 0)) })).filter(r => r.over180 > 0.5));

    const dormant = [...E.debtors, ...E.creditors].filter(l => !isZero(lp(l).cl) && !l.entries.some(x => x.v.d <= to && dayDiff(x.v.d, to) <= 180)).map(lr);
    add('dormant', 'Party balances with no movement in 180 days', 'medium', 'Debtor / creditor balances that have not moved for 6 months or more - confirm, reconcile or write off.', lcols, dormant);

    const ccd = costCentres(E);
    if (ccd.used) {
      const miss = new Map();
      for (const v of VR) for (const e of v.e) if (e.L.f && e.L.f.isRevenue && e.L.f.isDebit && e.a > 0 && !(e.c && e.c.length)) { const r = miss.get(e.l) || { _l: e.L, ledger: e.l, entries: 0, amount: 0 }; r.entries++; r.amount = r2(r.amount + e.a); miss.set(e.l, r); }
      add('ccMiss', 'Expenses without cost-centre allocation', 'info', 'Expense entries not allocated to any cost centre while cost centres are in use - cost-centre reports will understate these costs.', ['ledger', 'entries', 'amount'], [...miss.values()]);
    }
    const bankNeg = E.bank.filter(l => lp(l).cl < -0.5 && !E.under(l, 'Bank OD A/c') && !E.under(l, 'Bank OCC A/c')).map(lr);
    add('bankCr', 'Bank accounts with credit balance', 'medium', 'Bank ledgers (under Bank Accounts) in credit - either an overdraft that should sit under Bank OD A/c, or unreconciled entries.', lcols, bankNeg);
    if (E.excluded.some(inR)) add('excluded', 'Cancelled / optional / post-dated vouchers (excluded)', 'info', 'These vouchers are not counted in any balance.', ['date', 'type', 'no', 'party', 'status'], E.excluded.filter(inR).map(v => ({ date: v.d, type: v.t, no: v.n, party: v.p, status: v.x })));
    const chk = [...E.L.values()].filter(l => l.open != null && l.tallyClosing != null && Math.abs(l.tallyClosing - l.cl) > 0.5);
    if (chk.length) add('tallyCheck', 'Tally closing balance differs from opening + vouchers', 'medium', 'For these ledgers the closing balance reported by Tally does not equal opening balance plus the vouchers loaded. Usually Tally reported the balance at a different date, or some vouchers were not exported.', ['ledger', 'group', 'opening', 'closing', 'tally', 'diff'], chk.map(l => Object.assign(lr(l), { tally: l.tallyClosing, diff: r2(l.tallyClosing - l.cl) })));
    // ---- TDS liabilities pending for more than a month (FIFO: payments clear the oldest deductions first)
    const T = tdsPending(E, to);
    add('tdsPending', 'TDS deducted but not paid for over a month', 'high', `TDS liability ledgers whose deductions remain unpaid more than 30 days after deduction (as at ${to}). TDS deducted in a month is due by the 7th of the next month (30 April for March). Interest u/s 201(1A) @1.5% per month or part from the date of deduction is estimated.`,
      ['ledger', 'month', 'oldest', 'amount', 'due', 'daysLate', 'interest'], T.rows.filter(r => r.age > 30));
    add('tdsDebit', 'TDS liability ledgers with debit balance', 'medium', 'TDS payable ledgers showing a debit balance - excess / wrong-head payment or deduction not booked. Reconcile with the challans and TRACES.', lcols, T.ledgers.filter(l => lp(l).cl > 0.5).map(lr));
    // ---- idle bank balances
    const BK = bankSummary(E, to, 90, 15);
    add('idleBank', 'Idle funds in bank accounts', 'medium', 'Bank accounts (last 90 days) where, after keeping 15 days of average payments as a buffer, the lowest balance still leaves Rs 1 lakh or more never used, or the average balance leaves Rs 10 lakh or more surplus - candidates for a sweep-in / fixed deposit.',
      ['ledger', 'closing', 'minBal', 'avgOut', 'idle', 'surplus'], BK.filter(b => b.idle >= 100000 || b.surplus >= 1000000).map(b => ({ _l: b.l, ledger: b.name, closing: b.cl, minBal: b.minBal, avgOut: b.avgOut, idle: b.idle, surplus: b.surplus })));
    if (P.msme) {
      const M = msme(E, to, P.msme);
      add('msmeOverdue', 'MSME suppliers unpaid beyond the agreed period', 'high', 'Bills of suppliers marked Micro / Small / Medium that remain unpaid beyond the agreed period (max 45 days) - interest u/s 16 of the MSMED Act is payable and, for Micro / Small, the expense is disallowed u/s 43B(h) until paid.',
        ['ledger', 'msmeType', 'date', 'ref', 'amount', 'due', 'daysLate', 'interest'], M.open.filter(b => b.daysLate > 0).map(b => ({ _l: b.l, ledger: b.l.name, msmeType: b.type, date: b.date, ref: b.ref, amount: b.amt, due: b.due, daysLate: b.daysLate, interest: b.interest })));
    }
    // ---- GST: parties with mixed treatment across bills
    const GM = gstMix(E, VR);
    add('gstElig', 'Parties with both Eligible and Ineligible GST bills', 'medium', `Suppliers where input GST on some bills is booked as eligible (Input CGST / SGST / IGST) and on other bills as ineligible (Ineligible CGST / SGST / IGST) - ${GM.elig.parties} part${GM.elig.parties === 1 ? 'y' : 'ies'}, one row per bill. Check that the blocked-credit treatment (s.17(5)) is consistent for the same kind of supply, or that a bill booked as eligible should not be ineligible (or vice versa).`,
      ['partyL', 'date', 'type', 'no', 'treatment', 'gstElig', 'gstInel', 'bill', 'mix', 'narration'], GM.elig.rows);
    add('gstPlace', 'Parties with both IGST and CGST / SGST bills', 'medium', `Parties billed (or billing) IGST on some bills and CGST + SGST on others - ${GM.place.parties} part${GM.place.parties === 1 ? 'y' : 'ies'}, one row per bill. Check place of supply and the party's GSTIN / state: tax paid under the wrong head is not adjustable and must be re-paid (s.77 CGST / s.19 IGST).`,
      ['partyL', 'side', 'date', 'type', 'no', 'treatment', 'igst', 'cgst', 'bill', 'mix', 'narration'], GM.place.rows);
    // ---- TDS register
    const TR = tdsRegister(E, from, to);
    add('tdsRegister', 'TDS register (deductions in the period)', 'info', 'Every TDS deduction booked to a TDS liability ledger: party, date, amount billed / paid (the expense or payment on which TDS was deducted, excluding GST), TDS deducted and the rate applied (TDS / amount). Reversals are shown as negative. For payment vouchers the amount is the gross payment to the party (it may include GST). Deposits of TDS to the Government are not listed.',
      ['partyL', 'date', 'type', 'no', 'section', 'base', 'tds', 'rate', 'stdRate', 'nature', 'narration'], TR.rows);
    add('tdsRate', 'TDS deducted at a rate different from the section rate', 'medium', 'Deductions where TDS / amount billed differs from the rate in the TDS ledger name (e.g. 10% for 194J). The amount may include items on which TDS is not required, or TDS may be short or excess deducted - verify. Short deduction attracts interest u/s 201(1A) @1% p.m. and disallowance of 30% of the expense u/s 40(a)(ia).',
      ['partyL', 'date', 'type', 'no', 'section', 'base', 'tds', 'rate', 'stdRate', 'expected', 'short', 'narration'], TR.rows.filter(r => r._chk));
    add('tdsSummary', 'TDS summary by party and section', 'info', 'Total amount billed / paid and TDS deducted per party and TDS section in the period - useful for checking against Form 26Q / 24Q returns.',
      ['partyL', 'section', 'count', 'base', 'tds', 'rate'], TR.summary);
    if (!isZero(E.fin.tbDiff)) add('tbDiff', 'Difference in opening balances', 'medium', `Ledger balances do not net to zero (difference ${E.fin.tbDiff.toFixed(2)} Dr). Usually caused by opening stock carried in the books or mismatched opening balances.`, ['difference'], [{ difference: E.fin.tbDiff }]);
    out.forEach(i => { i.from = from; i.to = to; });
    return out;
  }

  /* ---------- GST classification ---------- */
  function gstInfo(E, l) {
    if (l._gst !== undefined) return l._gst;
    const n = l.name; let r = null;
    if (/gst|\bitc\b/i.test(n) && E.under(l, 'Duties & Taxes') && !/payable|credit ledger|cess|tds|tcs/i.test(n)) {
      const head = /igst/i.test(n) ? 'IGST' : /cgst|sgst|utgst/i.test(n) ? 'CGST' : '';
      const side = /output/i.test(n) ? 'out' : /input|inelig|\bitc\b/i.test(n) ? 'in' : '';
      if (side) r = { head, side, inel: /inelig/i.test(n) };
    }
    return (l._gst = r);
  }
  const isParty = (E, l) => l._party !== undefined ? l._party : (l._party = E.under(l, 'Sundry Creditors') || E.under(l, 'Sundry Debtors'));
  function gstMix(E, VR) {
    const byP = { in: new Map(), out: new Map() };
    for (const v of VR) {
      const parties = [...new Set(v.e.filter(e => isParty(E, e.L)).map(e => e.L))]; if (!parties.length) continue;
      for (const side of ['in', 'out']) {
        let el = 0, inel = 0, ig = 0, cg = 0;
        for (const e of v.e) { const g = gstInfo(E, e.L); if (!g || g.side !== side) continue; const a = side === 'in' ? e.a : -e.a; if (g.inel) inel += a; else if (side === 'in') el += a; if (g.head === 'IGST') ig += a; else if (g.head === 'CGST') cg += a; }
        if (el + inel <= 0.5 && side === 'in') continue; if (side === 'out' && ig + cg <= 0.5) continue; // skip reversals / no GST
        for (const pl of parties) {
          const m = byP[side]; if (!m.has(pl)) m.set(pl, []);
          const pa = v.e.filter(e => e.L === pl).reduce((s, e) => s + e.a, 0);
          m.get(pl).push({ v, el: r2(el), inel: r2(inel), ig: r2(ig), cg: r2(cg), bill: r2(Math.abs(pa)) });
        }
      }
    }
    const row = (pl, b, extra) => Object.assign({ _v: b.v, _l: pl, ledger: pl.name, date: b.v.d, type: b.v.t, no: b.v.n, bill: b.bill, narration: b.v.r || '' }, extra);
    const elig = { rows: [], parties: 0 }, place = { rows: [], parties: 0 };
    for (const [pl, bills] of byP.in) {
      const nE = bills.filter(b => b.el > 0.5).length, nI = bills.filter(b => b.inel > 0.5).length;
      if (nE && nI) { elig.parties++; const mix = `${bills.length} bill${bills.length === 1 ? '' : 's'}: ${nE} with eligible, ${nI} with ineligible GST`;
        bills.forEach(b => elig.rows.push(row(pl, b, { treatment: b.el > 0.5 && b.inel > 0.5 ? 'Both in same bill' : b.inel > 0.5 ? 'Ineligible' : 'Eligible', gstElig: b.el, gstInel: b.inel, mix }))); }
    }
    for (const side of ['in', 'out']) for (const [pl, bills] of byP[side]) {
      const nI = bills.filter(b => b.ig > 0.5).length, nC = bills.filter(b => b.cg > 0.5).length;
      if (nI && nC) { place.parties++; const mix = `${bills.length} bill${bills.length === 1 ? '' : 's'}: ${nI} IGST, ${nC} CGST + SGST`;
        bills.forEach(b => place.rows.push(row(pl, b, { side: side === 'in' ? 'Purchase / expense (input)' : 'Sales / income (output)', treatment: b.ig > 0.5 && b.cg > 0.5 ? 'Both in same bill' : b.ig > 0.5 ? 'IGST' : 'CGST + SGST', igst: b.ig, cgst: b.cg, mix }))); }
    }
    const srt = (a, b) => a.ledger.localeCompare(b.ledger) || (a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
    elig.rows.sort(srt); place.rows.sort((a, b) => a.side.localeCompare(b.side) || srt(a, b));
    return { elig, place };
  }

  /* ---------- TDS register ---------- */
  function tdsSection(n) {
    const m = /\b(19[2-6][A-Z]{0,3})\b/i.exec(n) || /\b(19[2-6][A-Z]{0,3})(?=[\s\-)])/i.exec(n); if (m) return m[1].toUpperCase();
    if (/salary/i.test(n)) return '192 (Salary)';
    const k = /\b(39[2-3]\([^)]*\)[^\-(]*)/.exec(n); return k ? k[1].trim() : n;
  }
  function tdsStdRate(n) { const m = /(\d+(?:\.\d+)?)\s*%/.exec(n); return m ? +m[1] : null; }
  function tdsRegister(E, from, to) {
    const TL = new Set(tdsLedgers(E)); const rows = []; const sum = new Map();
    for (const v of E.V) {
      if (v.d < from || v.d > to) continue;
      const te = v.e.filter(e => TL.has(e.L)); if (!te.length) continue;
      const party = v.e.find(e => isParty(E, e.L));
      const cb = v.e.some(e => E.cashBankSet.has(e.L));
      if (!party && cb && te.every(e => e.a > 0)) continue; // deposit of TDS to the Government
      const allTds = v.e.every(e => TL.has(e.L) || isParty(E, e.L)) && te.some(e => e.a > 0) && te.some(e => e.a < 0);
      for (const e of te) {
        const tds = r2(-e.a);
        const opp = v.e.filter(x => x.a * e.a < 0 && !TL.has(x.L) && !gstInfo(E, x.L) && !E.cashBankSet.has(x.L));
        const nonParty = opp.filter(x => !isParty(E, x.L));
        const useOpp = (tds > 0 ? opp.filter(x => x.a > 0) : (nonParty.length ? nonParty : opp));
        let base = r2(Math.abs(useOpp.reduce((s, x) => s + x.a, 0))) * Math.sign(tds);
        const sec = tdsSection(e.L.name), std = tdsStdRate(e.L.name);
        let nature = tds > 0 ? 'Deduction' : 'Reversal';
        if (allTds) { nature = 'Transfer between TDS heads'; base = 0; }
        else if (v.bt === 'Receipt' && tds < 0) nature = 'Deducted by customer (booked in TDS payable)';
        else if (Math.abs(Math.abs(base) - Math.abs(tds)) < 0.5) { nature = tds > 0 ? 'Adjustment' : 'Reversal to party'; base = 0; }
        if (te.length > 1 && !allTds) nature += ' (several TDS heads in one voucher - amount is the voucher total)';
        const rate = base ? r2(tds / base * 100) : null;
        const pname = party ? party.L.name : (v.p || (nonParty[0] && nonParty[0].L.name) || '(no party)');
        const r = { _v: v, _l: party ? party.L : null, ledger: pname, date: v.d, type: v.t, no: v.n, section: sec, tdsLedger: e.L.name, base, tds, rate, stdRate: std, nature, narration: v.r || '' };
        if (tds > 0 && base > 0 && std != null && te.length === 1) { r.expected = Math.round(base * std / 100); r.short = r2(r.expected - tds); if (Math.abs(r.short) > 1) r._chk = true; }
        rows.push(r);
        if (nature.startsWith('Transfer')) continue;
        const k = pname + '|' + sec; const s = sum.get(k) || { _l: r._l, ledger: pname, section: sec, count: 0, base: 0, tds: 0 }; s.count++; s.base = r2(s.base + base); s.tds = r2(s.tds + tds); sum.set(k, s);
      }
    }
    const summary = [...sum.values()].map(s => Object.assign(s, { rate: s.base ? r2(s.tds / s.base * 100) : null })).sort((a, b) => a.section.localeCompare(b.section) || b.tds - a.tds);
    return { rows, summary };
  }

  /* ---------- TDS ---------- */
  const addDays = (d, n) => new Date(Date.parse(d + 'T00:00:00Z') + n * 86400000).toISOString().slice(0, 10);
  function tdsDue(d) { const y = +d.slice(0, 4), m = +d.slice(5, 7); if (m === 3) return `${y}-04-30`; const ny = m === 12 ? y + 1 : y, nm = m === 12 ? 1 : m + 1; return `${ny}-${String(nm).padStart(2, '0')}-07`; }
  function monthsOrPart(a, b) { if (b < a) return 0; return (+b.slice(0, 4) - +a.slice(0, 4)) * 12 + (+b.slice(5, 7) - +a.slice(5, 7)) + 1; }
  function tdsLedgers(E) {
    const s = new Set(E.ledgersUnder(['TDS Liabilities', 'TDS Payable']));
    for (const l of E.ledgersUnder(['Duties & Taxes'])) if (/\bT\.?D\.?S\b|tax deducted/i.test(l.name) && !/receivable/i.test(l.name)) s.add(l);
    return [...s];
  }
  function tdsPending(E, asOf) {
    const ledgers = tdsLedgers(E), rows = [];
    for (const l of ledgers) {
      const lots = []; let adv = 0;
      if (l.op < -0.005) lots.push({ d: addDays(E.from, -1), a: -l.op, opening: true }); else if (l.op > 0.005) adv = l.op;
      for (const x of l.entries) {
        if (x.v.d > asOf) break;
        let a = x.e.a;
        if (a < 0) { let amt = -a; const use = Math.min(adv, amt); adv -= use; amt -= use; if (amt > 0.005) lots.push({ d: x.v.d, a: amt }); }
        else { for (const lot of lots) { if (a <= 0.005) break; const use = Math.min(lot.a, a); lot.a -= use; a -= use; } adv += a > 0.005 ? a : 0; }
      }
      const byM = new Map();
      for (const lot of lots) { if (lot.a <= 0.005) continue; const k = lot.opening ? 'Opening' : lot.d.slice(0, 7); const r = byM.get(k) || { _l: l, _d: lot.opening ? '' : lot.d, ledger: l.name, month: k, oldest: lot.d, amount: 0, interest: 0 }; r.amount += lot.a; r.interest += lot.a * 0.015 * monthsOrPart(lot.d, asOf); if (lot.d < r.oldest) r.oldest = lot.d; byM.set(k, r); }
      for (const r of byM.values()) { r.amount = r2(r.amount); r.interest = Math.round(r.interest); r.due = tdsDue(r.oldest); r.age = dayDiff(r.oldest, asOf); r.daysLate = Math.max(0, dayDiff(r.due, asOf)); rows.push(r); }
    }
    rows.sort((a, b) => a.oldest < b.oldest ? -1 : 1);
    return { ledgers, rows };
  }

  /* ---------- bank balances / idle funds ---------- */
  function bankSummary(E, asOf, lookback, bufferDays) {
    lookback = lookback || 90; bufferDays = bufferDays == null ? 15 : +bufferDays;
    const start = E.from, wFrom = addDays(asOf, -(lookback - 1)) < start ? start : addDays(asOf, -(lookback - 1));
    const wDays = dayDiff(wFrom, asOf) + 1, pDays = dayDiff(start, asOf) + 1;
    return E.bank.map(l => {
      const net = new Map(); let pay = 0, rec = 0, n = 0, last = '', wPay = 0;
      for (const x of l.entries) { if (x.v.d > asOf) break; net.set(x.v.d, (net.get(x.v.d) || 0) + x.e.a); n++; last = x.v.d; if (x.e.a < 0) { pay -= x.e.a; if (x.v.d >= wFrom) wPay -= x.e.a; } else rec += x.e.a; }
      let b = l.op, sum = 0, wSum = 0, minBal = Infinity, maxBal = -Infinity, minD = '', d = start; const mon = new Map();
      while (d <= asOf) {
        b += net.get(d) || 0; sum += b;
        const k = d.slice(0, 7); const m = mon.get(k) || { s: 0, n: 0, min: Infinity, cl: 0 }; m.s += b; m.n++; m.min = Math.min(m.min, b); m.cl = b; mon.set(k, m);
        if (d >= wFrom) { wSum += b; if (b < minBal) { minBal = b; minD = d; } if (b > maxBal) maxBal = b; }
        d = addDays(d, 1);
      }
      const avgOut = r2(wPay / wDays * 30), buffer = r2(wPay / wDays * bufferDays);
      const minB = minBal === Infinity ? b : minBal;
      const od = E.under(l, 'Bank OD A/c') || E.under(l, 'Bank OCC A/c');
      return { l, name: l.name, od, op: l.op, cl: r2(b), avgPeriod: r2(sum / pDays), avgWin: r2(wSum / wDays), minBal: r2(minB), minDate: minD, maxBal: r2(maxBal === -Infinity ? b : maxBal),
        receipts: r2(rec), payments: r2(pay), avgOut, txns: n, last, idleDays: last ? dayDiff(last, asOf) : null,
        buffer, idle: od ? 0 : r2(Math.max(0, minB - buffer)), surplus: od ? 0 : r2(Math.max(0, wSum / wDays - buffer)), cover: avgOut > 0 ? r2(b / avgOut) : null, wFrom, wDays,
        months: [...mon.entries()].map(([k, m]) => ({ month: k, avg: r2(m.s / m.n), min: r2(m.min), cl: r2(m.cl) })) };
    });
  }

  /* ---------- MSME (MSMED Act s.15/16, Income-tax s.43B(h)) ---------- */
  function msmeStatus(E, l, opt) {
    const tag = (opt.tags || {})[l.name]; if (tag) return { type: tag, src: 'Marked here' };
    const t = (opt.tally || {})[l.name]; if (t && t.type) return { type: t.type, src: 'Tally', udyam: t.udyam || '', activity: t.activity || '' };
    if (/\bmsme\b|\bmicro\b|udyam/i.test(l.name + ' ' + l.group.name)) return { type: 'MSME', src: 'Name / group' };
    return { type: '', src: '' };
  }
  function msme(E, asOf, opt) {
    opt = opt || {}; const defTerms = +opt.terms || 45, rate = (+opt.bankRate || 0) * 3 / 100;
    const intr = (amt, days) => days > 0 && rate > 0 ? amt * (Math.pow(1 + rate / 12, days / (365 / 12)) - 1) : 0;
    const vendors = [], open = [], late = [];
    for (const l of E.creditors) {
      const st = msmeStatus(E, l, opt);
      const cp = parseInt(l.creditPeriod, 10); const terms = Math.min(45, cp > 0 ? cp : defTerms);
      const lots = []; const byRef = new Map(); let adv = 0;
      const newLot = (d, a, ref, v, opening) => { const use = Math.min(adv, a); adv -= use; if (use > 0.005) late.push(...[]); a -= use; if (a <= 0.005) return; const lot = { l, d, a, orig: a, ref, v, opening }; lots.push(lot); if (ref) byRef.set(ref, lot); };
      const settle = (lot, a, x) => { const use = Math.min(lot.a, a); if (use <= 0.005) return 0; lot.a -= use; const days = dayDiff(lot.d, x.v.d); const due = addDays(lot.d, terms); const dl = dayDiff(due, x.v.d); if (x.v.d >= (opt.from || E.from)) late.push({ l, type: st.type, ref: lot.ref, date: lot.d, opening: !!lot.opening, payDate: x.v.d, v: x.v, amt: r2(use), days, due, daysLate: Math.max(0, dl), interest: Math.round(intr(use, dl)) }); return use; };
      if (l.op < -0.005) newLot(E.from, -l.op, 'Opening balance', null, true); else if (l.op > 0.005) adv = l.op;
      for (const x of l.entries) {
        if (x.v.d > asOf) break;
        const a = x.e.a, bills = (x.e.b || []).filter(b => b.n && !/on account/i.test(b.t || ''));
        if (a < 0) {
          if (bills.length) { let rest = -a; for (const b of bills) if (b.a < 0) { const ex = byRef.get(b.n); if (ex && !/new ref/i.test(b.t || '')) { ex.a += -b.a; ex.orig += -b.a; } else newLot(x.v.d, -b.a, b.n, x.v); rest += b.a; } if (rest > 0.005) newLot(x.v.d, rest, x.v.n || x.v.t, x.v); }
          else newLot(x.v.d, -a, x.v.n ? `${x.v.t} ${x.v.n}` : x.v.t, x.v);
        } else if (a > 0) {
          let rest = a;
          for (const b of bills) if (b.a > 0) { const lot = byRef.get(b.n); if (lot) rest -= settle(lot, Math.min(b.a, rest), x); }
          for (const lot of lots) { if (rest <= 0.005) break; rest -= settle(lot, rest, x); }
          if (rest > 0.005) adv += rest;
        }
      }
      let os = 0, over = 0, int = 0;
      for (const lot of lots) {
        if (lot.a <= 0.005) continue;
        const due = addDays(lot.d, terms), dl = dayDiff(due, asOf), it = Math.round(intr(lot.a, dl));
        const b = { l, type: st.type, ref: lot.ref, date: lot.d, opening: !!lot.opening, v: lot.v, amt: r2(lot.a), days: dayDiff(lot.d, asOf), due, daysLate: Math.max(0, dl), interest: it };
        open.push(b); os += lot.a; if (dl > 0) { over += lot.a; int += it; }
      }
      vendors.push({ l, name: l.name, type: st.type, src: st.src, udyam: st.udyam || '', activity: st.activity || '', terms, cl: r2(ledgerPeriod(l, E.from, asOf).cl), outstanding: r2(os), overdue: r2(over), interest: int, advance: r2(adv) });
    }
    const isM = x => x.type && x.type !== 'Not MSME';
    const mv = vendors.filter(isM), mo = open.filter(isM), ml = late.filter(isM);
    const sum = (a, k) => r2(a.reduce((s, x) => s + (x[k] || 0), 0));
    const dis43 = mo.filter(b => b.daysLate > 0 && b.type !== 'Medium' && !/trad/i.test((b.l && (opt.tally || {})[b.l.name] || {}).activity || ''));
    return { vendors, open: mo, allOpen: open, late: ml.filter(x => x.daysLate > 0), paid: ml, terms: defTerms, rate,
      summary: { principal: sum(mo, 'amt'), overdue: sum(mo.filter(b => b.daysLate > 0), 'amt'), interestOnOpen: sum(mo, 'interest'), paidLate: sum(ml.filter(x => x.daysLate > 0), 'amt'), interestOnLate: sum(ml, 'interest'), dis43B: sum(dis43, 'amt'), vendors: mv.length, over45: sum(mo.filter(b => b.days > 45), 'amt') } };
  }

  /* ---------- ratios ---------- */
  function ratios(E) {
    const F = E.fin, g = n => E.G.get(n), cl = n => g(n) ? g(n).cl : 0;
    const stockInCA = E.stock.inTB ? 0 : E.stock.closing;
    const CA = r2(cl('Current Assets') + stockInCA);
    const CL = r2(-cl('Current Liabilities'));
    const stock = E.stock.closing;
    const equity = r2(-cl('Capital Account') + F.bfKnown + F.residual + F.NP);
    const debt = r2(-cl('Loans (Liability)'));
    const deb = r2(E.debtors.reduce((s, l) => s + l.cl, 0));
    const cred = r2(-E.creditors.reduce((s, l) => s + l.cl, 0));
    const days = dayDiff(E.from, E.to) + 1;
    const cashBank = r2([...E.cashBankSet].reduce((s, l) => s + l.cl, 0));
    const div = (a, b) => (Math.abs(b) < 0.005 ? null : a / b);
    return [
      { name: 'Current ratio', value: div(CA, CL), unit: 'x', formula: 'Current assets (incl. closing stock) / Current liabilities', parts: `${CA} / ${CL}` },
      { name: 'Quick ratio', value: div(CA - stock, CL), unit: 'x', formula: '(Current assets - Stock) / Current liabilities', parts: `${r2(CA - stock)} / ${CL}` },
      { name: 'Cash & bank to current liabilities', value: div(cashBank, CL), unit: 'x', formula: 'Cash and bank balances / Current liabilities', parts: `${cashBank} / ${CL}` },
      { name: 'Debt-equity ratio', value: div(debt, equity), unit: 'x', formula: 'Loans (Liability) / (Capital + P&L balance)', parts: `${debt} / ${equity}` },
      { name: 'Gross profit margin', value: div(F.GP * 100, F.sales), unit: '%', formula: 'Gross profit / Sales', parts: `${F.GP} / ${F.sales}` },
      { name: 'Net profit margin', value: div(F.NP * 100, F.sales), unit: '%', formula: 'Net profit / Sales', parts: `${F.NP} / ${F.sales}` },
      { name: 'Debtor days (DSO)', value: div(deb * days, F.sales), unit: 'days', formula: `Closing debtors / Sales x ${days} days`, parts: `${deb} / ${F.sales}` },
      { name: 'Creditor days (DPO)', value: div(cred * days, F.purchases), unit: 'days', formula: `Closing creditors / Purchases x ${days} days`, parts: `${cred} / ${F.purchases}` },
      { name: 'Inventory days', value: div(stock * days, F.purchases), unit: 'days', formula: `Closing stock / Purchases x ${days} days`, parts: `${stock} / ${F.purchases}` },
      { name: 'Working capital', value: r2(CA - CL), unit: 'Rs', formula: 'Current assets - Current liabilities', parts: `${CA} - ${CL}` },
      { name: 'Return on equity', value: div(F.NP * 100, equity), unit: '%', formula: 'Net profit / Equity (closing)', parts: `${F.NP} / ${equity}` }
    ];
  }

  const API = { gstMix, gstInfo, tdsRegister, ledgerPeriod, tdsPending, tdsLedgers, bankSummary, msme, msmeStatus, addDays, build, balanceAt, contraName, monthly, groupLedgers, ageing, ageParty, bucketLabels, DEFAULT_BUCKETS, costCentres, insights, ratios, r2, isZero, dayDiff, monthsBetween };
  if (typeof module !== 'undefined' && module.exports) module.exports = API; else root.Engine = API;
})(this);
