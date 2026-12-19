/* Society Bill Generator - screens and user actions. Data is saved in this browser (localStorage). */
(function () {
  const SBG = window.SBG;
  const STORE = 'sbg_state_v1';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  /* ---------- State ---------- */
  function load() {
    try {
      const s = JSON.parse(localStorage.getItem(STORE));
      if (s && s.version) return mergeDefaults(s);
    } catch (e) { /* fall through to defaults */ }
    const s = SBG.defaultState();
    s.flats = SBG.sampleFlats();
    return s;
  }
  function mergeDefaults(s) {
    const d = SBG.defaultState();
    ['society', 'period', 'rates', 'ai'].forEach((k) => { d[k] = Object.assign(d[k], s[k] || {}); });
    d.receiptSeq = Object.assign({}, s.receiptSeq);
    d.flats = (s.flats || []).map(SBG.normalizeFlat);
    return d;
  }
  let state = load();
  const save = () => { SBG.syncReceiptSeq(state); localStorage.setItem(STORE, JSON.stringify(state)); };
  const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
  const allBills = () => state.flats.map((f, i) => SBG.computeBill(f, state, i));

  function toast(msg, isError) {
    const t = $('toast');
    t.textContent = msg;
    t.className = 'show' + (isError ? ' error' : '');
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { t.className = ''; }, 3500);
  }
  function download(name, content, type) {
    const blob = content instanceof Blob ? content : new Blob([content], { type });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }

  /* ---------- Tabs ---------- */
  document.querySelectorAll('#tabs button').forEach((btn) => btn.addEventListener('click', () => showTab(btn.dataset.tab)));
  function showTab(name) {
    document.querySelectorAll('#tabs button').forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
    document.querySelectorAll('.tab').forEach((s) => s.classList.toggle('active', s.id === 'tab-' + name));
    window.scrollTo(0, 0);
  }

  /* ---------- Settings ---------- */
  const getPath = (obj, path) => path.split('.').reduce((o, k) => (o ? o[k] : undefined), obj);
  const setPath = (obj, path, val) => {
    const keys = path.split('.');
    const last = keys.pop();
    keys.reduce((o, k) => o[k], obj)[last] = val;
  };
  function fillSettings() {
    document.querySelectorAll('[data-path]').forEach((el) => {
      const v = getPath(state, el.dataset.path);
      el.value = v == null ? '' : v;
    });
    $('apiKey').value = SBG.ai.getKey();
    keyStatus();
  }
  document.querySelectorAll('[data-path]').forEach((el) => {
    el.addEventListener('input', () => {
      const v = el.dataset.type === 'number' ? SBG.num(el.value) : el.value;
      setPath(state, el.dataset.path, v);
      save();
      renderData();
    });
  });
  function keyStatus() {
    $('keyStatus').innerHTML = SBG.ai.hasKey()
      ? '<span class="ok">&#10003; API key saved. AI features are on.</span>'
      : '<span class="warn">No API key yet. AI buttons will ask for one; the standard checks and templates still work.</span>';
  }
  $('apiKey').addEventListener('change', (e) => { SBG.ai.setKey(e.target.value); keyStatus(); toast('API key saved in this browser'); });

  $('btnExport').addEventListener('click', () => {
    download(`society-bill-backup-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(state, null, 2), 'application/json');
  });
  $('fileImport').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      if (!data.flats) throw new Error('This file is not a Society Bill Generator backup.');
      if (!confirm(`Replace the current data with this backup (${data.flats.length} flats)?`)) return;
      state = mergeDefaults(data);
      save();
      renderAll();
      toast('Backup restored');
    } catch (err) {
      toast(err.message, true);
    } finally {
      e.target.value = '';
    }
  });
  $('btnSample').addEventListener('click', () => {
    if (!confirm('Replace the current flats with 10 sample flats (dummy names) and set the bill dates back to 2025-26?')) return;
    state.flats = SBG.sampleFlats();
    state.receiptSeq = {};
    state.period = SBG.defaultState().period; // the sample payments only make sense with the sample dates
    save();
    renderAll();
    toast('Sample data loaded');
  });
  $('btnReset').addEventListener('click', () => {
    if (!confirm('Clear all flats and settings in this browser? Download a backup first if you need one.')) return;
    state = SBG.defaultState();
    save();
    renderAll();
    toast('All data cleared');
  });

  /* ---------- Flats ---------- */
  function renderFlats() {
    const q = $('flatSearch').value.trim().toLowerCase();
    const rows = state.flats
      .map((f, i) => ({ f, i }))
      .filter(({ f }) => !q || (f.unit + ' ' + f.member).toLowerCase().includes(q));
    $('flatTable').innerHTML = `
      <thead><tr><th>Flat</th><th>Member</th><th class="num">Area</th><th>Parking (G / O / 2W)</th><th>Sublet</th>
      <th class="num">Previous due</th><th class="num">Paid against it</th><th>Paid on</th><th></th></tr></thead>
      <tbody>${rows.map(({ f, i }) => {
        const pays = (f.prevPayments || []).filter((x) => SBG.num(x.amount));
        const paid = pays.reduce((s, x) => s + SBG.num(x.amount), 0);
        const dates = pays.map((x) => SBG.dmy(x.date) || 'no date').join(', ');
        return `
        <tr>
          <td><b>${esc(f.unit)}</b></td><td>${esc(f.member)}</td><td class="num">${SBG.num(f.area)}</td>
          <td>${SBG.num(f.garage)} / ${SBG.num(f.openCar)} / ${SBG.num(f.twoWheeler)}</td>
          <td>${f.sublet ? 'Yes' : '-'}</td>
          <td class="num">${SBG.rs(f.balanceBF)}</td><td class="num">${SBG.rs(paid)}</td>
          <td class="small">${dates || '-'}</td>
          <td class="actions"><button class="btn small secondary" data-edit="${i}">Edit</button>
            <button class="btn small danger-outline" data-del="${i}">Delete</button></td>
        </tr>`;
      }).join('') || '<tr><td colspan="9" class="empty">No flats yet. Click "+ Add flat", import a CSV, or load sample data.</td></tr>'}
      </tbody>`;
  }
  $('flatSearch').addEventListener('input', renderFlats);
  $('flatTable').addEventListener('click', (e) => {
    const edit = e.target.dataset.edit, del = e.target.dataset.del;
    if (edit !== undefined) openFlat(Number(edit));
    if (del !== undefined) {
      const f = state.flats[Number(del)];
      if ((f.receipts || []).length) {
        toast(`Flat ${f.unit} has receipts in the register, so it cannot be deleted this year. If the owner changed, use Edit.`, true);
        return;
      }
      if (confirm(`Delete flat ${f.unit} (${f.member})?`)) {
        state.flats.splice(Number(del), 1);
        save();
        renderData();
        toast(`Flat ${f.unit} deleted`);
      }
    }
  });

  let editingIndex = null;
  const FIELDS_TEXT = ['unit', 'member', 'email', 'mobile', 'otherCreditDesc', 'remarks'];
  const FIELDS_NUM = ['area', 'garage', 'openCar', 'twoWheeler', 'balanceBF', 'otherCredit'];

  // One instalment row: date + amount (receipt details, if any, are kept as they were)
  function payRow(p) {
    const div = document.createElement('div');
    div.className = 'pay-row';
    div.dataset.keep = JSON.stringify(p || {});
    const tag = p && p.no ? `${esc(p.no)}${p.mode ? ' · ' + esc(p.mode) : ''}${p.ref ? ' · ' + esc(p.ref) : ''}` : '';
    div.innerHTML = `<input class="p-date" type="date" value="${esc((p && p.date) || '')}">
      <input class="p-amt" type="number" placeholder="Amount" value="${(p && p.amount) || ''}">
      <span class="tag">${tag}</span>
      <button type="button" class="icon-btn" title="Remove">&times;</button>`;
    div.querySelector('button').addEventListener('click', () => div.remove());
    return div;
  }
  const DEP = ['overall', 'maint', 'parking', 'other'];

  function otherRow(item) {
    const div = document.createElement('div');
    div.className = 'other-row';
    div.innerHTML = `<input class="o-desc" placeholder="Description (shown in Remarks)" value="${esc(item.desc || '')}">
      <input class="o-amt" type="number" placeholder="Amount" value="${item.amount || ''}">
      <button type="button" class="icon-btn" title="Remove">&times;</button>`;
    div.querySelector('button').addEventListener('click', () => div.remove());
    return div;
  }
  function openFlat(index) {
    editingIndex = index;
    const f = index === null ? SBG.blankFlat() : state.flats[index];
    $('flatDialogTitle').textContent = index === null ? 'Add flat' : `Edit flat ${f.unit}`;
    FIELDS_TEXT.forEach((k) => { $('f_' + k).value = f[k] || ''; });
    FIELDS_NUM.forEach((k) => { $('f_' + k).value = SBG.num(f[k]) || ''; });
    $('f_sublet').checked = !!f.sublet;
    DEP.forEach((k) => {
      $('f_dep_' + k).value = SBG.num(f.deposits[k]) || '';
      $('f_use_' + k).checked = !!f.useDeposit[k];
    });
    const box = $('otherItems');
    box.innerHTML = '';
    (f.otherItems || []).forEach((it) => box.appendChild(otherRow(it)));
    const pbox = $('prevPayments');
    pbox.innerHTML = '';
    (f.prevPayments || []).forEach((p) => pbox.appendChild(payRow(p)));
    if (!pbox.children.length) pbox.appendChild(payRow(null));
    $('flatDialog').showModal();
  }
  $('btnAddFlat').addEventListener('click', () => openFlat(null));
  $('btnAddPrevPay').addEventListener('click', () => $('prevPayments').appendChild(payRow(null)));
  $('btnAddOther').addEventListener('click', () => $('otherItems').appendChild(otherRow({})));
  $('btnCloseFlat').addEventListener('click', () => $('flatDialog').close());
  $('btnCancelFlat').addEventListener('click', () => $('flatDialog').close());
  $('btnSaveFlat').addEventListener('click', () => {
    const base = editingIndex === null ? SBG.blankFlat() : state.flats[editingIndex];
    const f = Object.assign({}, base);
    FIELDS_TEXT.forEach((k) => { f[k] = $('f_' + k).value.trim(); });
    FIELDS_NUM.forEach((k) => { f[k] = SBG.num($('f_' + k).value); });
    f.sublet = $('f_sublet').checked;
    f.deposits = {};
    f.useDeposit = {};
    DEP.forEach((k) => { f.deposits[k] = SBG.num($('f_dep_' + k).value); f.useDeposit[k] = $('f_use_' + k).checked; });
    f.otherItems = [...$('otherItems').querySelectorAll('.other-row')]
      .map((r) => ({ desc: r.querySelector('.o-desc').value.trim(), amount: SBG.num(r.querySelector('.o-amt').value) }))
      .filter((it) => it.desc || it.amount);
    const badPay = [];
    f.prevPayments = [...$('prevPayments').querySelectorAll('.pay-row')].map((r) => {
      const keep = JSON.parse(r.dataset.keep || '{}');
      const amount = SBG.num(r.querySelector('.p-amt').value);
      const date = r.querySelector('.p-date').value;
      if (date && !amount) badPay.push(date);
      return Object.assign({ id: SBG.newId('p') }, keep, { date, amount });
    }).filter((p) => p.amount);
    if (!f.unit || !f.member) { toast('Flat number and member name are required', true); return; }
    if (badPay.length) { toast('An instalment has a date but no amount. Enter the amount or remove the row.', true); return; }
    const dup = state.flats.findIndex((x, i) => i !== editingIndex && x.unit.toLowerCase() === f.unit.toLowerCase());
    if (dup >= 0) { toast(`Flat ${f.unit} already exists`, true); return; }
    if (editingIndex === null) state.flats.push(f); else state.flats[editingIndex] = f;
    save();
    $('flatDialog').close();
    renderData();
    toast(`Flat ${f.unit} saved`);
  });

  /* ---------- CSV import / template ---------- */
  const CSV_COLS = ['unit', 'member', 'email', 'mobile', 'area', 'garage', 'openCar', 'twoWheeler', 'sublet',
    'balanceBF', 'paymentAmount', 'paymentDate', 'depOverall', 'depMaint', 'depParking', 'depOther'];
  function parseCsv(text) {
    const rows = [];
    let row = [], cell = '', q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c;
      } else if (c === '"') q = true;
      else if (c === ',') { row.push(cell); cell = ''; }
      else if (c === '\n' || c === '\r') {
        if (c === '\r' && text[i + 1] === '\n') i++;
        row.push(cell); rows.push(row); row = []; cell = '';
      } else cell += c;
    }
    if (cell || row.length) { row.push(cell); rows.push(row); }
    return rows.filter((r) => r.some((x) => x.trim() !== ''));
  }
  const csvCell = (v) => { const s = String(v == null ? '' : v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const toCsv = (rows) => '﻿' + rows.map((r) => r.map(csvCell).join(',')).join('\r\n');

  $('btnCsvTemplate').addEventListener('click', () => {
    download('flats-template.csv', toCsv([CSV_COLS,
      ['A/101', 'Mr Sample Member', 'member@example.com', '90000 00000', 950, 1, 0, 1, 'No', 12000, 12000, '2025-07-05', 0, 0, 0, 0]]), 'text/csv');
  });
  $('fileCsv').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const rows = parseCsv((await file.text()).replace(/^﻿/, ''));
      const head = rows.shift().map((h) => h.trim().toLowerCase());
      const col = (name) => head.indexOf(name.toLowerCase());
      if (col('unit') < 0) throw new Error('The CSV needs a "unit" column. Use the CSV template.');
      // Check every row first, so a file with a mistake changes nothing
      const NUMS = ['area', 'garage', 'openCar', 'twoWheeler', 'balanceBF', 'paymentAmount', 'depOverall', 'depMaint', 'depParking', 'depOther'];
      rows.forEach((r) => {
        const cell = (name) => (col(name) >= 0 ? (r[col(name)] || '').trim() : '');
        if (!cell('unit')) return;
        NUMS.forEach((k) => { if (SBG.csvNum(cell(k)) === null) throw new Error(`Nothing imported. Flat ${cell('unit')}: "${cell(k)}" in ${k} is not a number.`); });
        if (SBG.csvDate(cell('paymentDate')) === null) throw new Error(`Nothing imported. Flat ${cell('unit')}: "${cell('paymentDate')}" is not a valid date. Use day-month-year, e.g. 15-09-2025.`);
      });
      let added = 0, updated = 0;
      rows.forEach((r) => {
        const get = (name) => (col(name) >= 0 ? (r[col(name)] || '').trim() : '');
        const unit = get('unit');
        if (!unit) return;
        let idx = state.flats.findIndex((x) => x.unit.toLowerCase() === unit.toLowerCase());
        const f = idx >= 0 ? state.flats[idx] : SBG.blankFlat();
        f.unit = unit;
        ['member', 'email', 'mobile'].forEach((k) => { if (col(k) >= 0) f[k] = get(k); });
        ['area', 'garage', 'openCar', 'twoWheeler', 'balanceBF'].forEach((k) => { if (col(k) >= 0) f[k] = SBG.csvNum(get(k)); });
        // A CSV row holds one payment against the previous bill; more instalments can be added in the flat form
        if (col('paymentAmount') >= 0) {
          const amt = SBG.csvNum(get('paymentAmount'));
          f.prevPayments = amt ? [{ id: SBG.newId('p'), date: SBG.csvDate(get('paymentDate')), amount: amt }] : [];
        }
        if (col('sublet') >= 0) f.sublet = /^(y|yes|true|1)$/i.test(get('sublet'));
        [['depOverall', 'overall'], ['depMaint', 'maint'], ['depParking', 'parking'], ['depOther', 'other']].forEach(([c, k]) => {
          if (col(c) >= 0) f.deposits[k] = SBG.csvNum(get(c));
        });
        if (idx >= 0) updated++; else { state.flats.push(f); added++; }
      });
      save();
      renderData();
      toast(`CSV imported: ${added} added, ${updated} updated`);
    } catch (err) {
      toast(err.message, true);
    } finally {
      e.target.value = '';
    }
  });

  /* ---------- Bills ---------- */
  function renderBills() {
    const bills = allBills();
    const P = state.period;
    $('billsPeriod').textContent = `Bill period ${SBG.dmy(P.start)} to ${SBG.dmy(P.end)} · Bill date ${SBG.dmy(P.billDate)} · Due ${SBG.dmy(P.dueDate)}`;
    const t = bills.reduce((s, b) => {
      ['currentTotal', 'interest', 'arrears', 'totalAdj', 'netDue'].forEach((k) => { s[k] = (s[k] || 0) + b[k]; });
      return s;
    }, {});
    $('billTable').innerHTML = `
      <thead><tr><th>Bill #</th><th>Flat</th><th>Member</th><th class="num">Current charges</th><th class="num">of which interest</th>
      <th class="num">Arrears</th><th class="num">Adjusted</th><th class="num">Net due</th><th>Previous bill</th><th></th></tr></thead>
      <tbody>${bills.map((b) => `
        <tr>
          <td>${b.billNo}</td><td><b>${esc(b.unit)}</b></td><td>${esc(b.member)}</td>
          <td class="num">${SBG.rs(b.currentTotal)}</td><td class="num">${SBG.rs(b.interest)}</td>
          <td class="num">${SBG.rs(b.arrears)}</td><td class="num">${SBG.rs(b.totalAdj)}</td>
          <td class="num"><b>${SBG.rs(b.netDue)}</b></td>
          <td><span class="pill ${b.paymentState === 'Paid on time' ? 'green' : b.paymentState === 'Paid late' ? 'amber' : 'red'}">${b.paymentState}</span></td>
          <td class="actions"><button class="btn small secondary" data-view="${b.index}">View</button>
            <button class="btn small" data-pdf="${b.index}">PDF</button></td>
        </tr>`).join('') || '<tr><td colspan="10" class="empty">Add flats first.</td></tr>'}
      </tbody>
      ${bills.length ? `<tfoot><tr><td colspan="3">Total (${bills.length} flats)</td><td class="num">${SBG.rs(t.currentTotal)}</td>
        <td class="num">${SBG.rs(t.interest)}</td><td class="num">${SBG.rs(t.arrears)}</td><td class="num">${SBG.rs(t.totalAdj)}</td>
        <td class="num">${SBG.rs(t.netDue)}</td><td colspan="2"></td></tr></tfoot>` : ''}`;
  }
  $('billTable').addEventListener('click', (e) => {
    const v = e.target.dataset.view, p = e.target.dataset.pdf;
    if (v === undefined && p === undefined) return;
    try {
      const b = allBills()[Number(v !== undefined ? v : p)];
      const doc = SBG.pdf.single(b, state);
      if (v !== undefined) window.open(doc.output('bloburl'), '_blank');
      else doc.save(SBG.pdf.fileName(b, state));
    } catch (err) { toast(err.message, true); }
  });
  $('btnAllPdf').addEventListener('click', () => {
    const bills = allBills();
    if (!bills.length) { toast('Add flats first', true); return; }
    try {
      SBG.pdf.all(bills, state).save(SBG.pdf.allFileName(state));
      toast(`${bills.length} bills downloaded as one PDF`);
    } catch (err) { toast(err.message, true); }
  });
  $('btnSummaryCsv').addEventListener('click', () => {
    const rows = [['Bill No', 'Flat', 'Member', 'Service', 'Maint & Sinking', 'Parking', 'Sublet', 'Interest', 'Others',
      'Current Total', 'Arrears', 'Adjusted', 'Net Due', 'Previous bill']];
    allBills().forEach((b) => rows.push([b.billNo, b.unit, b.member, b.service, b.bldg, b.parking, b.sublet, b.interest,
      b.others, b.currentTotal, b.arrears, b.totalAdj, b.netDue, b.paymentState]));
    download(`bill-summary-${SBG.fyLabel(state.period.start)}.csv`, toCsv(rows), 'text/csv');
  });
  $('btnCarry').addEventListener('click', () => {
    const P = state.period;
    const msg = `Carry forward to ${SBG.fyLabel(SBG.addYears(P.start, 1))}?\n\n` +
      '- Each flat\'s net due becomes its "amount due from previous bill"\n' +
      '- Deposit balances are carried forward\n' +
      '- Payments recorded on the Payments tab become each flat\'s "payments against previous bill"\n' +
      '- Other charges and credits are cleared\n' +
      '- All dates move forward by one year\n\nDownload a backup and the receipt register (CSV) first: the register starts empty for the new year.';
    if (!confirm(msg)) return;
    const bills = allBills();
    state.flats.forEach((f, i) => {
      const b = bills[i];
      f.balanceBF = b.netDue;
      f.prevPayments = (f.receipts || []).filter((r) => !r.cancelled);
      f.receipts = [];
      f.otherItems = [];
      f.otherCredit = b.excessCredit;
      f.otherCreditDesc = b.excessCredit ? 'Credit brought forward from previous year' : '';
      f.remarks = '';
      b.deposits.forEach((d) => { f.deposits[d.key] = d.balance; });
    });
    P.prevDueDate = P.dueDate;
    ['start', 'end', 'billDate', 'dueDate'].forEach((k) => { P[k] = SBG.addYears(P[k], 1); });
    save();
    renderAll();
    const moved = state.flats.reduce((s, f) => s + f.prevPayments.length, 0);
    toast(`Carried forward. ${moved} recorded payment${moved === 1 ? '' : 's'} moved into the new bills.`);
  });

  /* ---------- Payments (receipt register for the current bills) ---------- */
  const pillFor = (s) => ({ 'Fully paid': 'green', 'Part paid': 'amber', 'Not paid': 'red', 'Nothing due': 'blue' }[s] || 'blue');
  $('p_mode').innerHTML = SBG.paymentModes.map((m) => `<option>${m}</option>`).join('');

  function renderPayments() {
    const bills = allBills();
    const P = state.period;
    $('payPeriod').textContent = `Payments against bills dated ${SBG.dmy(P.billDate)} (period ${SBG.dmy(P.start)} to ${SBG.dmy(P.end)}) · Due date ${SBG.dmy(P.dueDate)}`;

    const sel = $('p_flat');
    const keep = sel.value;
    sel.innerHTML = bills.map((b) => `<option value="${b.index}">${esc(b.unit)} - ${esc(b.member)} - balance ${SBG.rs(b.outstanding)}</option>`).join('')
      || '<option value="">Add flats first</option>';
    if ([...sel.options].some((o) => o.value === keep)) sel.value = keep;
    if (!$('p_date').value) $('p_date').value = today();
    payHint();

    const t = bills.reduce((s, b) => { s.net += b.netDue; s.recv += b.received; s.out += b.outstanding; return s; }, { net: 0, recv: 0, out: 0 });
    $('collectTable').innerHTML = `
      <thead><tr><th>Flat</th><th>Member</th><th class="num">Bill amount</th><th class="num">Received</th><th class="num">Instalments</th>
      <th class="num">Balance</th><th>Status</th></tr></thead>
      <tbody>${bills.map((b) => `<tr><td><b>${esc(b.unit)}</b></td><td>${esc(b.member)}</td><td class="num">${SBG.rs(b.netDue)}</td>
        <td class="num">${SBG.rs(b.received)}</td><td class="num">${b.receipts.length || '-'}</td>
        <td class="num"><b>${SBG.rs(b.outstanding)}</b></td>
        <td><span class="pill ${pillFor(b.collectionState)}">${b.collectionState}</span>${b.lateReceipts ? ' <span class="pill amber">late</span>' : ''}</td></tr>`).join('')
        || '<tr><td colspan="7" class="empty">Add flats first.</td></tr>'}</tbody>
      ${bills.length ? `<tfoot><tr><td colspan="2">Total</td><td class="num">${SBG.rs(t.net)}</td><td class="num">${SBG.rs(t.recv)}</td><td></td>
        <td class="num">${SBG.rs(t.out)}</td><td>${t.net > 0 ? Math.round((t.recv / t.net) * 100) + '% collected' : ''}</td></tr></tfoot>` : ''}`;

    const q = $('receiptSearch').value.trim().toLowerCase();
    const list = [];
    bills.forEach((b) => b.allReceipts.forEach((r) => list.push({ r, b })));
    list.sort((x, y) => String(y.r.date).localeCompare(String(x.r.date)) || String(y.r.no).localeCompare(String(x.r.no)));
    const rows = list.filter(({ r, b }) => !q || [b.unit, b.member, r.no, r.ref, r.mode, r.cancelled ? 'cancelled ' + r.cancelReason : ''].join(' ').toLowerCase().includes(q));
    $('receiptTable').innerHTML = `
      <thead><tr><th>Receipt no.</th><th>Date</th><th>Flat</th><th>Member</th><th class="num">Amount</th><th>Mode</th><th>Reference</th><th></th></tr></thead>
      <tbody>${rows.map(({ r, b }) => {
        const late = !r.cancelled && r.date && P.dueDate && SBG.daysBetween(P.dueDate, r.date) > 0;
        return `<tr class="${r.cancelled ? 'cancelled' : ''}"><td class="nowrap">${esc(r.no)}</td><td class="nowrap">${SBG.dmy(r.date)}${late ? ' <span class="pill amber">late</span>' : ''}</td>
          <td><b>${esc(b.unit)}</b></td><td>${esc(b.member)}</td><td class="num amt">${SBG.rs(r.amount)}</td><td>${esc(r.mode)}</td>
          <td>${esc(r.ref)}${r.cancelled ? `<div class="small"><span class="pill red">CANCELLED</span> ${SBG.dmy(r.cancelDate)}: ${esc(r.cancelReason)}</div>` : ''}</td>
          <td class="actions"><button class="btn small secondary" data-rcpt="${b.index}|${r.id}">View</button>
            <button class="btn small" data-rpdf="${b.index}|${r.id}">PDF</button>
            ${r.cancelled ? '' : `<button class="btn small danger-outline" data-rcancel="${b.index}|${r.id}">Cancel receipt</button>`}</td></tr>`;
      }).join('') || `<tr><td colspan="8" class="empty">${list.length ? 'No receipts match your search.' : 'No payments recorded yet. Use the form above when a member pays.'}</td></tr>`}</tbody>`;
  }

  function payHint() {
    const v = $('p_flat').value;
    if (v === '') { $('p_hint').textContent = ''; return; }
    const b = allBills()[Number(v)];
    if (!b) return;
    const d = $('p_date').value;
    const late = d && state.period.dueDate && SBG.daysBetween(state.period.dueDate, d) > 0;
    $('p_hint').innerHTML = `Bill ${esc(b.billNo)}: amount ${SBG.rs(b.netDue)}, received so far ${SBG.rs(b.received)}, balance <b>${SBG.rs(b.outstanding)}</b>.` +
      (late ? ` <span class="warn">This date is after the due date (${SBG.dmy(state.period.dueDate)}), so interest will be charged on this instalment in next year's bill.</span>` : '');
  }
  $('p_flat').addEventListener('change', () => { $('p_amount').value = ''; payHint(); });
  $('p_date').addEventListener('change', payHint);
  $('receiptSearch').addEventListener('input', renderPayments);

  function openReceipt(bIndex, id, save) {
    const b = allBills()[bIndex];
    const r = b && b.allReceipts.find((x) => x.id === id);
    if (!r) return;
    try {
      const doc = SBG.pdf.receipt(r, b, state);
      if (save) doc.save(SBG.pdf.receiptFileName(r, b));
      else window.open(doc.output('bloburl'), '_blank');
    } catch (err) { toast(err.message, true); }
  }

  $('btnSavePayment').addEventListener('click', () => {
    const v = $('p_flat').value;
    if (v === '') { toast('Add flats first', true); return; }
    const amount = SBG.num($('p_amount').value);
    const date = $('p_date').value;
    if (amount <= 0) { toast('Enter the amount received', true); return; }
    if (!date) { toast('Enter the date the payment was received', true); return; }
    if (date < state.period.billDate && !confirm(`This date is before the bill date (${SBG.dmy(state.period.billDate)}).\n\n` +
      'Payments against the PREVIOUS bill should be entered in the flat\'s form (Flats > Edit) instead.\n\nSave it against the current bill anyway?')) return;
    const idx = Number(v);
    const f = state.flats[idx];
    const before = SBG.computeBill(f, state, idx);
    if (before.outstanding > 0 && amount > before.outstanding &&
      !confirm(`Rs ${SBG.fmt(amount)} is more than the balance of Rs ${SBG.fmt(before.outstanding)}.\nThe extra will be treated as an advance next year. Save?`)) return;
    const r = { id: SBG.newId('p'), no: SBG.nextReceiptNo(state, date), date, amount, mode: $('p_mode').value, ref: $('p_ref').value.trim() };
    f.receipts = f.receipts || [];
    f.receipts.push(r);
    save();
    renderData();
    $('p_amount').value = '';
    $('p_ref').value = '';
    toast(`Receipt ${r.no} saved: ${SBG.rs(amount)} from flat ${f.unit}`);
    if ($('p_receipt').checked) openReceipt(idx, r.id, true);
  });

  $('receiptTable').addEventListener('click', (e) => {
    const view = e.target.dataset.rcpt, pdf = e.target.dataset.rpdf, cancel = e.target.dataset.rcancel;
    if (view) { const [i, id] = view.split('|'); openReceipt(Number(i), id, false); }
    if (pdf) { const [i, id] = pdf.split('|'); openReceipt(Number(i), id, true); }
    if (cancel) {
      const [i, id] = cancel.split('|');
      const f = state.flats[Number(i)];
      const r = f.receipts.find((x) => x.id === id);
      if (!r || r.cancelled) return;
      const reason = prompt(`Cancel receipt ${r.no} (${SBG.rs(r.amount)}, flat ${f.unit})?\n\n` +
        'It stays in the register marked CANCELLED, and its number is not used again. This cannot be undone.\n\nReason for cancelling:');
      if (reason === null) return;
      if (!reason.trim()) { toast('Not cancelled: please give a reason', true); return; }
      Object.assign(r, { cancelled: true, cancelDate: today(), cancelReason: reason.trim() });
      save();
      renderData();
      toast(`Receipt ${r.no} cancelled`);
    }
  });

  $('btnReceiptsCsv').addEventListener('click', () => {
    const rows = [['Receipt No', 'Date', 'Flat', 'Member', 'Amount', 'Mode', 'Reference', 'Bill No', 'After due date',
      'Status', 'Cancelled amount', 'Cancelled on', 'Reason']];
    const list = [];
    allBills().forEach((b) => b.allReceipts.forEach((r) => list.push({ r, b })));
    list.sort((x, y) => String(x.r.no).localeCompare(String(y.r.no), undefined, { numeric: true }));
    list.forEach(({ r, b }) => rows.push([r.no, SBG.dmy(r.date), b.unit, b.member, r.cancelled ? 0 : r.amount, r.mode, r.ref, b.billNo,
      r.date && SBG.daysBetween(state.period.dueDate, r.date) > 0 ? 'Yes' : 'No',
      r.cancelled ? 'Cancelled' : 'Valid', r.cancelled ? r.amount : '', r.cancelled ? SBG.dmy(r.cancelDate) : '', r.cancelReason || '']));
    if (rows.length === 1) { toast('No payments recorded yet', true); return; }
    download(`receipt-register-${SBG.fyLabel(state.period.start)}.csv`, toCsv(rows), 'text/csv');
  });

  /* ---------- Dashboard ---------- */
  function bars(el, items, fmt) {
    const max = Math.max(1, ...items.map((i) => i.value));
    el.innerHTML = items.map((i) => `
      <div class="bar-row"><span class="bar-label">${esc(i.label)}</span>
        <span class="bar-track"><span class="bar-fill ${i.cls || ''}" style="width:${(i.value / max) * 100}%"></span></span>
        <span class="bar-val">${fmt(i.value)}</span></div>`).join('') || '<p class="muted">No data yet.</p>';
  }
  function renderDashboard() {
    const bills = allBills();
    const P = state.period;
    $('periodLine').textContent = `Bill period ${SBG.dmy(P.start)} to ${SBG.dmy(P.end)} (${SBG.periodLabel(SBG.monthsInPeriod(P.start, P.end))})`;
    const sum = (k) => bills.reduce((s, b) => s + b[k], 0);
    const depositsHeld = bills.reduce((s, b) => s + b.deposits.reduce((x, d) => x + d.balance, 0), 0);
    const kpis = [
      ['Flats', bills.length, ''],
      ['Billed this period', SBG.rs(sum('currentTotal')), ''],
      ['Arrears brought forward', SBG.rs(sum('arrears')), 'amber'],
      ['Net amount due', SBG.rs(sum('netDue')), 'blue'],
      ['Collected so far', SBG.rs(sum('received')), 'green'],
      ['Still outstanding', SBG.rs(sum('outstanding')), 'red'],
      ['Members with arrears', bills.filter((b) => b.arrears > 0).length, 'red'],
      ['Deposits held', SBG.rs(depositsHeld), ''],
    ];
    $('kpis').innerHTML = kpis.map(([l, v, c]) => `<div class="kpi ${c}"><span>${l}</span><b>${v}</b></div>`).join('');

    const wings = {};
    bills.forEach((b) => { wings[b.wing] = (wings[b.wing] || 0) + b.netDue; });
    bars($('wingChart'), Object.keys(wings).sort().map((w) => ({ label: 'Wing ' + w, value: wings[w] })), SBG.rs);

    const states = ['Paid on time', 'Paid late', 'Not paid'];
    bars($('payChart'), states.map((s, i) => ({
      label: s, value: bills.filter((b) => b.paymentState === s).length, cls: ['green', 'amber', 'red'][i],
    })), (v) => `${v} flat${v === 1 ? '' : 's'}`);

    const top = bills.slice().sort((a, b) => b.netDue - a.netDue).slice(0, 5);
    $('topDues').innerHTML = `<thead><tr><th>Flat</th><th>Member</th><th class="num">Arrears</th><th class="num">Net due</th></tr></thead>
      <tbody>${top.map((b) => `<tr><td><b>${esc(b.unit)}</b></td><td>${esc(b.member)}</td><td class="num">${SBG.rs(b.arrears)}</td>
        <td class="num"><b>${SBG.rs(b.netDue)}</b></td></tr>`).join('') || '<tr><td colspan="4" class="empty">No bills yet.</td></tr>'}</tbody>`;
  }

  /* ---------- AI features ---------- */
  // Show Gemini's simple formatting (**bold**, "* " bullets, "# " headings) as readable text
  function mdLite(text) {
    return esc(text)
      .split('\n')
      .map((line) => line
        .replace(/^\s*#{1,6}\s+(.*)$/, '<b>$1</b>')
        .replace(/^(\s*)[*-]\s+/, (m, sp) => sp.replace(/ /g, '&nbsp;') + '&bull; ')
        .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'))
      .join('\n');
  }

  async function runAi(btn, outEl, promptFn, system) {
    const bills = allBills();
    if (!bills.length) { toast('Add flats first', true); return null; }
    const label = btn.textContent;
    btn.disabled = true;
    btn.textContent = 'Thinking...';
    outEl.classList.add('show');
    outEl.textContent = 'Asking Gemini...';
    try {
      const text = await SBG.ai.ask(promptFn(bills), system, state.ai.model);
      outEl.innerHTML = mdLite(text);
      return text;
    } catch (err) {
      outEl.innerHTML = `<span class="warn">${esc(err.message)}</span>`;
      return null;
    } finally {
      btn.disabled = false;
      btn.textContent = label;
    }
  }

  $('btnAiSummary').addEventListener('click', (e) =>
    runAi(e.target, $('aiSummaryOut'), (bills) => SBG.ai.summaryPrompt(bills, state), SBG.ai.SYSTEM_ANALYST));

  let lastFindings = [];
  $('btnChecks').addEventListener('click', () => {
    lastFindings = SBG.localChecks(allBills(), state);
    const counts = { High: 0, Medium: 0, Info: 0 };
    lastFindings.forEach((f) => counts[f.severity]++);
    $('checkResults').innerHTML = lastFindings.length ? `
      <p class="small"><span class="pill red">${counts.High} high</span> <span class="pill amber">${counts.Medium} medium</span>
        <span class="pill blue">${counts.Info} info</span></p>
      <div class="table-wrap"><table class="table compact"><thead><tr><th>Severity</th><th>Flat</th><th>Finding</th></tr></thead>
      <tbody>${lastFindings.map((f) => `<tr><td><span class="pill ${f.severity === 'High' ? 'red' : f.severity === 'Medium' ? 'amber' : 'blue'}">${f.severity}</span></td>
        <td><b>${esc(f.unit)}</b></td><td>${esc(f.issue)}</td></tr>`).join('')}</tbody></table></div>`
      : '<p class="ok">&#10003; No problems found.</p>';
  });
  $('btnAiReview').addEventListener('click', (e) => {
    if (!lastFindings.length) lastFindings = SBG.localChecks(allBills(), state);
    runAi(e.target, $('aiReviewOut'), (bills) => SBG.ai.reviewPrompt(bills, state, lastFindings), SBG.ai.SYSTEM_ANALYST);
  });

  $('chips').addEventListener('click', (e) => {
    if (!e.target.classList.contains('chip')) return;
    $('askInput').value = e.target.textContent;
    $('btnAsk').click();
  });
  $('askInput').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('btnAsk').click(); });
  $('btnAsk').addEventListener('click', (e) => {
    const q = $('askInput').value.trim();
    if (!q) { toast('Type a question first', true); return; }
    runAi(e.target, $('askOut'), (bills) => SBG.ai.askPrompt(bills, state, q), SBG.ai.SYSTEM_ANALYST);
  });

  function renderReminderFlats() {
    const sel = $('remFlat');
    const keep = sel.value;
    const due = allBills().filter((b) => b.outstanding > 0).sort((a, b) => b.outstanding - a.outstanding);
    sel.innerHTML = due.map((b) => `<option value="${b.index}">${esc(b.unit)} - ${esc(b.member)} - ${SBG.rs(b.outstanding)}${b.received ? ' balance' : ''}</option>`).join('')
      || '<option value="">No flats with dues</option>';
    if ([...sel.options].some((o) => o.value === keep)) sel.value = keep;
  }
  const selectedBill = () => {
    const v = $('remFlat').value;
    return v === '' ? null : allBills()[Number(v)];
  };
  const fillName = (text, b) => text.replace(/\[MEMBER NAME\]/gi, b.member || 'Member');
  $('btnTemplate').addEventListener('click', () => {
    const b = selectedBill();
    if (!b) { toast('No flat selected', true); return; }
    $('remText').value = fillName(SBG.ai.templateReminder(b, state), b);
  });
  $('btnDraft').addEventListener('click', async (e) => {
    const b = selectedBill();
    if (!b) { toast('No flat selected', true); return; }
    const btn = e.target, label = btn.textContent;
    btn.disabled = true;
    btn.textContent = 'Drafting...';
    try {
      const text = await SBG.ai.ask(SBG.ai.reminderPrompt(b, state, $('remTone').value, $('remLang').value), SBG.ai.SYSTEM_WRITER, state.ai.model);
      $('remText').value = fillName(text, b); // the name is added here, on this computer
    } catch (err) {
      toast(err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = label;
    }
  });
  $('btnCopy').addEventListener('click', async () => {
    const t = $('remText').value;
    if (!t) { toast('Nothing to copy yet', true); return; }
    try { await navigator.clipboard.writeText(t); toast('Copied. Paste it into WhatsApp or email.'); }
    catch (e) { $('remText').select(); document.execCommand('copy'); toast('Copied'); }
  });
  $('btnMail').addEventListener('click', () => {
    const b = selectedBill();
    const t = $('remText').value;
    if (!b || !t) { toast('Draft a reminder first', true); return; }
    const subject = `Payment reminder - Flat ${b.unit} - ${state.society.name}`;
    window.location.href = `mailto:${encodeURIComponent(b.email || '')}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(t)}`;
  });

  /* ---------- Render ---------- */
  function renderData() {
    $('societyNameTop').textContent = state.society.name;
    renderDashboard();
    renderFlats();
    renderBills();
    renderPayments();
    renderReminderFlats();
  }
  function renderAll() {
    fillSettings();
    renderData();
  }
  save();
  renderAll();
})();
