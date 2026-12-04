-- OmniBooks schema. Amounts are INTEGER baisa. Dates are ISO 'YYYY-MM-DD'.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS company (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  legal_name TEXT NOT NULL, trading_name TEXT, cr_no TEXT, tin TEXT, vatin TEXT,
  vat_effective_date TEXT, vat_cert_no TEXT, vat_cert_expiry TEXT,
  licence_no TEXT, licence_expiry TEXT, lease_no TEXT, lease_expiry TEXT,
  fy_end TEXT DEFAULT '12-31', address TEXT, phone TEXT, logo_path TEXT
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT, description TEXT);

CREATE TABLE IF NOT EXISTS roles (
  code TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT, perms TEXT NOT NULL DEFAULT '[]',
  rank INTEGER DEFAULT 1, is_system INTEGER DEFAULT 0, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT, email TEXT,
  role TEXT NOT NULL REFERENCES roles(code),
  password_hash TEXT NOT NULL, must_change INTEGER DEFAULT 1, active INTEGER DEFAULT 1,
  last_login TEXT, failed_logins INTEGER DEFAULT 0, locked_until TEXT
);

CREATE TABLE IF NOT EXISTS accounts (
  code TEXT PRIMARY KEY, name TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('Asset','Liability','Equity','Revenue','COGS','Expense')),
  is_capital INTEGER DEFAULT 0, is_system INTEGER DEFAULT 0, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS vat_codes (
  code TEXT PRIMARY KEY, rate_bp INTEGER NOT NULL, description TEXT,
  input_recoverable INTEGER NOT NULL DEFAULT 0, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS vat_return_lines (
  key TEXT PRIMARY KEY, section INTEGER, box TEXT, label TEXT, sort INTEGER
);

CREATE TABLE IF NOT EXISTS vat_periods (
  id INTEGER PRIMARY KEY, name TEXT, start_date TEXT NOT NULL, end_date TEXT NOT NULL,
  due_date TEXT, status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','FILED')),
  filed_on TEXT, filed_by TEXT, ota_reference TEXT, note TEXT,
  UNIQUE(start_date)
);

CREATE TABLE IF NOT EXISTS suppliers (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, vatin TEXT, phone TEXT,
  default_account TEXT REFERENCES accounts(code), default_vat_code TEXT REFERENCES vat_codes(code),
  payment_terms_days INTEGER DEFAULT 30, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS customers (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, vatin TEXT, address TEXT, phone TEXT,
  credit_limit INTEGER DEFAULT 0, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS payment_methods (
  code TEXT PRIMARY KEY, name TEXT, clearing_account TEXT REFERENCES accounts(code), active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS sales_channels (code TEXT PRIMARY KEY, name TEXT, active INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS pos_item_map (
  pos_item_name TEXT PRIMARY KEY, revenue_account TEXT REFERENCES accounts(code), vat_code TEXT DEFAULT 'SR'
);

CREATE TABLE IF NOT EXISTS attachments (
  id INTEGER PRIMARY KEY, sha256 TEXT UNIQUE NOT NULL, original_name TEXT, mime TEXT, size INTEGER,
  uploaded_by TEXT, uploaded_at TEXT
);

-- ---------------- Ledger ----------------
CREATE TABLE IF NOT EXISTS journal_entries (
  id INTEGER PRIMARY KEY, je_no TEXT UNIQUE, date TEXT NOT NULL, period_id INTEGER REFERENCES vat_periods(id),
  source_type TEXT NOT NULL, source_id INTEGER, narrative TEXT,
  status TEXT NOT NULL DEFAULT 'POSTED' CHECK (status IN ('POSTED','REVERSED','REVERSAL')),
  reversal_of INTEGER REFERENCES journal_entries(id), adjusts_period_id INTEGER REFERENCES vat_periods(id),
  created_by TEXT, created_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_je_source ON journal_entries(source_type, source_id);
CREATE INDEX IF NOT EXISTS ix_je_date ON journal_entries(date);

CREATE TABLE IF NOT EXISTS journal_lines (
  id INTEGER PRIMARY KEY, je_id INTEGER NOT NULL REFERENCES journal_entries(id),
  account TEXT NOT NULL REFERENCES accounts(code),
  debit INTEGER NOT NULL DEFAULT 0 CHECK (debit >= 0), credit INTEGER NOT NULL DEFAULT 0 CHECK (credit >= 0),
  description TEXT,
  vat_code TEXT REFERENCES vat_codes(code), vat_dir TEXT CHECK (vat_dir IN ('OUT','IN') OR vat_dir IS NULL),
  vat_base INTEGER DEFAULT 0, vat_amount INTEGER DEFAULT 0, vat_recoverable INTEGER DEFAULT 0,
  party_type TEXT, party_id INTEGER
);
CREATE INDEX IF NOT EXISTS ix_jl_je ON journal_lines(je_id);
CREATE INDEX IF NOT EXISTS ix_jl_acct ON journal_lines(account);

-- ---------------- Sales ----------------
CREATE TABLE IF NOT EXISTS pos_import_batches (
  id INTEGER PRIMARY KEY, file_name TEXT, file_sha256 TEXT UNIQUE, imported_by TEXT, imported_at TEXT,
  row_count INTEGER, receipt_count INTEGER, date_from TEXT, date_to TEXT, status TEXT DEFAULT 'POSTED'
);

CREATE TABLE IF NOT EXISTS pos_receipts (
  id INTEGER PRIMARY KEY, rec_no TEXT UNIQUE NOT NULL, rec_seq INTEGER, order_no TEXT,
  receipt_datetime TEXT, date TEXT NOT NULL, order_type TEXT, table_no TEXT, waiter TEXT, guest TEXT,
  prepared_by TEXT, gross INTEGER NOT NULL, discount INTEGER DEFAULT 0, paid INTEGER, change_due INTEGER,
  vat_code TEXT, net INTEGER, vat INTEGER, batch_id INTEGER REFERENCES pos_import_batches(id),
  status TEXT DEFAULT 'POSTED', void_reason TEXT
);
CREATE INDEX IF NOT EXISTS ix_pos_date ON pos_receipts(date);

CREATE TABLE IF NOT EXISTS pos_receipt_lines (
  id INTEGER PRIMARY KEY, receipt_id INTEGER REFERENCES pos_receipts(id), item TEXT, qty TEXT, amount INTEGER,
  revenue_account TEXT
);

CREATE TABLE IF NOT EXISTS pos_receipt_payments (
  id INTEGER PRIMARY KEY, receipt_id INTEGER REFERENCES pos_receipts(id), method TEXT, amount INTEGER
);

CREATE TABLE IF NOT EXISTS pos_days (
  id INTEGER PRIMARY KEY, date TEXT NOT NULL, batch_id INTEGER REFERENCES pos_import_batches(id),
  je_id INTEGER REFERENCES journal_entries(id), receipts INTEGER, gross INTEGER, vat INTEGER,
  vat_on_day_total INTEGER, UNIQUE(date, batch_id)
);

CREATE TABLE IF NOT EXISTS daily_sales (
  id INTEGER PRIMARY KEY, date TEXT NOT NULL UNIQUE, note TEXT, gross INTEGER, vat INTEGER,
  status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);
CREATE TABLE IF NOT EXISTS daily_sales_lines (
  id INTEGER PRIMARY KEY, daily_sales_id INTEGER REFERENCES daily_sales(id), channel TEXT,
  payment_method TEXT, revenue_account TEXT, gross INTEGER, discount INTEGER DEFAULT 0, refunds INTEGER DEFAULT 0,
  vat_code TEXT, net INTEGER, vat INTEGER
);

CREATE TABLE IF NOT EXISTS sales_invoices (
  id INTEGER PRIMARY KEY, inv_no TEXT UNIQUE NOT NULL, seq INTEGER UNIQUE NOT NULL, date TEXT NOT NULL,
  supply_date TEXT, customer_id INTEGER REFERENCES customers(id), channel TEXT DEFAULT 'CATERING',
  net INTEGER, vat INTEGER, total INTEGER, notes TEXT,
  status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);
CREATE TABLE IF NOT EXISTS sales_invoice_lines (
  id INTEGER PRIMARY KEY, invoice_id INTEGER REFERENCES sales_invoices(id), description TEXT, qty TEXT,
  unit_price INTEGER, discount INTEGER DEFAULT 0, revenue_account TEXT, net INTEGER, vat_code TEXT, vat INTEGER
);

CREATE TABLE IF NOT EXISTS credit_notes (
  id INTEGER PRIMARY KEY, cn_no TEXT UNIQUE NOT NULL, seq INTEGER UNIQUE NOT NULL, date TEXT NOT NULL,
  invoice_id INTEGER NOT NULL REFERENCES sales_invoices(id), reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
  net INTEGER, vat INTEGER, total INTEGER, status TEXT DEFAULT 'POSTED', created_by TEXT
);

CREATE TABLE IF NOT EXISTS customer_receipts (
  id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), date TEXT, amount INTEGER,
  method TEXT, reference TEXT, status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);

CREATE TABLE IF NOT EXISTS aggregator_statements (
  id INTEGER PRIMARY KEY, platform TEXT, period_from TEXT, period_to TEXT, statement_date TEXT,
  gross_sales INTEGER, commission INTEGER, commission_vat INTEGER, other_fees INTEGER DEFAULT 0,
  other_fees_vat INTEGER DEFAULT 0, payout INTEGER, platform_vatin TEXT, attachment_id INTEGER,
  sales_in_pos INTEGER DEFAULT 0,
  status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);

-- ---------------- Purchases / expenses ----------------
CREATE TABLE IF NOT EXISTS purchase_invoices (
  id INTEGER PRIMARY KEY, supplier_id INTEGER NOT NULL REFERENCES suppliers(id), supplier_inv_no TEXT NOT NULL,
  inv_date TEXT NOT NULL, due_date TEXT, net INTEGER, vat INTEGER, total INTEGER,
  status TEXT NOT NULL DEFAULT 'POSTED' CHECK (status IN ('PENDING','POSTED','VOID','REJECTED')),
  void_reason TEXT, attachment_id INTEGER REFERENCES attachments(id), source TEXT DEFAULT 'MANUAL',
  created_by TEXT, created_at TEXT,
  UNIQUE(supplier_id, supplier_inv_no)
);
CREATE TABLE IF NOT EXISTS purchase_invoice_lines (
  id INTEGER PRIMARY KEY, invoice_id INTEGER REFERENCES purchase_invoices(id), account TEXT REFERENCES accounts(code),
  description TEXT, net INTEGER, vat_code TEXT, vat INTEGER, vat_recoverable INTEGER
);

CREATE TABLE IF NOT EXISTS supplier_payments (
  id INTEGER PRIMARY KEY, supplier_id INTEGER REFERENCES suppliers(id), date TEXT, amount INTEGER,
  method TEXT, reference TEXT, status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);

CREATE TABLE IF NOT EXISTS petty_cash_vouchers (
  id INTEGER PRIMARY KEY, voucher_no TEXT UNIQUE, date TEXT, payee TEXT, supplier_vatin TEXT,
  account TEXT REFERENCES accounts(code), description TEXT, net INTEGER, vat_code TEXT, vat INTEGER,
  vat_recoverable INTEGER, paid_from TEXT DEFAULT '1110',
  approver_name TEXT NOT NULL CHECK (length(trim(approver_name)) > 0),
  attachment_id INTEGER, status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);
CREATE TABLE IF NOT EXISTS petty_cash_topups (
  id INTEGER PRIMARY KEY, date TEXT, amount INTEGER, from_account TEXT, note TEXT,
  status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);

CREATE TABLE IF NOT EXISTS recurring_templates (
  id INTEGER PRIMARY KEY, name TEXT, supplier_id INTEGER REFERENCES suppliers(id), account TEXT,
  description TEXT, net INTEGER, vat_code TEXT, day_of_month INTEGER DEFAULT 1,
  start_date TEXT, end_date TEXT, last_run_month TEXT, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS payroll_journals (
  id INTEGER PRIMARY KEY, month TEXT UNIQUE, gross_wages INTEGER, allowances INTEGER DEFAULT 0,
  accommodation INTEGER DEFAULT 0, visa_fees INTEGER DEFAULT 0, paid_from TEXT DEFAULT '1000',
  note TEXT, status TEXT DEFAULT 'POSTED', void_reason TEXT, created_by TEXT
);

CREATE TABLE IF NOT EXISTS fixed_assets (
  id INTEGER PRIMARY KEY, tag TEXT UNIQUE, description TEXT, account TEXT REFERENCES accounts(code),
  cost INTEGER, in_service_date TEXT, life_months INTEGER, disposed_on TEXT, purchase_invoice_id INTEGER,
  active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS depreciation_runs (
  id INTEGER PRIMARY KEY, month TEXT UNIQUE, amount INTEGER, je_id INTEGER, run_by TEXT, run_at TEXT
);

-- ---------------- Bank & cash ----------------
CREATE TABLE IF NOT EXISTS bank_accounts (
  id INTEGER PRIMARY KEY, name TEXT, bank TEXT, account_no_masked TEXT, gl_account TEXT REFERENCES accounts(code)
);
CREATE TABLE IF NOT EXISTS bank_statement_lines (
  id INTEGER PRIMARY KEY, bank_account_id INTEGER REFERENCES bank_accounts(id), date TEXT, description TEXT,
  amount INTEGER, import_batch TEXT, matched_je_line INTEGER, matched_by TEXT, matched_at TEXT,
  UNIQUE(bank_account_id, date, description, amount)
);
CREATE TABLE IF NOT EXISTS cash_counts (
  id INTEGER PRIMARY KEY, date TEXT UNIQUE, counted_by TEXT, pos_cash_sales INTEGER, till_payouts INTEGER,
  deposited INTEGER, cash_counted INTEGER, variance INTEGER, note TEXT, deposit_je INTEGER
);

-- ---------------- Controls ----------------
CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY, doc_type TEXT, doc_id INTEGER, requested_by TEXT, requested_at TEXT,
  approver TEXT, decision TEXT, decided_at TEXT, comment TEXT
);
CREATE TABLE IF NOT EXISTS exception_reviews (
  id INTEGER PRIMARY KEY, rule_code TEXT, ref TEXT, reviewed_by TEXT, comment TEXT, reviewed_at TEXT,
  UNIQUE(rule_code, ref)
);
CREATE TABLE IF NOT EXISTS close_checklist (
  id INTEGER PRIMARY KEY, month TEXT, item_code TEXT, done_by TEXT, done_at TEXT, note TEXT,
  UNIQUE(month, item_code)
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, ts TEXT, username TEXT, table_name TEXT, row_id INTEGER, action TEXT,
  before_json TEXT, after_json TEXT, prev_hash TEXT, hash TEXT
);
