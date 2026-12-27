// Optional test data: reads the Excel files in the Test_Data folder beside the program and enters them through the
// same functions the screens use, so every rule is checked. Without the folder, the option is not offered.
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { readSheet } from './xlsx.js';
import { saveRecord } from './masters.js';
import { importRegister } from './register.js';
import { changeStatus, createTasks, reviewTask } from './tasks.js';
import { createInvoice, createReceipt, finaliseInvoice, updateInvoice } from './billing.js';
import { createExpense } from './expenses.js';
import { gstinCheckDigit } from './validate.js';
import { addDays, fail, json, today } from './util.js';
import { root } from './config.js';

export const FILES = ['1_Staff.xlsx', '2_Clients.xlsx', '3_Work.xlsx', '4_Register.xlsx', '5_Leads.xlsx', '6_Billing.xlsx', '7_Expenses.xlsx'];
export const testFolder = () => root('Test_Data');
export const hasTestData = (folder = testFolder()) => existsSync(join(folder, FILES[0]));

/** Fictional firm details for whatever was left blank, so that a test invoice can be finished. */
export function fillFirm(given) {
  const filled = { address: '1 Test Street, Chennai', phone: '00000 00000', email: 'office@test.example', bank_account_name: 'Test account (fictional)', bank_name: 'Test Bank (fictional)', bank_branch: 'Test branch',
    bank_account_no: '000000000000', bank_account_type: 'Current', bank_ifsc: 'TEST0000000', ...given };
  if (given.gstin) return filled;
  const first = `33${given.pan ?? 'AAAFT0000T'}1Z`;
  return { ...filled, gstin: first + gstinCheckDigit(first), state: 'Tamil Nadu' };
}

const STEPS = {
  'Not Started': [], 'In Progress': ['In Progress'], 'Waiting for Client': ['In Progress', 'Waiting for Client'], 'Ready for Review': ['In Progress', 'Ready for Review'],
  Approved: ['In Progress', 'Ready for Review', 'Approved'], Completed: ['In Progress', 'Ready for Review', 'Approved', 'Completed'],
};

export function loadTestData(db, folder = testFolder()) {
  const [STAFF, CLIENTS, WORK, REGISTER, LEADS, BILLING, EXPENSES] = FILES;
  const owner = db.get("SELECT * FROM users WHERE role='owner' ORDER BY id"), branch = owner.branch_id, person = (id) => db.get('SELECT * FROM users WHERE id=?', id);
  const open = (name) => {
    const file = join(folder, name);
    if (!existsSync(file)) fail(422, `${name} is missing from the Test_Data folder. Copy the whole folder again, or start with your own data.`);
    return readFileSync(file);
  };
  /** Runs `work` for every row, with its cells by heading. A problem names the file and the row. */
  const each = (name, work) => {
    const rows = readSheet(open(name)).filter((r) => r.cells.some((c) => String(c ?? '').trim())), heads = (rows.shift()?.cells ?? []).map((h) => String(h).trim());
    for (const { number, cells } of rows) {
      const row = Object.fromEntries(heads.map((h, i) => [h, String(cells[i] ?? '').trim()]));
      try { work((key) => row[key] ?? fail(422, `the column "${key}" is missing.`)); }
      catch (e) { if (e.status) fail(422, `Test data, ${name}, row ${number}: ${e.message}`); throw e; }
    }
  };
  const id = (table, key, value, what) => db.get(`SELECT id FROM ${table} WHERE ${key}=?`, value)?.id ?? fail(422, `${what} "${value}" was not found.`);
  const user = (name) => (name ? id('users', 'name', name, 'Staff member') : owner.id), client = (name) => id('clients', 'trade_name', name, 'Client'), group = (name) => id('service_groups', 'name', name, 'Service category');
  const day = (days) => (days === '' ? null : addDays(today(), Number(days)));

  each(STAFF, (c) => {
    if (c('User ID (email)').toLowerCase() === owner.email.toLowerCase()) fail(422, 'this email is the one you chose for yourself. Use a different email for your own sign-in.');
    const made = saveRecord(db, owner, 'employees', null, { code: c('Code'), name: c('Name'), email: c('User ID (email)'), password: c('Password'), branch_id: branch, designation: c('Designation'),
      role: c('Role').toLowerCase(), reviewer_id: user(c('Reports to')), join_date: '2024-04-01', active: true });
    db.update('users', made.id, { must_change: 0 });
  });
  each(CLIENTS, (c) => saveRecord(db, owner, 'clients', null, { legal_name: c('Legal name'), trade_name: c('Trade name'), entity_type: c('Entity type'), pan: c('PAN'), gstins: c('GSTIN'), address: c('Address'), state: c('State'),
    contact_name: c('Contact person'), contact_email: c('Contact email'), branch_id: branch, partner_id: owner.id, manager_id: user(c('Manager')), staff: [user(c('Staff'))], risk: 'Low', status: 'Active',
    engagement: 'Signed', billing_type: 'Fixed fee', agreed_fee: c('Agreed fee'), active: true }));

  const fy = db.get('SELECT id FROM financial_years WHERE ? BETWEEN start_date AND end_date', today()) ?? fail(409, 'No financial year covers today. Check the date of this computer.');
  each(WORK, (c) => {
    const who = user(c('Staff')), reviewer = user(c('Reviewer')), steps = STEPS[c('Status')] ?? fail(422, `the status "${c('Status')}" is not used in test data.`);
    const [task] = createTasks(db, owner, { client_ids: [client(c('Client'))], service_id: id('services', 'name', c('Service'), 'Service'), title: c('Work'), fy_id: fy.id, responsible_id: who, reviewer_id: reviewer,
      due_date: day(c('Due in days')), priority: c('Priority') }).ids;
    for (const step of steps) {
      if (step === 'Approved') reviewTask(db, person(reviewer), task, { decision: 'Approved', comment: 'Test data' });
      else changeStatus(db, person(step === 'Completed' ? reviewer : who), task, { status: step, note: step === 'Waiting for Client' ? 'Bank statement awaited' : '' });
    }
  });

  const register = importRegister(db, owner, open(REGISTER), true), wrong = register.rows.find((r) => r.state === 'error');
  if (wrong) fail(422, `Test data, ${REGISTER}, row ${wrong.number}: ${wrong.note}`);
  if (!db.get('SELECT 1 FROM register')) fail(422, `Test data, ${REGISTER}: no entry could be read.`);

  each(LEADS, (c) => {
    const generator = db.get('SELECT id FROM lead_generators WHERE name=?', c('Lead source'))?.id ?? saveRecord(db, owner, 'lead_generators', null, { name: c('Lead source'), type: 'Other', active: true }).id;
    saveRecord(db, owner, 'leads', null, { lead_date: today(), name: c('Prospect'), contact_name: c('Contact person'), email: c('Email'), branch_id: branch, generator_id: generator, group_id: group(c('Service category')),
      stage: c('Stage'), expected_fee: c('Expected fee'), next_follow_up: day(c('Follow up in days')), active: true });
  });
  each(BILLING, (c) => {
    const task = db.get('SELECT id FROM tasks WHERE title=? AND client_id=?', c('Work'), client(c('Client'))) ?? fail(422, `the work "${c('Work')}" was not found for this client.`);
    const made = createInvoice(db, owner, { task_ids: [task.id] }), v = db.get('SELECT * FROM invoices WHERE id=?', made.id);
    updateInvoice(db, owner, v.id, { date: v.date, due_date: v.due_date, client_gstin: v.client_gstin, pos_code: v.pos_code, lines: json(v.lines).map((l) => ({ ...l, amount: c('Fee') })) });
    if (c('Stage') === 'Draft') return;
    finaliseInvoice(db, owner, v.id);
    const total = db.get('SELECT total FROM invoices WHERE id=?', v.id).total / 100, received = c('Received') === 'Full' ? total : Number(c('Received') || 0);
    if (received) createReceipt(db, owner, { date: today(), mode: c('Mode'), reference: c('Reference'), allocations: [{ invoice_id: v.id, amount: received }] });
  });
  each(EXPENSES, (c) => createExpense(db, owner, { date: today(), head_id: id('expense_heads', 'name', c('Category'), 'Category'), branch_id: branch, amount: c('Amount'), paid_to: c('Paid to'), mode: c('Mode') }));
}
