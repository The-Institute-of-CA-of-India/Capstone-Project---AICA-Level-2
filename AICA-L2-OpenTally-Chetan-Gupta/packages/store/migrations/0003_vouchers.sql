-- OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE.
-- 0003 — M2: vouchers, ledger entries, stock movements aur per-type/per-FY numbering.
-- Edit kabhi delete nahi karta: alter ek naya revision row banata hai aur purana SUPERSEDED ho jata hai;
-- reverse ek ulta voucher post karta hai. Triggers posted data ko immutable rakhte hain.

CREATE TABLE vouchers (
  id          TEXT PRIMARY KEY,
  type        TEXT NOT NULL CHECK (type IN (
                'SALES', 'PURCHASE', 'PAYMENT', 'RECEIPT', 'CONTRA', 'JOURNAL',
                'CREDIT_NOTE', 'DEBIT_NOTE', 'STOCK_JOURNAL')),
  number      TEXT NOT NULL CHECK (length(number) BETWEEN 1 AND 64),
  fy          TEXT NOT NULL,
  date        TEXT NOT NULL CHECK (length(date) = 10),
  narration   TEXT,
  revision    INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
  status      TEXT NOT NULL DEFAULT 'POSTED' CHECK (status IN ('POSTED', 'SUPERSEDED', 'REVERSED')),
  parent_id   TEXT REFERENCES vouchers (id) ON DELETE RESTRICT,
  reverses_id TEXT REFERENCES vouchers (id) ON DELETE RESTRICT,
  created_at  TEXT NOT NULL,
  created_by  TEXT NOT NULL
);

-- Number per type per FY; purane revisions number reuse karte hain, isliye sirf live rows unique.
CREATE UNIQUE INDEX vouchers_number_live ON vouchers (type, fy, number) WHERE status <> 'SUPERSEDED';
CREATE INDEX vouchers_date ON vouchers (date);
CREATE INDEX vouchers_parent ON vouchers (parent_id);
CREATE INDEX vouchers_reverses ON vouchers (reverses_id);

CREATE TABLE voucher_entries (
  id         TEXT PRIMARY KEY,
  voucher_id TEXT NOT NULL REFERENCES vouchers (id) ON DELETE RESTRICT,
  ledger_id  TEXT NOT NULL REFERENCES ledgers (id) ON DELETE RESTRICT,
  dr_paise   INTEGER NOT NULL DEFAULT 0 CHECK (typeof(dr_paise) = 'integer' AND dr_paise >= 0),
  cr_paise   INTEGER NOT NULL DEFAULT 0 CHECK (typeof(cr_paise) = 'integer' AND cr_paise >= 0),
  CHECK ((dr_paise > 0 AND cr_paise = 0) OR (cr_paise > 0 AND dr_paise = 0))
);

CREATE INDEX voucher_entries_voucher ON voucher_entries (voucher_id);
CREATE INDEX voucher_entries_ledger ON voucher_entries (ledger_id);

CREATE TABLE stock_movements (
  id         TEXT PRIMARY KEY,
  voucher_id TEXT NOT NULL REFERENCES vouchers (id) ON DELETE RESTRICT,
  item_id    TEXT NOT NULL REFERENCES stock_items (id) ON DELETE RESTRICT,
  godown_id  TEXT NOT NULL REFERENCES godowns (id) ON DELETE RESTRICT,
  direction  TEXT NOT NULL CHECK (direction IN ('IN', 'OUT')),
  qty_milli  INTEGER NOT NULL CHECK (typeof(qty_milli) = 'integer' AND qty_milli > 0),
  rate_paise INTEGER NOT NULL CHECK (typeof(rate_paise) = 'integer' AND rate_paise >= 0)
);

CREATE INDEX stock_movements_voucher ON stock_movements (voucher_id);
CREATE INDEX stock_movements_item ON stock_movements (item_id);

CREATE TABLE sequences (
  type        TEXT NOT NULL,
  fy          TEXT NOT NULL,
  next_number INTEGER NOT NULL CHECK (next_number >= 1),
  PRIMARY KEY (type, fy)
);

-- Posted voucher ka data immutable; sirf status aage badh sakta hai (POSTED -> SUPERSEDED/REVERSED).
CREATE TRIGGER vouchers_immutable
BEFORE UPDATE ON vouchers
WHEN NEW.id IS NOT OLD.id
  OR NEW.type IS NOT OLD.type
  OR NEW.number IS NOT OLD.number
  OR NEW.fy IS NOT OLD.fy
  OR NEW.date IS NOT OLD.date
  OR NEW.narration IS NOT OLD.narration
  OR NEW.revision IS NOT OLD.revision
  OR NEW.parent_id IS NOT OLD.parent_id
  OR NEW.reverses_id IS NOT OLD.reverses_id
  OR NEW.created_at IS NOT OLD.created_at
  OR NEW.created_by IS NOT OLD.created_by
BEGIN
  SELECT RAISE(ABORT, 'posted vouchers are immutable: only status may change');
END;

CREATE TRIGGER vouchers_status_once
BEFORE UPDATE OF status ON vouchers
WHEN NOT (OLD.status = 'POSTED' AND NEW.status IN ('SUPERSEDED', 'REVERSED'))
BEGIN
  SELECT RAISE(ABORT, 'invalid voucher status transition');
END;

CREATE TRIGGER vouchers_no_delete
BEFORE DELETE ON vouchers
BEGIN
  SELECT RAISE(ABORT, 'vouchers are append-only: DELETE is not allowed');
END;

CREATE TRIGGER voucher_entries_no_update
BEFORE UPDATE ON voucher_entries
BEGIN
  SELECT RAISE(ABORT, 'voucher entries are append-only: UPDATE is not allowed');
END;

CREATE TRIGGER voucher_entries_no_delete
BEFORE DELETE ON voucher_entries
BEGIN
  SELECT RAISE(ABORT, 'voucher entries are append-only: DELETE is not allowed');
END;

CREATE TRIGGER stock_movements_no_update
BEFORE UPDATE ON stock_movements
BEGIN
  SELECT RAISE(ABORT, 'stock movements are append-only: UPDATE is not allowed');
END;

CREATE TRIGGER stock_movements_no_delete
BEFORE DELETE ON stock_movements
BEGIN
  SELECT RAISE(ABORT, 'stock movements are append-only: DELETE is not allowed');
END;
