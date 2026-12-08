-- Compliance Desk database structure (version 1)
-- Dates are stored as text in ISO format 'YYYY-MM-DD' so they sort correctly.
-- Timestamps are stored as 'YYYY-MM-DD HH:MM:SS' (local time of the server PC).

-- The CA firm using the software. Only one row is ever allowed (id = 1).
CREATE TABLE IF NOT EXISTS firm (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    name        TEXT NOT NULL,
    frn         TEXT,                      -- ICAI firm registration number
    gstin       TEXT,
    pan         TEXT,
    email       TEXT,
    phone       TEXT,
    address     TEXT,
    start_fy    TEXT,                      -- e.g. '2026-27'
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Everyone who can log in. Accounts are created only by an admin.
CREATE TABLE IF NOT EXISTS users (
    id                   INTEGER PRIMARY KEY,
    name                 TEXT NOT NULL,
    email                TEXT NOT NULL UNIQUE COLLATE NOCASE,
    whatsapp             TEXT,
    role                 TEXT NOT NULL CHECK (role IN ('admin', 'manager', 'partner', 'staff')),
    designation          TEXT,
    password_hash        TEXT NOT NULL,
    must_change_password INTEGER NOT NULL DEFAULT 1,  -- 1 = force change at next login
    active               INTEGER NOT NULL DEFAULT 1,
    last_login           TEXT,
    created_at           TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- The coloured boxes on the dashboard (GST returns, TDS returns ...).
CREATE TABLE IF NOT EXISTS modules (
    id          INTEGER PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,      -- short fixed name used by the program, e.g. 'gst_returns'
    name        TEXT NOT NULL,             -- name shown on screen
    colour      TEXT NOT NULL,             -- box background colour
    text_colour TEXT NOT NULL DEFAULT '#FFFFFF',
    enabled     INTEGER NOT NULL DEFAULT 1,
    is_custom   INTEGER NOT NULL DEFAULT 0,
    sort_order  INTEGER NOT NULL DEFAULT 0
);

-- One row per type of compliance, e.g. 'GSTR-3B monthly'.
CREATE TABLE IF NOT EXISTS compliance_rules (
    id                 INTEGER PRIMARY KEY,
    module_id          INTEGER NOT NULL REFERENCES modules(id),
    name               TEXT NOT NULL,
    frequency          TEXT NOT NULL CHECK (frequency IN ('monthly', 'quarterly', 'half-yearly', 'yearly', 'one-off')),
    due_rule           TEXT NOT NULL,      -- how to work out the standard due date (used by duedates.py)
    applies_to         TEXT,               -- client types, comma separated, e.g. 'company,LLP'
    needs_verification INTEGER NOT NULL DEFAULT 1,  -- 1 until the admin checks it against CBIC/CBDT
    active             INTEGER NOT NULL DEFAULT 1,
    notes              TEXT
);

-- Revised dates when CBIC/CBDT extend a deadline.
CREATE TABLE IF NOT EXISTS due_date_overrides (
    id               INTEGER PRIMARY KEY,
    rule_id          INTEGER NOT NULL REFERENCES compliance_rules(id),
    period           TEXT NOT NULL,         -- e.g. '2026-11' or 'Q2 2026-27'
    original_date    TEXT NOT NULL,
    revised_date     TEXT NOT NULL,
    notification_ref TEXT,                  -- e.g. circular / notification number
    entered_by       INTEGER REFERENCES users(id),
    entered_at       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (rule_id, period)
);

-- Client master.
CREATE TABLE IF NOT EXISTS clients (
    id               INTEGER PRIMARY KEY,
    name             TEXT NOT NULL,
    type             TEXT NOT NULL CHECK (type IN ('individual', 'HUF', 'firm', 'LLP', 'company', 'trust')),
    pan              TEXT,
    gstin            TEXT,
    email            TEXT,
    mobile           TEXT,
    contact_person   TEXT,
    assigned_user_id INTEGER REFERENCES users(id),
    active           INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_clients_pan   ON clients(pan);
CREATE INDEX IF NOT EXISTS idx_clients_gstin ON clients(gstin);

-- Which compliances apply to which client.
CREATE TABLE IF NOT EXISTS client_compliances (
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    rule_id   INTEGER NOT NULL REFERENCES compliance_rules(id),
    PRIMARY KEY (client_id, rule_id)
);

-- Work items. Effective due date = revised_due if present, else original_due.
CREATE TABLE IF NOT EXISTS tasks (
    id              INTEGER PRIMARY KEY,
    client_id       INTEGER REFERENCES clients(id),         -- empty for internal tasks
    rule_id         INTEGER REFERENCES compliance_rules(id), -- empty for manual tasks
    module_id       INTEGER REFERENCES modules(id),
    title           TEXT NOT NULL,
    period          TEXT,
    original_due    TEXT,
    revised_due     TEXT,
    assigned_to     INTEGER REFERENCES users(id),
    created_by      INTEGER REFERENCES users(id),
    status          TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (status IN ('Pending', 'Awaiting data', 'In progress', 'Filed', 'Closed')),
    remarks         TEXT,
    notes           TEXT,                   -- details for special tasks
    is_special      INTEGER NOT NULL DEFAULT 0,
    whatsapp_status TEXT,                   -- e.g. 'WhatsApp opened' for special tasks
    completed_at    TEXT,                   -- when status became Filed/Closed (for "filed this month")
    created_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_assigned ON tasks(assigned_to);
CREATE INDEX IF NOT EXISTS idx_tasks_due      ON tasks(original_due, revised_due);
-- Stops the same compliance being created twice for one client and period.
CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_unique_rule
    ON tasks(client_id, rule_id, period) WHERE rule_id IS NOT NULL;

-- Ready-made "documents required" emails, one row per topic.
CREATE TABLE IF NOT EXISTS email_templates (
    id               INTEGER PRIMARY KEY,
    topic            TEXT NOT NULL UNIQUE,  -- e.g. 'Tax audit'
    subject_template TEXT NOT NULL,
    opening_first    TEXT,                  -- tone: First request
    opening_gentle   TEXT,                  -- tone: Gentle reminder
    opening_urgent   TEXT,                  -- tone: Urgent
    checklist        TEXT                   -- one document per line
);

-- Record of every email sent (or saved as draft) from the app.
CREATE TABLE IF NOT EXISTS email_log (
    id         INTEGER PRIMARY KEY,
    to_address TEXT NOT NULL,
    cc         TEXT,
    subject    TEXT NOT NULL,
    body       TEXT NOT NULL,
    method     TEXT NOT NULL DEFAULT 'sent' CHECK (method IN ('sent', 'draft')),
    sent_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    sent_by    INTEGER REFERENCES users(id),
    client_id  INTEGER REFERENCES clients(id),
    task_id    INTEGER REFERENCES tasks(id)
);

-- GST and Income-tax notices register.
CREATE TABLE IF NOT EXISTS notices (
    id            INTEGER PRIMARY KEY,
    client_id     INTEGER NOT NULL REFERENCES clients(id),
    module        TEXT NOT NULL CHECK (module IN ('GST', 'IT')),
    reference_no  TEXT,
    section       TEXT,                     -- free text only, never used in calculations
    date_received TEXT,
    reply_due     TEXT,
    hearing_date  TEXT,
    status        TEXT NOT NULL DEFAULT 'Open',
    task_id       INTEGER REFERENCES tasks(id),
    remarks       TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Simple key/value settings (reminder days, backup folder, backup time ...).
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

-- The licence file contents. Only one row (id = 1).
CREATE TABLE IF NOT EXISTS licence (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    licence_text  TEXT NOT NULL,
    last_verified TEXT
);

-- Who changed what, and when.
CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER REFERENCES users(id),
    action     TEXT NOT NULL,              -- e.g. 'create', 'update', 'delete', 'login'
    table_name TEXT,
    record_id  INTEGER,
    details    TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);
