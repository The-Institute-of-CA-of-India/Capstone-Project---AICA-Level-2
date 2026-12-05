-- OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE.
-- 0004 — bill-wise tracking: party ledger par "Maintain balances bill-by-bill" flag aur uske
-- allocations. Bills voucher ke saath likhe jate hain; settlement same reference ke AGAINST_REF
-- allocation se hota hai. Rows append-only hain, isliye reversal/alter khud ko history me rakhte hain.

ALTER TABLE ledgers ADD COLUMN bill_wise INTEGER NOT NULL DEFAULT 0 CHECK (bill_wise IN (0, 1));

CREATE TABLE bill_allocations (
  id           TEXT PRIMARY KEY,
  voucher_id   TEXT NOT NULL REFERENCES vouchers (id) ON DELETE RESTRICT,
  ledger_id    TEXT NOT NULL REFERENCES ledgers (id) ON DELETE RESTRICT,
  bill_type    TEXT NOT NULL CHECK (bill_type IN ('NEW', 'AGAINST_REF', 'ADVANCE', 'ON_ACCOUNT', 'OPENING')),
  reference    TEXT NOT NULL CHECK (length(reference) BETWEEN 1 AND 64),
  bill_date    TEXT NOT NULL CHECK (length(bill_date) = 10),
  due_date     TEXT CHECK (due_date IS NULL OR length(due_date) = 10),
  amount_paise INTEGER NOT NULL CHECK (typeof(amount_paise) = 'integer' AND amount_paise > 0)
);

CREATE INDEX bill_allocations_voucher ON bill_allocations (voucher_id);
CREATE INDEX bill_allocations_ledger_reference ON bill_allocations (ledger_id, reference);

CREATE TRIGGER bill_allocations_no_update
BEFORE UPDATE ON bill_allocations
BEGIN
  SELECT RAISE(ABORT, 'bill allocations are append-only: UPDATE is not allowed');
END;

CREATE TRIGGER bill_allocations_no_delete
BEFORE DELETE ON bill_allocations
BEGIN
  SELECT RAISE(ABORT, 'bill allocations are append-only: DELETE is not allowed');
END;
