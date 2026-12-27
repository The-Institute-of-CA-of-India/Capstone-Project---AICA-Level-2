// Billing rules: run with  node --test tests/   No real email is sent and no PDF is printed here.
import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { openDb } from '../app/server/db.js';
import { seedCatalogue } from '../app/server/catalogue.js';
import { createMailer } from '../app/server/mail.js';
import { reviewCentre, reviewTask, setOwnReview } from '../app/server/tasks.js';
import * as billing from '../app/server/billing.js';
import { cancelCredit, createAdvance, createCredit, creditable, listCredits, useAdvance } from '../app/server/credits.js';
import { listRetainers, runRetainers, saveRetainer } from '../app/server/retainers.js';
import { payrollSettings, payslip, savePayroll, workOut, cancelExpense, createExpense, listExpenses, paySalaries, reopenSalary, salarySheet, saveSalaries } from '../app/server/expenses.js';
import { saveRecord, listRecords, visibleDefinitions } from '../app/server/masters.js';
import { fyOf, inWords, totals } from '../app/server/gst.js';
import { gstinCheckDigit } from '../app/server/validate.js';
import { addDays, today } from '../app/server/util.js';

const gstin = (state, pan) => { const s = `${state}${pan}1Z`; return s + gstinCheckDigit(s); };
const HOME = gstin('33', 'AAAFT1234A'), AWAY = gstin('29', 'AABCB5678K');
const bad = (status, fn) => assert.throws(fn, (e) => e.status === status, `expected ${status}`);

function office() {
  const db = openDb(':memory:'), sent = [];
  seedCatalogue(db);
  db.close(); // seeding twice below proves reopening is not needed for a fresh database
  const d = openDb(':memory:'); seedCatalogue(d);
  d.insert('firm', { name: 'Test & Co' });
  const ho = d.insert('branches', { code: 'HO', name: 'HO' }), other = d.insert('branches', { code: 'B2', name: 'Two' });
  const add = (code, role) => d.get('SELECT * FROM users WHERE id=?', d.insert('users', { code, name: code, email: `${code}@t.example`, branch_id: ho, role, password_hash: 'x' }));
  const owner = add('own', 'owner'), partner = add('par', 'partner'), manager = add('bm', 'branch_manager'), staff = add('stf', 'staff');
  d.update('branches', ho, { manager_id: owner.id }); d.update('branches', other, { manager_id: partner.id });
  const gst = d.get("SELECT id FROM service_groups WHERE name='GST'").id, service = d.get('SELECT id FROM services WHERE group_id=?', gst).id, fy = d.get('SELECT id FROM financial_years').id;
  const client = (name, extra) => d.insert('clients', { legal_name: name, entity_type: 'LLP', branch_id: ho, risk: 'Low', status: 'Active', engagement: 'Signed', address: 'Street', contact_email: 'c@t.example', ...extra });
  const work = (clientId, extra) => d.insert('tasks', { client_id: clientId, branch_id: ho, service_id: service, fy_id: fy, title: 'GSTR-3B', responsible_id: staff.id, reviewer_id: owner.id, due_date: today(), priority: 'Normal', status: 'Completed', completed_on: today(), created_by: owner.id, created_at: 'x', updated_at: 'x', ...extra });
  d.setMeta('mail_user', 'office@t.example');
  const mailer = createMailer(d, { secrets: { exists: () => true, read: async () => 'x' }, send: async (m) => { sent.push(m); }, pdf: async (html) => Buffer.from(html) });
  const firm = () => saveRecord(d, owner, 'firm', 1, { gstin: HOME, address: 'Main Road', bank_name: 'Bank', bank_account_no: '123456789', bank_ifsc: 'HDFC0001234' });
  return { d, sent, owner, partner, manager, staff, ho, other, gst, client, work, mailer, firm };
}
const invoiceBody = (d, id, amount, extra = {}) => { const v = d.get('SELECT * FROM invoices WHERE id=?', id); return { date: v.date, due_date: v.due_date, client_gstin: v.client_gstin, pos_code: v.pos_code, lines: JSON.parse(v.lines).map((l) => ({ ...l, amount })), ...extra }; };

test('GST arithmetic, words and financial years', () => {
  const home = totals([{ kind: 'fee', rate: 18, amount: 1000050 }, { kind: 'reimbursement', rate: 18, amount: 20000 }], true);
  assert.deepEqual([home.cgst, home.sgst, home.igst, home.taxable, home.reimbursement, home.total, home.round_off], [90005, 90005, 0, 1000050, 20000, 1200100, 40]);
  assert.equal(totals([{ kind: 'fee', rate: 18, amount: 1000000 }], false).igst, 180000);
  assert.equal(inWords(12345678_50), 'Rupees One Crore Twenty Three Lakh Forty Five Thousand Six Hundred Seventy Eight and Fifty Paise Only');
  assert.equal(fyOf('2027-03-31'), '26-27'); assert.equal(fyOf('2027-04-01'), '27-28'); assert.equal(fyOf('2099-12-01'), '99-00');
});

test('lead to quotation to client, with approval before any email', async () => {
  const o = office(), { d, owner } = o;
  const gen = d.insert('lead_generators', { name: 'Web', type: 'Website' });
  const lead = { lead_date: today(), name: 'Beta Ltd', email: 'beta@t.example', branch_id: o.ho, generator_id: gen, stage: 'New' };
  const { id, mail } = saveRecord(d, o.staff, 'leads', null, { ...lead, assigned_id: o.staff.id });
  assert.equal(mail, null, 'no fee, no quotation');
  saveRecord(d, o.staff, 'leads', id, { group_id: o.gst, expected_fee: 10000 });
  saveRecord(d, o.staff, 'leads', id, { expected_fee: 12000 });
  let [q] = billing.listQuotes(d, owner);
  assert.deepEqual([q.total, q.status, d.get('SELECT COUNT(*) AS n FROM quotes').n], [1416000, 'Draft', 1]);
  await o.mailer.run({ hour: 0 }); assert.equal(o.sent.length, 0, 'a draft is never emailed');
  bad(403, () => billing.listQuotes(d, o.staff)); bad(403, () => billing.approveQuote(d, o.manager, q.id)); bad(404, () => billing.approveQuote(d, o.partner, q.id));
  bad(422, () => billing.approveQuote(d, owner, q.id)); // firm has no GSTIN yet
  o.firm(); billing.approveQuote(d, owner, q.id);
  await o.mailer.run({ hour: 0 });
  assert.deepEqual([o.sent.length, o.sent[0].to, o.sent[0].attachment.name], [1, 'beta@t.example', 'QT-' + fyOf(today()) + '-0001.pdf']);
  assert.equal(d.get('SELECT stage FROM leads').stage, 'Proposal Sent');
  saveRecord(d, o.staff, 'leads', id, { expected_fee: 99 });
  assert.equal(billing.listQuotes(d, owner)[0].total, 1416000, 'a sent quotation is frozen');
  billing.reviseQuote(d, owner, q.id); [q] = billing.listQuotes(d, owner);
  billing.approveQuote(d, owner, q.id); billing.decideQuote(d, owner, q.id, { decision: 'accept', entity_type: 'LLP' });
  assert.equal(d.get('SELECT stage FROM leads').stage, 'Won');
  const c = d.get("SELECT * FROM clients WHERE legal_name='Beta Ltd'"), v = billing.createInvoice(d, owner, { task_ids: [o.work(c.id)] });
  assert.equal(JSON.parse(d.get('SELECT lines FROM invoices WHERE id=?', v.id).lines)[0].amount, 1200000, 'the quoted fee is suggested');
});

test('invoice, payment with TDS, bill status, cancelling and Tally', async () => {
  const o = office(), { d, owner } = o;
  o.firm();
  const home = o.client('Alpha & Sons தமிழ்', { state: 'tamil nadu' }), away = o.client('Beta', { gstins: JSON.stringify([AWAY]) });
  const t1 = o.work(home), t2 = o.work(home), t3 = o.work(away), hidden = o.work(home, { branch_id: o.other });
  const status = (id) => billing.billableWork(d, owner).find((t) => t.id === id).bill;
  assert.equal(status(t1), 'Pending');
  bad(422, () => billing.createInvoice(d, owner, { task_ids: [t1, t3] })); bad(404, () => billing.createInvoice(d, o.partner, { task_ids: [t1] })); assert.deepEqual(billing.billableWork(d, o.partner).map((t) => t.id), [hidden]);
  const a = billing.createInvoice(d, owner, { task_ids: [t1, t2] }).id;
  bad(409, () => billing.createInvoice(d, owner, { task_ids: [t1] })); bad(422, () => billing.finaliseInvoice(d, owner, a));
  billing.updateInvoice(d, owner, a, invoiceBody(d, a, 5000));
  assert.equal(status(t1), 'Draft bill');
  assert.equal(billing.finaliseInvoice(d, owner, a).invoice_no, `INV/${fyOf(today())}/0001`); assert.ok(`INV/${fyOf(today())}/0001`.length <= 16);
  bad(409, () => billing.updateInvoice(d, owner, a, invoiceBody(d, a, 1))); bad(409, () => billing.deleteDraft(d, owner, a));
  assert.equal(status(t1), 'Bill made');
  const b = billing.createInvoice(d, owner, { task_ids: [t3] }).id;
  const body = invoiceBody(d, b, 1000); body.lines.push({ kind: 'reimbursement', description: 'ROC fee', amount: 300 });
  billing.updateInvoice(d, owner, b, body); billing.finaliseInvoice(d, owner, b);
  const vb = d.get('SELECT * FROM invoices WHERE id=?', b); assert.deepEqual([vb.igst, vb.cgst, vb.total], [18000, 0, 148000]);

  const pay = (rows, extra) => billing.createReceipt(d, owner, { date: today(), mode: 'UPI', allocations: rows, ...extra });
  bad(422, () => pay([{ invoice_id: a, amount: 11800, tds: 1 }])); bad(422, () => pay([{ invoice_id: a, amount: 1 }, { invoice_id: b, amount: 1 }])); bad(422, () => pay([{ invoice_id: a, amount: 1 }], { date: addDays(today(), 1) }));
  pay([{ invoice_id: a, amount: 5000 }]); assert.equal(billing.listInvoices(d, owner).find((v) => v.id === a).state, 'Part paid');
  const last = pay([{ invoice_id: a, amount: 5800, tds: 1000 }]); assert.equal(status(t1), 'Completed');
  bad(409, () => billing.cancelInvoice(d, owner, a, { reason: 'mistake' }));
  await o.mailer.run({ hour: 0 });
  assert.equal(o.sent.length, 4); assert.ok(o.sent.every((m) => m.attachment.data.length > 500));
  assert.match(o.sent[0].attachment.data.toString(), /Tax Invoice[\s\S]*123456789[\s\S]*HDFC0001234/);

  const x = billing.exportTally(d, owner, {});
  assert.deepEqual([x.invoices, x.receipts], [2, 2]);
  if (process.env.KEEP_XML) { writeFileSync(process.env.KEEP_XML + '/masters.xml', x.masters); writeFileSync(process.env.KEEP_XML + '/vouchers.xml', x.vouchers); }
  assert.ok(/^[\x00-\x7f]*$/.test(x.masters + x.vouchers));
  for (const v of x.vouchers.match(/<VOUCHER [\s\S]*?<\/VOUCHER>/g)) {
    const top = v.replace(/<BILLALLOCATIONS\.LIST>[\s\S]*?<\/BILLALLOCATIONS\.LIST>/g, ''), sum = [...top.matchAll(/<AMOUNT>(-?[\d.]+)<\/AMOUNT>/g)].reduce((n, m) => n + Math.round(m[1] * 100), 0);
    assert.equal(sum, 0, 'every voucher balances');
    for (const l of new Set([...v.matchAll(/<LEDGERNAME>(.*?)<\/LEDGERNAME>/g)].map((m) => m[1]))) assert.ok(x.masters.includes(`NAME="${l}"`) || l === 'Cash', `${l} is in masters`);
  }
  bad(422, () => billing.exportTally(d, owner, {})); assert.equal(billing.exportTally(d, owner, { again: true }).invoices, 2);
  assert.equal(billing.cancelReceipt(d, owner, last.id, { reason: 'cheque bounced' }).inTally, true); assert.equal(status(t1), 'Bill made');
  billing.cancelInvoice(d, owner, b, { reason: 'wrong client' }); assert.equal(status(t3), 'Pending');
  const c = billing.createInvoice(d, owner, { task_ids: [t3] }).id; assert.equal(JSON.parse(d.get('SELECT lines FROM invoices WHERE id=?', c).lines)[0].amount, 0);
  billing.updateInvoice(d, owner, c, invoiceBody(d, c, 10)); assert.match(billing.finaliseInvoice(d, owner, c).invoice_no, /0003$/, 'a cancelled number is not reused');
  bad(403, () => billing.summary(d, o.staff)); bad(403, () => billing.exportTally(d, o.manager, {}));
});

test('reminders: three at most, spaced, and stopped by payment', async () => {
  const o = office(), { d, owner } = o;
  o.firm();
  const id = billing.createInvoice(d, owner, { task_ids: [o.work(o.client('Late'))] }).id;
  billing.updateInvoice(d, owner, id, invoiceBody(d, id, 100)); billing.finaliseInvoice(d, owner, id);
  const due = d.get('SELECT due_date FROM invoices').due_date, seen = [];
  for (let n = 0; n < 80; n++) { billing.queueReminders(d, addDays(due, n)); if (d.get('SELECT reminders AS r FROM invoices').r > seen.length) seen.push(n); }
  assert.deepEqual(seen, [3, 18, 33]);
  billing.createReceipt(d, owner, { date: today(), mode: 'Cash', allocations: [{ invoice_id: id, amount: 118 }] });
  await o.mailer.run({ hour: 0 });
  assert.deepEqual(d.all("SELECT DISTINCT status FROM mail_log WHERE kind='reminder'").map((m) => m.status), ['Not sent'], 'paid invoices are not chased');
});

test('firm details are checked and fees stay hidden from other roles', () => {
  const o = office(), { d, owner } = o;
  bad(422, () => saveRecord(d, owner, 'firm', 1, { gstin: HOME.slice(0, 14) + (HOME[14] === 'A' ? 'B' : 'A') }));
  bad(422, () => saveRecord(d, owner, 'firm', 1, { bank_ifsc: 'HDFC1001234' })); o.firm();
  assert.equal(d.get('SELECT state FROM firm').state, 'Tamil Nadu');
  assert.ok(!visibleDefinitions(d, o.manager).clients.fields.some((f) => f.n === 'agreed_fee'));
  bad(403, () => listRecords(d, o.staff, 'firm'));
});

const balanced = (x) => {
  for (const v of x.vouchers.match(/<VOUCHER [\s\S]*?<\/VOUCHER>/g)) {
    const top = v.replace(/<BILLALLOCATIONS\.LIST>[\s\S]*?<\/BILLALLOCATIONS\.LIST>/g, '');
    assert.equal([...top.matchAll(/<AMOUNT>(-?[\d.]+)<\/AMOUNT>/g)].reduce((n, m) => n + Math.round(m[1] * 100), 0), 0, v);
    for (const [, l] of v.matchAll(/<LEDGERNAME>(.*?)<\/LEDGERNAME>/g)) assert.ok(x.masters.includes(`NAME="${l}"`) || l === 'Cash', `${l} is in masters`);
  }
};
const makeInvoice = (o, clientId, amount) => { const { d, owner } = o, id = billing.createInvoice(d, owner, { task_ids: [o.work(clientId)] }).id; billing.updateInvoice(d, owner, id, invoiceBody(d, id, amount)); return id; };
const row = (o, id) => billing.listInvoices(o.d, o.owner).find((v) => v.id === id);

test('numbers carry on from earlier books', () => {
  const o = office(), { d, owner } = o, fy = fyOf(today()), c = o.client('A');
  o.firm();
  bad(403, () => billing.saveSeries(d, o.partner, 'invoice', { pattern: 'A/{NO}', digits: 3, next: 5 }));
  for (const pattern of ['A/{FY}', 'A {NO}', 'VERYLONGPREFIX/{FY}/{NO}', '{NO}{NO}']) bad(422, () => billing.saveSeries(d, owner, 'invoice', { pattern, digits: 4, next: 5 }));
  assert.equal(billing.saveSeries(d, owner, 'invoice', { pattern: 'TC/{FY}/{NO}', digits: 3, next: 88 }).sample, `TC/${fy}/088`);
  assert.equal(billing.finaliseInvoice(d, owner, makeInvoice(o, c, 10)).invoice_no, `TC/${fy}/088`);
  assert.equal(billing.finaliseInvoice(d, owner, makeInvoice(o, c, 10)).invoice_no, `TC/${fy}/089`);
  bad(422, () => billing.saveSeries(d, owner, 'invoice', { pattern: 'TC/{FY}/{NO}', digits: 3, next: 89 }));
  billing.saveSeries(d, owner, 'invoice', { pattern: 'B{NO}', digits: 4, next: 500 });
  assert.equal(billing.finaliseInvoice(d, owner, makeInvoice(o, c, 10)).invoice_no, 'B0500');
});

test('credit notes: limits, exact full credit, re-billing', () => {
  const o = office(), { d, owner } = o;
  o.firm();
  const c = o.client('A'), id = makeInvoice(o, c, 1000.33), note = (amount, extra) => createCredit(d, owner, id, { date: today(), reason: 'Fee reduced', lines: [{ index: 0, amount }], ...extra });
  bad(409, () => note(1)); billing.finaliseInvoice(d, owner, id);
  bad(422, () => note(1000.34)); bad(422, () => note(0)); bad(422, () => note(1, { reason: 'x' })); bad(404, () => createCredit(d, o.partner, id, {})); bad(403, () => listCredits(d, o.staff));
  const first = note(400.11); assert.match(first.note_no, /^CN\/..-..\/0001$/); assert.equal(first.late, false);
  assert.equal(creditable(d, owner, id).lines[0].left, 60022); bad(409, () => billing.cancelInvoice(d, owner, id, { reason: 'mistake' }));
  assert.equal(row(o, id).state, 'Part paid');
  note(600.22);
  assert.deepEqual([row(o, id).state, row(o, id).outstanding, row(o, id).excess], ['Credited', 0, 0]);
  const sum = (k) => listCredits(d, owner).reduce((n, x) => n + x[k], 0), v = row(o, id);
  for (const k of ['taxable', 'cgst', 'sgst', 'total', 'round_off']) assert.equal(sum(k), v[k], k);
  assert.equal(billing.billableWork(d, owner)[0].bill, 'Pending', 'work can be billed again');
  const x = billing.exportTally(d, owner, {}); assert.equal(x.credits, 2); balanced(x);
  assert.equal(cancelCredit(d, owner, first.id, { reason: 'mistake' }).inTally, true); assert.equal(billing.billableWork(d, owner)[0].bill, 'Bill made');
});

test('advances: tax inside, set off on finalising, balance kept', async () => {
  const o = office(), { d, owner } = o;
  const c = o.client('A', { state: 'Tamil Nadu' }), other = o.client('B'), take = (x) => createAdvance(d, owner, { client_id: c, date: today(), mode: 'UPI', amount: 1180, rate: 18, ...x });
  bad(422, () => take()); o.firm(); bad(422, () => take({ amount: 0 })); bad(422, () => createAdvance(d, o.partner, { client_id: c, date: today(), mode: 'UPI', amount: 1 }));
  const a = take(); const r = () => billing.listReceipts(d, owner).find((x) => x.id === a.id);
  assert.deepEqual([r().advance_tax.taxable, r().advance_tax.cgst, r().advance_tax.sgst, r().unused], [100000, 9000, 9000, 118000]);
  const free = makeInvoice(o, other, 100); assert.equal(billing.finaliseInvoice(d, owner, free).advance, 0, 'another client is untouched');
  const one = makeInvoice(o, c, 600); assert.equal(billing.finaliseInvoice(d, owner, one).advance, 70800); assert.deepEqual([row(o, one).state, r().unused], ['Paid', 47200]);
  const two = makeInvoice(o, c, 1000); billing.finaliseInvoice(d, owner, two); assert.deepEqual([row(o, two).outstanding, r().unused], [70800, 0]);
  bad(422, () => useAdvance(d, owner, two));
  assert.match(billing.documentFor(d, owner, 'invoice', two).html, /Less: advance received[\s\S]*Balance due[\s\S]*708\.00/); assert.match(billing.documentFor(d, owner, 'receipt', a.id).html, /Receipt Voucher[\s\S]*1,000\.00/);
  const x = billing.exportTally(d, owner, {}); assert.equal(x.adjustments, 2); balanced(x); assert.match(x.vouchers, /<BILLTYPE>Advance<\/BILLTYPE>/);
  assert.equal(billing.cancelInvoice(d, owner, one, { reason: 'mistake' }).inTally, true); assert.equal(r().unused, 70800);
  assert.equal(useAdvance(d, owner, two).applied, 70800); assert.equal(row(o, two).state, 'Paid');
  billing.cancelReceipt(d, owner, a.id, { reason: 'cheque bounced' }); assert.equal(row(o, two).outstanding, 118000);
  await o.mailer.run({ hour: 0 }); assert.equal(o.sent.length, 2, 'cancelled documents are not emailed');
});

test('retainers: one draft a month, never twice, gaps not billed', () => {
  const o = office(), { d, owner } = o, month = today().slice(0, 7), c = o.client('A');
  o.firm();
  const base = { client_id: c, group_id: o.gst, description: 'Monthly GST work', amount: 5000, day: 1, rate: 18, start_month: month };
  bad(422, () => saveRetainer(d, owner, null, { ...base, day: 31 })); bad(422, () => saveRetainer(d, owner, null, { ...base, start_month: '2020-01' })); bad(403, () => listRetainers(d, o.staff));
  const { id, made } = saveRetainer(d, owner, null, base); assert.equal(made, 1);
  assert.equal(runRetainers(d, today()), 0);
  const later = addDays(month + '-28', 40); assert.ok(runRetainers(d, later) >= 1); const n = billing.listInvoices(d, owner).length; assert.equal(runRetainers(d, later), 0);
  const v = billing.listInvoices(d, owner)[0]; assert.deepEqual([v.status, v.total], ['Draft', 590000]);
  billing.deleteDraft(d, owner, v.id); assert.equal(runRetainers(d, later), 0, 'a deleted draft does not come back'); assert.equal(billing.listInvoices(d, owner).length, n - 1);
  saveRetainer(d, owner, id, { ...base, active: false }); assert.equal(runRetainers(d, addDays(later, 60)), 0);
});

test('expenses and salaries go to Tally, salaries only for the owner', () => {
  const o = office(), { d, owner, partner } = o, head = d.get("SELECT id FROM expense_heads WHERE name='Rent'").id, month = today().slice(0, 7);
  const spend = (u, x) => createExpense(d, u, { date: today(), head_id: head, branch_id: o.ho, paid_to: 'Landlord', amount: 10000, mode: 'Bank transfer', ...x });
  bad(403, () => spend(o.staff)); bad(422, () => spend(partner)); bad(422, () => spend(owner, { cgst: 900 })); bad(422, () => spend(owner, { cgst: 900, sgst: 900, igst: 1 }));
  const e = spend(owner, { cgst: 900, sgst: 900, tds: 1000 }); spend(partner, { branch_id: o.other, mode: 'Cash' });
  assert.equal(listExpenses(d, owner).find((x) => x.id === e.id).paid, 1080000); assert.equal(listExpenses(d, partner).length, 1);
  bad(403, () => salarySheet(d, partner, month)); bad(403, () => paySalaries(d, partner, {}));
  const rows = [{ user_id: o.staff.id, gross: 30000, pf: 1800, pt: 200, tds: 500, advance: 1000, employer_pf: 1800 }];
  bad(422, () => saveSalaries(d, owner, { month, rows: [{ ...rows[0], pf: 40000 }] })); saveSalaries(d, owner, { month, rows });
  assert.equal(billing.exportTally(d, partner, {}).salaries, 0);
  assert.equal(paySalaries(d, owner, { month, paid_on: today(), mode: 'Bank transfer' }).people, 1); bad(422, () => paySalaries(d, owner, { month, paid_on: today(), mode: 'UPI' }));
  const mine = salarySheet(d, owner, month).find((x) => x.user_id === o.staff.id); assert.deepEqual([mine.net, mine.status], [2650000, 'Paid']);
  assert.deepEqual((({ gross, advance, status }) => [gross, advance, status])(salarySheet(d, owner, '2027-12').find((x) => x.user_id === o.staff.id)), [3000000, 0, 'New'], 'next month starts from the last figures');
  const x = billing.exportTally(d, owner, {}); assert.deepEqual([x.expenses, x.salaries], [1, 1]); balanced(x);
  assert.equal(reopenSalary(d, owner, mine.id).inTally, true); assert.equal(cancelExpense(d, owner, e.id, { reason: 'entered twice' }).inTally, true);
});

test('WhatsApp links carry the right number and text', () => {
  const o = office(), { d, owner } = o; o.firm();
  const c = o.client('A & B', { contact_phone: '+91 98765 43210' }), id = makeInvoice(o, c, 100);
  bad(409, () => billing.whatsapp(d, owner, 'invoice', id)); billing.finaliseInvoice(d, owner, id);
  const { url } = billing.whatsapp(d, owner, 'reminder', id); assert.ok(url.startsWith('https://wa.me/919876543210?text=Dear%20A%20%26%20B')); assert.match(decodeURIComponent(url), /Rs\. 118\.00/);
  d.update('clients', c, { contact_phone: '12345' }); bad(422, () => billing.whatsapp(d, owner, 'invoice', id)); bad(404, () => billing.whatsapp(d, owner, 'constructor', id));
});

test('PF and ESI are optional; payslips are for the owner', () => {
  const o = office(), { d, owner } = o, month = today().slice(0, 7), s = payrollSettings(d), calc = (gross) => { const { user_id, ...r } = workOut(d, owner, { rows: [{ user_id: 1, gross }] }).rows[0]; return r; };
  assert.deepEqual([s.pf, s.esi, s.pt], [false, false, false]); assert.deepEqual(calc(20000), {});
  bad(403, () => savePayroll(d, o.partner, s)); bad(422, () => savePayroll(d, owner, { ...s, pf_rate: '' })); assert.equal(billing.summary(d, o.partner).payroll, null);
  savePayroll(d, owner, { ...s, pf: true, esi: true });
  assert.deepEqual(calc(20010), { pf: 2401, employer_pf: 2401, esi: 151, employer_esi: 651 }); assert.deepEqual(calc(40000), { pf: 3000, employer_pf: 3000, esi: 0, employer_esi: 0 });
  saveSalaries(d, owner, { month, rows: [{ user_id: o.staff.id, gross: 20000, advance: 500 }] }); const id = salarySheet(d, owner, month).find((x) => x.user_id === o.staff.id).id;
  bad(404, () => payslip(d, owner, id)); paySalaries(d, owner, { month, paid_on: today(), mode: 'UPI' }); bad(403, () => payslip(d, o.partner, id));
  assert.match(payslip(d, owner, id).html, /Payslip[\s\S]*Advance recovered[\s\S]*19,500\.00/);
});

test('only the owner can approve own work, and only when switched on', () => {
  const o = office(), { d, owner, staff, partner } = o, c = o.client('A'), ready = (who) => { const id = o.work(c, { status: 'Ready for Review', completed_on: null, responsible_id: who.id, reviewer_id: who.id === partner.id ? owner.id : partner.id, submitted_at: new Date().toISOString() }); d.insert('reviews', { task_id: id, submitted_by: who.id, submitted_at: new Date().toISOString() }); return id; };
  const mine = ready(owner), theirs = ready(partner), approve = (u, id) => reviewTask(d, u, id, { decision: 'Approved' });
  bad(403, () => approve(owner, mine)); bad(403, () => setOwnReview(d, partner, { on: true })); assert.equal(reviewCentre(d, owner).ownReview, false); assert.equal(reviewCentre(d, partner).ownReview, null);
  setOwnReview(d, owner, { on: true }); bad(403, () => approve(partner, theirs)); approve(owner, mine);
  assert.match(reviewCentre(d, owner).history[0].comment, /Owner approved own work/);
  approve(owner, theirs); assert.equal(d.get('SELECT comment FROM reviews WHERE task_id=?', theirs).comment, null);
  const again = ready(owner); setOwnReview(d, owner, { on: false }); bad(403, () => approve(owner, again)); approve(partner, again);
});
