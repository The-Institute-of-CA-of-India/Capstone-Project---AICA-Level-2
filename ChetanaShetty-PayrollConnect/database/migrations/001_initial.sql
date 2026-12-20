-- Payroll Connect - initial schema (shared by the Client and the CA application)
-- Amounts are stored as TEXT holding exact decimal strings (never binary floats).

CREATE TABLE IF NOT EXISTS app_settings (
    key            TEXT PRIMARY KEY,
    value          TEXT
);

CREATE TABLE IF NOT EXISTS user_roles (
    role           TEXT PRIMARY KEY,
    description    TEXT NOT NULL,
    permissions    TEXT NOT NULL            -- JSON array of permission codes
);

CREATE TABLE IF NOT EXISTS app_users (
    id             INTEGER PRIMARY KEY,
    username       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name      TEXT,
    role           TEXT NOT NULL REFERENCES user_roles(role),
    password_hash  TEXT NOT NULL,
    kek_salt       TEXT NOT NULL,
    wrapped_dek    TEXT NOT NULL,           -- data-encryption key wrapped with the user's password key
    active         INTEGER NOT NULL DEFAULT 1,
    failed_logins  INTEGER NOT NULL DEFAULT 0,
    locked_until   TEXT,
    created_at     TEXT NOT NULL,
    last_login_at  TEXT
);

CREATE TABLE IF NOT EXISTS companies (
    id                 INTEGER PRIMARY KEY,
    code               TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name               TEXT NOT NULL,
    address            TEXT,
    pan                TEXT,
    tan                TEXT,
    current_fy         INTEGER,
    contact_person     TEXT,
    email              TEXT,
    mobile             TEXT,
    payroll_frequency  TEXT NOT NULL DEFAULT 'Monthly',
    logo_path          TEXT,
    client_sign_pub    TEXT,                -- CA side: registered client signing key (TOFU)
    client_enc_pub     TEXT,                -- CA side: client encryption key for approved packages
    active             INTEGER NOT NULL DEFAULT 1,
    created_at         TEXT NOT NULL,
    updated_at         TEXT
);
CREATE INDEX IF NOT EXISTS ix_companies_name ON companies(name);
CREATE INDEX IF NOT EXISTS ix_companies_tan ON companies(tan);

CREATE TABLE IF NOT EXISTS company_settings (
    company_id     INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    key            TEXT NOT NULL,
    value          TEXT,
    PRIMARY KEY (company_id, key)
);

CREATE TABLE IF NOT EXISTS employees (
    id                  INTEGER PRIMARY KEY,
    company_id          INTEGER NOT NULL REFERENCES companies(id),
    emp_code            TEXT NOT NULL COLLATE NOCASE,
    name                TEXT NOT NULL,
    designation         TEXT,
    department          TEXT,
    employment_type     TEXT DEFAULT 'Payroll',
    status              TEXT NOT NULL DEFAULT 'Active',     -- Active | Resigned | Inactive
    pan_enc             TEXT,
    pan_hash            TEXT,
    pan_masked          TEXT,
    dob                 TEXT,
    doj                 TEXT,
    dor                 TEXT,
    residential_status  TEXT NOT NULL DEFAULT 'Resident',
    bank_name           TEXT,
    bank_account_enc    TEXT,
    bank_account_masked TEXT,
    ifsc                TEXT,
    incentive_eligible  INTEGER NOT NULL DEFAULT 0,
    regime_declared     TEXT,                                -- new | old | NULL (no intimation)
    created_at          TEXT NOT NULL,
    updated_at          TEXT,
    UNIQUE (company_id, emp_code)
);
CREATE INDEX IF NOT EXISTS ix_employees_company ON employees(company_id, status);
CREATE INDEX IF NOT EXISTS ix_employees_pan ON employees(pan_hash);

-- Salary structures: every revision is a new row (history is never overwritten)
CREATE TABLE IF NOT EXISTS salary_structures (
    id               INTEGER PRIMARY KEY,
    employee_id      INTEGER NOT NULL REFERENCES employees(id),
    effective_from   TEXT NOT NULL,                 -- YYYY-MM
    fixed_gross      TEXT NOT NULL DEFAULT '0',
    basic            TEXT NOT NULL DEFAULT '0',
    hra              TEXT NOT NULL DEFAULT '0',
    supplementary    TEXT NOT NULL DEFAULT '0',
    conveyance       TEXT NOT NULL DEFAULT '0',
    medical          TEXT NOT NULL DEFAULT '0',
    other_allowance  TEXT NOT NULL DEFAULT '0',
    pf_monthly       TEXT NOT NULL DEFAULT '0',
    pt_monthly       TEXT NOT NULL DEFAULT '0',
    employer_nps     TEXT NOT NULL DEFAULT '0',
    reason           TEXT,
    approved         INTEGER NOT NULL DEFAULT 1,
    created_by       TEXT,
    created_at       TEXT NOT NULL,
    UNIQUE (employee_id, effective_from)
);

-- Revision log for salary structures (who changed what and why)
CREATE TABLE IF NOT EXISTS salary_structure_revisions (
    id               INTEGER PRIMARY KEY,
    structure_id     INTEGER NOT NULL REFERENCES salary_structures(id),
    previous_json    TEXT,
    revised_json     TEXT NOT NULL,
    reason           TEXT,
    revised_by       TEXT,
    revised_at       TEXT NOT NULL
);

-- One payroll run per company / year / month / version
CREATE TABLE IF NOT EXISTS payroll_runs (
    id               INTEGER PRIMARY KEY,
    company_id       INTEGER NOT NULL REFERENCES companies(id),
    fy               INTEGER NOT NULL,              -- start year (2026 = 2026-27)
    month_index      INTEGER NOT NULL CHECK (month_index BETWEEN 1 AND 12),
    version          INTEGER NOT NULL DEFAULT 1,
    status           TEXT NOT NULL DEFAULT 'draft', -- draft|validated|submitted|imported|under_review|approved|reopened|superseded|historical
    source           TEXT NOT NULL DEFAULT 'manual',-- manual|excel|payroll_package|historical_import|approved_package
    submission_id    TEXT,
    calc_version     TEXT,
    locked           INTEGER NOT NULL DEFAULT 0,
    notes            TEXT,
    created_by       TEXT,
    created_at       TEXT NOT NULL,
    approved_by      TEXT,
    approved_at      TEXT,
    UNIQUE (company_id, fy, month_index, version)
);
CREATE INDEX IF NOT EXISTS ix_runs_company ON payroll_runs(company_id, fy, month_index, status);

-- Monthly attendance, earnings and deductions for one employee in one run
CREATE TABLE IF NOT EXISTS monthly_salary (
    id                    INTEGER PRIMARY KEY,
    run_id                INTEGER NOT NULL REFERENCES payroll_runs(id) ON DELETE CASCADE,
    employee_id           INTEGER NOT NULL REFERENCES employees(id),
    month_days            INTEGER NOT NULL,
    paid_days             TEXT NOT NULL DEFAULT '0',
    lwp_days              TEXT NOT NULL DEFAULT '0',
    holiday_days          TEXT NOT NULL DEFAULT '0',
    fixed_basic           TEXT NOT NULL DEFAULT '0',
    fixed_hra             TEXT NOT NULL DEFAULT '0',
    fixed_supplementary   TEXT NOT NULL DEFAULT '0',
    fixed_conveyance      TEXT NOT NULL DEFAULT '0',
    fixed_medical         TEXT NOT NULL DEFAULT '0',
    fixed_other_allowance TEXT NOT NULL DEFAULT '0',
    earned_basic          TEXT NOT NULL DEFAULT '0',
    earned_hra            TEXT NOT NULL DEFAULT '0',
    earned_supplementary  TEXT NOT NULL DEFAULT '0',
    earned_conveyance     TEXT NOT NULL DEFAULT '0',
    earned_medical        TEXT NOT NULL DEFAULT '0',
    earned_other_allowance TEXT NOT NULL DEFAULT '0',
    holiday_payment       TEXT NOT NULL DEFAULT '0',
    incentives            TEXT NOT NULL DEFAULT '0',
    commission            TEXT NOT NULL DEFAULT '0',
    bonus                 TEXT NOT NULL DEFAULT '0',
    subsistence_allowance TEXT NOT NULL DEFAULT '0',
    overtime              TEXT NOT NULL DEFAULT '0',
    arrears               TEXT NOT NULL DEFAULT '0',
    other_earnings        TEXT NOT NULL DEFAULT '0',
    perquisites           TEXT NOT NULL DEFAULT '0',
    employer_nps          TEXT NOT NULL DEFAULT '0',
    pf                    TEXT NOT NULL DEFAULT '0',
    vpf                   TEXT NOT NULL DEFAULT '0',
    esi                   TEXT NOT NULL DEFAULT '0',
    lwf                   TEXT NOT NULL DEFAULT '0',
    professional_tax      TEXT NOT NULL DEFAULT '0',
    advance_recovery      TEXT NOT NULL DEFAULT '0',
    loan_recovery         TEXT NOT NULL DEFAULT '0',
    other_deductions      TEXT NOT NULL DEFAULT '0',
    tds_normal            TEXT NOT NULL DEFAULT '0',
    tds_incentive         TEXT NOT NULL DEFAULT '0',
    earned_gross          TEXT NOT NULL DEFAULT '0',
    total_deductions      TEXT NOT NULL DEFAULT '0',
    net_pay               TEXT NOT NULL DEFAULT '0',
    adjustment_reason     TEXT,
    remarks               TEXT,
    UNIQUE (run_id, employee_id)
);
CREATE INDEX IF NOT EXISTS ix_monthly_employee ON monthly_salary(employee_id);

CREATE TABLE IF NOT EXISTS tax_declarations (
    id                     INTEGER PRIMARY KEY,
    employee_id            INTEGER NOT NULL REFERENCES employees(id),
    fy                     INTEGER NOT NULL,
    data_json              TEXT NOT NULL,          -- structured declaration (see core.tds_engine.Declaration)
    status                 TEXT NOT NULL DEFAULT 'provisional',  -- provisional | verified | rejected
    approval_status        TEXT NOT NULL DEFAULT 'pending',      -- pending | approved | rejected
    approved_by            TEXT,
    approved_at            TEXT,
    notes                  TEXT,
    updated_by             TEXT,
    updated_at             TEXT NOT NULL,
    UNIQUE (employee_id, fy)
);

CREATE TABLE IF NOT EXISTS tax_regime_selections (
    id               INTEGER PRIMARY KEY,
    employee_id      INTEGER NOT NULL REFERENCES employees(id),
    fy               INTEGER NOT NULL,
    regime           TEXT NOT NULL CHECK (regime IN ('new','old')),
    intimation_date  TEXT,
    approved_by      TEXT,
    approved_at      TEXT,
    remarks          TEXT,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS previous_employer_details (
    id               INTEGER PRIMARY KEY,
    employee_id      INTEGER NOT NULL REFERENCES employees(id),
    fy               INTEGER NOT NULL,
    employer_name    TEXT,
    employer_tan     TEXT,
    salary           TEXT NOT NULL DEFAULT '0',
    tds              TEXT NOT NULL DEFAULT '0',
    pf               TEXT NOT NULL DEFAULT '0',
    professional_tax TEXT NOT NULL DEFAULT '0',
    verified         INTEGER NOT NULL DEFAULT 0,
    UNIQUE (employee_id, fy)
);

CREATE TABLE IF NOT EXISTS annual_tax_computations (
    id               INTEGER PRIMARY KEY,
    employee_id      INTEGER NOT NULL REFERENCES employees(id),
    run_id           INTEGER REFERENCES payroll_runs(id) ON DELETE CASCADE,
    fy               INTEGER NOT NULL,
    regime           TEXT NOT NULL,
    annual_tax       TEXT NOT NULL,
    computation_json TEXT NOT NULL,
    calc_version     TEXT NOT NULL,
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_atc_emp ON annual_tax_computations(employee_id, fy);

CREATE TABLE IF NOT EXISTS monthly_tds (
    id               INTEGER PRIMARY KEY,
    run_id           INTEGER NOT NULL REFERENCES payroll_runs(id) ON DELETE CASCADE,
    employee_id      INTEGER NOT NULL REFERENCES employees(id),
    system_normal    TEXT NOT NULL DEFAULT '0',
    system_incentive TEXT NOT NULL DEFAULT '0',
    final_normal     TEXT NOT NULL DEFAULT '0',
    final_incentive  TEXT NOT NULL DEFAULT '0',
    override_reason  TEXT,
    overridden_by    TEXT,
    overridden_at    TEXT,
    annual_tax       TEXT,
    regime           TEXT,
    flags_json       TEXT,
    calc_version     TEXT,
    UNIQUE (run_id, employee_id)
);

CREATE TABLE IF NOT EXISTS tax_config_versions (
    id               INTEGER PRIMARY KEY,
    year_code        TEXT NOT NULL,
    config_version   TEXT NOT NULL,
    file_hash        TEXT NOT NULL,
    status           TEXT NOT NULL,                 -- approved | rejected | pending
    approved_by      TEXT,
    approved_at      TEXT,
    remarks          TEXT,
    config_json      TEXT,
    UNIQUE (year_code, file_hash)
);

CREATE TABLE IF NOT EXISTS payroll_submissions (
    id               INTEGER PRIMARY KEY,
    company_id       INTEGER NOT NULL REFERENCES companies(id),
    submission_id    TEXT NOT NULL UNIQUE,
    fy               INTEGER NOT NULL,
    month_index      INTEGER NOT NULL,
    version          INTEGER NOT NULL,
    direction        TEXT NOT NULL,                 -- outgoing (client) | incoming (CA)
    kind             TEXT NOT NULL DEFAULT 'payroll',  -- payroll | approvedpayroll
    file_name        TEXT,
    file_hash        TEXT NOT NULL,
    run_id           INTEGER REFERENCES payroll_runs(id),
    status           TEXT NOT NULL,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payroll_approvals (
    id               INTEGER PRIMARY KEY,
    run_id           INTEGER NOT NULL REFERENCES payroll_runs(id),
    action           TEXT NOT NULL,                 -- approved | reopened | rejected
    by_user          TEXT NOT NULL,
    at               TEXT NOT NULL,
    reason           TEXT
);

CREATE TABLE IF NOT EXISTS import_history (
    id               INTEGER PRIMARY KEY,
    company_id       INTEGER REFERENCES companies(id),
    file_name        TEXT,
    file_hash        TEXT,
    file_type        TEXT,
    rows_imported    INTEGER,
    result           TEXT,
    imported_by      TEXT,
    imported_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS export_history (
    id               INTEGER PRIMARY KEY,
    company_id       INTEGER REFERENCES companies(id),
    report           TEXT NOT NULL,
    file_name        TEXT,
    exported_by      TEXT,
    exported_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id               INTEGER PRIMARY KEY,
    ts               TEXT NOT NULL,
    username         TEXT,
    company_id       INTEGER,
    employee_id      INTEGER,
    entity           TEXT NOT NULL,
    action           TEXT NOT NULL,
    old_value        TEXT,
    new_value        TEXT,
    reason           TEXT,
    calc_version     TEXT,
    prev_hash        TEXT NOT NULL,
    row_hash         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_company ON audit_log(company_id, ts);

CREATE TABLE IF NOT EXISTS payroll_anomalies (
    id               INTEGER PRIMARY KEY,
    run_id           INTEGER NOT NULL REFERENCES payroll_runs(id) ON DELETE CASCADE,
    employee_id      INTEGER REFERENCES employees(id),
    kind             TEXT NOT NULL,
    severity         TEXT NOT NULL,                 -- high | medium | low
    method           TEXT NOT NULL,                 -- rule | statistical
    score            REAL,
    explanation      TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'open',  -- open | reviewed | dismissed
    reviewed_by      TEXT,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS column_mappings (
    id               INTEGER PRIMARY KEY,
    company_id       INTEGER REFERENCES companies(id),
    source_header    TEXT NOT NULL,
    target_field     TEXT NOT NULL,
    confirmed_by     TEXT,
    confirmed_at     TEXT NOT NULL,
    UNIQUE (company_id, source_header)
);
