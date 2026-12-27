import { api, query } from '../api.js';
import { h, header, card, table, badge, select, stat, field, dialog, toast, empty, fmtDate } from '../ui.js';
import { session, render } from '../app.js';
import { refOptions } from './forms.js';

const TABS = { work: 'Pending to bill', quotes: 'Quotations', invoices: 'Invoices', receipts: 'Receipts and advances', credits: 'Credit notes', retainers: 'Monthly retainers', expenses: 'Expenses', salaries: 'Salaries', tally: 'Tally export', setup: 'Numbering, logo, Tally names' };
const money = (paise) => '₹' + (paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const plain = (paise) => (paise ? String(paise / 100) : '');
const whole = (paise) => '₹' + Math.round(paise / 100).toLocaleString('en-IN');
const small = (...text) => h('div', { class: 'muted small' }, text);
const pdf = (kind, id, label = 'PDF') => h('a', { class: 'button', href: `/api/billing/pdf/${kind}/${id}`, target: '_blank', rel: 'noopener' }, label);
const mailNote = (r) => r.mail && small(`Email: ${r.mail.toLowerCase()}`);
const say = (...parts) => toast(parts.filter(Boolean).join(' '));

const activeOnly = (rows) => rows.filter((r) => r.active);
/** Opens WhatsApp with the message typed in. The person attaches the PDF and presses Send there. */
const whatsapp = (kind, id, label = 'WhatsApp') => h('button', { onclick: async (e) => {
  const button = e.currentTarget;
  button.disabled = true;
  try {
    const { url } = await api.post(`billing/whatsapp/${kind}/${id}`);
    const link = h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' });
    link.click();
    toast('WhatsApp opened. Attach the PDF there if needed, then press Send.');
  } catch (err) { toast(err.message, true); }
  button.disabled = false;
} }, label);

/** Button that calls the server, reports the result and refreshes. */
const act = (label, call, done, cls) => h('button', { class: cls, onclick: async (e) => {
  const button = e.currentTarget;
  button.disabled = true;
  try { const r = await call(); say(typeof done === 'function' ? done(r) : done, r.mail); render(); } catch (err) { toast(err.message, true); button.disabled = false; }
} }, label);
const ask = (title, intro, body, call, action, done) => dialog(title, body, async (data) => { const r = await call(data); say(typeof done === 'function' ? done(r) : done, r.mail); render(); }, { action, intro });

// ------------------------------------------------ Line editor shared by quotations and invoices
function lineEditor(info, lines, allowReimbursement) {
  const groups = refOptions('groups').filter((g) => g.active || lines.some((l) => l.group_id === g.id));
  const holder = h('div', { class: 'line-list' }), total = h('p', { class: 'line-total' });
  const read = () => [...holder.children].map((el) => el.read());
  const sum = () => {
    const rows = read(), base = rows.reduce((n, l) => n + (Number(l.amount) || 0), 0), tax = rows.reduce((n, l) => n + ((Number(l.amount) || 0) * l.rate) / 100, 0);
    total.textContent = `Fees and expenses ${money(base * 100)}  +  GST ${money(tax * 100)}  =  about ${money(Math.round(base + tax) * 100)}`;
  };
  const add = (l) => {
    const extra = l.kind === 'reimbursement';
    const description = h('textarea', { 'aria-label': 'Description', rows: 2 }, l.description ?? '');
    const group = select('', groups, l.group_id, null), sac = h('input', { value: l.sac ?? '', 'aria-label': 'SAC', inputmode: 'numeric' });
    const rate = select('', info.rates.map((r) => ({ v: r, l: r + '%' })), l.rate ?? 18, null), amount = h('input', { type: 'number', step: '0.01', min: '0', value: plain(l.amount), 'aria-label': 'Amount before GST' });
    group.addEventListener('change', () => { sac.value = info.sac[group.value] ?? sac.value; });
    const cell = (label, el) => h('label', null, label, el);
    const box = h('div', { class: 'line' }, h('div', { class: 'line-wide' }, cell(extra ? 'Expense paid for the client (no GST)' : 'Description', description)),
      !extra && [cell('Service category', group), cell('SAC', sac), cell('GST', rate)], cell('Amount before GST (₹)', amount),
      h('button', { type: 'button', class: 'danger', onclick: () => { box.remove(); sum(); } }, 'Remove'));
    box.read = () => ({ kind: extra ? 'reimbursement' : 'fee', task_id: l.task_id, description: description.value, group_id: extra ? null : group.value, sac: sac.value, rate: extra ? 0 : Number(rate.value), amount: amount.value });
    box.addEventListener('input', sum);
    holder.append(box); sum();
  };
  lines.forEach(add);
  return { read, el: h('div', { class: 'wide' }, h('h3', null, 'Lines'), holder,
    h('div', { class: 'actions' }, h('button', { type: 'button', onclick: () => add({ kind: 'fee', group_id: groups[0]?.id, sac: info.sac[groups[0]?.id] }) }, 'Add fee line'),
      allowReimbursement && h('button', { type: 'button', onclick: () => add({ kind: 'reimbursement' }) }, 'Add reimbursement')), total) };
}

// ------------------------------------------------ Pending to bill
async function workTab(params) {
  const rows = await api.get('billing/work'), state = params.bill ?? 'Pending', chosen = new Map();
  const filter = select('bill', ['Pending', 'Draft bill', 'Bill made', 'Completed', 'Not billable'], state, 'All');
  filter.addEventListener('change', () => { location.hash = '#/billing' + query({ tab: 'work', bill: filter.value || 'All' }); });
  const make = h('button', { class: 'primary', disabled: true, onclick: async () => {
    try { await api.post('billing/invoices', { task_ids: [...chosen.keys()] }); toast('Draft invoice prepared. Check the fees, then finalise it.'); location.hash = '#/billing?tab=invoices'; } catch (err) { toast(err.message, true); }
  } }, 'Prepare invoice');
  const tick = (t) => h('input', { type: 'checkbox', 'aria-label': `Bill ${t.title}`, onchange: (e) => {
    e.target.checked ? chosen.set(t.id, t.client_id) : chosen.delete(t.id);
    const one = new Set(chosen.values()).size === 1;
    make.disabled = !one; make.textContent = chosen.size && !one ? 'Choose one client at a time' : 'Prepare invoice';
  } });
  const shown = rows.filter((t) => state === 'All' || t.bill === state);
  return card('Completed work and its bill status', h('div', { class: 'filters' }, h('label', null, 'Bill status', filter), make),
    table([
      { label: 'Select', cell: (t) => t.bill === 'Pending' && tick(t) }, { label: 'Client', cell: (t) => t.client },
      { label: 'Work', cell: (t) => h('div', null, t.title, small(`${t.service} · ${t.period}`)) }, { label: 'Category', cell: (t) => t.category },
      { label: 'Completed on', class: 'nowrap', cell: (t) => fmtDate(t.completed_on) }, { label: 'Bill', cell: (t) => h('div', null, badge(t.bill), t.invoice_no && small(t.invoice_no)) },
      { label: 'Action', cell: (t) => (t.bill === 'Pending' ? act('Not billable', () => api.put('billing/work/' + t.id, { billable: false }), 'Marked not billable.') : t.bill === 'Not billable' && act('Make billable', () => api.put('billing/work/' + t.id, { billable: true }), 'Moved to pending.')) },
    ], shown, { emptyTitle: state === 'Pending' ? 'Nothing is waiting to be billed' : 'Nothing with this status', emptyHint: 'Work appears here when an assignment is marked Completed.' }));
}

// ------------------------------------------------ Quotations
async function quotesTab(info) {
  const [rows, defs] = await Promise.all([api.get('billing/quotes'), api.get('masters')]);
  const edit = (q) => {
    const lines = lineEditor(info, q.lines, false);
    ask(`Edit quotation ${q.quote_no}`, null, h('div', { class: 'fields' }, field({ n: 'name', l: 'To', req: true }, q.name), field({ n: 'contact_name', l: 'Contact person' }, q.contact_name),
      field({ n: 'email', l: 'Email', t: 'email', req: true }, q.email), field({ n: 'valid_until', l: 'Valid until', t: 'date', req: true }, q.valid_until), field({ n: 'address', l: 'Address', t: 'textarea' }, q.address), lines.el),
    (d) => api.put('billing/quotes/' + q.id, { ...d, lines: lines.read() }), 'Save', 'Quotation saved.');
  };
  const accept = (q) => ask(`Accept ${q.quote_no}`, 'The lead is marked Won. A new client gets the client welcome email if that is switched on.', h('div', { class: 'fields' },
    field({ n: 'client_id', l: 'Existing client', t: 'ref', opts: refOptions('clients').filter((c) => c.active), help: `Leave blank to create "${q.name}" as a new client.` }),
    field({ n: 'entity_type', l: 'Entity type (new client)', t: 'select', opts: defs.clients.fields.find((f) => f.n === 'entity_type').opts })),
  (d) => api.post(`billing/quotes/${q.id}/decide`, { ...d, decision: 'accept' }), 'Mark accepted', 'Quotation accepted.');
  return card('Quotations', h('p', { class: 'muted' }, 'A draft is prepared as soon as a lead has a service and an expected fee. Approving it emails the PDF to the lead.'), table([
    { label: 'No.', class: 'nowrap', cell: (q) => h('div', null, h('b', null, q.quote_no), small(fmtDate(q.date))) }, { label: 'To', cell: (q) => h('div', null, q.name, small(q.email || 'No email address')) },
    { label: 'Services', cell: (q) => q.lines.map((l) => h('div', null, l.description)) }, { label: 'Total', class: 'right nowrap', cell: (q) => money(q.total) },
    { label: 'Valid until', class: 'nowrap', cell: (q) => fmtDate(q.valid_until) }, { label: 'Status', cell: (q) => h('div', null, badge(q.expired ? 'Expired' : q.status === 'Cancelled' ? 'Revised' : q.status), mailNote(q)) },
    { label: 'Action', cell: (q) => h('div', { class: 'actions' }, pdf('quote', q.id),
      q.status === 'Draft' && [h('button', { onclick: () => edit(q) }, 'Edit'), act('Approve and email', () => api.post(`billing/quotes/${q.id}/approve`), `${q.quote_no} approved.`, 'primary')],
      q.status === 'Sent' && [h('button', { onclick: () => accept(q) }, 'Accepted'), act('Declined', () => api.post(`billing/quotes/${q.id}/decide`, { decision: 'decline' }), 'Marked declined.'), act('Email again', () => api.post('billing/send/quote/' + q.id), ''), whatsapp('quote', q.id)],
      ['Sent', 'Declined'].includes(q.status) && act('Revise', () => api.post(`billing/quotes/${q.id}/revise`), (r) => `Draft ${r.quote_no} prepared.`)) },
  ], rows, { emptyTitle: 'No quotations yet', emptyHint: 'Add a lead with "Service needed" and "Expected fee".' }));
}

// ------------------------------------------------ Invoices
function cancelDialog(kind, row, number) {
  ask(`Cancel ${number}?`, 'The number stays in the records marked Cancelled. If this is already reported in a GST return, a credit note is needed instead.', h('div', { class: 'fields' }, field({ n: 'reason', l: 'Reason', req: true })),
    (d) => api.post(`billing/${kind}s/${row.id}/cancel`, d), 'Cancel it', (r) => `${number} cancelled.${r.inTally ? ' It was already exported, so cancel it in Tally too.' : ''}`);
}

async function creditDialog(v) {
  let d;
  try { d = await api.get('billing/creditable/' + v.id); } catch (err) { toast(err.message, true); return; }
  const rows = d.lines.filter((l) => l.left > 0).map((l) => ({ ...l, amount: h('input', { type: 'number', step: '0.01', min: '0', 'aria-label': `Credit for ${l.description}` }) }));
  if (!rows.length) { toast('This invoice is already fully credited.', true); return; }
  ask(`Credit note against ${v.invoice_no}`, 'Enter amounts before GST. GST is worked out from the invoice. The credit note is numbered and emailed when you save.', h('div', { class: 'fields' },
    field({ n: 'date', l: 'Date', t: 'date', req: true }, session.lookups.today), field({ n: 'reason', l: 'Reason', t: 'select', opts: d.reasons, req: true }),
    h('div', { class: 'wide' }, table([{ label: 'Line', cell: (r) => r.description }, { label: 'Can be credited', class: 'right nowrap', cell: (r) => money(r.left) }, { label: 'Credit (₹)', cell: (r) => r.amount }], rows),
      h('p', null, h('button', { type: 'button', onclick: () => rows.forEach((r) => { r.amount.value = plain(r.left); }) }, 'Credit everything'))), field({ n: 'notes', l: 'Note on the credit note', t: 'textarea' })),
  (data) => api.post(`billing/invoices/${v.id}/credit`, { ...data, lines: rows.map((r) => ({ index: r.index, amount: r.amount.value })) }), 'Make credit note',
  (r) => `Credit note ${r.note_no} made.${r.late ? ' It is dated after 30 November following the invoice year, so GST may no longer be reducible. Please check.' : ''}`);
}

function paymentDialog(info, invoice, invoices) {
  const open = invoices.filter((v) => v.client_id === invoice.client_id && v.branch_id === invoice.branch_id && v.outstanding > 0);
  const rows = open.map((v) => {
    const amount = h('input', { type: 'number', step: '0.01', min: '0', 'aria-label': `Received for ${v.invoice_no}`, value: v.id === invoice.id ? plain(v.outstanding) : '' });
    const tds = h('input', { type: 'number', step: '0.01', min: '0', 'aria-label': `TDS on ${v.invoice_no}` });
    tds.addEventListener('input', () => { if (v.id === invoice.id) amount.value = String(Math.max(0, Math.round(v.outstanding - Number(tds.value) * 100)) / 100); });
    return { v, amount, tds };
  });
  ask(`Receive payment from ${invoice.client}`, 'A numbered receipt is made and emailed when you save.', h('div', { class: 'fields' },
    field({ n: 'date', l: 'Date received', t: 'date', req: true }, session.lookups.today), field({ n: 'mode', l: 'Mode', t: 'select', opts: info.modes, req: true }, info.modes[0]), field({ n: 'reference', l: 'Reference (UTR / cheque no.)' }),
    h('div', { class: 'wide' }, table([
      { label: 'Invoice', cell: (r) => h('div', null, r.v.invoice_no, small(`Taxable ${money(r.v.taxable)}`)) }, { label: 'Balance', class: 'right nowrap', cell: (r) => money(r.v.outstanding) },
      { label: 'TDS deducted (₹)', cell: (r) => r.tds }, { label: 'Received (₹)', cell: (r) => r.amount }], rows))),
  (d) => api.post('billing/receipts', { ...d, allocations: rows.map((r) => ({ invoice_id: r.v.id, amount: r.amount.value, tds: r.tds.value })) }), 'Save and send receipt', (r) => `Receipt ${r.receipt_no} made.`);
}

function periodFilters(params, extra) {
  const go = (name, value) => { location.hash = '#/billing' + query({ ...params, [name]: value }); };
  const control = (label, name, el) => { el.addEventListener('change', () => go(name, el.value)); return h('label', null, label, el); };
  return h('div', { class: 'filters' }, control('From', 'from', h('input', { type: 'date', value: params.from ?? '' })), control('To', 'to', h('input', { type: 'date', value: params.to ?? '' })),
    control('Client', 'client', select('client', refOptions('clients'), params.client, 'All')), extra?.(control),
    h('a', { class: 'button', href: api.exportUrl('billing', { from: params.from, to: params.to, client: params.client, state: params.state }) }, 'Export to Excel'));
}

async function invoicesTab(info, params) {
  const all = await api.get('billing/invoices'), rows = Object.keys(params).length > 1 ? await api.get('billing/invoices', { from: params.from, to: params.to, client: params.client, state: params.state }) : all;
  const edit = (v) => {
    const lines = lineEditor(info, v.lines, true);
    ask('Edit draft invoice', `${v.client}. GST is split by place of supply when you save.`, h('div', { class: 'fields' }, field({ n: 'date', l: 'Invoice date', t: 'date', req: true }, v.date), field({ n: 'due_date', l: 'Due date', t: 'date', req: true }, v.due_date),
      field({ n: 'client_gstin', l: 'Client GSTIN', t: 'select', opts: v.gstins, help: v.gstins.length ? '' : 'None on the client record: billed as unregistered.' }, v.client_gstin),
      field({ n: 'pos_code', l: 'Place of supply', t: 'ref', opts: info.states, req: true }, v.pos_code), lines.el, field({ n: 'notes', l: 'Note on the invoice', t: 'textarea' }, v.notes)),
    (d) => api.put('billing/invoices/' + v.id, { ...d, lines: lines.read() }), 'Save draft', 'Draft saved.');
  };
  const advance = (v) => info.advances.find((a) => a.client_id === v.client_id && a.branch_id === v.branch_id)?.unused ?? 0;
  const finalise = (v) => ask('Finalise this invoice?', `${v.client}, ${money(v.total)}. It gets the next number and cannot be edited afterwards.${advance(v) ? ` The client's unused advance of ${money(advance(v))} is set off against it.` : ''}${v.email ? ` It is emailed to ${v.email} if invoice emails are on.` : ' The client has no email address, so it will not be emailed.'}`, null,
    () => api.post(`billing/invoices/${v.id}/finalise`), 'Finalise', (r) => `Invoice ${r.invoice_no} made.${r.advance ? ` ${money(r.advance)} of advance used.` : ''}`);
  return card('Invoices', periodFilters(params, (control) => control('Status', 'state', select('state', ['Draft', 'Outstanding', 'Unpaid', 'Part paid', 'Overdue', 'Paid', 'Credited', 'Cancelled'], params.state, 'All'))), table([
    { label: 'No.', class: 'nowrap', cell: (v) => h('div', null, h('b', null, v.invoice_no ?? 'Draft'), small(fmtDate(v.date))) }, { label: 'Client', cell: (v) => h('div', null, v.client, small(v.client_gstin ?? 'Unregistered')) },
    { label: 'Taxable', class: 'right nowrap', cell: (v) => money(v.taxable) }, { label: 'GST', class: 'right nowrap', cell: (v) => money(v.cgst + v.sgst + v.igst) }, { label: 'Total', class: 'right nowrap', cell: (v) => h('b', null, money(v.total)) },
    { label: 'Balance', class: 'right nowrap', cell: (v) => (v.status !== 'Final' ? '—' : h('div', null, money(v.outstanding), v.excess > 0 && small(`Paid in excess: ${money(v.excess)}`))) }, { label: 'Due', class: 'nowrap', cell: (v) => h('span', { class: v.state === 'Overdue' ? 'overdue' : '' }, fmtDate(v.due_date)) },
    { label: 'Status', cell: (v) => h('div', null, badge(v.state), mailNote(v), v.reminders > 0 && small(`${v.reminders} reminder${v.reminders > 1 ? 's' : ''}`)) },
    { label: 'Action', cell: (v) => h('div', { class: 'actions' }, pdf('invoice', v.id),
      v.status === 'Draft' && [h('button', { onclick: () => edit(v) }, 'Edit'), h('button', { class: 'primary', onclick: () => finalise(v) }, 'Finalise'),
        h('button', { class: 'danger', onclick: () => ask('Delete this draft?', 'The work returns to Pending to bill.', null, () => api.post(`billing/invoices/${v.id}/delete`), 'Delete draft', 'Draft deleted.') }, 'Delete')],
      v.outstanding > 0 && [h('button', { class: 'primary', onclick: () => paymentDialog(info, v, all) }, 'Receive payment'), advance(v) > 0 && act(`Use advance`, () => api.post(`billing/invoices/${v.id}/advance`), (r) => `${money(r.applied)} of advance used.`), whatsapp('reminder', v.id, 'WhatsApp reminder'), act(v.reminder_off ? 'Turn reminders on' : 'Turn reminders off', () => api.put(`billing/invoices/${v.id}/reminders`, { on: !!v.reminder_off }), 'Saved.')],
      v.status === 'Final' && [act('Email again', () => api.post('billing/send/invoice/' + v.id), ''), whatsapp('invoice', v.id), v.credited < v.total && h('button', { onclick: () => creditDialog(v) }, 'Credit note')], v.status === 'Final' && !v.locked && h('button', { class: 'danger', onclick: () => cancelDialog('invoice', v, v.invoice_no) }, 'Cancel')) },
  ], rows, { emptyTitle: 'No invoices here', emptyHint: 'Choose completed work under Pending to bill.' }));
}

function advanceDialog(info) {
  ask('Receive an advance', 'For money received before any invoice. GST is taken as included in the amount. A receipt voucher is made and emailed, and the advance is set off when you finalise the client’s next invoice.', h('div', { class: 'fields' },
    field({ n: 'client_id', l: 'Client', t: 'ref', opts: activeOnly(refOptions('clients')), req: true }), field({ n: 'date', l: 'Date received', t: 'date', req: true }, session.lookups.today), field({ n: 'amount', l: 'Amount received (₹)', t: 'number', req: true }),
    field({ n: 'tds', l: 'TDS deducted (₹)', t: 'number' }), field({ n: 'rate', l: 'GST rate', t: 'select', opts: info.rates.map((r) => ({ v: r, l: r + '%' })), req: true }, 18), field({ n: 'mode', l: 'Mode', t: 'select', opts: info.modes, req: true }, info.modes[0]),
    field({ n: 'reference', l: 'Reference (UTR / cheque no.)' }), field({ n: 'purpose', l: 'Advance for', hint: 'e.g. Statutory audit 2026-27' })), (d) => api.post('billing/advances', d), 'Save and send receipt', (r) => `Receipt ${r.receipt_no} made.`);
}

async function receiptsTab(info, params) {
  const rows = await api.get('billing/receipts', { from: params.from, to: params.to, client: params.client });
  return card('Receipts and advances', h('div', { class: 'actions' }, h('button', { class: 'primary', onclick: () => advanceDialog(info) }, 'Receive an advance')), periodFilters(params), table([
    { label: 'No.', class: 'nowrap', cell: (r) => h('div', null, h('b', null, r.receipt_no), small(fmtDate(r.date))) }, { label: 'Client', cell: (r) => r.client }, { label: 'Mode', cell: (r) => h('div', null, r.mode, small(r.reference)) },
    { label: 'Against', cell: (r) => h('div', null, r.advance > 0 && h('div', null, `Advance${r.purpose ? `: ${r.purpose}` : ''}`), [...r.allocations, ...r.uses].map((a) => h('div', null, a.invoice_no)), r.unused > 0 && small(`Unused: ${money(r.unused)}`)) }, { label: 'TDS', class: 'right nowrap', cell: (r) => (r.tds ? money(r.tds) : '—') }, { label: 'Received', class: 'right nowrap', cell: (r) => h('b', null, money(r.amount)) },
    { label: 'Status', cell: (r) => h('div', null, badge(r.status === 'Final' ? 'Received' : r.status), mailNote(r)) },
    { label: 'Action', cell: (r) => h('div', { class: 'actions' }, pdf('receipt', r.id), r.status === 'Final' && [act('Email again', () => api.post('billing/send/receipt/' + r.id), ''), whatsapp('receipt', r.id), h('button', { class: 'danger', onclick: () => cancelDialog('receipt', r, r.receipt_no) }, 'Cancel')]) },
  ], rows, { emptyTitle: 'No receipts here', emptyHint: 'Use "Receive payment" on an invoice.' }));
}

// ------------------------------------------------ Tally
function download(name, text) {
  const link = h('a', { href: URL.createObjectURL(new Blob([text], { type: 'application/xml' })), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
async function tallyTab() {
  const fresh = await api.get('billing/tally'), waiting = Object.values(fresh).reduce((n, x) => n + x, 0), today = session.lookups.today;
  const from = h('input', { type: 'date' }), to = h('input', { type: 'date' }), again = h('input', { type: 'checkbox' }), out = h('div', { role: 'status' });
  const make = h('button', { class: 'primary', onclick: async () => {
    make.disabled = true;
    try {
      const r = await api.post('billing/tally', { from: from.value, to: to.value, again: again.checked });
      out.replaceChildren(h('p', null, h('b', null, `Ready: ${[['invoices', r.invoices], ['receipts', r.receipts], ['credit notes', r.credits], ['advance adjustments', r.adjustments], ['expenses', r.expenses], ['salaries', r.salaries]].filter(([, n]) => n).map(([l, n]) => `${n} ${l}`).join(', ')}.`)), h('div', { class: 'actions' },
        h('button', { class: 'primary', onclick: () => download(`tally-1-masters-${today}.xml`, r.masters) }, '1. Download masters'), h('button', { class: 'primary', onclick: () => download(`tally-2-transactions-${today}.xml`, r.vouchers) }, '2. Download transactions')));
    } catch (err) { out.replaceChildren(h('div', { class: 'error' }, err.message)); }
    make.disabled = false;
  } }, 'Prepare Tally files');
  return card('Tally export', h('p', null, `Not exported yet: ${fresh.invoices} invoices, ${fresh.receipts} receipts, ${fresh.credits} credit notes, ${fresh.expenses} expenses${session.me.can.administer ? `, ${fresh.salaries} salaries` : ''}.${waiting ? '' : ' Nothing is waiting.'}`),
    h('div', { class: 'filters' }, h('label', null, 'From', from), h('label', null, 'To', to), h('label', { class: 'inline' }, again, 'Include those already exported'), make), out,
    h('h3', null, 'Import into TallyPrime'), h('ol', null, h('li', null, 'Take a Tally backup and open the right company. For the first time, try it in a test company.'),
      h('li', null, 'Press Alt+O (Import) > Masters, choose file 1, and set "Behaviour for existing masters" to Ignore Duplicates.'), h('li', null, 'Press Alt+O > Transactions and choose file 2.'),
      h('li', null, 'To keep these invoice numbers, set the Sales, Receipt, Credit Note and Payment voucher types to manual numbering in Tally.'), h('li', null, 'GST on unused advances is not posted by these files. It is listed in the "Advances" sheet of Export to Excel, for your GST return.'), h('li', null, 'Check one invoice, one receipt and the GST ledgers in Tally before relying on the rest.')));
}

function setupTab(info) {
  const owner = session.me.can.administer, names = { company: 'Tally company name (blank = the open company)', debtors: 'Clients under group', income_group: 'Fee ledgers under group', cgst: 'CGST ledger', sgst: 'SGST ledger', igst: 'IGST ledger',
    tds: 'TDS receivable ledger', round_off: 'Round off ledger', reimbursement: 'Reimbursement ledger', bank: 'Bank ledger', cash: 'Cash ledger', sales_type: 'Sales voucher type', receipt_type: 'Receipt voucher type',
    credit_type: 'Credit note voucher type', journal_type: 'Journal voucher type', payment_type: 'Payment voucher type', input_cgst: 'Input CGST ledger', input_sgst: 'Input SGST ledger', input_igst: 'Input IGST ledger', tds_payable: 'TDS payable ledger', salary: 'Salary ledger',
    employer: 'Employer PF and ESI ledger', pf_payable: 'PF payable ledger', esi_payable: 'ESI payable ledger', pt_payable: 'Professional tax payable ledger', salary_tds: 'TDS on salary payable ledger', staff_advance: 'Staff advances ledger' };
  const number = (s) => ask(`Numbering: ${s.label.toLowerCase()}`, 'To carry on from your present books, copy the style of your last number and enter the next one. {NO} is the running number, {FY} is 26-27, {YEAR} is 2026-27.', h('div', { class: 'fields' },
    field({ n: 'pattern', l: 'Pattern', req: true, help: 'With {FY} or {YEAR}, numbers restart every April.' }, s.pattern), field({ n: 'digits', l: 'Digits in the number', t: 'number', req: true, help: '4 gives 0001.' }, s.digits), field({ n: 'next', l: 'Next number', t: 'number', req: true }, s.next)),
  (d) => api.put('billing/series/' + s.kind, d), 'Save', (r) => `The next one will be ${r.sample}.`);
  const picture = h('input', { type: 'file', accept: 'image/png,image/jpeg,image/webp', 'aria-label': 'Logo picture' });
  picture.addEventListener('change', async () => {
    try {
      const image = await createImageBitmap(picture.files[0]), scale = Math.min(1, 400 / Math.max(image.width, image.height)), canvas = h('canvas', { width: Math.round(image.width * scale), height: Math.round(image.height * scale) }), draw = canvas.getContext('2d');
      draw.fillStyle = '#fff'; draw.fillRect(0, 0, canvas.width, canvas.height); draw.drawImage(image, 0, 0, canvas.width, canvas.height);
      await api.put('billing/logo', { jpeg: canvas.toDataURL('image/jpeg', 0.9).split(',')[1] });
      toast('Logo saved.'); render();
    } catch (err) { toast(err.status ? err.message : 'That picture could not be read. Use a PNG or JPG file.', true); }
  });
  const edit = () => ask('Tally names', 'Type these exactly as they appear in Tally.', h('div', { class: 'fields' }, Object.entries(names).map(([n, l]) => field({ n, l }, info.tally[n]))), (d) => api.put('billing/tally', d), 'Save', 'Tally names saved.');
  return [card('Numbering', table([{ label: 'Document', cell: (s) => s.label }, { label: 'Next number', cell: (s) => h('b', null, s.sample) }, { label: 'Action', cell: (s) => owner && h('button', { onclick: () => number(s) }, 'Change') }], info.series)),
  card('Logo on quotations, invoices and receipts', h('p', null, info.logo ? 'A logo is saved.' : 'No logo yet.'), owner && h('div', { class: 'actions' }, picture, info.logo && act('Remove logo', () => api.put('billing/logo', { jpeg: '' }), 'Logo removed.')),
    h('p', { class: 'muted small' }, 'GSTIN, address, bank details, signatory and terms are under Masters > Firm.')),
  card('Tally names', h('dl', null, Object.entries(names).map(([n, l]) => h('div', null, h('dt', null, l), h('dd', null, info.tally[n] || '—')))), h('p', { class: 'muted small' }, 'Each service category has its own income ledger, set under Masters > Service groups.'), owner && h('p', null, h('button', { onclick: edit }, 'Edit')))];
}

// ------------------------------------------------ Credit notes
async function creditsTab(params) {
  const rows = await api.get('billing/credits', { from: params.from, to: params.to, client: params.client });
  return card('Credit notes', h('p', { class: 'muted' }, 'To make one, open Invoices and press "Credit note" on the invoice.'), periodFilters(params), table([
    { label: 'No.', class: 'nowrap', cell: (n) => h('div', null, h('b', null, n.note_no), small(fmtDate(n.date))) }, { label: 'Client', cell: (n) => n.client }, { label: 'Against', cell: (n) => h('div', null, n.invoice_no, small(n.reason)) },
    { label: 'Taxable', class: 'right nowrap', cell: (n) => money(n.taxable) }, { label: 'GST', class: 'right nowrap', cell: (n) => money(n.cgst + n.sgst + n.igst) }, { label: 'Total', class: 'right nowrap', cell: (n) => h('b', null, money(n.total)) },
    { label: 'Status', cell: (n) => h('div', null, badge(n.status === 'Final' ? 'Credited' : n.status), mailNote(n)) },
    { label: 'Action', cell: (n) => h('div', { class: 'actions' }, pdf('credit', n.id), n.status === 'Final' && [act('Email again', () => api.post('billing/send/credit/' + n.id), ''), whatsapp('credit', n.id), h('button', { class: 'danger', onclick: () => cancelDialog('credit', n, n.note_no) }, 'Cancel')]) },
  ], rows, { emptyTitle: 'No credit notes', emptyHint: 'They are made from a finalised invoice.' }));
}

// ------------------------------------------------ Monthly retainers
async function retainersTab(info) {
  const rows = await api.get('billing/retainers'), groups = activeOnly(refOptions('groups'));
  const edit = (r) => ask(r ? `Retainer: ${r.client}` : 'New monthly retainer', 'A draft invoice is prepared on the chosen day each month. It is sent only after you finalise it.', h('div', { class: 'fields' },
    !r && field({ n: 'client_id', l: 'Client', t: 'ref', opts: activeOnly(refOptions('clients')), req: true }), field({ n: 'description', l: 'Description on the invoice', req: true, help: 'The month is added by itself.' }, r?.description),
    field({ n: 'group_id', l: 'Service category', t: 'ref', opts: groups, req: true }, r?.group_id), field({ n: 'amount', l: 'Monthly fee before GST (₹)', t: 'number', req: true }, r && plain(r.amount)),
    field({ n: 'rate', l: 'GST rate', t: 'select', opts: info.rates.map((x) => ({ v: x, l: x + '%' })), req: true }, r?.rate ?? 18), field({ n: 'day', l: 'Day of the month', t: 'number', req: true, help: '1 to 28' }, r?.day ?? 1),
    monthField('start_month', 'First month', r?.start_month ?? session.lookups.today.slice(0, 7), true), monthField('end_month', 'Last month (blank = no end)', r?.end_month), field({ n: 'active', l: 'Running', t: 'checkbox' }, r ? r.active : true)),
  (d) => (r ? api.put('billing/retainers/' + r.id, d) : api.post('billing/retainers', d)), 'Save', (x) => (x.made ? 'Saved. This month’s draft is under Invoices.' : 'Saved.'));
  return card('Monthly retainers', h('div', { class: 'actions' }, h('button', { class: 'primary', onclick: () => edit() }, 'New retainer')), table([
    { label: 'Client', cell: (r) => r.client }, { label: 'Work', cell: (r) => h('div', null, r.description, small(r.category)) }, { label: 'Monthly fee', class: 'right nowrap', cell: (r) => money(r.amount) }, { label: 'Day', cell: (r) => r.day },
    { label: 'Months', cell: (r) => h('div', null, `${r.start_month} to ${r.end_month ?? 'no end'}`, small(r.last_month ? `Last prepared: ${r.last_month}` : 'None prepared yet')) }, { label: 'Status', cell: (r) => badge(r.active ? 'Running' : 'Stopped') },
    { label: 'Action', cell: (r) => h('button', { onclick: () => edit(r) }, 'Edit') }], rows, { emptyTitle: 'No retainers yet', emptyHint: 'Add clients who pay a fixed fee every month.' }));
}
function monthField(n, l, value, req) { const el = field({ n, l, req }, value); el.querySelector('input').type = 'month'; el.querySelector('input').value = value ?? ''; return el; }

// ------------------------------------------------ Office expenses
async function expensesTab(info, params) {
  const rows = await api.get('billing/expenses', { from: params.from, to: params.to, head: params.head }), live = rows.filter((e) => e.status === 'Final');
  const go = (name, el) => { el.addEventListener('change', () => { location.hash = '#/billing' + query({ ...params, [name]: el.value }); }); return el; };
  const mine = refOptions('branches').filter((b) => b.active && (info.owner || session.lookups.myBranches.includes(b.id)));
  const add = () => ask('New expense', 'Enter GST only if the firm claims it as input credit. Otherwise include it in the amount.', h('div', { class: 'fields' }, field({ n: 'date', l: 'Date paid', t: 'date', req: true }, session.lookups.today),
    field({ n: 'head_id', l: 'Category', t: 'ref', opts: activeOnly(info.heads), req: true, help: 'Add more under Masters > Expense categories.' }), field({ n: 'branch_id', l: 'Branch', t: 'ref', opts: mine, req: true }, mine[0]?.id), field({ n: 'paid_to', l: 'Paid to', req: true }),
    field({ n: 'amount', l: 'Amount (₹)', t: 'number', req: true }), field({ n: 'cgst', l: 'CGST credit (₹)', t: 'number' }), field({ n: 'sgst', l: 'SGST credit (₹)', t: 'number' }), field({ n: 'igst', l: 'IGST credit (₹)', t: 'number' }), field({ n: 'tds', l: 'TDS we deducted (₹)', t: 'number' }),
    field({ n: 'mode', l: 'Mode', t: 'select', opts: info.modes, req: true }, info.modes[0]), field({ n: 'reference', l: 'Reference' }), field({ n: 'description', l: 'Details', t: 'textarea' })), (d) => api.post('billing/expenses', d), 'Save expense', (r) => `Expense ${r.voucher_no} saved.`);
  return card('Office expenses', h('div', { class: 'actions' }, h('button', { class: 'primary', onclick: add }, 'New expense')),
    h('div', { class: 'filters' }, h('label', null, 'From', go('from', h('input', { type: 'date', value: params.from ?? '' }))), h('label', null, 'To', go('to', h('input', { type: 'date', value: params.to ?? '' }))), h('label', null, 'Category', go('head', select('head', info.heads, params.head, 'All'))),
      h('a', { class: 'button', href: api.exportUrl('billing', { from: params.from, to: params.to }) }, 'Export to Excel')), h('p', null, 'Total paid: ', h('b', null, money(live.reduce((n, e) => n + e.paid, 0)))), table([
      { label: 'No.', class: 'nowrap', cell: (e) => h('div', null, h('b', null, e.voucher_no), small(fmtDate(e.date))) }, { label: 'Category', cell: (e) => h('div', null, e.head, small(e.branch)) }, { label: 'Paid to', cell: (e) => h('div', null, e.paid_to, small(e.description)) },
      { label: 'Amount', class: 'right nowrap', cell: (e) => money(e.amount) }, { label: 'GST credit', class: 'right nowrap', cell: (e) => money(e.cgst + e.sgst + e.igst) }, { label: 'TDS', class: 'right nowrap', cell: (e) => money(e.tds) }, { label: 'Paid', class: 'right nowrap', cell: (e) => h('b', null, money(e.paid)) },
      { label: 'Mode', cell: (e) => h('div', null, e.mode, small(e.reference)) }, { label: 'Action', cell: (e) => (e.status === 'Final' ? h('button', { class: 'danger', onclick: () => cancelDialog('expense', e, e.voucher_no) }, 'Cancel') : badge('Cancelled')) },
    ], rows, { emptyTitle: 'No expenses here', emptyHint: 'Press "New expense" to add one.' }));
}

// ------------------------------------------------ Salaries (owner only)
const PAY = [['gross', 'Gross'], ['pf', 'PF'], ['esi', 'ESI'], ['pt', 'Prof. tax'], ['tds', 'TDS'], ['advance', 'Advance recovered'], ['employer_pf', 'Employer PF'], ['employer_esi', 'Employer ESI']];
const STATUTORY = { pf: 'pf', employer_pf: 'pf', esi: 'esi', employer_esi: 'esi', pt: 'pt' };
function payrollDialog(p) {
  ask('PF, ESI and professional tax', 'Switch on only what applies to your firm. Check the rates and limits against the current rules before using them.', h('div', { class: 'fields' },
    field({ n: 'pf', l: 'PF applies', t: 'checkbox' }, p.pf), field({ n: 'esi', l: 'ESI applies', t: 'checkbox' }, p.esi), field({ n: 'pt', l: 'Professional tax applies', t: 'checkbox', help: 'You type the amount; slabs differ by state.' }, p.pt),
    [['pf_rate', 'PF, employee %'], ['pf_employer', 'PF, employer %'], ['pf_ceiling', 'PF wage ceiling (₹)'], ['esi_rate', 'ESI, employee %'], ['esi_employer', 'ESI, employer %'], ['esi_limit', 'ESI wage limit (₹)']].map(([n, l]) => field({ n, l, t: 'number', req: true }, p[n]))),
  (d) => api.put('billing/payroll', d), 'Save', 'Saved.');
}
async function salariesTab(info, params) {
  const month = /^\d{4}-\d{2}$/.test(params.month ?? '') ? params.month : session.lookups.today.slice(0, 7), rows = await api.get('billing/salaries', { month }), on = info.payroll;
  // A column that does not apply stays hidden, unless an older sheet already holds figures in it.
  const shown = PAY.filter(([k]) => !STATUTORY[k] || on[STATUTORY[k]] || rows.some((r) => r[k] > 0));
  const pick = h('input', { type: 'month', value: month, 'aria-label': 'Salary month' });
  pick.addEventListener('change', () => { location.hash = '#/billing' + query({ tab: 'salaries', month: pick.value }); });
  const sheet = rows.map((r) => {
    const net = h('b', null), inputs = Object.fromEntries(PAY.map(([k, l]) => [k, h('input', { type: 'number', step: '0.01', min: '0', class: 'pay', value: plain(r[k]), disabled: r.status === 'Paid', 'aria-label': `${l}, ${r.name}` })]));
    const sum = () => { const v = (k) => Number(inputs[k].value) || 0; net.textContent = money(Math.round((v('gross') - v('pf') - v('esi') - v('pt') - v('tds') - v('advance')) * 100)); };
    Object.values(inputs).forEach((i) => i.addEventListener('input', sum)); sum();
    return { ...r, inputs, sum, netEl: net };
  });
  const save = () => api.put('billing/salaries', { month, rows: sheet.filter((r) => r.status !== 'Paid').map((r) => ({ user_id: r.user_id, ...Object.fromEntries(PAY.map(([k]) => [k, r.inputs[k].value])) })) });
  const fill = async () => {
    const open = sheet.filter((r) => r.status !== 'Paid' && Number(r.inputs.gross.value) > 0);
    try {
      const out = await api.post('billing/salaries/work-out', { rows: open.map((r) => ({ user_id: r.user_id, gross: r.inputs.gross.value })) });
      open.forEach((r, i) => { for (const [k, x] of Object.entries(out.rows[i])) if (r.inputs[k]) r.inputs[k].value = x || ''; r.sum(); });
      toast('PF and ESI filled in. Check them, then save the sheet.');
    } catch (err) { toast(err.message, true); }
  };
  const pay = () => ask(`Mark ${month} salaries as paid`, 'The sheet is saved first, then locked. This only records the payment: make the bank transfer yourself.', h('div', { class: 'fields' }, field({ n: 'paid_on', l: 'Date paid', t: 'date', req: true }, session.lookups.today),
    field({ n: 'mode', l: 'Mode', t: 'select', opts: info.modes, req: true }, info.modes[0]), field({ n: 'reference', l: 'Reference' })), async (d) => { await save(); return api.post('billing/salaries/pay', { ...d, month }); }, 'Mark as paid', (r) => `${r.people} salaries marked paid.`);
  return card('Salary sheet', h('p', { class: 'muted' }, 'Only the Firm Owner sees this. New months start with the last figures. PF, ESI and professional tax are off unless you switch them on. Leave gross blank for anyone not paid.'),
    h('div', { class: 'filters' }, h('label', null, 'Month', pick), (on.pf || on.esi) && h('button', { onclick: fill }, 'Work out PF / ESI'), act('Save sheet', save, 'Salary sheet saved.'), h('button', { class: 'primary', onclick: pay }, 'Mark as paid'), h('button', { onclick: () => payrollDialog(on) }, 'PF / ESI settings')),
    table([{ label: 'Employee', cell: (r) => h('div', null, r.name, r.paid_on && small(`Paid ${fmtDate(r.paid_on)}`)) }, ...shown.map(([k, l]) => ({ label: l, cell: (r) => r.inputs[k] })), { label: 'Net pay', class: 'right nowrap', cell: (r) => r.netEl },
      { label: 'Status', cell: (r) => h('div', null, badge(r.status === 'New' ? 'Not saved' : r.status), r.status === 'Paid' && pdf('payslip', r.id, 'Payslip'), r.status === 'Paid' && act('Reopen', () => api.post(`billing/salaries/${r.id}/reopen`), (x) => `Reopened.${x.inTally ? ' It was already exported, so correct it in Tally too.' : ''}`)) }], sheet));
}

export async function billingView({ params }) {
  const info = await api.get('billing'), tab = Object.hasOwn(TABS, params.tab ?? '') && (params.tab !== 'salaries' || info.owner) ? params.tab : 'work', kept = { ...params, tab };
  const body = { work: () => workTab(kept), quotes: () => quotesTab(info), invoices: () => invoicesTab(info, kept), receipts: () => receiptsTab(info, kept), credits: () => creditsTab(kept), retainers: () => retainersTab(info), expenses: () => expensesTab(info, kept), salaries: () => salariesTab(info, kept), tally: tallyTab, setup: () => setupTab(info) }[tab];
  return [
    header('Billing', 'Quotations, invoices, receipts, expenses and Tally. Visible to the owner and partners only.'),
    info.missing.length > 0 && h('p', { class: 'notice' }, `Firm details missing: ${info.missing.join(', ')}. `, h('a', { href: '#/masters?type=firm' }, 'Add them under Masters > Firm')),
    h('div', { class: 'cards' }, stat('Work pending to bill', info.pending, '#/billing?tab=work'), stat('Overdue', whole(info.overdue), '#/billing?tab=invoices&state=Overdue'), stat('Quotations to approve', info.quotes, '#/billing?tab=quotes'),
      stat('Outstanding', whole(info.outstanding), '#/billing?tab=invoices&state=Outstanding'), stat('Received this month', whole(info.received), '#/billing?tab=receipts'), stat('Draft invoices', info.drafts, '#/billing?tab=invoices&state=Draft')),
    h('nav', { class: 'tabs', 'aria-label': 'Billing' }, Object.entries(TABS).filter(([k]) => k !== 'salaries' || info.owner).map(([k, label]) => h('a', { href: '#/billing?tab=' + k, 'aria-current': k === tab ? 'page' : null }, label))),
    ...[await body()].flat(),
  ].filter(Boolean);
}
