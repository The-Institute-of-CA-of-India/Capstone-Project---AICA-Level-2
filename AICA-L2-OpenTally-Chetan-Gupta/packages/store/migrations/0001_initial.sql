-- OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE.
-- 0001 — M1 schema: company, chart of accounts, inventory masters, append-only audit log.
-- Money INTEGER paise, quantity INTEGER milli-units, dates TEXT YYYY-MM-DD. Koi float column nahi;
-- CHECK constraints DB level par bhi integer enforce karte hain.

CREATE TABLE company (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  fy_start    TEXT NOT NULL CHECK (length(fy_start) = 10),
  books_begin TEXT NOT NULL CHECK (length(books_begin) = 10),
  gstin       TEXT,
  state_code  TEXT,
  currency    TEXT NOT NULL DEFAULT 'INR' CHECK (currency IN ('INR')),
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE TABLE groups (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL COLLATE NOCASE UNIQUE,
  nature     TEXT NOT NULL CHECK (nature IN ('ASSETS', 'LIABILITIES', 'INCOME', 'EXPENSES')),
  parent_id  TEXT REFERENCES groups (id) ON DELETE RESTRICT,
  is_primary INTEGER NOT NULL CHECK (is_primary IN (0, 1))
);

CREATE INDEX groups_parent ON groups (parent_id);

CREATE TABLE ledgers (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL COLLATE NOCASE UNIQUE,
  group_id      TEXT NOT NULL REFERENCES groups (id) ON DELETE RESTRICT,
  opening_paise INTEGER NOT NULL DEFAULT 0 CHECK (typeof(opening_paise) = 'integer'),
  is_bank       INTEGER NOT NULL DEFAULT 0 CHECK (is_bank IN (0, 1)),
  is_cash       INTEGER NOT NULL DEFAULT 0 CHECK (is_cash IN (0, 1)),
  gstin         TEXT,
  created_at    TEXT NOT NULL
);

CREATE INDEX ledgers_group ON ledgers (group_id);

CREATE TABLE stock_items (
  id                 TEXT PRIMARY KEY,
  name               TEXT NOT NULL COLLATE NOCASE UNIQUE,
  unit               TEXT NOT NULL CHECK (unit IN ('NOS', 'KG', 'GMS', 'LTR', 'MTR', 'BOX', 'DOZ', 'PKT')),
  hsn                TEXT,
  gst_rate_bp        INTEGER NOT NULL DEFAULT 0 CHECK (gst_rate_bp BETWEEN 0 AND 10000),
  opening_qty_milli  INTEGER NOT NULL DEFAULT 0 CHECK (typeof(opening_qty_milli) = 'integer'),
  opening_rate_paise INTEGER NOT NULL DEFAULT 0 CHECK (opening_rate_paise >= 0),
  created_at         TEXT NOT NULL
);

CREATE TABLE godowns (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL COLLATE NOCASE UNIQUE,
  created_at TEXT NOT NULL
);

-- Append-only edit log. Triggers DB level par UPDATE/DELETE rok dete hain, taki koi bhi code path
-- (ya galti se likhi gayi SQL) history badal na sake.
CREATE TABLE audit_log (
  id          TEXT PRIMARY KEY,
  at          TEXT NOT NULL,
  actor       TEXT NOT NULL,
  action      TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id   TEXT NOT NULL,
  before_json TEXT,
  after_json  TEXT,
  trace_id    TEXT NOT NULL
);

CREATE INDEX audit_log_entity ON audit_log (entity_type, entity_id);
CREATE INDEX audit_log_at ON audit_log (at);

CREATE TRIGGER audit_log_append_only_update
BEFORE UPDATE ON audit_log
BEGIN
  SELECT RAISE(ABORT, 'audit_log is append-only: UPDATE is not allowed');
END;

CREATE TRIGGER audit_log_append_only_delete
BEFORE DELETE ON audit_log
BEGIN
  SELECT RAISE(ABORT, 'audit_log is append-only: DELETE is not allowed');
END;
