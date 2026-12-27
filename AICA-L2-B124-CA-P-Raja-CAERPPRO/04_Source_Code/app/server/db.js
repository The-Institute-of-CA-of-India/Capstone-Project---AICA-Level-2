import { DatabaseSync } from 'node:sqlite';
import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
import { now } from './util.js';

const simple = (name, extra = '') =>
  `CREATE TABLE IF NOT EXISTS ${name}(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE ${extra}, active INTEGER NOT NULL DEFAULT 1);`;

const SCHEMA = `
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS firm(id INTEGER PRIMARY KEY, name TEXT NOT NULL, registration_no TEXT, address TEXT, email TEXT, phone TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS branches(id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, address TEXT, state TEXT, manager_id INTEGER, email TEXT, phone TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  branch_id INTEGER NOT NULL REFERENCES branches(id), branch_access TEXT NOT NULL DEFAULT '[]', designation TEXT, role TEXT NOT NULL,
  reviewer_id INTEGER, team_id INTEGER, join_date TEXT, exit_date TEXT, skills TEXT NOT NULL DEFAULT '[]', service_groups TEXT NOT NULL DEFAULT '[]',
  password_hash TEXT NOT NULL, must_change INTEGER NOT NULL DEFAULT 0, failed_count INTEGER NOT NULL DEFAULT 0, locked_until TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL, created_at TEXT NOT NULL);
${simple('service_groups')}
CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES service_groups(id), name TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, UNIQUE(group_id, name));
CREATE TABLE IF NOT EXISTS financial_years(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, start_date TEXT NOT NULL, end_date TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS periods(id INTEGER PRIMARY KEY, fy_id INTEGER NOT NULL REFERENCES financial_years(id), name TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, UNIQUE(fy_id, name));
${simple('document_types', ', category TEXT')}
${simple('teams', ', branch_id INTEGER, lead_id INTEGER')}
${simple('skills')}
CREATE TABLE IF NOT EXISTS holidays(id INTEGER PRIMARY KEY, date TEXT NOT NULL, name TEXT NOT NULL, branch_id INTEGER, active INTEGER NOT NULL DEFAULT 1);
${simple('work_sources')}
${simple('tags')}
CREATE TABLE IF NOT EXISTS custom_fields(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, type TEXT NOT NULL, options TEXT NOT NULL DEFAULT '[]', required INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS templates(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, service_id INTEGER NOT NULL REFERENCES services(id), recurrence TEXT NOT NULL, priority TEXT NOT NULL, est_hours REAL, checklist TEXT NOT NULL DEFAULT '[]', active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY, legal_name TEXT NOT NULL, trade_name TEXT, entity_type TEXT NOT NULL, pan TEXT UNIQUE, tan TEXT, cin TEXT, llpin TEXT,
  gstins TEXT NOT NULL DEFAULT '[]', address TEXT, state TEXT, contact_name TEXT, contact_email TEXT, contact_phone TEXT,
  branch_id INTEGER NOT NULL REFERENCES branches(id), partner_id INTEGER, manager_id INTEGER, staff TEXT NOT NULL DEFAULT '[]',
  risk TEXT NOT NULL, status TEXT NOT NULL, engagement TEXT NOT NULL, onboarded_on TEXT, billing_type TEXT, agreed_fee REAL,
  tags TEXT NOT NULL DEFAULT '[]', custom TEXT NOT NULL DEFAULT '{}', override_reason TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id), branch_id INTEGER NOT NULL REFERENCES branches(id),
  service_id INTEGER NOT NULL REFERENCES services(id), fy_id INTEGER NOT NULL REFERENCES financial_years(id), period_id INTEGER REFERENCES periods(id), title TEXT NOT NULL,
  responsible_id INTEGER NOT NULL REFERENCES users(id), reviewer_id INTEGER NOT NULL REFERENCES users(id), planned_start TEXT, due_date TEXT NOT NULL,
  priority TEXT NOT NULL, est_hours REAL, status TEXT NOT NULL, blocker TEXT, notes TEXT, source_id INTEGER, tags TEXT NOT NULL DEFAULT '[]', template_id INTEGER,
  created_by INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, started_at TEXT, submitted_at TEXT, approved_at TEXT, completed_at TEXT,
  completed_on TEXT, rework_count INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS tasks_scope ON tasks(branch_id, status, due_date);
CREATE TABLE IF NOT EXISTS checklist(id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id), text TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, done_by INTEGER, done_at TEXT);
CREATE TABLE IF NOT EXISTS time_entries(id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id), user_id INTEGER NOT NULL REFERENCES users(id), work_date TEXT NOT NULL, hours REAL NOT NULL, note TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id), submitted_by INTEGER NOT NULL, submitted_at TEXT NOT NULL, reviewer_id INTEGER, decided_at TEXT, decision TEXT, comment TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor_id INTEGER, entity TEXT NOT NULL, entity_id INTEGER, action TEXT NOT NULL, detail TEXT);
CREATE TABLE IF NOT EXISTS compliance(id INTEGER PRIMARY KEY, date TEXT NOT NULL, law TEXT NOT NULL, name TEXT NOT NULL, applies_to TEXT, checked TEXT NOT NULL, note TEXT, source TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE INDEX IF NOT EXISTS compliance_date ON compliance(date);
CREATE TABLE IF NOT EXISTS lead_generators(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, type TEXT NOT NULL, phone TEXT, email TEXT, branch_id INTEGER, notes TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, lead_date TEXT NOT NULL, name TEXT NOT NULL, contact_name TEXT, phone TEXT, email TEXT, branch_id INTEGER NOT NULL REFERENCES branches(id),
  generator_id INTEGER NOT NULL REFERENCES lead_generators(id), group_id INTEGER REFERENCES service_groups(id), stage TEXT NOT NULL, expected_fee REAL, next_follow_up TEXT,
  assigned_id INTEGER REFERENCES users(id), notes TEXT, created_by INTEGER NOT NULL, closed_on TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS register(id INTEGER PRIMARY KEY, reg_no TEXT NOT NULL UNIQUE, direction TEXT NOT NULL, fy TEXT NOT NULL, seq INTEGER NOT NULL, date TEXT NOT NULL,
  client_id INTEGER NOT NULL REFERENCES clients(id), group_id INTEGER NOT NULL REFERENCES service_groups(id), description TEXT NOT NULL, ref_no TEXT, mode TEXT NOT NULL,
  incharge_id INTEGER NOT NULL REFERENCES users(id), sent_by TEXT NOT NULL, received_by TEXT NOT NULL, due_date TEXT, status TEXT NOT NULL, remarks TEXT,
  created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, UNIQUE(direction, fy, seq));
CREATE INDEX IF NOT EXISTS register_date ON register(date);
CREATE TABLE IF NOT EXISTS updates(id INTEGER PRIMARY KEY, ref TEXT NOT NULL UNIQUE, topic TEXT NOT NULL, date TEXT NOT NULL, number TEXT, title TEXT NOT NULL, url TEXT NOT NULL, seen_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS updates_date ON updates(date);
CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), work_date TEXT NOT NULL,
  in_at TEXT NOT NULL, in_lat REAL, in_lng REAL, in_acc REAL, in_dist REAL, in_place TEXT, out_at TEXT, out_lat REAL, out_lng REAL, out_acc REAL, out_dist REAL, out_place TEXT, fixed_by INTEGER, fix_reason TEXT);
CREATE INDEX IF NOT EXISTS attendance_day ON attendance(work_date, user_id);
CREATE TABLE IF NOT EXISTS mail_log(id INTEGER PRIMARY KEY, ref TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, person_id INTEGER, name TEXT NOT NULL, email TEXT NOT NULL, status TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, error TEXT, created_on TEXT NOT NULL, next_try TEXT, sent_at TEXT);
CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY, quote_no TEXT NOT NULL UNIQUE, fy TEXT NOT NULL, seq INTEGER NOT NULL, date TEXT NOT NULL, valid_until TEXT NOT NULL, lead_id INTEGER NOT NULL REFERENCES leads(id),
  branch_id INTEGER NOT NULL REFERENCES branches(id), name TEXT NOT NULL, contact_name TEXT, email TEXT, address TEXT, lines TEXT NOT NULL, taxable INTEGER NOT NULL, round_off INTEGER NOT NULL, total INTEGER NOT NULL,
  status TEXT NOT NULL, edited INTEGER NOT NULL DEFAULT 0, client_id INTEGER REFERENCES clients(id), snapshot TEXT, created_by INTEGER NOT NULL, created_at TEXT NOT NULL, approved_by INTEGER, approved_at TEXT, UNIQUE(fy, seq));
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, invoice_no TEXT UNIQUE, fy TEXT, seq INTEGER, date TEXT NOT NULL, due_date TEXT NOT NULL, client_id INTEGER NOT NULL REFERENCES clients(id), branch_id INTEGER NOT NULL REFERENCES branches(id),
  client_gstin TEXT, pos_code TEXT NOT NULL, lines TEXT NOT NULL, taxable INTEGER NOT NULL, reimbursement INTEGER NOT NULL, cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, round_off INTEGER NOT NULL, total INTEGER NOT NULL,
  notes TEXT, status TEXT NOT NULL, cancel_reason TEXT, reminder_off INTEGER NOT NULL DEFAULT 0, reminders INTEGER NOT NULL DEFAULT 0, last_reminder TEXT, snapshot TEXT, tally_at TEXT,
  created_by INTEGER NOT NULL, created_at TEXT NOT NULL, finalised_by INTEGER, finalised_at TEXT, UNIQUE(fy, seq));
CREATE TABLE IF NOT EXISTS invoice_tasks(task_id INTEGER PRIMARY KEY REFERENCES tasks(id), invoice_id INTEGER NOT NULL REFERENCES invoices(id));
CREATE TABLE IF NOT EXISTS receipts(id INTEGER PRIMARY KEY, receipt_no TEXT NOT NULL UNIQUE, fy TEXT NOT NULL, seq INTEGER NOT NULL, date TEXT NOT NULL, client_id INTEGER NOT NULL REFERENCES clients(id), branch_id INTEGER NOT NULL REFERENCES branches(id),
  mode TEXT NOT NULL, reference TEXT, amount INTEGER NOT NULL, tds INTEGER NOT NULL, status TEXT NOT NULL, cancel_reason TEXT, snapshot TEXT, tally_at TEXT, created_by INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(fy, seq));
CREATE TABLE IF NOT EXISTS receipt_allocations(receipt_id INTEGER NOT NULL REFERENCES receipts(id), invoice_id INTEGER NOT NULL REFERENCES invoices(id), amount INTEGER NOT NULL, tds INTEGER NOT NULL, PRIMARY KEY(receipt_id, invoice_id));
CREATE TABLE IF NOT EXISTS credit_notes(id INTEGER PRIMARY KEY, note_no TEXT NOT NULL UNIQUE, fy TEXT NOT NULL, seq INTEGER NOT NULL, date TEXT NOT NULL, invoice_id INTEGER NOT NULL REFERENCES invoices(id), client_id INTEGER NOT NULL REFERENCES clients(id),
  branch_id INTEGER NOT NULL REFERENCES branches(id), reason TEXT NOT NULL, notes TEXT, lines TEXT NOT NULL, taxable INTEGER NOT NULL, reimbursement INTEGER NOT NULL, cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, round_off INTEGER NOT NULL,
  total INTEGER NOT NULL, status TEXT NOT NULL, cancel_reason TEXT, snapshot TEXT, tally_at TEXT, created_by INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(fy, seq));
CREATE TABLE IF NOT EXISTS advance_uses(id INTEGER PRIMARY KEY, receipt_id INTEGER NOT NULL REFERENCES receipts(id), invoice_id INTEGER NOT NULL REFERENCES invoices(id), amount INTEGER NOT NULL, date TEXT NOT NULL, tally_at TEXT);
CREATE TABLE IF NOT EXISTS retainers(id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id), branch_id INTEGER NOT NULL REFERENCES branches(id), group_id INTEGER NOT NULL REFERENCES service_groups(id), description TEXT NOT NULL,
  amount INTEGER NOT NULL, rate INTEGER NOT NULL, day INTEGER NOT NULL, start_month TEXT NOT NULL, end_month TEXT, active INTEGER NOT NULL DEFAULT 1, created_by INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS retainer_runs(retainer_id INTEGER NOT NULL REFERENCES retainers(id), month TEXT NOT NULL, invoice_id INTEGER, PRIMARY KEY(retainer_id, month));
CREATE TABLE IF NOT EXISTS expense_heads(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, tally_ledger TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, voucher_no TEXT NOT NULL UNIQUE, fy TEXT NOT NULL, seq INTEGER NOT NULL, date TEXT NOT NULL, branch_id INTEGER NOT NULL REFERENCES branches(id), head_id INTEGER NOT NULL REFERENCES expense_heads(id),
  paid_to TEXT NOT NULL, description TEXT, amount INTEGER NOT NULL, cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, tds INTEGER NOT NULL, paid INTEGER NOT NULL, mode TEXT NOT NULL, reference TEXT,
  status TEXT NOT NULL, cancel_reason TEXT, tally_at TEXT, created_by INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(fy, seq));
CREATE TABLE IF NOT EXISTS salaries(id INTEGER PRIMARY KEY, month TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), gross INTEGER NOT NULL, pf INTEGER NOT NULL, esi INTEGER NOT NULL, pt INTEGER NOT NULL, tds INTEGER NOT NULL, advance INTEGER NOT NULL,
  employer_pf INTEGER NOT NULL, employer_esi INTEGER NOT NULL, net INTEGER NOT NULL, status TEXT NOT NULL, paid_on TEXT, mode TEXT, reference TEXT, tally_at TEXT, created_by INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(month, user_id));
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT, 'audit history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT, 'audit history is append-only'); END;
`;

const ADDED = {
  users: ['birth_date TEXT'],
  firm: ['gstin TEXT', 'pan TEXT', 'state TEXT', 'website TEXT', 'bank_account_name TEXT', 'bank_name TEXT', 'bank_branch TEXT', 'bank_account_no TEXT', 'bank_account_type TEXT', 'bank_ifsc TEXT', 'upi_id TEXT',
    'signatory TEXT', 'signatory_title TEXT', 'payment_days REAL', 'quote_days REAL', 'invoice_terms TEXT', 'quote_terms TEXT'],
  service_groups: ['sac TEXT', 'tally_ledger TEXT'],
  clients: ['tally_ledger TEXT'],
  receipts: ['advance INTEGER NOT NULL DEFAULT 0', 'advance_tax TEXT', 'pos_code TEXT', 'purpose TEXT'],
  updates: ['kind TEXT'],
  tasks: ['not_billable INTEGER NOT NULL DEFAULT 0'],
};
// Suggested service accounting codes; the firm can change them under Masters > Service groups.
const SAC = { 'Audit & Assurance': '998221', 'Accounting & Bookkeeping': '998222', 'Financial Statements': '998222', 'Payroll & Labour Compliance': '998223', GST: '998231', 'Income Tax': '998231', 'TDS / TCS': '998231',
  'Notices & Litigation': '9982', 'ROC / MCA / Company Law': '9982', Advisory: '998311', 'Systems & Process': '998313' };

// Starting list of expense categories: [name, Tally ledger if it differs].
const HEADS = [['Rent', null], ['Electricity', 'Electricity Charges'], ['Internet and telephone', 'Telephone and Internet Charges'], ['Printing and stationery', null], ['Travel and conveyance', null], ['Software and subscriptions', null], ['Office maintenance', null],
  ['Staff welfare', null], ['Professional fees paid', null], ['Bank charges', null], ['Paid for clients (reimbursable)', 'Reimbursement of Expenses'], ['Other expenses', 'Miscellaneous Expenses']];

export function openDb(file) {
  if (file !== ':memory:') mkdirSync(dirname(file), { recursive: true });
  const raw = new DatabaseSync(file);
  raw.exec('PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;');
  raw.exec(SCHEMA);
  // Columns added after the first release. Existing data is only ever added to.
  for (const [table, columns] of Object.entries(ADDED)) {
    const have = new Set(raw.prepare(`SELECT name FROM pragma_table_info('${table}')`).all().map((c) => c.name));
    for (const c of columns) if (!have.has(c.split(' ')[0])) raw.exec(`ALTER TABLE ${table} ADD COLUMN ${c}`);
  }
  for (const [group, sac] of Object.entries(SAC)) raw.prepare('UPDATE service_groups SET sac=? WHERE name=? AND sac IS NULL').run(sac, group);
  if (!raw.prepare('SELECT 1 FROM expense_heads').get()) for (const [head, ledger] of HEADS) raw.prepare('INSERT INTO expense_heads(name,tally_ledger) VALUES(?,?)').run(head, ledger);
  const cache = new Map();
  const stmt = (sql) => cache.get(sql) ?? cache.set(sql, raw.prepare(sql)).get(sql);
  const db = {
    all: (sql, ...p) => stmt(sql).all(...p),
    get: (sql, ...p) => stmt(sql).get(...p),
    run: (sql, ...p) => stmt(sql).run(...p),
    insert(table, row) {
      const keys = Object.keys(row);
      return Number(db.run(`INSERT INTO ${table}(${keys.join(',')}) VALUES(${keys.map(() => '?').join(',')})`, ...keys.map((k) => row[k])).lastInsertRowid);
    },
    update(table, id, row) {
      const keys = Object.keys(row);
      if (keys.length) db.run(`UPDATE ${table} SET ${keys.map((k) => k + '=?').join(',')} WHERE id=?`, ...keys.map((k) => row[k]), id);
    },
    /** All-or-nothing unit of work. */
    tx(fn) {
      raw.exec('BEGIN IMMEDIATE');
      try { const out = fn(); raw.exec('COMMIT'); return out; }
      catch (e) { raw.exec('ROLLBACK'); throw e; }
    },
    audit(actorId, entity, entityId, action, detail) {
      db.insert('audit', { at: now(), actor_id: actorId, entity, entity_id: entityId, action, detail: detail ? JSON.stringify(detail) : null });
    },
    meta: (key) => db.get('SELECT value FROM meta WHERE key=?', key)?.value,
    setMeta: (key, value) => db.run('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', key, value),
    backupTo: (path) => raw.prepare('VACUUM INTO ?').run(path),
    close: () => raw.close(),
  };
  return db;
}
