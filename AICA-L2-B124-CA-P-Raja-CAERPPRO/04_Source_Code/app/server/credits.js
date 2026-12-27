// Credit notes against finalised invoices, and advances received before an invoice exists.
import { PAID, allow, branchFilter, day, find, firmOf, freeze, readyFirm, text } from './billing.js';
import { RATES, stateCode, toPaise, totals } from './gst.js';
import { nextNumber } from './series.js';
import { queueDocument } from './mail.js';
import { fail, json, now, today } from './util.js';

const RECEIPT_MODES = ['Bank transfer', 'UPI', 'Cheque', 'Cash', 'Card'];
export const CREDIT_REASONS = ['Fee reduced', 'Service not provided', 'Wrong amount billed', 'Wrong client or GSTIN', 'Discount after billing', 'Other'];
const TAXES = ['taxable', 'reimbursement', 'cgst', 'sgst', 'igst'];

// ---------------------------------------------------------------- Credit notes

const priorNotes = (db, invoiceId) => db.all("SELECT * FROM credit_notes WHERE invoice_id=? AND status='Final'", invoiceId);

/** What can still be credited on each line of an invoice, in paise. */
export function creditable(db, u, id) {
  const v = find(db, u, 'invoices', id, 'Invoice');
  if (v.status !== 'Final') fail(409, 'Only a finalised invoice can be credited.');
  const notes = priorNotes(db, id).flatMap((n) => json(n.lines));
  return { invoice_no: v.invoice_no, date: v.date, reasons: CREDIT_REASONS, lines: json(v.lines).map((l, index) => ({ index, description: l.description, kind: l.kind, rate: l.rate,
    left: l.amount - notes.filter((n) => n.index === index).reduce((s, n) => s + n.amount, 0) })) };
}

export function createCredit(db, u, id, body) {
  const v = find(db, u, 'invoices', id, 'Invoice'), left = creditable(db, u, id).lines, date = day(body.date, 'Date', 'date');
  if (date < v.date) fail(422, 'The date is before the invoice.', { date: 'Before the invoice' });
  if (date > today()) fail(422, 'The date is in the future.', { date: 'In the future' });
  if (!CREDIT_REASONS.includes(body.reason)) fail(422, 'Choose a reason.', { reason: 'Required' });
  const firm = readyFirm(db), client = db.get('SELECT * FROM clients WHERE id=?', v.client_id), given = new Map((Array.isArray(body.lines) ? body.lines : []).map((l) => [Number(l.index), toPaise(l.amount, 'Amount')]));
  const lines = json(v.lines).map((l, index) => ({ kind: l.kind, description: l.description, group_id: l.group_id, sac: l.sac, rate: l.rate, index, amount: given.get(index) ?? 0 })).filter((l) => l.amount);
  if (!lines.length) fail(422, 'Enter the amount to credit.');
  for (const l of lines) if (l.amount > left[l.index].left) fail(422, `"${l.description}": the credit is more than what is left on the invoice.`);
  // Tax follows the original invoice, whatever the firm's details say today.
  const intra = v.igst ? false : v.cgst ? true : v.pos_code === firm.gstin.slice(0, 2);
  const { lines: taxed, ...t } = totals(lines, intra), notes = priorNotes(db, id), spent = (k) => notes.reduce((n, x) => n + x[k], 0);
  // The last credit takes exactly what remains, so rounding never leaves a stray rupee behind.
  if (left.every((l) => l.left === (given.get(l.index) ?? 0))) { for (const k of [...TAXES, 'total', 'round_off']) t[k] = v[k] - spent(k); }
  else if (t.total > v.total - spent('total')) { const over = t.total - (v.total - spent('total')); t.total -= over; t.round_off -= over; }
  return db.tx(() => {
    const { fy, seq, number } = nextNumber(db, 'credit', date);
    const made = db.insert('credit_notes', { note_no: number, fy, seq, date, invoice_id: id, client_id: v.client_id, branch_id: v.branch_id, reason: body.reason, notes: text(body.notes), lines: JSON.stringify(taxed), ...t,
      status: 'Final', snapshot: freeze(firm, client), created_by: u.id, created_at: now() });
    // A fully credited invoice frees its work, so it can be billed again.
    if (t.total + spent('total') >= v.total) db.run('DELETE FROM invoice_tasks WHERE invoice_id=?', id);
    db.audit(u.id, 'credit_notes', made, 'created', { number, invoice: v.invoice_no });
    return { id: made, note_no: number, late: date > `20${v.fy.slice(3)}-11-30`, mail: queueDocument(db, 'credit', made, client.contact_name || client.legal_name, client.contact_email) };
  });
}

export function listCredits(db, u, q = {}) {
  allow(u);
  return db.all(`SELECT n.*, v.invoice_no, v.date AS invoice_date, v.client_gstin, v.pos_code, COALESCE(NULLIF(c.trade_name,''),c.legal_name) AS client, c.contact_phone AS phone,
      (SELECT status FROM mail_log m WHERE m.kind='credit' AND m.person_id=n.id ORDER BY m.id DESC LIMIT 1) AS mail
    FROM credit_notes n JOIN invoices v ON v.id=n.invoice_id JOIN clients c ON c.id=n.client_id WHERE ${branchFilter(db, u, 'n.branch_id')} ORDER BY n.date DESC, n.id DESC`)
    .filter((n) => (!q.from || n.date >= q.from) && (!q.to || n.date <= q.to) && (!q.client || n.client_id === Number(q.client))).map(({ snapshot, ...n }) => ({ ...n, lines: json(n.lines) }));
}

export function cancelCredit(db, u, id, body) {
  const n = find(db, u, 'credit_notes', id, 'Credit note'), reason = text(body.reason, 300);
  if (n.status !== 'Final') fail(409, 'This credit note is already cancelled.');
  if (reason.length < 5) fail(422, 'Give a reason.', { reason: 'Required' });
  const v = db.get('SELECT * FROM invoices WHERE id=?', n.invoice_id);
  db.tx(() => {
    db.update('credit_notes', id, { status: 'Cancelled', cancel_reason: reason });
    for (const l of json(v.lines)) if (l.task_id) db.run('INSERT OR IGNORE INTO invoice_tasks(task_id,invoice_id) VALUES(?,?)', l.task_id, v.id);
    db.audit(u.id, 'credit_notes', id, 'cancelled', { reason });
  });
  return { ok: true, inTally: !!n.tally_at };
}

// ---------------------------------------------------------------- Advances

const USED = '(SELECT COALESCE(SUM(x.amount),0) FROM advance_uses x WHERE x.receipt_id=r.id)';

/** GST is due on service advances when received, so the receipt voucher shows the tax inside the amount. */
export function createAdvance(db, u, body) {
  allow(u);
  const client = db.get(`SELECT * FROM clients c WHERE c.id=? AND ${branchFilter(db, u, 'c.branch_id')}`, Number(body.client_id)) ?? fail(422, 'Choose a client.', { client_id: 'Required' });
  const date = day(body.date, 'Date', 'date'), mode = String(body.mode ?? ''), rate = Number(body.rate ?? 18), firm = readyFirm(db);
  if (date > today()) fail(422, 'The date is in the future.', { date: 'In the future' });
  if (!RECEIPT_MODES.includes(mode)) fail(422, 'Choose how the money was received.', { mode: 'Required' });
  if (!RATES.includes(rate)) fail(422, 'Choose a GST rate.', { rate: 'Not valid' });
  const amount = toPaise(body.amount, 'Amount received', 'amount'), tds = toPaise(body.tds, 'TDS', 'tds'), gross = amount + tds;
  if (!amount) fail(422, 'Enter the amount received.', { amount: 'Required' });
  const pos = json(client.gstins)[0]?.slice(0, 2) ?? stateCode(client.state) ?? firm.gstin.slice(0, 2), intra = pos === firm.gstin.slice(0, 2), tax = gross - Math.round((gross * 100) / (100 + rate));
  const half = Math.round(tax / 2), split = intra ? { cgst: half, sgst: half, igst: 0 } : { cgst: 0, sgst: 0, igst: tax };
  return db.tx(() => {
    const { fy, seq, number } = nextNumber(db, 'receipt', date);
    const id = db.insert('receipts', { receipt_no: number, fy, seq, date, client_id: client.id, branch_id: client.branch_id, mode, reference: text(body.reference, 100), amount, tds, advance: gross, purpose: text(body.purpose, 200), pos_code: pos,
      advance_tax: JSON.stringify({ rate, taxable: gross - split.cgst - split.sgst - split.igst, ...split }), status: 'Final', created_by: u.id, created_at: now(), snapshot: freeze(firmOf(db), client) });
    db.audit(u.id, 'receipts', id, 'advance received', { number });
    return { id, receipt_no: number, mail: queueDocument(db, 'receipt', id, client.contact_name || client.legal_name, client.contact_email) };
  });
}

export const unusedAdvances = (db, u) => db.all(`SELECT r.client_id, r.branch_id, SUM(r.advance-${USED}) AS unused FROM receipts r WHERE r.status='Final' AND r.advance>${USED} AND ${branchFilter(db, u, 'r.branch_id')} GROUP BY r.client_id, r.branch_id`);

/** Sets the client's oldest unused advances against an invoice. Runs inside the caller's transaction. */
export function applyAdvances(db, v, date) {
  let balance = v.total - db.get(`SELECT ${PAID} AS n FROM invoices v WHERE v.id=?`, v.id).n, applied = 0;
  for (const r of db.all(`SELECT r.id, r.advance-${USED} AS unused FROM receipts r WHERE r.client_id=? AND r.branch_id=? AND r.status='Final' AND r.advance>${USED} AND r.date<=? ORDER BY r.date, r.id`, v.client_id, v.branch_id, date)) {
    const amount = Math.min(balance, r.unused);
    if (amount <= 0) break;
    db.insert('advance_uses', { receipt_id: r.id, invoice_id: v.id, amount, date });
    balance -= amount; applied += amount;
  }
  return applied;
}

export function useAdvance(db, u, id) {
  const v = find(db, u, 'invoices', id, 'Invoice');
  if (v.status !== 'Final') fail(409, 'Finalise the invoice first.');
  const applied = db.tx(() => { const n = applyAdvances(db, v, today()); if (n) db.audit(u.id, 'invoices', id, 'advance used', { rupees: n / 100 }); return n; });
  return applied ? { ok: true, applied } : fail(422, 'There is no unused advance for this client, or nothing is due.');
}
