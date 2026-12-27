// Office expenses (owner and in-charge partners) and the monthly salary sheet (owner only).
// PF, ESI and professional tax are optional and off to begin with, as many firms are below the staff limits.
import { can } from './access.js';
import { allow, branchFilter, day, find, firmOf, text } from './billing.js';
import { payslipHtml } from './document.js';
import { toPaise } from './gst.js';
import { nextNumber } from './series.js';
import { fail, json, now, today } from './util.js';

const MODES = ['Bank transfer', 'UPI', 'Cheque', 'Cash', 'Card'];
const readMode = (v) => (MODES.includes(v) ? v : fail(422, 'Choose how it was paid.', { mode: 'Required' }));
const paidDate = (v, name) => { const d = day(v, 'Date', name); return d > today() ? fail(422, 'The date is in the future.', { [name]: 'In the future' }) : d; };

export function listExpenses(db, u, q = {}) {
  allow(u);
  return db.all(`SELECT e.*, h.name AS head, b.name AS branch FROM expenses e JOIN expense_heads h ON h.id=e.head_id JOIN branches b ON b.id=e.branch_id WHERE ${branchFilter(db, u, 'e.branch_id')} ORDER BY e.date DESC, e.id DESC`)
    .filter((e) => (!q.from || e.date >= q.from) && (!q.to || e.date <= q.to) && (!q.head || e.head_id === Number(q.head)));
}

export function createExpense(db, u, body) {
  allow(u);
  const date = paidDate(body.date, 'date'), head = db.get('SELECT id FROM expense_heads WHERE id=? AND active=1', Number(body.head_id)) ?? fail(422, 'Choose a category.', { head_id: 'Required' });
  const branch = db.get(`SELECT id FROM branches WHERE id=? AND ${branchFilter(db, u, 'id')}`, Number(body.branch_id)) ?? fail(422, 'Choose a branch you manage.', { branch_id: 'Required' });
  const money = Object.fromEntries([['amount', 'Amount'], ['cgst', 'CGST'], ['sgst', 'SGST'], ['igst', 'IGST'], ['tds', 'TDS']].map(([k, l]) => [k, toPaise(body[k], l, k)])), paidTo = text(body.paid_to, 200), mode = readMode(body.mode);
  if (!money.amount) fail(422, 'Enter the amount.', { amount: 'Required' });
  if (!paidTo) fail(422, 'Enter who was paid.', { paid_to: 'Required' });
  if (money.igst && (money.cgst || money.sgst)) fail(422, 'A bill has either CGST and SGST, or IGST.', { igst: 'Not with CGST/SGST' });
  if (money.cgst !== money.sgst) fail(422, 'CGST and SGST should be equal.', { sgst: 'Not equal' });
  if (money.tds >= money.amount) fail(422, 'TDS is more than the amount.', { tds: 'Too high' });
  return db.tx(() => {
    const { fy, seq, number } = nextNumber(db, 'expense', date);
    const id = db.insert('expenses', { voucher_no: number, fy, seq, date, branch_id: branch.id, head_id: head.id, paid_to: paidTo, description: text(body.description, 500), ...money, paid: money.amount + money.cgst + money.sgst + money.igst - money.tds,
      mode, reference: text(body.reference, 100), status: 'Final', created_by: u.id, created_at: now() });
    db.audit(u.id, 'expenses', id, 'created', { number });
    return { id, voucher_no: number };
  });
}

export function cancelExpense(db, u, id, body) {
  const e = find(db, u, 'expenses', id, 'Expense'), reason = text(body.reason, 300);
  if (e.status !== 'Final') fail(409, 'This expense is already cancelled.');
  if (reason.length < 5) fail(422, 'Give a reason.', { reason: 'Required' });
  db.update('expenses', id, { status: 'Cancelled', cancel_reason: reason });
  db.audit(u.id, 'expenses', id, 'cancelled', { reason });
  return { ok: true, inTally: !!e.tally_at };
}

// ---------------------------------------------------------------- Salaries

const PARTS = [['gross', 'Gross salary'], ['pf', 'PF'], ['esi', 'ESI'], ['pt', 'Professional tax'], ['tds', 'TDS'], ['advance', 'Advance recovered'], ['employer_pf', 'Employer PF'], ['employer_esi', 'Employer ESI']];
const owner = (u) => { if (!can.administer(u)) fail(403, 'Only the Firm Owner can open salaries.'); };
const month = (m) => (/^20\d{2}-(0[1-9]|1[0-2])$/.test(String(m ?? '')) ? String(m) : fail(422, 'Choose a month.', { month: 'Required' }));
const zero = Object.fromEntries(PARTS.map(([k]) => [k, 0]));

const PAYROLL = { pf: false, esi: false, pt: false, pf_rate: 12, pf_employer: 12, pf_ceiling: 25000, esi_rate: 0.75, esi_employer: 3.25, esi_limit: 21000 };
export const payrollSettings = (db) => ({ ...PAYROLL, ...json(db.meta('payroll'), {}) });
export function savePayroll(db, u, body) {
  owner(u);
  const out = {};
  for (const [k, def] of Object.entries(PAYROLL)) {
    if (typeof def === 'boolean') { out[k] = body[k] === true; continue; }
    const n = Number(body[k]), most = k.endsWith('ceiling') || k.endsWith('limit') ? 1e6 : 100;
    if (String(body[k] ?? '').trim() === '' || !(n >= 0 && n <= most)) fail(422, 'Check the rates and limits.', { [k]: 'Not valid' });
    out[k] = n;
  }
  db.setMeta('payroll', JSON.stringify(out));
  db.audit(u.id, 'salaries', null, 'PF/ESI settings changed', out);
  return { ok: true };
}

/** PF to the nearest rupee on pay up to the ceiling; ESI rounded up to the next rupee, for pay up to the limit. Suggestions only: the owner may overtype them. */
export function workOut(db, u, body) {
  owner(u);
  const s = payrollSettings(db), up = (n) => Math.ceil(Math.round(n * 1000) / 1000);
  return { rows: (Array.isArray(body.rows) ? body.rows : []).map((r) => {
    const gross = toPaise(r.gross, 'Gross salary') / 100, base = Math.min(gross, s.pf_ceiling), covered = s.esi && gross <= s.esi_limit;
    return { user_id: r.user_id, ...(s.pf && { pf: Math.round((base * s.pf_rate) / 100), employer_pf: Math.round((base * s.pf_employer) / 100) }), ...(s.esi && { esi: covered ? up((gross * s.esi_rate) / 100) : 0, employer_esi: covered ? up((gross * s.esi_employer) / 100) : 0 }) };
  }) };
}

export function payslip(db, u, id) {
  owner(u);
  const s = db.get("SELECT s.*, p.name, p.code FROM salaries s JOIN users p ON p.id=s.user_id WHERE s.id=? AND s.status='Paid'", id) ?? fail(404, 'Mark the salary as paid first.');
  return { html: payslipHtml(s, firmOf(db)), name: `payslip-${s.month}-${id}` };
}

/** Everyone working in the month. A person without a saved row starts with last time's figures. */
export function salarySheet(db, u, m) {
  owner(u); month(m);
  return db.all('SELECT id,name FROM users WHERE (active=1 AND (join_date IS NULL OR join_date<=?) AND (exit_date IS NULL OR exit_date>=?)) OR id IN (SELECT user_id FROM salaries WHERE month=?) ORDER BY name', `${m}-31`, `${m}-01`, m).map((p) => {
    const row = db.get('SELECT * FROM salaries WHERE user_id=? AND month=?', p.id, m), last = row ?? db.get('SELECT * FROM salaries WHERE user_id=? AND month<? ORDER BY month DESC', p.id, m);
    return { ...zero, ...(last && Object.fromEntries(PARTS.map(([k]) => [k, last[k]]))), ...(!row && { advance: 0 }), user_id: p.id, name: p.name, id: row?.id ?? null, status: row?.status ?? 'New', net: row?.net ?? 0, paid_on: row?.paid_on ?? null, tally_at: row?.tally_at ?? null };
  });
}

export function saveSalaries(db, u, body) {
  owner(u);
  const m = month(body.month), rows = Array.isArray(body.rows) ? body.rows : [];
  return db.tx(() => {
    for (const r of rows) {
      const person = db.get('SELECT id,name FROM users WHERE id=?', Number(r.user_id)) ?? fail(422, 'Unknown employee.'), old = db.get('SELECT * FROM salaries WHERE user_id=? AND month=?', person.id, m);
      if (old?.status === 'Paid') continue;
      const v = Object.fromEntries(PARTS.map(([k, l]) => [k, toPaise(r[k], `${person.name}, ${l}`)])), net = v.gross - v.pf - v.esi - v.pt - v.tds - v.advance;
      if (net < 0) fail(422, `${person.name}: deductions are more than the salary.`);
      if (!v.gross) { if (old) db.run('DELETE FROM salaries WHERE id=?', old.id); continue; }
      if (old) db.update('salaries', old.id, { ...v, net }); else db.insert('salaries', { month: m, user_id: person.id, ...v, net, status: 'Draft', created_by: u.id, created_at: now() });
    }
    db.audit(u.id, 'salaries', null, 'sheet saved', { month: m });
    return { ok: true };
  });
}

export function paySalaries(db, u, body) {
  owner(u);
  const m = month(body.month), paid_on = paidDate(body.paid_on, 'paid_on'), mode = readMode(body.mode);
  if (paid_on < `${m}-01`) fail(422, 'The date is before the salary month.', { paid_on: 'Too early' });
  const n = db.run("UPDATE salaries SET status='Paid', paid_on=?, mode=?, reference=? WHERE month=? AND status='Draft'", paid_on, mode, text(body.reference, 100), m).changes;
  if (!n) fail(422, 'Save the salary sheet first. Nothing is waiting to be paid.');
  db.audit(u.id, 'salaries', null, 'marked paid', { month: m, people: Number(n) });
  return { ok: true, people: Number(n) };
}

export function reopenSalary(db, u, id) {
  owner(u);
  const s = db.get("SELECT * FROM salaries WHERE id=? AND status='Paid'", id) ?? fail(404, 'Salary not found.');
  db.update('salaries', id, { status: 'Draft', paid_on: null, mode: null, reference: null, tally_at: null });
  db.audit(u.id, 'salaries', id, 'reopened', { month: s.month });
  return { ok: true, inTally: !!s.tally_at };
}

export const paidSalaries = (db, u, q = {}) => (can.administer(u) ? db.all("SELECT s.*, p.name FROM salaries s JOIN users p ON p.id=s.user_id WHERE s.status='Paid' ORDER BY s.paid_on, s.id").filter((s) => (!q.from || s.paid_on >= q.from) && (!q.to || s.paid_on <= q.to)) : []);
