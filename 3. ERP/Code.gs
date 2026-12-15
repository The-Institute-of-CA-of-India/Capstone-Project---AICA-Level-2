/**
 * Giftora Shop Manager
 * A Google Apps Script web app that keeps its data in this Google Sheet.
 *
 * Tracks: products and stock (weighted average cost), purchases (item discount,
 * bill discount, transport shared by value), damages and supplier claims/discounts
 * (at purchase or later), sales with optional WhatsApp bill, customers, profit.
 *
 * All sheets are created automatically the first time the app opens.
 * Do not rename sheets or column headings.
 */

var TZ = 'Asia/Kolkata';

var SHEETS = {
  Settings:      ['Key', 'Value'],
  Collections:   ['Collection'],
  Products:      ['Code', 'Name', 'Collection', 'SellPrice', 'Qty', 'StockValue', 'LowStockAt', 'Active', 'Created'],
  Customers:     ['Phone', 'Name', 'City', 'Notes', 'Created', 'NoPromo'],
  Suppliers:     ['Name', 'Phone', 'Notes', 'Created'],
  Purchases:     ['PurchaseID', 'Date', 'Supplier', 'SupplierBillNo', 'ItemsValue', 'ItemDiscounts', 'BillDiscount', 'Transport', 'Total', 'Status', 'Notes'],
  PurchaseItems: ['LineID', 'PurchaseID', 'Date', 'Code', 'Name', 'Qty', 'Rate', 'Discount', 'BillDiscShare', 'TransportShare', 'LandedValue', 'UnitCost', 'Status'],
  Sales:         ['SaleID', 'Date', 'Phone', 'Customer', 'ItemsValue', 'ItemDiscounts', 'BillDiscount', 'Total', 'Payment', 'Cost', 'Profit', 'Status', 'Notes', 'Expenses'],
  SaleExpenses:  ['SaleID', 'Date', 'Expense', 'Amount', 'Status'],
  SaleItems:     ['SaleID', 'Date', 'Code', 'Name', 'Collection', 'Qty', 'Price', 'Discount', 'BillDiscShare', 'NetAmount', 'Cost', 'Profit', 'Status'],
  Adjustments:   ['AdjID', 'Date', 'Type', 'Source', 'Code', 'Name', 'Supplier', 'PurchaseID', 'LineID', 'Qty', 'Amount', 'StockValueChange', 'ProfitImpact', 'Status', 'Notes'],
  StockMoves:    ['Date', 'Code', 'Name', 'Type', 'Ref', 'QtyChange', 'ValueChange', 'QtyAfter', 'ValueAfter'],
  // FIFO: each batch of stock (a purchase line, opening stock, found stock) and what each sale or loss took from it.
  Lots:          ['LotID', 'Code', 'Date', 'Source', 'Ref', 'QtyIn', 'UnitCost', 'QtyLeft', 'ValueLeft', 'Status'],
  LotUse:        ['Ref', 'Date', 'Code', 'LotID', 'Qty', 'Value', 'Status'],
  // WhatsApp promotions: the message, and each customer it goes to (Pending / Sent / Skipped).
  Promotions:    ['PromoID', 'Created', 'Name', 'Message', 'Filter', 'Status'],
  PromoSends:    ['PromoID', 'Phone', 'Name', 'SentAt', 'Status'],
  // Other income and shop expenses (rent, salary, electricity, scrap sale…).
  Ledger:        ['EntryID', 'Date', 'Type', 'Name', 'Amount', 'Status', 'Created']
};

// Columns kept as plain text so Google Sheets doesn't turn them into numbers or dates.
var TEXT_COLS = {
  Settings: ['Key', 'Value'],
  Products: ['Code', 'Created'],
  Customers: ['Phone', 'Created'],
  Suppliers: ['Phone', 'Created'],
  Purchases: ['PurchaseID', 'Date', 'SupplierBillNo'],
  PurchaseItems: ['LineID', 'PurchaseID', 'Date', 'Code'],
  Sales: ['SaleID', 'Date', 'Phone'],
  SaleItems: ['SaleID', 'Date', 'Code'],
  SaleExpenses: ['SaleID', 'Date', 'Expense'],
  Adjustments: ['AdjID', 'Date', 'Code', 'PurchaseID', 'LineID'],
  StockMoves: ['Date', 'Code', 'Ref'],
  Lots: ['LotID', 'Code', 'Date', 'Ref'],
  LotUse: ['Ref', 'Date', 'Code', 'LotID'],
  Promotions: ['PromoID', 'Created', 'Name', 'Message', 'Filter'],
  PromoSends: ['PromoID', 'Phone', 'SentAt'],
  Ledger: ['EntryID', 'Date', 'Name', 'Created']
};

var DEFAULTS = {
  ShopName: 'Giftora',
  Tagline: 'Because Gifting Matters',
  Phone: '79764 36817',
  Address: 'Shop no. 10, Basement floor, Yadav Plaza, Kalwar Road, Govindpura, Jaipur',
  Instagram: '@giftora.jaipur',
  BillFooter: 'Thank you for shopping at Giftora!',
  LowStockAt: '2',
  IconUrl: '',
  // WhatsApp bill messages. {bill} is the full bill; see Settings in the app for the other words in {}.
  MsgNew: 'Hi {name}!\n\nWelcome to *{shop}*, and thank you for your first purchase with us. Here is your bill:\n\n{bill}\n\nWe hope you love your gifts. Save this number to reach us any time.\n\n_{tagline}_\n{address}\nPh: {phone}\nInstagram: {instagram}',
  MsgRepeat: 'Hi {name}!\n\nSo good to see you again at *{shop}*. Thank you for shopping with us once more. Here is your bill:\n\n{bill}\n\nThank you for being a regular customer!\n\n_{tagline}_\nInstagram: {instagram}',
  next_S: '1', next_P: '1', next_A: '1', next_GFT: '1', next_PR: '1', next_E: '1'
};

var EDITABLE_SETTINGS = ['ShopName', 'Tagline', 'Phone', 'Address', 'Instagram', 'BillFooter', 'LowStockAt', 'IconUrl', 'MsgNew', 'MsgRepeat'];

var COLLECTIONS = [
  'God Idols', 'Couple & Love Gifts', 'Showpieces & Home Decor', 'Keychains & Magnets',
  'Buddha & Little Monks', 'Anime & Collectibles', 'Die-cast Cars & Bikes', 'Lamps & Night Lights',
  'Wall & Alarm Clocks', 'Wall Art & Frames', 'Mugs & Sippers', 'Soft Toys', 'Candles & Aroma',
  'Perfumes', 'Watches', 'Jewellery', 'Wallets & Belts', 'Lighters'
];

var PAYMENT_MODES = ['Cash', 'UPI', 'Card'];

// Ready-made names for expenses added to a sale bill. Any other name can be typed in.
var EXPENSE_TYPES = ['Transportation', 'Other expenses'];

/* ------------------------------------------------------------------ */
/* Web app entry and sheet menu                                        */
/* ------------------------------------------------------------------ */

function doGet() {
  setup_();
  var out = HtmlService.createHtmlOutputFromFile('Index')
    .setTitle('Giftora Shop')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, maximum-scale=1');
  // Browser-tab icon: put a public https link to the Giftora logo (PNG) in Settings → IconUrl.
  var icon = String(settings_().IconUrl || '').trim();
  if (/^https:\/\//.test(icon)) { try { out.setFaviconUrl(icon); } catch (e) { /* bad link: keep the default icon */ } }
  return out;
}

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Giftora')
    .addItem('Set app PIN', 'setPinFromSheet')
    .addItem('Set up sheets', 'setupSheets')
    .addToUi();
}

/** Run once from the editor (or the Giftora menu) to create all sheets. */
function setupSheets() {
  setup_();
}

/* ------------------------------------------------------------------ */
/* Sheet helpers                                                       */
/* ------------------------------------------------------------------ */

function ss_() { return SpreadsheetApp.getActive(); }

function setup_() {
  var ss = ss_();
  if (ss.getSpreadsheetTimeZone() !== TZ) ss.setSpreadsheetTimeZone(TZ);
  Object.keys(SHEETS).forEach(function (name) {
    var old = ss.getSheetByName(name);
    if (old) {
      if (name === 'Settings') {
        // Add any settings introduced by an update, keeping the values already there.
        var have0 = settingsRows_().map(function (r) { return r.Key; });
        var add0 = Object.keys(DEFAULTS).filter(function (k) { return have0.indexOf(k) < 0; });
        if (add0.length) append_('Settings', add0.map(function (k) { return { Key: k, Value: String(DEFAULTS[k]) }; }));
      }
      // Add any columns introduced by an update, at the end, without touching existing data.
      var h0 = SHEETS[name], have = old.getLastColumn();
      if (have < h0.length) {
        old.getRange(1, have + 1, 1, h0.length - have).setValues([h0.slice(have)]).setFontWeight('bold').setBackground('#fde7f3');
      }
      return;
    }
    var sh = ss.insertSheet(name);
    var h = SHEETS[name];
    sh.getRange(1, 1, 1, h.length).setValues([h]).setFontWeight('bold').setBackground('#fde7f3');
    sh.setFrozenRows(1);
    (TEXT_COLS[name] || []).forEach(function (col) {
      sh.getRange(1, h.indexOf(col) + 1, sh.getMaxRows(), 1).setNumberFormat('@');
    });
    if (name === 'Collections') append_('Collections', COLLECTIONS.map(function (c) { return { Collection: c }; }));
    if (name === 'Settings') append_('Settings', Object.keys(DEFAULTS).map(function (k) { return { Key: k, Value: String(DEFAULTS[k]) }; }));
  });
  var blank = ss.getSheetByName('Sheet1');
  if (blank && blank.getLastRow() === 0 && ss.getSheets().length > 1) ss.deleteSheet(blank);
}

function sheet_(name) {
  var sh = ss_().getSheetByName(name);
  if (!sh) { setup_(); sh = ss_().getSheetByName(name); }
  return sh;
}

function norm_(v) {
  if (v instanceof Date) {
    if (v.getFullYear() < 1900) return Utilities.formatDate(v, TZ, 'HH:mm');
    return Utilities.formatDate(v, TZ, 'yyyy-MM-dd HH:mm');
  }
  return v;
}

/** Reads a sheet into an array of objects. Each object remembers its row in _row. */
// Speed: each sheet is read from Google Sheets at most once per request, then served from memory.
// Writes through append_/update_ keep this copy in step. Callers always get their own copies.
var MEMO_ = {};
function copy_(o) { var c = {}; for (var k in o) c[k] = o[k]; return c; }
function table_(name) {
  if (!MEMO_[name]) {
    var sh = sheet_(name), h = SHEETS[name], n = sh.getLastRow() - 1;
    MEMO_[name] = n < 1 ? [] : sh.getRange(2, 1, n, h.length).getValues().map(function (r, i) {
      var o = { _row: i + 2 };
      h.forEach(function (k, j) { o[k] = norm_(r[j]); });
      return o;
    });
  }
  return MEMO_[name].map(copy_);
}

/** Appends objects as rows. Returns the row number of the first new row. */
function append_(name, objs) {
  if (!objs || !objs.length) return 0;
  var sh = sheet_(name), h = SHEETS[name];
  var first = sh.getLastRow() + 1;
  var need = first + objs.length - 1 - sh.getMaxRows();
  if (need > 0) sh.insertRowsAfter(sh.getMaxRows(), need + 200); // new rows keep the text formats
  var rows = objs.map(function (o) { return h.map(function (k) { return o[k] === undefined || o[k] === null ? '' : o[k]; }); });
  sh.getRange(first, 1, rows.length, h.length).setValues(rows);
  if (MEMO_[name]) objs.forEach(function (o, i) { var c = {}; h.forEach(function (k) { c[k] = o[k] === undefined || o[k] === null ? '' : o[k]; }); c._row = first + i; MEMO_[name].push(c); });
  return first;
}

function update_(name, obj) {
  var h = SHEETS[name];
  sheet_(name).getRange(obj._row, 1, 1, h.length)
    .setValues([h.map(function (k) { return obj[k] === undefined || obj[k] === null ? '' : obj[k]; })]);
  if (MEMO_[name] && MEMO_[name][obj._row - 2]) MEMO_[name][obj._row - 2] = copy_(obj);
}

function withLock_(fn) {
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try { return fn(); } finally { lock.releaseLock(); }
}

/* ------------------------------------------------------------------ */
/* Small utilities                                                     */
/* ------------------------------------------------------------------ */

/** Rows that no longer count: cancelled, deleted, or replaced by an edit. */
function off_(st) { return st === 'Cancelled' || st === 'Deleted' || st === 'Edited'; }
function num_(v) { var n = Number(v); return isFinite(n) ? n : 0; }
function r2_(x) { return Math.round((num_(x) + (x >= 0 ? 1e-9 : -1e-9)) * 100) / 100; }
function sum_(arr) { return r2_(arr.reduce(function (a, b) { return a + num_(b); }, 0)); }
function int_(v, label) {
  var n = Number(v);
  if (!isFinite(n) || Math.floor(n) !== n) throw new Error(label + ' must be a whole number.');
  return n;
}
function lower_(s) { return String(s || '').trim().toLowerCase(); }
function now_() { return Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm'); }
function today_() { return now_().slice(0, 10); }

/** Uses the chosen date (yyyy-MM-dd) with the current time; today if none. */
function stamp_(d) {
  var now = now_();
  if (!d || !/^\d{4}-\d{2}-\d{2}$/.test(String(d))) return now;
  if (String(d) > now.slice(0, 10)) throw new Error('The date cannot be in the future.');
  return String(d) + ' ' + now.slice(11);
}

function phone_(v) {
  var d = String(v || '').replace(/\D/g, '');
  if (!d) return '';
  if (d.length > 10) d = d.slice(-10);
  if (d.length !== 10) throw new Error('Phone number should have 10 digits.');
  return d;
}

/** Splits a total (in rupees) across weights, to the paisa, so the parts add up exactly. */
function alloc_(total, weights) {
  var n = weights.length, out = [];
  for (var i = 0; i < n; i++) out.push(0);
  var paise = Math.round(num_(total) * 100);
  if (!n || paise <= 0) return out;
  var w = weights.map(function (x) { return Math.max(0, num_(x)); });
  var W = w.reduce(function (a, b) { return a + b; }, 0);
  if (W <= 0) w = w.map(function () { return 1; }), W = n;
  var raw = w.map(function (x) { return x / W * paise; });
  var fl = raw.map(Math.floor);
  var left = paise - fl.reduce(function (a, b) { return a + b; }, 0);
  raw.map(function (x, i) { return { i: i, f: x - fl[i] }; })
    .sort(function (a, b) { return b.f - a.f; })
    .slice(0, left).forEach(function (o) { fl[o.i] += 1; });
  return fl.map(function (p) { return p / 100; });
}

function money_(n) {
  n = r2_(n);
  var neg = n < 0; n = Math.abs(n);
  var parts = n.toFixed(2).split('.');
  var x = parts[0], last3 = x.slice(-3), rest = x.slice(0, -3);
  if (rest) last3 = ',' + last3;
  rest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',');
  var s = rest + last3 + (parts[1] === '00' ? '' : '.' + parts[1]);
  return (neg ? '-' : '') + '₹' + s;
}

function niceDate_(s) {
  var m = String(s || '').match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return String(s || '');
  var mon = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][Number(m[2]) - 1];
  return Number(m[3]) + ' ' + mon + ' ' + m[1];
}

function inRange_(dateStr, from, to) {
  var d = String(dateStr || '').slice(0, 10);
  return (!from || d >= from) && (!to || d <= to);
}

/* ------------------------------------------------------------------ */
/* Settings and counters                                               */
/* ------------------------------------------------------------------ */

function settingsRows_() { return table_('Settings'); }

function settings_() {
  var o = {};
  Object.keys(DEFAULTS).forEach(function (k) { o[k] = DEFAULTS[k]; });
  settingsRows_().forEach(function (r) { if (r.Key) o[r.Key] = String(r.Value); });
  return o;
}

function setSetting_(key, value) {
  var row = settingsRows_().filter(function (r) { return r.Key === key; })[0];
  if (row) { row.Value = String(value); update_('Settings', row); }
  else append_('Settings', [{ Key: key, Value: String(value) }]);
}

function nextId_(prefix) {
  var key = 'next_' + prefix;
  var row = settingsRows_().filter(function (r) { return r.Key === key; })[0];
  var n = row ? parseInt(row.Value, 10) || 1 : 1;
  setSetting_(key, n + 1);
  var width = prefix === 'GFT' ? 4 : 5;
  var s = String(n); while (s.length < width) s = '0' + s;
  return prefix + '-' + s;
}

/* ------------------------------------------------------------------ */
/* Products and stock                                                  */
/* ------------------------------------------------------------------ */

function loadProducts_() {
  var list = table_('Products');
  var map = {};
  list.forEach(function (p) { if (p.Code) map[p.Code] = p; });
  return { list: list, map: map };
}

function isActive_(p) { return !(p.Active === false || String(p.Active).toUpperCase() === 'FALSE'); }

function lowAt_(p, st) {
  return p.LowStockAt === '' || p.LowStockAt === undefined ? num_(st.LowStockAt) : num_(p.LowStockAt);
}

function productOut_(p, st) {
  var q = num_(p.Qty), v = num_(p.StockValue);
  return {
    code: p.Code, name: p.Name, collection: p.Collection, sellPrice: num_(p.SellPrice),
    qty: q, stockValue: r2_(v), avgCost: q > 0 ? r2_(v / q) : 0, nextCost: q > 0 ? (nextCost_(p.Code) || r2_(v / q)) : 0,
    lowAt: lowAt_(p, st), active: isActive_(p)
  };
}

/** Adds the fresh product list and Home figures to a save result, so the app needs no second trip. */
function withProducts_(o) {
  o.products = productList_();
  o.dash = dashboard_(o.products);
  return o;
}

function productList_() {
  var st = settings_();
  return table_('Products').filter(function (p) { return p.Code; }).map(function (p) { return productOut_(p, st); });
}

/** Gives a code to any product typed straight into the sheet without one. */
function fixProducts_() {
  table_('Products').forEach(function (p) {
    if (!p.Name || p.Code) return;
    p.Code = nextId_('GFT');
    p.Qty = num_(p.Qty); p.StockValue = r2_(p.StockValue);
    if (p.Active === '') p.Active = true;
    if (!p.Created) p.Created = now_();
    update_('Products', p);
  });
}

function newProduct_(prods, name, collection, sellPrice, lowAt) {
  var p = {
    Code: nextId_('GFT'), Name: String(name).trim(), Collection: collection, SellPrice: r2_(sellPrice),
    Qty: 0, StockValue: 0, LowStockAt: lowAt === '' || lowAt === undefined || lowAt === null ? '' : num_(lowAt),
    Active: true, Created: now_()
  };
  p._row = append_('Products', [p]);
  prods.list.push(p);
  prods.map[p.Code] = p;
  return p;
}

/* ------------------------------------------------------------------ */
/* FIFO stock batches                                                  */
/* ------------------------------------------------------------------ */
// Every purchase line, opening stock and found stock is a batch with its own cost per piece.
// Sales, damages and missing pieces always use the oldest batch first (first in, first out).

var LOTSEQ_ = 1e9;
function lotOrder_(a, b) { return String(a.Date).localeCompare(String(b.Date)) || (a._seq - b._seq); }

function lots_() {
  if (!MEMO_.__lots) {
    var by = {};
    table_('Lots').forEach(function (l) {
      if (l.Status === 'Cancelled') return;
      l.QtyLeft = num_(l.QtyLeft); l.ValueLeft = num_(l.ValueLeft); l._seq = l._row;
      (by[l.Code] = by[l.Code] || []).push(l);
    });
    Object.keys(by).forEach(function (c) { by[c].sort(lotOrder_); });
    MEMO_.__lots = { by: by, dirty: [], uses: [] };
  }
  return MEMO_.__lots;
}
function lotDirty_(l) { if (!l._d) { l._d = true; lots_().dirty.push(l); } }

function addLot_(p, o) {
  var q = num_(o.qty), v = r2_(o.value);
  var l = {
    LotID: o.id, Code: p.Code, Date: o.date, Source: o.source, Ref: o.ref || '', QtyIn: q,
    UnitCost: q ? Math.round(v / q * 10000) / 10000 : 0, QtyLeft: q, ValueLeft: v, Status: 'Active', _seq: LOTSEQ_++
  };
  var L = lots_();
  (L.by[p.Code] = L.by[p.Code] || []).push(l);
  L.by[p.Code].sort(lotOrder_);
  lotDirty_(l);
  return l;
}

/** The item's batches, oldest first. Stock from before FIFO (or typed into the sheet) becomes one starting batch. */
function lotsOf_(p) {
  var L = lots_(), arr = L.by[p.Code] || [];
  var q = arr.reduce(function (s, l) { return s + l.QtyLeft; }, 0);
  var v = arr.reduce(function (s, l) { return s + l.ValueLeft; }, 0);
  var gap = num_(p.Qty) - q;
  if (gap > 0) {
    addLot_(p, { id: 'START-' + p.Code + '-' + (arr.length + 1), date: '0000-00-00', source: 'Carried over', qty: gap, value: Math.max(0, r2_(num_(p.StockValue) - v)) });
    arr = L.by[p.Code];
  }
  return arr;
}

function findLot_(code, lotId) {
  return (lots_().by[code] || []).filter(function (l) { return l.LotID === lotId; })[0] || null;
}

/** Takes qty pieces, oldest batch first (or a named batch first), and returns their cost. */
function takeFifo_(p, qty, ref, date, preferLot) {
  var arr = lotsOf_(p).slice(), need = qty, val = 0, L = lots_();
  if (preferLot) {
    var i = arr.map(function (l) { return l.LotID; }).indexOf(preferLot);
    if (i > 0) arr.unshift(arr.splice(i, 1)[0]);
  }
  arr.forEach(function (l) {
    if (need <= 0 || l.QtyLeft <= 0) return;
    var q = Math.min(need, l.QtyLeft);
    var v = q === l.QtyLeft ? r2_(l.ValueLeft) : r2_(l.ValueLeft * q / l.QtyLeft);
    l.QtyLeft -= q; l.ValueLeft = r2_(l.ValueLeft - v); lotDirty_(l);
    L.uses.push({ Ref: ref, Date: date, Code: p.Code, LotID: l.LotID, Qty: q, Value: v, Status: 'Active' });
    val += v; need -= q;
  });
  if (need > 0) throw new Error('Only ' + num_(p.Qty) + ' of "' + p.Name + '" in stock.');
  return r2_(val);
}

/** Puts back what a bill or entry took from the batches. Returns the pieces and value put back. */
function restoreUses_(ref, code) {
  var back = { qty: 0, value: 0 };
  table_('LotUse').forEach(function (u) {
    if (u.Ref !== ref || u.Code !== code || u.Status === 'Cancelled') return;
    var l = findLot_(code, u.LotID);
    if (l) { l.QtyLeft += num_(u.Qty); l.ValueLeft = r2_(l.ValueLeft + num_(u.Value)); lotDirty_(l); }
    back.qty += num_(u.Qty); back.value = r2_(back.value + num_(u.Value));
    u.Status = 'Cancelled'; update_('LotUse', u);
  });
  return back;
}

function flushLots_() {
  if (!MEMO_.__lots) return;
  var L = MEMO_.__lots, fresh = [];
  L.dirty.forEach(function (l) {
    delete l._d;
    l.QtyLeft = Math.max(0, l.QtyLeft); l.ValueLeft = Math.max(0, r2_(l.ValueLeft));
    if (l._row) update_('Lots', l); else fresh.push(l);
  });
  if (fresh.length) {
    var first = append_('Lots', fresh);
    fresh.forEach(function (l, i) { l._row = first + i; });
  }
  append_('LotUse', L.uses);
  L.dirty = []; L.uses = [];
}

/** Cost per piece of the next piece to be sold (the oldest batch still in stock). */
function nextCost_(code) {
  var l = (lots_().by[code] || []).filter(function (x) { return x.QtyLeft > 0; })[0];
  return l ? r2_(l.ValueLeft / l.QtyLeft) : 0;
}

/** Value of q pieces at the product's current average cost. */
function takeValue_(p, q) {
  var Q = num_(p.Qty), V = num_(p.StockValue);
  if (Q <= 0 || q <= 0) return 0;
  if (q >= Q) return r2_(V);
  return r2_(V * q / Q);
}

/** Changes a product's stock and records the movement. */
function move_(p, dq, dv, type, ref, date, moves) {
  p.Qty = num_(p.Qty) + dq;
  p.StockValue = r2_(num_(p.StockValue) + dv);
  if (p.Qty <= 0 || p.StockValue < 0) p.StockValue = p.Qty <= 0 ? 0 : Math.max(0, p.StockValue);
  p._dirty = true;
  moves.push({
    Date: date, Code: p.Code, Name: p.Name, Type: type, Ref: ref,
    QtyChange: dq, ValueChange: r2_(dv), QtyAfter: p.Qty, ValueAfter: p.StockValue
  });
}

function flush_(prods) {
  prods.list.forEach(function (p) { if (p._dirty) { delete p._dirty; update_('Products', p); } });
  flushLots_();
}

function lastUnitCost_(code) {
  var lines = table_('PurchaseItems').filter(function (l) { return l.Code === code && !off_(l.Status); });
  return lines.length ? num_(lines[lines.length - 1].UnitCost) : 0;
}

function collectionsList_() {
  return table_('Collections').map(function (r) { return String(r.Collection).trim(); }).filter(String);
}

function saveProduct_(d) {
  return withLock_(function () {
    var st = settings_();
    var prods = loadProducts_();
    var name = String(d.name || '').trim();
    if (!name) throw new Error('Enter the item name.');
    if (!d.collection) throw new Error('Choose a collection.');
    if (num_(d.sellPrice) < 0) throw new Error('Selling price cannot be negative.');
    var p;
    if (d.code) {
      p = prods.map[d.code];
      if (!p) throw new Error('Item not found.');
      p.Name = name; p.Collection = d.collection; p.SellPrice = r2_(d.sellPrice);
      p.Active = d.active !== false;
      update_('Products', p);
    } else {
      var dup = prods.list.filter(function (x) { return lower_(x.Name) === lower_(name) && x.Collection === d.collection; })[0];
      if (dup) throw new Error('"' + name + '" already exists in ' + d.collection + ' (' + dup.Code + ').');
      var q = d.openingQty ? int_(d.openingQty, 'Opening quantity') : 0;
      if (q < 0) throw new Error('Opening quantity cannot be negative.');
      var cost = num_(d.openingCost);
      if (cost < 0) throw new Error('Cost cannot be negative.');
      p = newProduct_(prods, name, d.collection, d.sellPrice, d.lowAt);
      if (q > 0) {
        var moves = [];
        addLot_(p, { id: 'OPEN-' + p.Code, date: now_(), source: 'Opening stock', ref: p.Code, qty: q, value: r2_(q * cost) });
        move_(p, q, r2_(q * cost), 'Opening stock', p.Code, now_(), moves);
        append_('StockMoves', moves);
        flush_(prods);
      }
    }
    return withProducts_({ product: productOut_(p, st) });
  });
}

function getProduct_(code) {
  var prods = loadProducts_();
  var p = prods.map[code];
  if (!p) throw new Error('Item not found.');
  var moves = table_('StockMoves').filter(function (m) { return m.Code === code; }).reverse().slice(0, 60);
  var buys = table_('PurchaseItems').filter(function (l) { return l.Code === code && !off_(l.Status); });
  var purchases = {};
  table_('Purchases').forEach(function (b) { purchases[b.PurchaseID] = b; });
  return {
    product: productOut_(p, settings_()),
    moves: moves.map(clean_),
    lots: lotsOf_(p).filter(function (l) { return l.QtyLeft > 0; }).map(function (l) {
      return { date: l.Date, source: l.Source, ref: l.Ref, qtyIn: num_(l.QtyIn), qtyLeft: l.QtyLeft, unitCost: r2_(l.ValueLeft / l.QtyLeft) };
    }),
    buys: buys.reverse().slice(0, 20).map(function (l) {
      var b = purchases[l.PurchaseID] || {};
      return { purchaseId: l.PurchaseID, lineId: l.LineID, date: l.Date, supplier: b.Supplier || '', qty: num_(l.Qty), rate: num_(l.Rate), unitCost: num_(l.UnitCost) };
    })
  };
}

function clean_(o) { var c = {}; Object.keys(o).forEach(function (k) { if (k !== '_row') c[k] = o[k]; }); return c; }

/* ------------------------------------------------------------------ */
/* Customers and suppliers                                             */
/* ------------------------------------------------------------------ */

function upsertCustomer_(phone, name) {
  var row = table_('Customers').filter(function (c) { return String(c.Phone) === phone; })[0];
  if (!row) {
    append_('Customers', [{ Phone: phone, Name: name, City: '', Notes: '', Created: now_() }]);
    return name;
  }
  if (name && !row.Name) { row.Name = name; update_('Customers', row); }
  return name || row.Name;
}

function upsertSupplier_(name, phone) {
  var row = table_('Suppliers').filter(function (s) { return lower_(s.Name) === lower_(name); })[0];
  if (!row) { append_('Suppliers', [{ Name: name, Phone: phone || '', Notes: '', Created: now_() }]); return; }
  if (phone && !row.Phone) { row.Phone = phone; update_('Suppliers', row); }
}

function customerStats_() {
  var stats = {};
  table_('Sales').forEach(function (s) {
    if (off_(s.Status) || !s.Phone) return;
    var k = String(s.Phone);
    var o = stats[k] || (stats[k] = { visits: 0, spent: 0, last: '' });
    o.visits++; o.spent = r2_(o.spent + num_(s.Total));
    if (String(s.Date) > o.last) o.last = String(s.Date);
  });
  return stats;
}

function getCustomers_() {
  var stats = customerStats_();
  return table_('Customers').filter(function (c) { return c.Phone; }).map(function (c) {
    var s = stats[String(c.Phone)] || { visits: 0, spent: 0, last: '' };
    return { phone: String(c.Phone), name: c.Name, city: c.City, notes: c.Notes, created: c.Created, visits: s.visits, spent: s.spent, last: s.last, noPromo: isYes_(c.NoPromo) };
  }).sort(function (a, b) { return String(b.last || b.created).localeCompare(String(a.last || a.created)); });
}

function getCustomer_(phone) {
  phone = phone_(phone);
  var c = getCustomers_().filter(function (x) { return x.phone === phone; })[0];
  if (!c) throw new Error('Customer not found.');
  var sales = table_('Sales').filter(function (s) { return String(s.Phone) === phone && s.Status !== 'Deleted'; }).reverse().map(saleSummary_);
  return { customer: c, sales: sales };
}

function saveCustomer_(d) {
  return withLock_(function () {
    var phone = phone_(d.phone);
    if (!phone) throw new Error('Enter the phone number.');
    var oldPhone = d.oldPhone ? phone_(d.oldPhone) : '';
    var rows = table_('Customers');
    var name = String(d.name || '').trim();
    var o = { Phone: phone, Name: name, City: String(d.city || '').trim(), Notes: String(d.notes || '').trim(), NoPromo: d.noPromo ? 'Yes' : '' };
    var row = rows.filter(function (c) { return String(c.Phone) === (oldPhone || phone); })[0];
    if (oldPhone && oldPhone !== phone) {
      if (!row) throw new Error('Customer not found.');
      if (rows.some(function (c) { return String(c.Phone) === phone; })) throw new Error('Another customer already has the number ' + phone + '.');
    }
    if (row) {
      row.Phone = phone; row.Name = o.Name; row.City = o.City; row.Notes = o.Notes;
      if (d.noPromo !== undefined) row.NoPromo = o.NoPromo;
      update_('Customers', row);
      // Keep their bills in step: new number, and the new name on each bill.
      table_('Sales').forEach(function (s) {
        if (String(s.Phone) !== (oldPhone || phone)) return;
        var changed = false;
        if (String(s.Phone) !== phone) { s.Phone = phone; changed = true; }
        if (name && s.Customer !== name) { s.Customer = name; changed = true; }
        if (changed) update_('Sales', s);
      });
    } else {
      if (d.isNew === false) throw new Error('Customer not found.');
      o.Created = now_();
      append_('Customers', [o]);
    }
    return { customers: getCustomers_() };
  });
}

/** Removes a customer from the customer list. Their past bills stay as they are. */
function deleteCustomer_(phone) {
  return withLock_(function () {
    phone = phone_(phone);
    var row = table_('Customers').filter(function (c) { return String(c.Phone) === phone; })[0];
    if (!row) throw new Error('Customer not found.');
    sheet_('Customers').deleteRow(row._row);
    delete MEMO_['Customers'];
    return { customers: getCustomers_() };
  });
}

/* ------------------------------------------------------------------ */
/* Sales                                                               */
/* ------------------------------------------------------------------ */

/** Checks a sale bill from the app before anything is written.
    held[code] = pieces this bill already has (when it is being edited), so they count as available. */
function checkSale_(s, prods, held) {
  held = held || {};
  var items = (s && s.items) || [];
  if (!items.length) throw new Error('Add at least one item to the bill.');
  var need = {};
  items.forEach(function (it) {
    var p = prods.map[it.code];
    if (!p) throw new Error('Item not found: ' + it.code);
    it.qty = int_(it.qty, 'Quantity');
    if (it.qty <= 0) throw new Error('Quantity must be at least 1 for "' + p.Name + '".');
    it.price = r2_(it.price); it.discount = r2_(it.discount);
    if (it.price < 0) throw new Error('Price cannot be negative.');
    if (it.discount < 0 || it.discount > r2_(it.qty * it.price)) throw new Error('Discount on "' + p.Name + '" is more than its price.');
    need[it.code] = (need[it.code] || 0) + it.qty;
  });
  Object.keys(need).forEach(function (code) {
    var p = prods.map[code], have = num_(p.Qty) + (held[code] || 0);
    if (have < need[code]) throw new Error('Only ' + have + ' of "' + p.Name + '" in stock.');
  });
  var lineNet = items.map(function (it) { return r2_(it.qty * it.price - it.discount); });
  var sub = sum_(lineNet);
  var billDisc = r2_(s.billDiscount);
  if (billDisc < 0 || billDisc > sub) throw new Error('Bill discount is more than the bill.');
  var exps = [];
  ((s && s.expenses) || []).forEach(function (e) {
    var name = String((e && e.name) || '').trim(), amt = r2_(e && e.amount);
    if (!name && !amt) return;
    if (!name) throw new Error('Enter a name for the expense of ' + money_(amt) + '.');
    if (amt <= 0) throw new Error('Enter an amount for the expense "' + name + '".');
    exps.push({ name: name, amount: amt });
  });
  return {
    items: items, lineNet: lineNet, sub: sub, billDisc: billDisc, shares: alloc_(billDisc, lineNet),
    exps: exps, expTotal: sum_(exps.map(function (e) { return e.amount; })),
    payment: PAYMENT_MODES.indexOf(s.payment) >= 0 ? s.payment : 'Cash',
    phone: phone_(s.phone), cname: String(s.customer || '').trim(), notes: String(s.notes || '')
  };
}

/** Takes the pieces out of stock (oldest batch first) and builds the bill rows. Nothing is appended here. */
function buildSale_(id, date, v, prods, moves) {
  if (v.phone) v.cname = upsertCustomer_(v.phone, v.cname);
  var rows = [];
  v.items.forEach(function (it, i) {
    var p = prods.map[it.code];
    var cost = takeFifo_(p, it.qty, id, date);
    var net = r2_(v.lineNet[i] - v.shares[i]);
    move_(p, -it.qty, -cost, 'Sale', id, date, moves);
    rows.push({
      SaleID: id, Date: date, Code: p.Code, Name: p.Name, Collection: p.Collection, Qty: it.qty,
      Price: it.price, Discount: it.discount, BillDiscShare: v.shares[i], NetAmount: net,
      Cost: cost, Profit: r2_(net - cost), Status: 'Active'
    });
  });
  // Expenses are paid by the customer on top of the goods, so they add to the bill total but not to profit.
  var goods = r2_(v.sub - v.billDisc), total = r2_(goods + v.expTotal), cost = sum_(rows.map(function (r) { return r.Cost; }));
  var sale = {
    SaleID: id, Date: date, Phone: v.phone, Customer: v.cname,
    ItemsValue: sum_(v.items.map(function (it) { return it.qty * it.price; })),
    ItemDiscounts: sum_(v.items.map(function (it) { return it.discount; })),
    BillDiscount: v.billDisc, Total: total, Payment: v.payment, Cost: cost, Profit: r2_(goods - cost),
    Status: 'Active', Notes: v.notes, Expenses: v.expTotal
  };
  var expRows = v.exps.map(function (e) { return { SaleID: id, Date: date, Expense: e.name, Amount: e.amount, Status: 'Active' }; });
  return { sale: sale, rows: rows, expRows: expRows };
}

function saleResult_(sale, rows, expRows) {
  var plist = productList_();
  return { sale: clean_(sale), items: rows, expenses: expRows, text: billText_(sale, rows, settings_(), expRows), details: billDetails_(sale, rows, expRows), visits: visits_(sale.Phone, sale.SaleID), products: plist, dash: dashboard_(plist) };
}

function saveSale_(s) {
  return withLock_(function () {
    var prods = loadProducts_();
    var v = checkSale_(s, prods);
    var date = stamp_(s.date);
    var id = nextId_('S'), moves = [];
    var b = buildSale_(id, date, v, prods, moves);
    append_('Sales', [b.sale]);
    append_('SaleItems', b.rows);
    append_('SaleExpenses', b.expRows);
    append_('StockMoves', moves);
    flush_(prods);
    return saleResult_(b.sale, b.rows, b.expRows);
  });
}

/** Changes a saved bill: its old items go back into stock, then the new items are taken out. The bill keeps its number. */
function updateSale_(id, s) {
  return withLock_(function () {
    var sale = table_('Sales').filter(function (x) { return x.SaleID === id; })[0];
    if (!sale || sale.Status === 'Deleted') throw new Error('Bill not found.');
    if (sale.Status === 'Cancelled') throw new Error('This bill is cancelled, so it can\'t be edited.');
    var prods = loadProducts_();
    var old = table_('SaleItems').filter(function (r) { return r.SaleID === id && !off_(r.Status); });
    var held = {};
    old.forEach(function (r) { held[r.Code] = (held[r.Code] || 0) + num_(r.Qty); });
    // Check everything before writing anything.
    var v = checkSale_(s, prods, held);
    var day = String(s.date || '').slice(0, 10);
    var date = day && day !== String(sale.Date).slice(0, 10) ? stamp_(day) : sale.Date;
    var moves = [];
    returnSaleStock_(id, old, prods, moves, 'Sale edited', now_());
    old.forEach(function (r) { r.Status = 'Edited'; update_('SaleItems', r); });
    saleExpenses_(id).forEach(function (e) { e.Status = 'Edited'; update_('SaleExpenses', e); });
    var b = buildSale_(id, date, v, prods, moves);
    b.sale._row = sale._row;
    update_('Sales', b.sale);
    append_('SaleItems', b.rows);
    append_('SaleExpenses', b.expRows);
    append_('StockMoves', moves);
    flush_(prods);
    return saleResult_(b.sale, b.rows, b.expRows);
  });
}

/** Puts a bill's pieces back into the stock batches they came from. */
function returnSaleStock_(id, items, prods, moves, type, date) {
  var by = {};
  items.forEach(function (it) {
    var g = by[it.Code] || (by[it.Code] = { qty: 0, cost: 0, date: it.Date });
    g.qty += num_(it.Qty); g.cost = r2_(g.cost + num_(it.Cost));
  });
  Object.keys(by).forEach(function (code) {
    var p = prods.map[code], g = by[code];
    if (!p) return;
    var back = restoreUses_(id, code), rest = g.qty - back.qty;
    if (rest > 0) addLot_(p, { id: 'RET-' + id + '-' + code + '-' + Utilities.getUuid().slice(0, 6), date: g.date, source: type, ref: id, qty: rest, value: Math.max(0, r2_(g.cost - back.value)) });
    move_(p, g.qty, g.cost, type, id, date, moves);
  });
}

/** The bill part of the WhatsApp message: number, date, items and totals (no shop header). */
function billDetails_(sale, items, exps) {
  exps = exps || [];
  var L = [];
  L.push('Bill no: ' + sale.SaleID);
  L.push('Date: ' + niceDate_(sale.Date));
  if (sale.Customer) L.push('Customer: ' + sale.Customer);
  L.push('');
  items.forEach(function (it, i) {
    L.push((i + 1) + '. ' + it.Name);
    L.push('    ' + it.Qty + ' x ' + money_(it.Price) + ' = ' + money_(it.Qty * it.Price));
    if (num_(it.Discount) > 0) L.push('    Discount: -' + money_(it.Discount));
  });
  L.push('');
  var anyDisc = num_(sale.ItemDiscounts) > 0 || num_(sale.BillDiscount) > 0;
  if (anyDisc || exps.length) L.push('Items total: ' + money_(sale.ItemsValue));
  if (anyDisc) {
    if (num_(sale.ItemDiscounts) > 0) L.push('Item discounts: -' + money_(sale.ItemDiscounts));
    if (num_(sale.BillDiscount) > 0) L.push('Bill discount: -' + money_(sale.BillDiscount));
  }
  exps.forEach(function (e) { L.push(e.Expense + ': +' + money_(e.Amount)); });
  if (anyDisc) L.push('You saved: ' + money_(num_(sale.ItemDiscounts) + num_(sale.BillDiscount)));
  L.push('*Total: ' + money_(sale.Total) + '*');
  L.push('Paid by ' + sale.Payment);
  return L.join('\n');
}

/** Plain bill text with the shop header and footer. */
function billText_(sale, items, st, exps) {
  var L = ['*' + st.ShopName + '*'];
  if (st.Tagline) L.push('_' + st.Tagline + '_');
  if (st.Address) L.push(st.Address);
  if (st.Phone) L.push('Ph: ' + st.Phone);
  L.push('');
  L.push(billDetails_(sale, items, exps));
  L.push('');
  if (st.BillFooter) L.push(st.BillFooter);
  if (st.Instagram) L.push('Instagram: ' + st.Instagram);
  return L.join('\n');
}

/** How many active bills this phone number has, to suggest the new or repeat customer message. */
function visits_(phone, saleId) {
  if (!phone) return 0;
  return table_('Sales').filter(function (x) {
    return String(x.Phone) === String(phone) && !off_(x.Status) && String(x.SaleID) <= String(saleId);
  }).length;
}

function saleSummary_(s) {
  return {
    id: s.SaleID, date: s.Date, phone: String(s.Phone || ''), customer: s.Customer, total: num_(s.Total),
    profit: num_(s.Profit), payment: s.Payment, status: s.Status
  };
}

function getSales_(opts) {
  opts = opts || {};
  var q = lower_(opts.q);
  return table_('Sales').filter(function (s) {
    if (s.Status === 'Deleted') return false;
    if (!inRange_(s.Date, opts.from, opts.to)) return false;
    if (q && (lower_(s.SaleID) + ' ' + lower_(s.Customer) + ' ' + String(s.Phone)).indexOf(q) < 0) return false;
    return true;
  }).reverse().slice(0, opts.limit || 300).map(saleSummary_);
}

function getSale_(id) {
  var sale = table_('Sales').filter(function (s) { return s.SaleID === id; })[0];
  if (!sale || sale.Status === 'Deleted') throw new Error('Bill not found.');
  var items = table_('SaleItems').filter(function (r) { return r.SaleID === id && r.Status !== 'Edited'; });
  var exps = saleExpenses_(id);
  return { sale: clean_(sale), items: items.map(clean_), expenses: exps.map(clean_), text: billText_(sale, items, settings_(), exps), details: billDetails_(sale, items, exps), visits: visits_(sale.Phone, sale.SaleID) };
}

/** The bill's expense lines (not the ones replaced by an edit). */
function saleExpenses_(id) {
  return table_('SaleExpenses').filter(function (e) { return e.SaleID === id && e.Status !== 'Edited'; });
}

/** Puts a bill's items back into stock and leaves it out of sales and profit. */
function cancelSaleRows_(sale) {
  var id = sale.SaleID, prods = loadProducts_(), moves = [];
  var items = table_('SaleItems').filter(function (r) { return r.SaleID === id && !off_(r.Status); });
  returnSaleStock_(id, items, prods, moves, 'Sale cancelled', now_());
  items.forEach(function (it) { it.Status = 'Cancelled'; update_('SaleItems', it); });
  saleExpenses_(id).forEach(function (e) { if (!off_(e.Status)) { e.Status = 'Cancelled'; update_('SaleExpenses', e); } });
  sale.Status = 'Cancelled'; update_('Sales', sale);
  append_('StockMoves', moves);
  flush_(prods);
}

function cancelSale_(id) {
  return withLock_(function () {
    var sale = table_('Sales').filter(function (s) { return s.SaleID === id; })[0];
    if (!sale || sale.Status === 'Deleted') throw new Error('Bill not found.');
    if (sale.Status === 'Cancelled') throw new Error('This bill is already cancelled.');
    cancelSaleRows_(sale);
    return withProducts_({});
  });
}

/** Deletes a bill: its items go back into stock and it no longer shows in the app.
    The sheet keeps the row, marked "Deleted", so nothing is lost by accident. */
function deleteSale_(id) {
  return withLock_(function () {
    var sale = table_('Sales').filter(function (s) { return s.SaleID === id; })[0];
    if (!sale || sale.Status === 'Deleted') throw new Error('Bill not found.');
    if (sale.Status !== 'Cancelled') cancelSaleRows_(sale);
    sale.Status = 'Deleted'; update_('Sales', sale);
    return withProducts_({});
  });
}

/* ------------------------------------------------------------------ */
/* Purchases                                                           */
/* ------------------------------------------------------------------ */

/** Checks a purchase bill from the app before anything is written. */
function checkPurchase_(b, prods) {
  var lines = (b && b.items) || [];
  if (!lines.length) throw new Error('Add at least one item to the purchase bill.');
  var supplier = String(b.supplier || '').trim();
  if (!supplier) throw new Error('Enter the supplier name.');
  var cols = collectionsList_();
  lines.forEach(function (ln) {
    var label = ln.code ? ((prods.map[ln.code] || {}).Name || ln.code) : String((ln.newProduct || {}).name || 'new item');
    if (ln.code && !prods.map[ln.code]) throw new Error('Item not found: ' + ln.code);
    if (!ln.code) {
      var np = ln.newProduct || {};
      if (!String(np.name || '').trim()) throw new Error('Enter a name for the new item.');
      if (cols.indexOf(np.collection) < 0) throw new Error('Choose a collection for "' + np.name + '".');
    }
    ln.qty = int_(ln.qty, 'Quantity');
    if (ln.qty <= 0) throw new Error('Quantity must be at least 1 for "' + label + '".');
    ln.rate = r2_(ln.rate); ln.discount = r2_(ln.discount);
    ln.damaged = ln.damaged ? int_(ln.damaged, 'Damaged quantity') : 0;
    ln.claim = r2_(ln.claim);
    if (ln.rate < 0) throw new Error('Rate cannot be negative for "' + label + '".');
    if (ln.discount < 0 || ln.discount > r2_(ln.qty * ln.rate)) throw new Error('Discount on "' + label + '" is more than its value.');
    if (ln.damaged < 0 || ln.damaged > ln.qty) throw new Error('Damaged quantity for "' + label + '" is more than the quantity bought.');
    if (ln.claim < 0) throw new Error('Claim amount cannot be negative.');
    if (ln.claim > 0 && !ln.damaged) throw new Error('Enter the damaged quantity for the claim on "' + label + '".');
  });
  var net0 = lines.map(function (ln) { return r2_(ln.qty * ln.rate - ln.discount); });
  var billDisc = r2_(b.billDiscount), transport = r2_(b.transport);
  if (billDisc < 0 || billDisc > sum_(net0)) throw new Error('Bill discount is more than the bill.');
  if (transport < 0) throw new Error('Transport cannot be negative.');
  return { lines: lines, supplier: supplier, net0: net0, billDisc: billDisc, transport: transport };
}

/** Creates any new items, adds the stock batches and builds the bill rows. */
function buildPurchase_(pid, date, v, b, prods, moves, adjs) {
  var lines = v.lines;
  lines.forEach(function (ln) {
    if (ln.code) return;
    var np = ln.newProduct;
    var same = prods.list.filter(function (x) { return lower_(x.Name) === lower_(np.name) && x.Collection === np.collection; })[0];
    ln.code = same ? same.Code : newProduct_(prods, np.name, np.collection, np.sellPrice, '').Code;
  });
  // Share bill discount and transport by value.
  var bShare = alloc_(v.billDisc, v.net0);
  var afterB = v.net0.map(function (x, i) { return r2_(x - bShare[i]); });
  var tShare = alloc_(v.transport, afterB);
  var rows = [];
  lines.forEach(function (ln, i) {
    var p = prods.map[ln.code];
    var landed = r2_(afterB[i] + tShare[i]);
    var unit = Math.round(landed / ln.qty * 10000) / 10000;
    var lineId = pid + '-' + (i + 1);
    rows.push({
      LineID: lineId, PurchaseID: pid, Date: date, Code: p.Code, Name: p.Name, Qty: ln.qty, Rate: ln.rate,
      Discount: ln.discount, BillDiscShare: bShare[i], TransportShare: tShare[i], LandedValue: landed,
      UnitCost: unit, Status: 'Active'
    });
    lotsOf_(p);
    addLot_(p, { id: lineId, date: date, source: 'Purchase', ref: pid, qty: ln.qty, value: landed });
    move_(p, ln.qty, landed, 'Purchase', pid, date, moves);
    if (ln.sellPrice !== undefined && ln.sellPrice !== '' && num_(ln.sellPrice) > 0 && num_(ln.sellPrice) !== num_(p.SellPrice)) {
      p.SellPrice = r2_(ln.sellPrice);
    }
    if (ln.damaged > 0) {
      damage_(p, {
        qty: ln.damaged, unitCost: unit, claim: ln.claim, purchaseId: pid, lineId: lineId,
        supplier: v.supplier, source: 'At purchase', date: date, notes: 'Damaged on arrival'
      }, moves, adjs);
    }
  });
  var bill = {
    PurchaseID: pid, Date: date, Supplier: v.supplier, SupplierBillNo: String(b.billNo || '').trim(),
    ItemsValue: sum_(lines.map(function (ln) { return ln.qty * ln.rate; })),
    ItemDiscounts: sum_(lines.map(function (ln) { return ln.discount; })),
    BillDiscount: v.billDisc, Transport: v.transport, Total: sum_(rows.map(function (r) { return r.LandedValue; })),
    Status: 'Active', Notes: String(b.notes || '')
  };
  return { bill: bill, rows: rows };
}

function savePurchase_(b) {
  return withLock_(function () {
    var prods = loadProducts_();
    var v = checkPurchase_(b, prods);
    var date = stamp_(b.date);
    var pid = nextId_('P'), moves = [], adjs = [];
    var r = buildPurchase_(pid, date, v, b, prods, moves, adjs);
    upsertSupplier_(v.supplier, String(b.supplierPhone || '').trim());
    append_('Purchases', [r.bill]);
    append_('PurchaseItems', r.rows);
    append_('Adjustments', adjs);
    append_('StockMoves', moves);
    flush_(prods);
    return withProducts_({ purchase: clean_(r.bill), lines: r.rows, suppliers: supplierNames_() });
  });
}

function supplierNames_() {
  return table_('Suppliers').map(function (s) { return String(s.Name); }).filter(String).sort();
}

function getPurchases_(opts) {
  opts = opts || {};
  var q = lower_(opts.q);
  return table_('Purchases').filter(function (b) {
    if (b.Status === 'Deleted') return false;
    if (!inRange_(b.Date, opts.from, opts.to)) return false;
    if (q && (lower_(b.PurchaseID) + ' ' + lower_(b.Supplier) + ' ' + lower_(b.SupplierBillNo)).indexOf(q) < 0) return false;
    return true;
  }).reverse().slice(0, opts.limit || 200).map(function (b) {
    return { id: b.PurchaseID, date: b.Date, supplier: b.Supplier, billNo: String(b.SupplierBillNo || ''), total: num_(b.Total), transport: num_(b.Transport), status: b.Status };
  });
}

function getPurchase_(id) {
  var st = purchaseState_(id);
  var bill = st.bill;
  var adjs = table_('Adjustments').filter(function (a) { return a.PurchaseID === id && a.Status !== 'Edited'; });
  var lines = table_('PurchaseItems').filter(function (l) { return l.PurchaseID === id && l.Status !== 'Edited'; }).map(function (l) {
    var mine = adjs.filter(function (a) { return a.LineID === l.LineID && !off_(a.Status); });
    var o = clean_(l);
    o.DamagedQty = mine.filter(function (a) { return a.Type === 'Damage'; }).reduce(function (s, a) { return s + num_(a.Qty); }, 0);
    o.Claims = sum_(mine.filter(function (a) { return a.Type === 'Damage' || a.Type === 'Claim received'; }).map(function (a) { return a.Amount; }));
    o.LaterDiscount = sum_(mine.filter(function (a) { return a.Type === 'Supplier discount'; }).map(function (a) { return a.Amount; }));
    return o;
  });
  var sup = table_('Suppliers').filter(function (s) { return lower_(s.Name) === lower_(bill.Supplier); })[0];
  return { bill: clean_(bill), lines: lines, adjustments: adjs.map(clean_), canEdit: bill.Status === 'Active' && !st.problem, problem: st.problem, supplierPhone: sup ? String(sup.Phone || '') : '' };
}

/** Whether a purchase bill can still be changed: none of its pieces sold and no later entries.
    Returns the bill and its parts; problem is '' when it can be changed. */
function purchaseState_(id) {
  var bill = table_('Purchases').filter(function (b) { return b.PurchaseID === id; })[0];
  if (!bill || bill.Status === 'Deleted') throw new Error('Purchase bill not found.');
  var prods = loadProducts_();
  var st = { bill: bill, prods: prods, adjs: [], lines: [], good: [], problem: '' };
  if (bill.Status === 'Cancelled') { st.problem = 'This bill is cancelled.'; return st; }
  st.adjs = table_('Adjustments').filter(function (a) { return a.PurchaseID === id && !off_(a.Status); });
  if (st.adjs.some(function (a) { return a.Source !== 'At purchase'; })) {
    st.problem = 'This bill has later discounts, damages or claims, so its items can\'t be changed.';
    return st;
  }
  st.lines = table_('PurchaseItems').filter(function (l) { return l.PurchaseID === id && !off_(l.Status); });
  st.good = st.lines.map(function (l) {
    var dmg = st.adjs.filter(function (a) { return a.LineID === l.LineID && a.Type === 'Damage'; }).reduce(function (s, a) { return s + num_(a.Qty); }, 0);
    return num_(l.Qty) - dmg;
  });
  var sold = function (code) { var p = prods.map[code]; return 'Some pieces of "' + (p ? p.Name : code) + '" from this bill are already sold, so its items can\'t be changed.'; };
  st.lines.forEach(function (l, i) {
    var lot = findLot_(l.Code, l.LineID);
    if (!st.problem && lot && lot.QtyLeft < st.good[i]) st.problem = sold(l.Code);
  });
  var needBy = {};
  st.lines.forEach(function (l, i) { needBy[l.Code] = (needBy[l.Code] || 0) + st.good[i]; });
  Object.keys(needBy).forEach(function (code) {
    var p = prods.map[code];
    if (!st.problem && (!p || num_(p.Qty) < needBy[code])) st.problem = sold(code);
  });
  return st;
}

/** Takes a purchase bill's pieces back out of stock and marks its rows with status. */
function removePurchaseStock_(st, status, moves, date) {
  var id = st.bill.PurchaseID, prods = st.prods, L = lots_();
  st.lines.forEach(function (l, i) {
    var p = prods.map[l.Code];
    var lot = findLot_(l.Code, l.LineID), v = 0;
    if (lot) {
      v = r2_(lot.ValueLeft); lot.QtyLeft = 0; lot.ValueLeft = 0; lot.Status = 'Cancelled'; lotDirty_(lot);
      L.by[l.Code] = (L.by[l.Code] || []).filter(function (x) { return x !== lot; });
    } else if (st.good[i] > 0) v = takeFifo_(p, st.good[i], id, date);
    if (st.good[i] > 0) move_(p, -st.good[i], -v, status === 'Edited' ? 'Purchase edited' : 'Purchase cancelled', id, date, moves);
    l.Status = status; update_('PurchaseItems', l);
  });
  st.adjs.forEach(function (a) { a.Status = status; update_('Adjustments', a); });
}

function cancelPurchase_(id) {
  return withLock_(function () {
    var st = purchaseState_(id);
    if (st.bill.Status === 'Cancelled') throw new Error('This bill is already cancelled.');
    if (st.problem) throw new Error(st.problem + ' Use "Correct stock count" instead.');
    var moves = [];
    removePurchaseStock_(st, 'Cancelled', moves, now_());
    st.bill.Status = 'Cancelled'; update_('Purchases', st.bill);
    append_('StockMoves', moves);
    flush_(st.prods);
    return withProducts_({});
  });
}

/** Deletes a purchase bill: its pieces come out of stock and it no longer shows in the app.
    The sheet keeps the row, marked "Deleted". Only possible while its items could still be changed. */
function deletePurchase_(id) {
  return withLock_(function () {
    var st = purchaseState_(id);
    if (st.bill.Status !== 'Cancelled') {
      if (st.problem) throw new Error(st.problem + ' It can\'t be deleted. Use "Correct stock count" instead.');
      var moves = [];
      removePurchaseStock_(st, 'Cancelled', moves, now_());
      append_('StockMoves', moves);
      flush_(st.prods);
    }
    st.bill.Status = 'Deleted'; update_('Purchases', st.bill);
    return withProducts_({});
  });
}

/** Changes a purchase bill's items, rates, discounts and transport. The bill keeps its number. */
function updatePurchase_(id, b) {
  return withLock_(function () {
    var st = purchaseState_(id);
    if (st.problem) throw new Error(st.problem + ' You can still change the supplier, bill no. and note.');
    var prods = st.prods;
    var v = checkPurchase_(b, prods);
    var day = String(b.date || '').slice(0, 10);
    var date = day && day !== String(st.bill.Date).slice(0, 10) ? stamp_(day) : st.bill.Date;
    var moves = [], adjs = [];
    removePurchaseStock_(st, 'Edited', moves, now_());
    var r = buildPurchase_(id, date, v, b, prods, moves, adjs);
    r.bill._row = st.bill._row;
    update_('Purchases', r.bill);
    upsertSupplier_(v.supplier, String(b.supplierPhone || '').trim());
    append_('PurchaseItems', r.rows);
    append_('Adjustments', adjs);
    append_('StockMoves', moves);
    flush_(prods);
    return withProducts_({ purchase: clean_(r.bill), lines: r.rows, suppliers: supplierNames_() });
  });
}

/** Changes only the supplier, supplier bill no. and note. Always possible. */
function updatePurchaseDetails_(id, d) {
  return withLock_(function () {
    var bill = table_('Purchases').filter(function (b) { return b.PurchaseID === id; })[0];
    if (!bill || bill.Status === 'Deleted') throw new Error('Purchase bill not found.');
    var supplier = String(d.supplier || '').trim();
    if (!supplier) throw new Error('Enter the supplier name.');
    bill.Supplier = supplier; bill.SupplierBillNo = String(d.billNo || '').trim(); bill.Notes = String(d.notes || '').trim();
    update_('Purchases', bill);
    table_('Adjustments').forEach(function (a) { if (a.PurchaseID === id && a.Supplier !== supplier) { a.Supplier = supplier; update_('Adjustments', a); } });
    upsertSupplier_(supplier, String(d.supplierPhone || '').trim());
    return { suppliers: supplierNames_() };
  });
}

/* ------------------------------------------------------------------ */
/* Adjustments: damage, supplier discount, claim received, stock count */
/* ------------------------------------------------------------------ */

function damage_(p, o, moves, adjs) {
  if (o.qty > num_(p.Qty)) throw new Error('Only ' + num_(p.Qty) + ' of "' + p.Name + '" in stock.');
  var id = o.id || nextId_('A');
  // From the bill's own batch first when known, otherwise the oldest stock.
  var out = takeFifo_(p, o.qty, id, o.date, o.lineId || '');
  move_(p, -o.qty, -out, 'Damage', id, o.date, moves);
  adjs.push({
    AdjID: id, Date: o.date, Type: 'Damage', Source: o.source, Code: p.Code, Name: p.Name,
    Supplier: o.supplier || '', PurchaseID: o.purchaseId || '', LineID: o.lineId || '', Qty: o.qty,
    Amount: r2_(o.claim), StockValueChange: -out, ProfitImpact: r2_(num_(o.claim) - out),
    Status: 'Active', Notes: o.notes || ''
  });
}

/**
 * a.type:
 *  'damage'   {code, qty, claim, purchaseId?, lineId?, notes}
 *  'discount' {purchaseId, lineId? (blank = whole bill), amount, notes}
 *  'claim'    {amount, purchaseId?, lineId?, supplier?, notes}
 *  'count'    {code, newQty, notes}
 */
function saveAdjustment_(a) {
  return withLock_(function () {
    var prods = loadProducts_();
    var moves = [], adjs = [], date = stamp_(a.date), notes = String(a.notes || '');
    var bill = null, line = null;
    if (a.purchaseId) {
      bill = table_('Purchases').filter(function (b) { return b.PurchaseID === a.purchaseId; })[0];
      if (!bill) throw new Error('Purchase bill not found.');
      if (off_(bill.Status)) throw new Error('This purchase bill is cancelled.');
    }
    var billLines = bill ? table_('PurchaseItems').filter(function (l) { return l.PurchaseID === bill.PurchaseID && !off_(l.Status); }) : [];
    if (a.lineId) {
      line = billLines.filter(function (l) { return l.LineID === a.lineId; })[0];
      if (!line) throw new Error('That item is not on this purchase bill.');
    }

    if (a.type === 'damage') {
      var code = line ? line.Code : a.code;
      var p = prods.map[code];
      if (!p) throw new Error('Choose the item that was damaged.');
      var q = int_(a.qty, 'Damaged quantity');
      if (q <= 0) throw new Error('Damaged quantity must be at least 1.');
      if (r2_(a.claim) < 0) throw new Error('Claim amount cannot be negative.');
      damage_(p, {
        qty: q, unitCost: line ? num_(line.UnitCost) : 0, claim: r2_(a.claim), purchaseId: bill ? bill.PurchaseID : '',
        lineId: line ? line.LineID : '', supplier: bill ? bill.Supplier : String(a.supplier || ''), source: 'Later', date: date, notes: notes
      }, moves, adjs);
    } else if (a.type === 'discount') {
      if (!bill) throw new Error('Choose the purchase bill the discount is for.');
      var amt = r2_(a.amount);
      if (amt <= 0) throw new Error('Enter the discount amount.');
      var targets = line ? [line] : billLines;
      var maxAmt = sum_(targets.map(function (l) { return l.LandedValue; }));
      if (amt > maxAmt) throw new Error('Discount is more than the value of ' + (line ? 'this item' : 'the bill') + ' (' + money_(maxAmt) + ').');
      var shares = alloc_(amt, targets.map(function (l) { return num_(l.LandedValue); }));
      var id = nextId_('A');
      targets.forEach(function (l, i) {
        if (!shares[i]) return;
        var p = prods.map[l.Code];
        var stockPart = 0, lot = p ? (lotsOf_(p), findLot_(l.Code, l.LineID)) : null;
        if (lot) {
          // Only the pieces of this bill still on the shelf get cheaper; the rest of the discount is profit.
          stockPart = Math.min(r2_(shares[i] * lot.QtyLeft / Math.max(1, num_(l.Qty))), r2_(lot.ValueLeft));
          if (stockPart > 0) { lot.ValueLeft = r2_(lot.ValueLeft - stockPart); lotDirty_(lot); move_(p, 0, -stockPart, 'Supplier discount', id, date, moves); }
        } else if (p && num_(p.Qty) > 0) {
          var ratio = Math.min(1, num_(p.Qty) / Math.max(1, num_(l.Qty)));
          stockPart = Math.min(r2_(shares[i] * ratio), num_(p.StockValue));
          if (stockPart > 0) move_(p, 0, -stockPart, 'Supplier discount', id, date, moves);
        }
        adjs.push({
          AdjID: id, Date: date, Type: 'Supplier discount', Source: 'Later', Code: l.Code, Name: l.Name,
          Supplier: bill.Supplier, PurchaseID: bill.PurchaseID, LineID: l.LineID, Qty: '', Amount: shares[i],
          StockValueChange: -stockPart, ProfitImpact: r2_(shares[i] - stockPart), Status: 'Active', Notes: notes
        });
      });
    } else if (a.type === 'claim') {
      var c = r2_(a.amount);
      if (c <= 0) throw new Error('Enter the claim amount received.');
      adjs.push({
        AdjID: nextId_('A'), Date: date, Type: 'Claim received', Source: 'Later', Code: line ? line.Code : '',
        Name: line ? line.Name : '', Supplier: bill ? bill.Supplier : String(a.supplier || ''), PurchaseID: bill ? bill.PurchaseID : '',
        LineID: line ? line.LineID : '', Qty: '', Amount: c, StockValueChange: 0, ProfitImpact: c, Status: 'Active', Notes: notes
      });
    } else if (a.type === 'count') {
      var pc = prods.map[a.code];
      if (!pc) throw new Error('Item not found.');
      var nq = int_(a.newQty, 'Stock count');
      if (nq < 0) throw new Error('Stock count cannot be negative.');
      var delta = nq - num_(pc.Qty);
      if (!delta) throw new Error('Stock is already ' + nq + '.');
      var val, cid = nextId_('A');
      if (delta < 0) val = -takeFifo_(pc, -delta, cid, date);   // missing pieces: oldest stock first
      else {
        // Found pieces: a new batch at the cost of the latest stock.
        var arrC = lotsOf_(pc).filter(function (l) { return l.QtyLeft > 0; });
        var unitC = arrC.length ? arrC[arrC.length - 1].ValueLeft / arrC[arrC.length - 1].QtyLeft : lastUnitCost_(pc.Code);
        val = r2_(unitC * delta);
        addLot_(pc, { id: cid, date: date, source: 'Stock count', ref: cid, qty: delta, value: val });
      }
      move_(pc, delta, val, 'Stock count', cid, date, moves);
      adjs.push({
        AdjID: cid, Date: date, Type: 'Stock count', Source: 'Later', Code: pc.Code, Name: pc.Name, Supplier: '',
        PurchaseID: '', LineID: '', Qty: delta, Amount: '', StockValueChange: val, ProfitImpact: val, Status: 'Active', Notes: notes
      });
    } else {
      throw new Error('Unknown entry type.');
    }
    append_('Adjustments', adjs);
    append_('StockMoves', moves);
    flush_(prods);
    return withProducts_({ adjustments: adjs.map(clean_) });
  });
}

/* ------------------------------------------------------------------ */
/* Reports                                                             */
/* ------------------------------------------------------------------ */

function summary_(from, to, data) {
  var sales = data.sales.filter(function (s) { return !off_(s.Status) && inRange_(s.Date, from, to); });
  var items = data.items.filter(function (r) { return !off_(r.Status) && inRange_(r.Date, from, to); });
  var adjs = data.adjs.filter(function (a) { return !off_(a.Status) && inRange_(a.Date, from, to); });
  var buys = data.buys.filter(function (b) { return !off_(b.Status) && inRange_(b.Date, from, to); });
  var impact = function (type) { return sum_(adjs.filter(function (a) { return a.Type === type; }).map(function (a) { return a.ProfitImpact; })); };
  var o = {
    from: from, to: to,
    bills: sales.length,
    sales: sum_(sales.map(function (s) { return num_(s.Total) - num_(s.Expenses); })),
    expenses: sum_(sales.map(function (s) { return s.Expenses; })),
    cost: sum_(sales.map(function (s) { return s.Cost; })),
    gross: sum_(sales.map(function (s) { return s.Profit; })),
    itemsSold: items.reduce(function (s, r) { return s + num_(r.Qty); }, 0),
    discountsGiven: sum_(sales.map(function (s) { return num_(s.ItemDiscounts) + num_(s.BillDiscount); })),
    damage: impact('Damage'),
    supplierDiscounts: impact('Supplier discount'),
    claims: impact('Claim received'),
    countAdj: impact('Stock count'),
    purchases: sum_(buys.map(function (b) { return b.Total; })),
    purchaseBills: buys.length,
    transport: sum_(buys.map(function (b) { return b.Transport; }))
  };
  var led = (data.ledger || []).filter(function (e) { return e.Status !== 'Deleted' && inRange_(e.Date, from, to); });
  o.otherIncome = sum_(led.filter(function (e) { return e.Type === 'Income'; }).map(function (e) { return e.Amount; }));
  o.otherExpenses = sum_(led.filter(function (e) { return e.Type === 'Expense'; }).map(function (e) { return e.Amount; }));
  o.entries = led.slice().reverse().map(function (e) { return { id: e.EntryID, date: e.Date, type: e.Type, name: e.Name, amount: num_(e.Amount) }; });
  o.net = r2_(o.gross + o.damage + o.supplierDiscounts + o.claims + o.countAdj + o.otherIncome - o.otherExpenses);
  o.margin = o.sales ? Math.round(o.gross / o.sales * 1000) / 10 : 0;

  var pay = {};
  PAYMENT_MODES.forEach(function (m) { pay[m] = 0; });
  sales.forEach(function (s) { pay[s.Payment] = r2_((pay[s.Payment] || 0) + num_(s.Total)); });
  o.byPayment = pay;

  var byCol = {}, byItem = {}, byDay = {};
  items.forEach(function (r) {
    var c = byCol[r.Collection] || (byCol[r.Collection] = { name: r.Collection || '(none)', qty: 0, sales: 0, profit: 0 });
    c.qty += num_(r.Qty); c.sales = r2_(c.sales + num_(r.NetAmount)); c.profit = r2_(c.profit + num_(r.Profit));
    var it = byItem[r.Code] || (byItem[r.Code] = { code: r.Code, name: r.Name, qty: 0, sales: 0, profit: 0 });
    it.qty += num_(r.Qty); it.sales = r2_(it.sales + num_(r.NetAmount)); it.profit = r2_(it.profit + num_(r.Profit));
  });
  sales.forEach(function (s) {
    var d = String(s.Date).slice(0, 10);
    var x = byDay[d] || (byDay[d] = { date: d, bills: 0, sales: 0, profit: 0 });
    x.bills++; x.sales = r2_(x.sales + num_(s.Total) - num_(s.Expenses)); x.profit = r2_(x.profit + num_(s.Profit));
  });
  var bySales = function (a, b) { return b.sales - a.sales; };
  o.byCollection = Object.keys(byCol).map(function (k) { return byCol[k]; }).sort(bySales);
  o.topItems = Object.keys(byItem).map(function (k) { return byItem[k]; }).sort(bySales).slice(0, 10);
  o.daily = Object.keys(byDay).sort().map(function (k) { return byDay[k]; });
  o.adjustments = adjs.slice().reverse().map(clean_);
  var byExp = {};
  data.exps.filter(function (e) { return !off_(e.Status) && inRange_(e.Date, from, to); }).forEach(function (e) {
    var k = String(e.Expense);
    byExp[k] = r2_((byExp[k] || 0) + num_(e.Amount));
  });
  o.byExpense = Object.keys(byExp).sort().map(function (k) { return { name: k, amount: byExp[k] }; });
  return o;
}

function reportData_() {
  return { sales: table_('Sales'), items: table_('SaleItems'), adjs: table_('Adjustments'), buys: table_('Purchases'), exps: table_('SaleExpenses'), ledger: table_('Ledger') };
}

function getReport_(from, to) {
  var o = summary_(from, to, reportData_());
  o.stock = stockSummary_(productList_());
  return o;
}

function stockSummary_(products) {
  var act = products.filter(function (p) { return p.active; });
  return {
    items: act.length,
    inStock: act.filter(function (p) { return p.qty > 0; }).length,
    pieces: act.reduce(function (s, p) { return s + p.qty; }, 0),
    value: sum_(act.map(function (p) { return p.stockValue; })),
    sellValue: sum_(act.map(function (p) { return p.qty * p.sellPrice; }))
  };
}

function dashboard_(products) {
  var data = reportData_();
  var t = today_();
  var today = summary_(t, t, data), month = summary_(t.slice(0, 8) + '01', t, data);
  var recent = data.sales.filter(function (s) { return s.Status !== 'Deleted'; }).slice(-6).reverse().map(saleSummary_);
  return {
    today: { sales: today.sales, gross: today.gross, bills: today.bills, net: today.net },
    month: { sales: month.sales, gross: month.gross, bills: month.bills, net: month.net },
    stock: stockSummary_(products), recent: recent, date: t
  };
}

function getDashboard_() { return dashboard_(productList_()); }

/* ------------------------------------------------------------------ */
/* Promotions: WhatsApp messages sent one by one from the app (free)    */
/* ------------------------------------------------------------------ */
// No WhatsApp API is used. The app opens WhatsApp with each customer's message typed in,
// and the shop presses Send. These sheets only remember the message and who has been sent it.

function isYes_(v) { return v === true || /^(yes|true)$/i.test(String(v || '').trim()); }

/** Customers with their visits, spending, last visit and the collections they have bought from. */
function promoAudience_() {
  var phoneOf = {}, cols = {};
  table_('Sales').forEach(function (s) { if (!off_(s.Status) && s.Phone) phoneOf[s.SaleID] = String(s.Phone); });
  table_('SaleItems').forEach(function (r) {
    var ph = phoneOf[r.SaleID];
    if (!ph || off_(r.Status) || !r.Collection) return;
    (cols[ph] = cols[ph] || {})[r.Collection] = true;
  });
  return getCustomers_().map(function (c) { c.cols = Object.keys(cols[c.phone] || {}); return c; });
}

function promoList_() {
  var counts = {};
  table_('PromoSends').forEach(function (r) {
    var c = counts[r.PromoID] || (counts[r.PromoID] = { total: 0, sent: 0, skipped: 0 });
    c.total++;
    if (r.Status === 'Sent') c.sent++;
    if (r.Status === 'Skipped') c.skipped++;
  });
  return table_('Promotions').filter(function (p) { return p.PromoID && p.Status !== 'Deleted'; }).reverse().map(function (p) {
    var c = counts[p.PromoID] || { total: 0, sent: 0, skipped: 0 };
    return { id: p.PromoID, name: p.Name, created: p.Created, filter: p.Filter, total: c.total, sent: c.sent, skipped: c.skipped };
  });
}

function getPromoData_() { return { audience: promoAudience_(), promos: promoList_() }; }

/** Saves a new promotion and the customers it goes to (customers who turned promotions off are left out). */
function createPromo_(d) {
  return withLock_(function () {
    var msg = String((d && d.message) || '').trim();
    if (!msg) throw new Error('Write the message first.');
    var cust = {};
    table_('Customers').forEach(function (c) { if (c.Phone) cust[String(c.Phone)] = c; });
    var phones = [];
    ((d && d.phones) || []).forEach(function (p) {
      p = String(p);
      if (cust[p] && !isYes_(cust[p].NoPromo) && phones.indexOf(p) < 0) phones.push(p);
    });
    if (!phones.length) throw new Error('No customers to send to. Change who gets it.');
    var id = nextId_('PR'), now = now_();
    var name = String(d.name || '').trim() || ('Promotion of ' + niceDate_(now));
    append_('Promotions', [{ PromoID: id, Created: now, Name: name, Message: msg, Filter: String(d.filter || ''), Status: 'Active' }]);
    append_('PromoSends', phones.map(function (p) { return { PromoID: id, Phone: p, Name: cust[p].Name || '', SentAt: '', Status: 'Pending' }; }));
    return getPromo_(id);
  });
}

/** A promotion with each customer and whether they have been sent it. */
function getPromo_(id) {
  var p = table_('Promotions').filter(function (x) { return x.PromoID === id; })[0];
  if (!p || p.Status === 'Deleted') throw new Error('Promotion not found.');
  var cust = {};
  getCustomers_().forEach(function (c) { cust[c.phone] = c; });
  var list = table_('PromoSends').filter(function (r) { return r.PromoID === id; }).map(function (r) {
    var c = cust[String(r.Phone)] || {};
    return { phone: String(r.Phone), name: c.name || r.Name || '', city: c.city || '', last: c.last || '', visits: c.visits || 0, status: r.Status || 'Pending', sentAt: r.SentAt || '', noPromo: !!c.noPromo };
  });
  return { promo: { id: p.PromoID, name: p.Name, message: p.Message, created: p.Created, filter: p.Filter }, list: list };
}

/** Marks one customer of a promotion as Sent, Skipped or Pending again. */
function markPromo_(id, phone, status) {
  if (['Sent', 'Skipped', 'Pending'].indexOf(status) < 0) throw new Error('Unknown status.');
  return withLock_(function () {
    var row = table_('PromoSends').filter(function (r) { return r.PromoID === id && String(r.Phone) === String(phone); })[0];
    if (!row) throw new Error('This customer is not in the promotion.');
    row.Status = status; row.SentAt = status === 'Sent' ? now_() : '';
    update_('PromoSends', row);
    return { ok: true };
  });
}

/** Removes a promotion from the list. The sheet keeps it, marked "Deleted". */
function deletePromo_(id) {
  return withLock_(function () {
    var p = table_('Promotions').filter(function (x) { return x.PromoID === id; })[0];
    if (!p || p.Status === 'Deleted') throw new Error('Promotion not found.');
    p.Status = 'Deleted'; update_('Promotions', p);
    return { promos: promoList_() };
  });
}

/* ------------------------------------------------------------------ */
/* Other income and shop expenses                                      */
/* ------------------------------------------------------------------ */
// Money in or out that is not a sale or a purchase: rent, salary, electricity, scrap sale, interest…
// Shop expenses are taken off net profit; other income is added to it.

var ENTRY_TYPES = ['Expense', 'Income'];
var ENTRY_SUGGEST = {
  Expense: ['Rent', 'Salary', 'Electricity', 'Internet & phone', 'Packaging', 'Transport', 'Repairs', 'Tea & snacks'],
  Income: ['Scrap sale', 'Interest', 'Commission', 'Rent received']
};

/** Names to suggest in the form: the common ones plus every name used before. */
function entryNames_() {
  var o = { Expense: ENTRY_SUGGEST.Expense.slice(), Income: ENTRY_SUGGEST.Income.slice() };
  table_('Ledger').forEach(function (r) {
    if (r.Status === 'Deleted' || !o[r.Type]) return;
    var n = String(r.Name || '').trim();
    if (n && o[r.Type].map(lower_).indexOf(lower_(n)) < 0) o[r.Type].push(n);
  });
  return o;
}

/** Adds or changes one entry: {id?, type: 'Expense'|'Income', date, name, amount}. */
function saveEntry_(d) {
  return withLock_(function () {
    d = d || {};
    var type = ENTRY_TYPES.indexOf(d.type) >= 0 ? d.type : '';
    if (!type) throw new Error('Choose expense or income.');
    var name = String(d.name || '').trim();
    if (!name) throw new Error('Enter a name, e.g. ' + (type === 'Expense' ? 'Rent' : 'Scrap sale') + '.');
    var amount = r2_(d.amount);
    if (!(amount > 0)) throw new Error('Enter the amount.');
    var day = String(d.date || '').slice(0, 10), row;
    if (d.id) {
      row = table_('Ledger').filter(function (r) { return r.EntryID === d.id; })[0];
      if (!row || row.Status === 'Deleted') throw new Error('Entry not found.');
      row.Date = day && day !== String(row.Date).slice(0, 10) ? stamp_(day) : row.Date;
      row.Type = type; row.Name = name; row.Amount = amount;
      update_('Ledger', row);
    } else {
      var date = stamp_(day);   // checks the date before a number is used up
      row = { EntryID: nextId_('E'), Date: date, Type: type, Name: name, Amount: amount, Status: 'Active', Created: now_() };
      row._row = append_('Ledger', [row]);
    }
    return withProducts_({ entry: clean_(row), entryNames: entryNames_() });
  });
}

/** Deletes an entry: it no longer counts. The sheet keeps the row, marked "Deleted". */
function deleteEntry_(id) {
  return withLock_(function () {
    var row = table_('Ledger').filter(function (r) { return r.EntryID === id; })[0];
    if (!row || row.Status === 'Deleted') throw new Error('Entry not found.');
    row.Status = 'Deleted'; update_('Ledger', row);
    return withProducts_({ entryNames: entryNames_() });
  });
}

/* ------------------------------------------------------------------ */
/* Start-up data and settings                                          */
/* ------------------------------------------------------------------ */

function getInit_() {
  // Speed: only check the sheet layout when the code's layout has changed since the last check.
  var props = PropertiesService.getScriptProperties();
  var layout = JSON.stringify([SHEETS, Object.keys(DEFAULTS)]).length + ':' + Object.keys(SHEETS).length;
  if (props.getProperty('layout') !== layout) {
    setup_();
    // Switching to FIFO: stock already in the shop becomes one starting batch per item, at its current value.
    var pr = loadProducts_(); pr.list.forEach(function (x) { if (x.Code && num_(x.Qty) > 0) lotsOf_(x); }); flushLots_();
    props.setProperty('layout', layout);
  }
  fixProducts_();
  var st = settings_();
  var products = productList_();
  var settings = {};
  EDITABLE_SETTINGS.forEach(function (k) { settings[k] = st[k]; });
  return {
    settings: settings, collections: collectionsList_(), payments: PAYMENT_MODES, expenseTypes: EXPENSE_TYPES, msgDefaults: { MsgNew: DEFAULTS.MsgNew, MsgRepeat: DEFAULTS.MsgRepeat },
    products: products,
    customers: getCustomers_().map(function (c) { return { phone: c.phone, name: c.name, city: c.city, visits: c.visits, last: c.last }; }),
    suppliers: supplierNames_(), dash: dashboard_(products), today: today_(), entryNames: entryNames_()
  };
}

function saveSettings_(d) {
  return withLock_(function () {
    EDITABLE_SETTINGS.forEach(function (k) { if (d[k] !== undefined) setSetting_(k, String(d[k]).trim()); });
    if (d.collections) {
      var names = [];
      d.collections.forEach(function (c) { c = String(c).trim(); if (c && names.indexOf(c) < 0) names.push(c); });
      if (!names.length) throw new Error('Keep at least one collection.');
      var used = {};
      table_('Products').forEach(function (p) { if (isActive_(p) && p.Collection) used[p.Collection] = true; });
      var missing = Object.keys(used).filter(function (c) { return names.indexOf(c) < 0; });
      if (missing.length) throw new Error('These collections still have items, so they can\'t be removed: ' + missing.join(', ') + '. Move the items first.');
      var sh = sheet_('Collections');
      if (sh.getLastRow() > 1) sh.getRange(2, 1, sh.getLastRow() - 1, 1).clearContent();
      sh.getRange(2, 1, names.length, 1).setValues(names.map(function (n) { return [n]; }));
      delete MEMO_['Collections'];
    }
    return getInit_();
  });
}

/* ------------------------------------------------------------------ */
/* Access: anyone with the link, protected by the shop PIN             */
/* ------------------------------------------------------------------ */
// The web app is deployed for "Anyone", so every request from the app comes through run(),
// which checks the device's PIN token first. All other app functions end in _ and so
// cannot be called from a browser directly.

var API_ = {
  getInit: getInit_, getDashboard: getDashboard_, saveProduct: saveProduct_, getProduct: getProduct_,
  getCustomers: getCustomers_, getCustomer: getCustomer_, saveCustomer: saveCustomer_,
  saveSale: saveSale_, getSales: getSales_, getSale: getSale_, cancelSale: cancelSale_, updateSale: updateSale_, deleteSale: deleteSale_,
  savePurchase: savePurchase_, getPurchases: getPurchases_, getPurchase: getPurchase_, cancelPurchase: cancelPurchase_,
  updatePurchase: updatePurchase_, updatePurchaseDetails: updatePurchaseDetails_, deletePurchase: deletePurchase_, deleteCustomer: deleteCustomer_,
  getPromoData: getPromoData_, createPromo: createPromo_, getPromo: getPromo_, markPromo: markPromo_, deletePromo: deletePromo_,
  saveEntry: saveEntry_, deleteEntry: deleteEntry_,
  saveAdjustment: saveAdjustment_, getReport: getReport_, saveSettings: saveSettings_, changePin: changePin_
};

function run(token, fn, args) {
  checkToken_(token);
  if (!Object.prototype.hasOwnProperty.call(API_, fn)) throw new Error('Unknown action.');
  return API_[fn].apply(null, args || []);
}

/**
 * Data link for the app when it is opened as a normal web page instead of inside Google's frame
 * (inside the frame, phones mis-place taps after the keyboard closes).
 * The page sends {fn, token, args} — or {fn:'unlock', pin} — as plain text, and gets back
 * {ok:true, result} or {ok:false, error}. The same PIN token check as run() applies to every action.
 */
function doPost(e) {
  var out;
  try {
    var req = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    // 'page' sends the app screen itself (the same page anyone with the /exec link already gets),
    // so the small opener page on the web host never needs updating.
    var result = req.fn === 'page' ? HtmlService.createHtmlOutputFromFile('Index').getContent()
      : req.fn === 'unlock' ? unlock(req.pin) : run(req.token, req.fn, req.args || []);
    out = { ok: true, result: result === undefined ? null : result };
  } catch (err) {
    out = { ok: false, error: String((err && err.message) || err) };
  }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

function pinProps_() { return PropertiesService.getScriptProperties(); }

function hashPin_(pin, salt) {
  var bytes = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, salt + ':' + pin, Utilities.Charset.UTF_8);
  return Utilities.base64Encode(bytes);
}

function checkToken_(token) {
  var real = pinProps_().getProperty('pinToken');
  if (!real) throw new Error('NO_PIN');
  if (!token || String(token) !== real) throw new Error('PIN_NEEDED');
}

function validPin_(pin) {
  pin = String(pin || '').trim();
  if (!/^\d{4,8}$/.test(pin)) throw new Error('The PIN must be 4 to 8 digits.');
  return pin;
}

/** Saves a new PIN. Every device that was unlocked with the old PIN has to enter the new one. */
function storePin_(pin) {
  var salt = Utilities.getUuid();
  var token = Utilities.getUuid() + Utilities.getUuid();
  pinProps_().setProperties({ pinSalt: salt, pinHash: hashPin_(pin, salt), pinToken: token });
  return token;
}

/** Called from the PIN screen. Too many wrong tries locks PIN entry for 15 minutes. */
function unlock(pin) {
  var pr = pinProps_(), hash = pr.getProperty('pinHash');
  if (!hash) throw new Error('NO_PIN');
  var cache = CacheService.getScriptCache(), fails = Number(cache.get('pinFails') || 0);
  if (fails >= 10) throw new Error('Too many wrong PINs. Try again in 15 minutes.');
  if (hashPin_(String(pin || '').trim(), pr.getProperty('pinSalt')) !== hash) {
    cache.put('pinFails', String(fails + 1), 900);
    throw new Error('Wrong PIN. Please try again.');
  }
  cache.remove('pinFails');
  return pr.getProperty('pinToken');
}

/** Change the PIN from the app's Settings (needs the current PIN). Returns this device's new token. */
function changePin_(oldPin, newPin) {
  var pr = pinProps_();
  if (hashPin_(String(oldPin || '').trim(), pr.getProperty('pinSalt')) !== pr.getProperty('pinHash')) throw new Error('The current PIN is wrong.');
  return storePin_(validPin_(newPin));
}

/** Giftora menu → Set app PIN. Only people who can edit the Google Sheet can do this. */
function setPinFromSheet() {
  var ui = SpreadsheetApp.getUi();
  var r = ui.prompt('Set app PIN', 'Enter a new PIN of 4 to 8 digits. Every phone and laptop will need to enter it once.', ui.ButtonSet.OK_CANCEL);
  if (r.getSelectedButton() !== ui.Button.OK) return;
  try { storePin_(validPin_(r.getResponseText())); ui.alert('PIN saved. Open the app link and enter it to unlock.'); }
  catch (e) { ui.alert(e.message); }
}

