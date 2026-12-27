// Quotes, tax invoices and receipts. Finalised documents are numbered, frozen and never edited; mistakes are cancelled.
import { can, inchargeIds } from './access.js';
import { RATES, STATES, STATE_LIST, fyOf, rupees, stateCode, toPaise, totals } from './gst.js';
import { advanceHtml, creditHtml, invoiceHtml, quoteHtml, receiptHtml } from './document.js';
import { buildTally, saveTallySettings, tallySettings } from './tally.js';
import { queueDocument } from './mail.js';
import { saveRecord } from './masters.js';
import { nextNumber, saveSeries, seriesList } from './series.js';
import { applyAdvances, listCredits, unusedAdvances } from './credits.js';
import { listExpenses, paidSalaries, payrollSettings } from './expenses.js';
import { writeXlsx } from './xlsx.js';
import { addDays, fail, isDate, json, now, today } from './util.js';

export const RECEIPT_MODES = ['Bank transfer', 'UPI', 'Cheque', 'Cash', 'Card'];
const REMIND_AFTER = 3, REMIND_EVERY = 15, REMIND_MAX = 3;
const EMAIL = /^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/;

export const allow = (u) => { if (!can.bill(u)) fail(403, 'Only the Firm Owner and partners can open billing.'); };
export const branchFilter = (db, u, column) => (u.role === 'owner' ? '1=1' : `${column} IN (${inchargeIds(db, u).map(Number).join(',') || '0'})`);
export const firmOf = (db) => ({ ...(db.get('SELECT * FROM firm') ?? fail(422, 'Add the firm under Masters > Firm first.')), logo: db.meta('firm_logo') ?? '' });
export function find(db, u, table, id, label) {
  allow(u);
  return db.get(`SELECT * FROM ${table} WHERE id=? AND ${branchFilter(db, u, 'branch_id')}`, id) ?? fail(404, `${label} not found.`);
}
/** Keeps the firm and client details as they were on the day; the logo is stored once, separately. */
export const freeze = ({ logo, ...firm }, client) => JSON.stringify({ firm, client });
export function readyFirm(db) {
  const firm = firmOf(db), missing = [['gstin', 'GSTIN'], ['address', 'address']].filter(([k]) => !firm[k]).map(([, l]) => l);
  if (missing.length) fail(422, `Add the firm's ${missing.join(' and ')} under Masters > Firm first.`);
  return firm;
}
export const text = (v, max = 1000) => String(v ?? '').trim().slice(0, max);
export const day = (v, label, name) => (isDate(String(v ?? '')) ? String(v) : fail(422, `${label}: enter a valid date.`, { [name]: 'Not valid' }));

function readLines(db, given, old = []) {
  if (!Array.isArray(given) || !given.length) fail(422, 'Add at least one line.');
  if (given.length > 50) fail(422, 'At most 50 lines are allowed.');
  const known = new Map(old.filter((l) => l.task_id).map((l) => [l.task_id, l]));
  return given.map((l, i) => {
    const n = `Line ${i + 1}`, description = text(l.description), kind = l.kind === 'reimbursement' ? 'reimbursement' : 'fee', amount = toPaise(l.amount, `${n} amount`);
    if (!description) fail(422, `${n}: enter a description.`);
    const linked = known.get(Number(l.task_id));
    const base = { kind, description, amount, task_id: linked?.task_id ?? null, service_id: linked?.service_id ?? null };
    if (kind === 'reimbursement') return { ...base, group_id: null, sac: '', rate: 0 };
    const group = db.get('SELECT id FROM service_groups WHERE id=?', Number(l.group_id)) ?? fail(422, `${n}: choose a service category.`);
    const sac = text(l.sac, 8), rate = Number(l.rate);
    if (!/^99\d{2}(\d{2})?$/.test(sac)) fail(422, `${n}: SAC must be 4 or 6 digits starting with 99.`);
    if (!RATES.includes(rate)) fail(422, `${n}: choose a GST rate.`);
    return { ...base, group_id: group.id, sac, rate };
  });
}

// ---------------------------------------------------------------- Quotes

/** Keeps a draft quote in step with its lead until someone edits or approves the quote. Runs inside the lead's save. */
export function syncQuote(db, leadId, userId) {
  const lead = db.get('SELECT * FROM leads WHERE id=?', leadId), quote = db.get("SELECT * FROM quotes WHERE lead_id=? AND status<>'Cancelled' ORDER BY id DESC", leadId);
  if (!lead.active || ['Won', 'Lost'].includes(lead.stage) || !lead.expected_fee || !lead.group_id || (quote && (quote.status !== 'Draft' || quote.edited))) return null;
  const group = db.get('SELECT * FROM service_groups WHERE id=?', lead.group_id), firm = db.get('SELECT * FROM firm');
  const t = totals([{ kind: 'fee', group_id: group.id, description: `${group.name} – professional services`, sac: group.sac || '9982', rate: 18, amount: Math.round(lead.expected_fee * 100) }], true);
  const row = { name: lead.name, contact_name: lead.contact_name, email: lead.email, branch_id: lead.branch_id, lines: JSON.stringify(t.lines), taxable: t.taxable, round_off: t.round_off, total: t.total };
  if (quote) { db.update('quotes', quote.id, row); return null; }
  const date = today(), { fy, seq, number } = nextNumber(db, 'quote', date);
  db.insert('quotes', { ...row, quote_no: number, fy, seq, date, valid_until: addDays(date, firm?.quote_days || 15), lead_id: leadId, status: 'Draft', created_by: userId, created_at: now() });
  return `Quotation ${number} prepared for approval.`;
}

const readQuote = (q) => ({ ...q, lines: json(q.lines), expired: q.status === 'Sent' && q.valid_until < today() });
export function listQuotes(db, u) {
  allow(u);
  return db.all(`SELECT q.*, (SELECT status FROM mail_log m WHERE m.kind='quote' AND m.person_id=q.id ORDER BY m.id DESC LIMIT 1) AS mail FROM quotes q WHERE ${branchFilter(db, u, 'q.branch_id')} ORDER BY q.id DESC`)
    .map(({ snapshot, ...q }) => readQuote(q));
}

export function updateQuote(db, u, id, body) {
  const q = find(db, u, 'quotes', id, 'Quotation');
  if (q.status !== 'Draft') fail(409, 'Only a draft can be changed.');
  const email = text(body.email, 200), valid = day(body.valid_until, 'Valid until', 'valid_until'), name = text(body.name, 200);
  if (!name) fail(422, 'Name is required.', { name: 'Required' });
  if (email && !EMAIL.test(email)) fail(422, 'Enter a valid email address.', { email: 'Not valid' });
  const t = totals(readLines(db, body.lines), true);
  db.update('quotes', id, { name, contact_name: text(body.contact_name, 200), email, address: text(body.address), valid_until: valid, lines: JSON.stringify(t.lines), taxable: t.taxable, round_off: t.round_off, total: t.total, edited: 1 });
  db.audit(u.id, 'quotes', id, 'updated');
  return { ok: true };
}

/** One click: dates, freezes and emails the quotation, and moves the lead on. */
export function approveQuote(db, u, id) {
  const q = find(db, u, 'quotes', id, 'Quotation');
  if (q.status !== 'Draft') fail(409, 'This quotation is already approved.');
  if (!q.email) fail(422, 'Add an email address to the quotation first.');
  if (!q.total) fail(422, 'Enter the fee first.');
  const firm = readyFirm(db), date = today();
  if (q.valid_until < date) fail(422, 'The "valid until" date has passed. Edit the quotation first.');
  return db.tx(() => {
    db.update('quotes', id, { status: 'Sent', approved_by: u.id, approved_at: now(), snapshot: freeze(firm) });
    const lead = db.get('SELECT * FROM leads WHERE id=?', q.lead_id);
    if (['New', 'Contacted'].includes(lead?.stage)) db.update('leads', lead.id, { stage: 'Proposal Sent' });
    db.audit(u.id, 'quotes', id, 'approved');
    return { ok: true, mail: queueDocument(db, 'quote', id, q.contact_name || q.name, q.email) };
  });
}

/** Accepted: the lead is won and becomes a client (or is linked to an existing one). */
export function decideQuote(db, u, id, body) {
  const q = find(db, u, 'quotes', id, 'Quotation');
  if (q.status !== 'Sent') fail(409, 'Only a sent quotation can be accepted or declined.');
  const lead = db.get('SELECT * FROM leads WHERE id=?', q.lead_id);
  return db.tx(() => {
    if (body.decision !== 'accept') {
      db.update('quotes', id, { status: 'Declined' });
      if (lead) db.update('leads', lead.id, { stage: 'Lost', closed_on: today() });
      db.audit(u.id, 'quotes', id, 'declined');
      return { ok: true };
    }
    let clientId = Number(body.client_id) || null, mail = null;
    if (clientId) { if (!db.get(`SELECT 1 FROM clients WHERE id=? AND ${branchFilter(db, u, 'branch_id')}`, clientId)) fail(422, 'Choose a client you manage.'); }
    else ({ id: clientId, mail } = saveRecord(db, u, 'clients', null, { legal_name: q.name, entity_type: body.entity_type, contact_name: q.contact_name, contact_email: q.email, contact_phone: lead?.phone,
      address: q.address, branch_id: q.branch_id, risk: 'Low', status: 'Active', engagement: 'Signed', onboarded_on: today() }, { inTransaction: true }));
    db.update('quotes', id, { status: 'Accepted', client_id: clientId });
    if (lead) db.update('leads', lead.id, { stage: 'Won', closed_on: today() });
    db.audit(u.id, 'quotes', id, 'accepted', { client: clientId });
    return { ok: true, mail };
  });
}

/** A fresh draft copied from a sent, expired or declined quotation, for changed fees. */
export function reviseQuote(db, u, id) {
  const q = find(db, u, 'quotes', id, 'Quotation');
  if (!['Sent', 'Declined'].includes(q.status)) fail(409, 'Only a sent or declined quotation can be revised.');
  return db.tx(() => {
    const date = today(), { fy, seq, number } = nextNumber(db, 'quote', date), { id: _, snapshot, approved_by, approved_at, client_id, ...copy } = q;
    db.update('quotes', id, { status: 'Cancelled' });
    const made = db.insert('quotes', { ...copy, quote_no: number, fy, seq, date, valid_until: addDays(date, db.get('SELECT quote_days AS n FROM firm')?.n || 15), status: 'Draft', edited: 1, created_by: u.id, created_at: now() });
    if (q.status === 'Declined') db.run("UPDATE leads SET stage='Negotiation', closed_on=NULL WHERE id=?", q.lead_id);
    db.audit(u.id, 'quotes', made, 'revised', { from: q.quote_no });
    return { id: made, quote_no: number };
  });
}

// ---------------------------------------------------------------- Work to bill and invoices

const CREDITED = `(SELECT COALESCE(SUM(n.total),0) FROM credit_notes n WHERE n.invoice_id=v.id AND n.status='Final')`;
/** Everything that settles an invoice (alias v): money with TDS, advances used and credit notes. */
export const PAID = `((SELECT COALESCE(SUM(a.amount+a.tds),0) FROM receipt_allocations a JOIN receipts r ON r.id=a.receipt_id WHERE a.invoice_id=v.id AND r.status='Final')
  + (SELECT COALESCE(SUM(x.amount),0) FROM advance_uses x JOIN receipts r ON r.id=x.receipt_id WHERE x.invoice_id=v.id AND r.status='Final') + ${CREDITED})`;
const paymentState = (v, d = today()) => (v.status !== 'Final' ? v.status : v.credited >= v.total ? 'Credited' : v.paid >= v.total ? 'Paid' : v.paid > 0 ? 'Part paid' : v.due_date < d ? 'Overdue' : 'Unpaid');

/** Completed assignments with their bill status: Pending, Draft bill, Bill made, Completed (paid) or Not billable. */
export function billableWork(db, u) {
  allow(u);
  return db.all(`SELECT t.id, t.title, t.completed_on, t.client_id, t.not_billable, COALESCE(NULLIF(c.trade_name,''),c.legal_name) AS client, s.name AS service, g.name AS category, p.name AS period, y.name AS fy,
      v.id AS invoice_id, v.invoice_no, v.status, v.total, v.due_date, ${PAID} AS paid
    FROM tasks t JOIN clients c ON c.id=t.client_id JOIN services s ON s.id=t.service_id JOIN service_groups g ON g.id=s.group_id JOIN financial_years y ON y.id=t.fy_id
    LEFT JOIN periods p ON p.id=t.period_id LEFT JOIN invoice_tasks i ON i.task_id=t.id LEFT JOIN invoices v ON v.id=i.invoice_id
    WHERE t.status='Completed' AND ${branchFilter(db, u, 't.branch_id')} ORDER BY t.completed_on DESC, t.id DESC`)
    .map((t) => ({ id: t.id, title: t.title, completed_on: t.completed_on, client_id: t.client_id, client: t.client, service: t.service, category: t.category, period: t.period ?? t.fy, invoice_id: t.invoice_id, invoice_no: t.invoice_no,
      bill: t.invoice_id ? (t.status === 'Draft' ? 'Draft bill' : t.paid >= t.total ? 'Completed' : 'Bill made') : t.not_billable ? 'Not billable' : 'Pending' }));
}

export function setBillable(db, u, id, body) {
  find(db, u, 'tasks', id, 'Assignment');
  if (db.get('SELECT 1 FROM invoice_tasks WHERE task_id=?', id)) fail(409, 'This work is already on an invoice.');
  db.update('tasks', id, { not_billable: body.billable ? 0 : 1 });
  db.audit(u.id, 'tasks', id, body.billable ? 'marked billable' : 'marked not billable');
  return { ok: true };
}

function suggestedFee(db, clientId, serviceId, groupId) {
  for (const v of db.all("SELECT lines FROM invoices WHERE client_id=? AND status='Final' ORDER BY id DESC LIMIT 20", clientId)) { const l = json(v.lines).find((x) => x.service_id === serviceId); if (l) return l.amount; }
  const q = db.get("SELECT lines FROM quotes WHERE client_id=? AND status='Accepted' ORDER BY id DESC", clientId);
  return json(q?.lines).find((l) => l.group_id === groupId)?.amount ?? 0;
}

/** Writes a draft invoice. Runs inside the caller's transaction. */
export function draftInvoice(db, clientId, branchId, given, userId, date) {
  const client = db.get('SELECT * FROM clients WHERE id=?', clientId), firm = firmOf(db), gstin = json(client.gstins)[0] ?? null;
  const pos = gstin?.slice(0, 2) ?? stateCode(client.state) ?? firm.gstin?.slice(0, 2) ?? '33';
  const { lines, ...sums } = totals(given, pos === firm.gstin?.slice(0, 2));
  const id = db.insert('invoices', { date, due_date: addDays(date, firm.payment_days || 15), client_id: client.id, branch_id: branchId, client_gstin: gstin, pos_code: pos, lines: JSON.stringify(lines), ...sums, status: 'Draft', created_by: userId, created_at: now() });
  db.audit(userId, 'invoices', id, 'created');
  return id;
}

export function createInvoice(db, u, body) {
  allow(u);
  const ids = [...new Set((Array.isArray(body.task_ids) ? body.task_ids : []).map(Number))];
  if (!ids.length || ids.length > 50) fail(422, 'Choose the completed work to bill.');
  return db.tx(() => {
    const tasks = ids.map((id) => db.get(`SELECT t.*, s.name AS service, s.group_id, g.sac, p.name AS period, y.name AS fy FROM tasks t JOIN services s ON s.id=t.service_id JOIN service_groups g ON g.id=s.group_id
      JOIN financial_years y ON y.id=t.fy_id LEFT JOIN periods p ON p.id=t.period_id WHERE t.id=? AND t.status='Completed' AND ${branchFilter(db, u, 't.branch_id')}`, id) ?? fail(404, 'Some of that work is not available to bill.'));
    if (new Set(tasks.map((t) => `${t.client_id}/${t.branch_id}`)).size > 1) fail(422, 'Choose work of one client and branch for each invoice.');
    if (ids.some((id) => db.get('SELECT 1 FROM invoice_tasks WHERE task_id=?', id))) fail(409, 'Some of that work is already on an invoice.');
    const lines = tasks.map((k) => ({ kind: 'fee', task_id: k.id, service_id: k.service_id, group_id: k.group_id, sac: k.sac || '9982', rate: 18, amount: suggestedFee(db, k.client_id, k.service_id, k.group_id),
      description: `${k.title}${k.title.includes(k.service) ? '' : ` (${k.service})`} – ${k.period ? `${k.period}, ` : ''}${k.fy}` }));
    const id = draftInvoice(db, tasks[0].client_id, tasks[0].branch_id, lines, u.id, today());
    for (const k of ids) { db.insert('invoice_tasks', { task_id: k, invoice_id: id }); db.update('tasks', k, { not_billable: 0 }); }
    return { id };
  });
}

const readInvoice = ({ snapshot, ...v }) => ({ ...v, lines: json(v.lines), outstanding: v.status === 'Final' ? Math.max(0, v.total - v.paid) : 0, excess: v.status === 'Final' ? Math.max(0, v.paid - v.total) : 0, state: paymentState(v) });
export function listInvoices(db, u, q = {}) {
  allow(u);
  const rows = db.all(`SELECT v.*, COALESCE(NULLIF(c.trade_name,''),c.legal_name) AS client, c.contact_email AS email, c.contact_phone AS phone, c.gstins, ${PAID} AS paid, ${CREDITED} AS credited,
      EXISTS(SELECT 1 FROM receipt_allocations a JOIN receipts r ON r.id=a.receipt_id WHERE a.invoice_id=v.id AND r.status='Final') OR EXISTS(SELECT 1 FROM credit_notes n WHERE n.invoice_id=v.id AND n.status='Final') AS locked,
      (SELECT status FROM mail_log m WHERE m.kind IN ('invoice','reminder') AND m.person_id=v.id ORDER BY m.id DESC LIMIT 1) AS mail
    FROM invoices v JOIN clients c ON c.id=v.client_id WHERE ${branchFilter(db, u, 'v.branch_id')} ORDER BY (v.status='Draft') DESC, v.date DESC, v.id DESC`);
  return rows.map((v) => ({ ...readInvoice(v), gstins: json(v.gstins) }))
    .filter((v) => (!q.from || v.date >= q.from) && (!q.to || v.date <= q.to) && (!q.client || v.client_id === Number(q.client)) && (!q.state || (q.state === 'Outstanding' ? v.outstanding > 0 : v.state === q.state)));
}

export function updateInvoice(db, u, id, body) {
  const v = find(db, u, 'invoices', id, 'Invoice');
  if (v.status !== 'Draft') fail(409, 'A finalised invoice cannot be changed. Cancel it and make a new one.');
  const firm = firmOf(db), client = db.get('SELECT gstins FROM clients WHERE id=?', v.client_id), gstin = text(body.client_gstin, 15) || null, pos = String(body.pos_code ?? '');
  if (gstin && !json(client.gstins).includes(gstin)) fail(422, 'Choose one of the client’s GSTINs.', { client_gstin: 'Not on the client record' });
  if (!STATES[pos]) fail(422, 'Choose the place of supply.', { pos_code: 'Required' });
  const date = day(body.date, 'Invoice date', 'date'), due = day(body.due_date, 'Due date', 'due_date');
  if (due < date) fail(422, 'Due date is before the invoice date.', { due_date: 'Before invoice date' });
  const { lines, ...sums } = totals(readLines(db, body.lines, json(v.lines)), pos === firm.gstin?.slice(0, 2));
  db.tx(() => {
    db.update('invoices', id, { date, due_date: due, client_gstin: gstin, pos_code: pos, notes: text(body.notes), lines: JSON.stringify(lines), ...sums });
    const kept = lines.map((l) => l.task_id).filter(Boolean);
    db.run(`DELETE FROM invoice_tasks WHERE invoice_id=? AND task_id NOT IN (${kept.map(Number).join(',') || '0'})`, id);
    db.audit(u.id, 'invoices', id, 'updated');
  });
  return { ok: true };
}

export function deleteDraft(db, u, id) {
  const v = find(db, u, 'invoices', id, 'Invoice');
  if (v.status !== 'Draft') fail(409, 'A finalised invoice cannot be deleted. Cancel it instead.');
  db.tx(() => { db.run('DELETE FROM invoice_tasks WHERE invoice_id=?', id); db.run('DELETE FROM invoices WHERE id=?', id); db.audit(u.id, 'invoices', id, 'draft deleted'); });
  return { ok: true };
}

export function finaliseInvoice(db, u, id) {
  const v = find(db, u, 'invoices', id, 'Invoice');
  if (v.status !== 'Draft') fail(409, 'This invoice is already finalised.');
  const firm = readyFirm(db), client = db.get('SELECT * FROM clients WHERE id=?', v.client_id), lines = json(v.lines);
  if (lines.some((l) => !l.amount)) fail(422, 'Every line needs an amount. Edit the draft first.');
  if (v.client_gstin && !client.address) fail(422, 'Add the client’s address first. A tax invoice to a registered client must show it.');
  if (v.date > today()) fail(422, 'The invoice date is in the future.');
  const { lines: taxed, ...sums } = totals(lines, v.pos_code === firm.gstin.slice(0, 2));
  return db.tx(() => {
    const latest = db.get('SELECT MAX(date) AS d FROM invoices WHERE fy=?', fyOf(v.date)).d;
    if (latest && v.date < latest) fail(422, `An invoice dated ${latest.split('-').reverse().join('-')} already exists. Use that date or later so numbers stay in date order.`);
    const { fy, seq, number } = nextNumber(db, 'invoice', v.date);
    db.update('invoices', id, { invoice_no: number, fy, seq, lines: JSON.stringify(taxed), ...sums, status: 'Final', finalised_by: u.id, finalised_at: now(), snapshot: freeze(firm, client) });
    const advance = applyAdvances(db, db.get('SELECT * FROM invoices WHERE id=?', id), v.date);
    if (advance) db.update('invoices', id, { snapshot: JSON.stringify({ ...JSON.parse(freeze(firm, client)), advance }) });
    db.audit(u.id, 'invoices', id, 'finalised', { number });
    return { invoice_no: number, advance, mail: queueDocument(db, 'invoice', id, client.contact_name || client.legal_name, client.contact_email), noEmail: !client.contact_email };
  });
}

export function cancelInvoice(db, u, id, body) {
  const v = find(db, u, 'invoices', id, 'Invoice'), reason = text(body.reason, 300);
  if (v.status !== 'Final') fail(409, 'Only a finalised invoice can be cancelled.');
  if (reason.length < 5) fail(422, 'Give a reason.', { reason: 'Required' });
  if (db.get("SELECT 1 FROM receipt_allocations a JOIN receipts r ON r.id=a.receipt_id WHERE a.invoice_id=? AND r.status='Final'", id)) fail(409, 'Money has been received against this invoice. Cancel the receipt first.');
  if (db.get("SELECT 1 FROM credit_notes WHERE invoice_id=? AND status='Final'", id)) fail(409, 'This invoice has a credit note. Cancel the credit note first.');
  const inTally = !!v.tally_at || !!db.get('SELECT 1 FROM advance_uses WHERE invoice_id=? AND tally_at IS NOT NULL', id);
  db.tx(() => {
    db.update('invoices', id, { status: 'Cancelled', cancel_reason: reason });
    db.run('DELETE FROM invoice_tasks WHERE invoice_id=?', id);
    db.run('DELETE FROM advance_uses WHERE invoice_id=?', id); // the advance is free to use again
    db.audit(u.id, 'invoices', id, 'cancelled', { reason });
  });
  return { ok: true, inTally };
}

export function setReminders(db, u, id, body) {
  find(db, u, 'invoices', id, 'Invoice');
  db.update('invoices', id, { reminder_off: body.on ? 0 : 1 });
  db.audit(u.id, 'invoices', id, body.on ? 'reminders on' : 'reminders off');
  return { ok: true };
}

// ---------------------------------------------------------------- Receipts

const allocationsOf = (db, id) => db.all('SELECT a.invoice_id, a.amount, a.tds, v.invoice_no, v.date AS invoice_date, v.total AS invoice_total FROM receipt_allocations a JOIN invoices v ON v.id=a.invoice_id WHERE a.receipt_id=? ORDER BY v.id', id);
export function listReceipts(db, u, q = {}) {
  allow(u);
  return db.all(`SELECT r.*, COALESCE(NULLIF(c.trade_name,''),c.legal_name) AS client, c.contact_phone AS phone, (SELECT status FROM mail_log m WHERE m.kind='receipt' AND m.person_id=r.id ORDER BY m.id DESC LIMIT 1) AS mail
    FROM receipts r JOIN clients c ON c.id=r.client_id WHERE ${branchFilter(db, u, 'r.branch_id')} ORDER BY r.date DESC, r.id DESC`)
    .filter((r) => (!q.from || r.date >= q.from) && (!q.to || r.date <= q.to) && (!q.client || r.client_id === Number(q.client)))
    .map(({ snapshot, ...r }) => {
      const uses = r.advance ? db.all('SELECT x.*, v.invoice_no FROM advance_uses x JOIN invoices v ON v.id=x.invoice_id WHERE x.receipt_id=? ORDER BY x.id', r.id) : [];
      return { ...r, advance_tax: json(r.advance_tax, null), allocations: allocationsOf(db, r.id), uses, unused: r.status === 'Final' ? r.advance - uses.reduce((n, x) => n + x.amount, 0) : 0 };
    });
}

/** Saves the payment, numbers the receipt and emails it, all in one step. */
export function createReceipt(db, u, body) {
  allow(u);
  const date = day(body.date, 'Date', 'date'), mode = String(body.mode ?? ''), reference = text(body.reference, 100);
  if (date > today()) fail(422, 'The date is in the future.', { date: 'In the future' });
  if (!RECEIPT_MODES.includes(mode)) fail(422, 'Choose how the money was received.', { mode: 'Required' });
  const given = (Array.isArray(body.allocations) ? body.allocations : []).map((a) => ({ id: Number(a.invoice_id), amount: toPaise(a.amount, 'Amount'), tds: toPaise(a.tds, 'TDS') })).filter((a) => a.amount || a.tds);
  if (!given.length) fail(422, 'Enter the amount received.');
  if (new Set(given.map((a) => a.id)).size !== given.length) fail(422, 'An invoice is listed twice.');
  return db.tx(() => {
    const invoices = given.map((a) => {
      const v = { ...find(db, u, 'invoices', a.id, 'Invoice'), paid: db.get(`SELECT ${PAID} AS n FROM invoices v WHERE v.id=?`, a.id).n };
      if (v.status !== 'Final') fail(409, 'Money can be received only against a finalised invoice.');
      if (date < v.date) fail(422, `The date is before invoice ${v.invoice_no}.`, { date: 'Before the invoice' });
      if (a.amount + a.tds > v.total - v.paid) fail(422, `Amount plus TDS is more than the balance on ${v.invoice_no}.`);
      if (a.tds > v.taxable) fail(422, `TDS on ${v.invoice_no} is more than its taxable value.`);
      return v;
    });
    if (new Set(invoices.map((v) => `${v.client_id}/${v.branch_id}`)).size > 1) fail(422, 'One receipt can cover invoices of one client and branch.');
    const client = db.get('SELECT * FROM clients WHERE id=?', invoices[0].client_id), { fy, seq, number } = nextNumber(db, 'receipt', date), sum = (k) => given.reduce((n, a) => n + a[k], 0);
    const id = db.insert('receipts', { receipt_no: number, fy, seq, date, client_id: client.id, branch_id: invoices[0].branch_id, mode, reference, amount: sum('amount'), tds: sum('tds'), status: 'Final', created_by: u.id, created_at: now(), snapshot: freeze(firmOf(db), client) });
    for (const a of given) db.insert('receipt_allocations', { receipt_id: id, invoice_id: a.id, amount: a.amount, tds: a.tds });
    db.audit(u.id, 'receipts', id, 'created', { number });
    return { id, receipt_no: number, mail: sum('amount') ? queueDocument(db, 'receipt', id, client.contact_name || client.legal_name, client.contact_email) : null };
  });
}

export function cancelReceipt(db, u, id, body) {
  const r = find(db, u, 'receipts', id, 'Receipt'), reason = text(body.reason, 300);
  if (r.status !== 'Final') fail(409, 'This receipt is already cancelled.');
  if (reason.length < 5) fail(422, 'Give a reason.', { reason: 'Required' });
  db.tx(() => { db.update('receipts', id, { status: 'Cancelled', cancel_reason: reason }); db.audit(u.id, 'receipts', id, 'cancelled', { reason }); });
  return { ok: true, inTally: !!r.tally_at || !!db.get('SELECT 1 FROM advance_uses WHERE receipt_id=? AND tally_at IS NOT NULL', id) };
}

// ---------------------------------------------------------------- Documents, email, exports

const TABLES = { quote: ['quotes', 'Quotation', 'quote_no'], invoice: ['invoices', 'Invoice', 'invoice_no'], receipt: ['receipts', 'Receipt', 'receipt_no'], credit: ['credit_notes', 'Credit note', 'note_no'] };
function render(db, kind, row) {
  const kept = json(row.snapshot, {}), firm = kept.firm ? { ...kept.firm, logo: db.meta('firm_logo') ?? '' } : firmOf(db);
  if (kind === 'quote') return quoteHtml({ ...row, lines: json(row.lines) }, firm);
  const client = kept.client ?? db.get('SELECT * FROM clients WHERE id=?', row.client_id);
  if (kind === 'credit') { const v = db.get('SELECT invoice_no, date AS invoice_date, client_gstin, pos_code FROM invoices WHERE id=?', row.invoice_id); return creditHtml({ ...row, ...v, lines: json(row.lines) }, firm, client); }
  if (kind === 'receipt' && row.advance) return advanceHtml({ ...row, advance_tax: json(row.advance_tax, {}) }, firm, client);
  return kind === 'invoice' ? invoiceHtml({ ...row, lines: json(row.lines), advance: kept.advance ?? 0 }, firm, client) : receiptHtml({ ...row, allocations: allocationsOf(db, row.id) }, firm, client);
}
export function documentFor(db, u, kind, id) {
  const [table, label, number] = TABLES[Object.hasOwn(TABLES, kind) ? kind : ''] ?? fail(404, 'Not found.');
  const row = find(db, u, table, id, label);
  return { html: render(db, kind, row), name: (row[number] || `draft-${kind}-${id}`).replaceAll('/', '-') };
}

/** What the mailer needs for a queued document, or null if it should no longer go. */
export function documentMail(db, kind, id) {
  const type = kind === 'reminder' ? 'invoice' : kind, [table, , number] = TABLES[type], row = db.get(`SELECT * FROM ${table} WHERE id=?`, id);
  if (!row || row.status === 'Cancelled' || row.status === 'Draft') return null;
  const outstanding = type === 'invoice' ? row.total - db.get(`SELECT ${PAID} AS n FROM invoices v WHERE v.id=?`, id).n : 0;
  if (kind === 'reminder' && outstanding <= 0) return null;
  return { number: row[number], date: row.date, due: row.due_date ?? row.valid_until, total: kind === 'reminder' ? outstanding : row.advance ? row.amount : row.total ?? row.amount, html: render(db, type, row), firm: json(row.snapshot, {}).firm ?? firmOf(db) };
}

export function resend(db, u, kind, id) {
  const [table, label] = TABLES[Object.hasOwn(TABLES, kind) ? kind : ''] ?? fail(404, 'Not found.'), row = find(db, u, table, id, label);
  if (['Draft', 'Cancelled'].includes(row.status)) fail(409, 'Drafts and cancelled documents are not emailed.');
  const client = kind === 'quote' ? { contact_name: row.contact_name, legal_name: row.name, contact_email: row.email } : db.get('SELECT * FROM clients WHERE id=?', row.client_id);
  if (!client.contact_email) fail(422, 'Add a contact email to the client first.');
  if (db.get("SELECT 1 FROM mail_log WHERE kind=? AND person_id=? AND status IN ('Queued','Sending')", kind, id)) fail(409, 'This is already waiting to be sent.');
  db.audit(u.id, table, id, 'emailed again');
  return { ok: true, mail: queueDocument(db, kind, id, client.contact_name || client.legal_name, client.contact_email, true) };
}

/** A ready-typed WhatsApp message. The person presses Send in WhatsApp; this app sends nothing there itself. */
export function whatsapp(db, u, kind, id) {
  const type = kind === 'reminder' ? 'invoice' : kind, [table, label] = TABLES[Object.hasOwn(TABLES, type) ? type : ''] ?? fail(404, 'Not found.'), row = find(db, u, table, id, label), d = documentMail(db, kind, id);
  if (!d) fail(409, kind === 'reminder' ? 'Nothing is due on this invoice.' : 'Drafts and cancelled documents are not sent.');
  const person = kind === 'quote' ? { name: row.contact_name || row.name, phone: db.get('SELECT phone FROM leads WHERE id=?', row.lead_id)?.phone } : db.get('SELECT COALESCE(contact_name,legal_name) AS name, contact_phone AS phone FROM clients WHERE id=?', row.client_id);
  let phone = String(person.phone ?? '').replace(/\D/g, '').replace(/^0+/, '');
  if (/^[6-9]\d{9}$/.test(phone)) phone = '91' + phone;
  if (!/^[1-9]\d{10,14}$/.test(phone) || (phone.startsWith('91') && !/^91[6-9]\d{9}$/.test(phone))) fail(422, `Add a valid mobile number to the ${kind === 'quote' ? 'lead' : 'client'} first.`);
  const date = (x) => x.split('-').reverse().join('-'), amount = `Rs. ${rupees(d.total)}`;
  const body = { quote: () => `Please find our quotation ${d.number} for ${amount} including GST, valid until ${date(d.due)}.`, invoice: () => `Please find our invoice ${d.number} for ${amount}, due on ${date(d.due)}.`,
    reminder: () => `A gentle reminder that ${amount} is due on our invoice ${d.number} (due date ${date(d.due)}). Please ignore this if already paid.`, receipt: () => `We have received ${amount} with thanks. Receipt no. ${d.number}.`,
    credit: () => `Please find our credit note ${d.number} for ${amount}.` }[kind]();
  db.audit(u.id, table, id, 'whatsapp opened', { kind });
  return { url: `https://wa.me/${phone}?text=${encodeURIComponent(`Dear ${person.name},\n\n${body}\n\nRegards,\nTeam ${d.firm.name}`)}` };
}

/** First reminder 3 days after the due date, then every 15 days, three at most. */
export function queueReminders(db, date) {
  for (const v of db.all(`SELECT v.*, ${PAID} AS paid, c.contact_email, c.contact_name, c.legal_name FROM invoices v JOIN clients c ON c.id=v.client_id
    WHERE v.status='Final' AND v.reminder_off=0 AND v.reminders<${REMIND_MAX} AND v.due_date<=? AND c.contact_email IS NOT NULL`, addDays(date, -REMIND_AFTER))) {
    if (v.paid >= v.total || (v.last_reminder && v.last_reminder > addDays(date, -REMIND_EVERY))) continue;
    if (queueDocument(db, 'reminder', v.id, v.contact_name || v.legal_name, v.contact_email)) db.update('invoices', v.id, { reminders: v.reminders + 1, last_reminder: date });
  }
}

export function summary(db, u) {
  const invoices = listInvoices(db, u), month = today().slice(0, 7), firm = db.get('SELECT * FROM firm') ?? {}, sum = (rows, k) => rows.reduce((n, r) => n + r[k], 0);
  return {
    pending: billableWork(db, u).filter((t) => t.bill === 'Pending').length, drafts: invoices.filter((v) => v.status === 'Draft').length, quotes: listQuotes(db, u).filter((q) => q.status === 'Draft').length,
    outstanding: sum(invoices, 'outstanding'), overdue: sum(invoices.filter((v) => v.due_date < today()), 'outstanding'), received: sum(listReceipts(db, u).filter((r) => r.status === 'Final' && r.date.startsWith(month)), 'amount'),
    missing: [['gstin', 'GSTIN'], ['address', 'address'], ['bank_account_no', 'bank details'], ['email', 'email'], ['phone', 'phone']].filter(([k]) => !firm[k]).map(([, l]) => l),
    states: STATE_LIST, rates: RATES, modes: RECEIPT_MODES, sac: Object.fromEntries(db.all('SELECT id,sac FROM service_groups').map((g) => [g.id, g.sac || '9982'])), firmState: firm.gstin?.slice(0, 2) ?? '', series: seriesList(db), advances: unusedAdvances(db, u), heads: db.all('SELECT id,name,active FROM expense_heads ORDER BY name'), owner: can.administer(u), payroll: can.administer(u) ? payrollSettings(db) : null,
    tally: tallySettings(db), logo: !!db.meta('firm_logo'),
  };
}

const money = (paise) => paise / 100;
export function exportBills(db, u, q) {
  const credits = listCredits(db, u, q), expenses = listExpenses(db, u, q), invoices = listInvoices(db, u, q).filter((v) => v.status !== 'Draft'), receipts = listReceipts(db, u, q), wide = (label, width = 14, extra = {}) => ({ label, width, ...extra });
  return { name: 'invoices-and-receipts', xlsx: writeXlsx([
    { name: 'Invoices', columns: [wide('Invoice No', 18), wide('Date', 13, { date: true }), wide('Client', 32), wide('GSTIN', 19), wide('Place of supply', 18), wide('Taxable'), wide('CGST'), wide('SGST'), wide('IGST'), wide('Reimbursement'), wide('Round off'), wide('Total'), wide('Settled'), wide('Balance'), wide('Due', 13, { date: true }), wide('Status')],
      rows: invoices.map((v) => [v.invoice_no, v.date, v.client, v.client_gstin, STATES[v.pos_code], ...[v.taxable, v.cgst, v.sgst, v.igst, v.reimbursement, v.round_off, v.total, v.paid, v.outstanding].map(money), v.due_date, v.state]) },
    { name: 'Receipts', columns: [wide('Receipt No', 18), wide('Date', 13, { date: true }), wide('Client', 32), wide('Mode'), wide('Reference', 20), wide('Received'), wide('TDS'), wide('Against invoices', 34), wide('Status')],
      rows: receipts.map((r) => [r.receipt_no, r.date, r.client, r.mode, r.reference, money(r.amount), money(r.tds), [...r.allocations, ...r.uses].map((a) => a.invoice_no).join(', '), r.status]) },
    { name: 'Advances', columns: [wide('Receipt No', 18), wide('Date', 13, { date: true }), wide('Client', 32), wide('Place of supply', 18), wide('Advance'), wide('GST rate %'), wide('Taxable'), wide('CGST'), wide('SGST'), wide('IGST'), wide('Used'), wide('Unused')],
      rows: receipts.filter((r) => r.advance && r.status === 'Final').map((r) => [r.receipt_no, r.date, r.client, STATES[r.pos_code], money(r.advance), r.advance_tax.rate, ...['taxable', 'cgst', 'sgst', 'igst'].map((k) => money(r.advance_tax[k])), money(r.advance - r.unused), money(r.unused)]) },
    { name: 'Credit notes', columns: [wide('Credit Note No', 18), wide('Date', 13, { date: true }), wide('Against invoice', 18), wide('Invoice date', 13, { date: true }), wide('Client', 32), wide('GSTIN', 19), wide('Reason', 24), wide('Taxable'), wide('CGST'), wide('SGST'), wide('IGST'), wide('Total'), wide('Status')],
      rows: credits.map((n) => [n.note_no, n.date, n.invoice_no, n.invoice_date, n.client, n.client_gstin, n.reason, ...[n.taxable, n.cgst, n.sgst, n.igst, n.total].map(money), n.status]) },
    { name: 'Expenses', columns: [wide('Voucher No', 18), wide('Date', 13, { date: true }), wide('Branch', 18), wide('Category', 28), wide('Paid to', 28), wide('Details', 34), wide('Amount'), wide('CGST'), wide('SGST'), wide('IGST'), wide('TDS'), wide('Paid'), wide('Mode'), wide('Status')],
      rows: expenses.map((e) => [e.voucher_no, e.date, e.branch, e.head, e.paid_to, e.description, ...[e.amount, e.cgst, e.sgst, e.igst, e.tds, e.paid].map(money), e.mode, e.status]) },
  ]) };
}

export function exportTally(db, u, body) {
  allow(u);
  const pick = (rows) => rows.filter((r) => r.status === 'Final' && (body.again || !r.tally_at));
  const range = { from: body.from, to: body.to };
  const within = (d) => (!range.from || d >= range.from) && (!range.to || d <= range.to);
  const uses = db.all(`SELECT x.*, r.receipt_no, r.client_id, v.invoice_no FROM advance_uses x JOIN receipts r ON r.id=x.receipt_id JOIN invoices v ON v.id=x.invoice_id WHERE r.status='Final' AND ${branchFilter(db, u, 'v.branch_id')}`).filter((x) => within(x.date) && (body.again || !x.tally_at));
  return buildTally(db, u, { invoices: pick(listInvoices(db, u, range)), receipts: pick(listReceipts(db, u, range)), credits: pick(listCredits(db, u, range)), uses, expenses: pick(listExpenses(db, u, range)),
    salaries: paidSalaries(db, u, range).filter((s) => body.again || !s.tally_at) });
}
/** How many finished entries have never gone into a Tally file. */
export function tallyWaiting(db, u) {
  const fresh = (rows) => rows.filter((r) => r.status !== 'Draft' && r.status !== 'Cancelled' && !r.tally_at).length;
  return { invoices: fresh(listInvoices(db, u)), receipts: fresh(listReceipts(db, u)), credits: fresh(listCredits(db, u)), expenses: fresh(listExpenses(db, u)), salaries: fresh(paidSalaries(db, u)) };
}
export { saveTallySettings, saveSeries };

export function saveLogo(db, u, body) {
  if (!can.administer(u)) fail(403, 'Only the Firm Owner can change the logo.');
  const data = String(body.jpeg ?? '');
  if (data && (!/^\/9j\/[A-Za-z0-9+/]+=*$/.test(data) || data.length > 200000)) fail(422, 'That picture could not be used.');
  db.setMeta('firm_logo', data);
  db.audit(u.id, 'firm', null, data ? 'logo changed' : 'logo removed');
  return { ok: true };
}
