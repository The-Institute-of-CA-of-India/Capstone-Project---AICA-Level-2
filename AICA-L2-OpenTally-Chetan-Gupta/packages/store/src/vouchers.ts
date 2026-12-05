/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Voucher posting ka ek hi raasta: validate -> transaction -> sequence -> insert -> audit.
 * Delete kabhi nahi hota: alter naya revision likhta hai (purana SUPERSEDED), reverse ek ulta
 * voucher post karta hai. Balance wahi core rules se check hote hain jo UI form use karega.
 */
import { randomUUID } from "node:crypto";
import type { DatabaseSync } from "node:sqlite";
import type {
  BillAllocation,
  Company,
  DateRange,
  PostingsState,
  StockMovement,
  Voucher,
  VoucherEntry,
  VoucherTypeId,
} from "@opentally/core";
import { VOUCHER_TYPES, validateVoucher } from "@opentally/core";
import { appendAudit, type AuditMoment } from "./audit.js";
import { assertSettlementsCovered, billBalances, billIssues, duplicateBillIssues, loadBillAllocations } from "./bills.js";
import { transaction } from "./db.js";
import { StoreError } from "./errors.js";
import { listGodowns, listGroups, listLedgers, listStockItems } from "./repository.js";
import { requireIsoDate } from "./validate.js";

export type VoucherStatus = "POSTED" | "SUPERSEDED" | "REVERSED";

/** Core Voucher + woh bookkeeping jo sirf store jaanta hai (revision chain, status). */
export interface VoucherRecord extends Voucher {
  fy: string;
  revision: number;
  status: VoucherStatus;
  parentId: string | null;
  reversesId: string | null;
}

export interface VoucherDraft {
  type: VoucherTypeId;
  date: string;
  /** Manual number; nahi diya to sequence se allocate hota hai. */
  number?: string;
  narration?: string;
  entries: readonly VoucherEntry[];
  stock?: readonly StockMovement[];
  /** Party ledger par bill-wise allocations (optional). */
  bills?: readonly BillAllocation[];
}

export interface AlterVoucherInput {
  date?: string;
  narration?: string;
  entries?: readonly VoucherEntry[];
  stock?: readonly StockMovement[];
  bills?: readonly BillAllocation[];
}

export interface ReverseVoucherOptions {
  date?: string;
  narration?: string;
}

export interface FiscalYear {
  /** e.g. "2026-27" — window ka start year + next year ka last two digits. */
  label: string;
  from: string;
  to: string;
}

interface VoucherRow {
  id: string;
  type: string;
  number: string;
  fy: string;
  date: string;
  narration: string | null;
  revision: number;
  status: string;
  parent_id: string | null;
  reverses_id: string | null;
  created_at: string;
  created_by: string;
}

interface EntryRow {
  ledger_id: string;
  dr_paise: number;
  cr_paise: number;
}

interface MovementRow {
  item_id: string;
  godown_id: string;
  direction: string;
  qty_milli: number;
  rate_paise: number;
}

const VOUCHER_COLUMNS =
  "id, type, number, fy, date, narration, revision, status, parent_id, reverses_id, created_at, created_by";
const DAY_MS = 86_400_000;

// ---------- public API ----------

export function postVoucher(
  db: DatabaseSync,
  company: Company,
  draft: VoucherDraft,
  moment: AuditMoment,
): VoucherRecord {
  const type = requireType(draft.type);

  return transaction(db, () => {
    const fy = fiscalYearOf(draft.date, company.fyStart);
    const number =
      draft.number === undefined || draft.number.trim() === ""
        ? allocateNumber(db, type, fy.label)
        : claimNumber(db, type, fy.label, draft.number);

    const voucher: Voucher = {
      id: randomUUID(),
      type,
      number,
      date: draft.date,
      entries: [...draft.entries],
      stock: [...(draft.stock ?? [])],
      bills: [...(draft.bills ?? [])],
      ...(draft.narration !== undefined && draft.narration.trim() !== "" ? { narration: draft.narration } : {}),
    };

    assertPostable(db, company, voucher);
    insertVoucher(db, voucher, { fy: fy.label, revision: 1, status: "POSTED", parentId: null, reversesId: null }, moment);

    const record = mustVoucher(db, voucher.id);
    appendAudit(db, { ...moment, action: "post", entityType: "voucher", entityId: record.id, after: record });
    return record;
  });
}

export function alterVoucher(
  db: DatabaseSync,
  company: Company,
  id: string,
  changes: AlterVoucherInput,
  moment: AuditMoment,
): VoucherRecord {
  return transaction(db, () => {
    const original = mustVoucher(db, id);
    if (original.status === "SUPERSEDED") {
      throw new StoreError("voucher.superseded", `voucher ${original.number} was already replaced by a later revision`);
    }
    if (original.status === "REVERSED") {
      throw new StoreError("voucher.reversed", `voucher ${original.number} is reversed; post a new voucher instead`);
    }

    const date = changes.date ?? original.date;
    const fy = fiscalYearOf(date, company.fyStart);
    if (fy.label !== original.fy) {
      throw new StoreError(
        "voucher.fiscal-year",
        `cannot move voucher ${original.number} from FY ${original.fy} to ${fy.label}; post a new voucher instead`,
        { field: "date" },
      );
    }

    const narration = changes.narration ?? original.narration;
    const revised: Voucher = {
      id: randomUUID(),
      type: original.type,
      number: original.number,
      date,
      entries: [...(changes.entries ?? original.entries)],
      stock: [...(changes.stock ?? original.stock)],
      bills: [...(changes.bills ?? original.bills ?? [])],
      ...(narration ? { narration } : {}),
    };

    // Purana revision abhi POSTED hai; uske bills ko is revision ke checks me nahi ginna hai.
    assertPostable(db, company, revised, original.id);
    const billsBefore = billBalances(db);
    // Pehle purana SUPERSEDED, phir naya revision: warna live-number unique index clash karega.
    setStatus(db, original.id, "SUPERSEDED");
    insertVoucher(
      db,
      revised,
      {
        fy: original.fy,
        revision: original.revision + 1,
        status: "POSTED",
        parentId: original.id,
        // Reversal ka revision apna link na khoye — warna drill-down toot jata hai.
        reversesId: original.reversesId,
      },
      moment,
    );

    assertSettlementsCovered(db, billsBefore);

    const record = mustVoucher(db, revised.id);
    appendAudit(db, { ...moment, action: "alter", entityType: "voucher", entityId: record.id, before: original, after: record });
    return record;
  });
}

export function reverseVoucher(
  db: DatabaseSync,
  company: Company,
  id: string,
  options: ReverseVoucherOptions,
  moment: AuditMoment,
): VoucherRecord {
  return transaction(db, () => {
    const original = mustVoucher(db, id);
    if (original.status === "REVERSED") {
      throw new StoreError("voucher.already-reversed", `voucher ${original.number} is already reversed`);
    }
    if (original.status === "SUPERSEDED") {
      throw new StoreError("voucher.superseded", `voucher ${original.number} was replaced by a later revision`);
    }

    const date = options.date ?? original.date;
    const fy = fiscalYearOf(date, company.fyStart);

    const reversal: Voucher = {
      id: randomUUID(),
      type: original.type,
      number: allocateNumber(db, original.type, fy.label),
      date,
      entries: original.entries.map((entry) => ({ ledgerId: entry.ledgerId, dr: entry.cr, cr: entry.dr })),
      stock: original.stock.map((movement) => ({
        ...movement,
        direction: movement.direction === "IN" ? "OUT" : "IN",
      })),
      // Bill rows original ke saath jaate hain: reversal ki date se original ke bills effect chhod
      // dete hain, isliye reversal ko kuch allot nahi karna — na koi naya bill, na settlement.
      bills: [],
      narration: options.narration ?? `Reversal of ${original.number}`,
    };

    assertPostable(db, company, reversal);
    const billsBefore = billBalances(db);
    insertVoucher(
      db,
      reversal,
      { fy: fy.label, revision: 1, status: "POSTED", parentId: null, reversesId: original.id },
      moment,
    );
    setStatus(db, original.id, "REVERSED");
    assertSettlementsCovered(db, billsBefore);

    const record = mustVoucher(db, reversal.id);
    appendAudit(db, { ...moment, action: "reverse", entityType: "voucher", entityId: record.id, before: original, after: record });
    return record;
  });
}

export function getVoucher(db: DatabaseSync, id: string): VoucherRecord | undefined {
  const row = db.prepare(`SELECT ${VOUCHER_COLUMNS} FROM vouchers WHERE id = ?`).get(id) as unknown as
    | VoucherRow
    | undefined;
  return row ? mapVoucher(db, row) : undefined;
}

/** Reports ke liye live vouchers: superseded revisions chhup jate hain, reversal apna effect rakhta hai. */
export function listVouchers(db: DatabaseSync, range?: DateRange): VoucherRecord[] {
  const rows = (
    range
      ? db
          .prepare(
            `SELECT ${VOUCHER_COLUMNS} FROM vouchers WHERE status <> 'SUPERSEDED' AND date >= ? AND date <= ? ORDER BY date ASC, rowid ASC`,
          )
          .all(range.from, range.to)
      : db
          .prepare(`SELECT ${VOUCHER_COLUMNS} FROM vouchers WHERE status <> 'SUPERSEDED' ORDER BY date ASC, rowid ASC`)
          .all()
  ) as unknown as VoucherRow[];
  return rows.map((row) => mapVoucher(db, row));
}

// ---------- fiscal year & numbering ----------

/** Company ke FY anchor (fyStart ka month/day) se date ka fiscal window nikalta hai. */
export function fiscalYearOf(date: string, fyStart: string): FiscalYear {
  requireIsoDate(date, "voucher", "date");
  requireIsoDate(fyStart, "company", "fyStart");

  const month = Number(fyStart.slice(5, 7));
  const day = Number(fyStart.slice(8, 10));
  let startYear = Number(date.slice(0, 4));
  let from = isoDate(Date.UTC(startYear, month - 1, day));

  if (date < from) {
    startYear -= 1;
    from = isoDate(Date.UTC(startYear, month - 1, day));
  }

  const nextStart = Date.UTC(startYear + 1, month - 1, day);
  return {
    label: `${startYear}-${String((startYear + 1) % 100).padStart(2, "0")}`,
    from,
    to: isoDate(nextStart - DAY_MS),
  };
}

function isoDate(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

function allocateNumber(db: DatabaseSync, type: VoucherTypeId, fy: string): string {
  const row = db.prepare("SELECT next_number FROM sequences WHERE type = ? AND fy = ?").get(type, fy) as unknown as
    | { next_number: number }
    | undefined;
  let candidate = row?.next_number ?? 1;

  // Manual numbers sequence ko peeche chhod sakte hain; live number dobara mat do.
  while (liveNumberExists(db, type, fy, String(candidate))) candidate += 1;

  db.prepare(
    `INSERT INTO sequences (type, fy, next_number) VALUES (?, ?, ?)
     ON CONFLICT (type, fy) DO UPDATE SET next_number = excluded.next_number`,
  ).run(type, fy, candidate + 1);

  return String(candidate);
}

function claimNumber(db: DatabaseSync, type: VoucherTypeId, fy: string, raw: string): string {
  const number = raw.trim();
  if (number.length === 0) {
    throw new StoreError("voucher.number", "voucher number cannot be blank", { field: "number" });
  }
  if (number.length > 64) {
    throw new StoreError("voucher.number", "voucher number is longer than 64 characters", { field: "number" });
  }
  if (/[\u0000-\u001f\u007f]/.test(number)) {
    throw new StoreError("voucher.number", "voucher number cannot contain control characters", { field: "number" });
  }
  if (liveNumberExists(db, type, fy, number)) {
    throw new StoreError("voucher.number", `voucher number ${number} already exists for ${type} in ${fy}`, {
      field: "number",
    });
  }
  return number;
}

function liveNumberExists(db: DatabaseSync, type: VoucherTypeId, fy: string, number: string): boolean {
  const row = db
    .prepare("SELECT 1 AS hit FROM vouchers WHERE type = ? AND fy = ? AND number = ? AND status <> 'SUPERSEDED'")
    .get(type, fy, number);
  return row !== undefined;
}

// ---------- insert & read ----------

interface InsertMeta {
  fy: string;
  revision: number;
  status: VoucherStatus;
  parentId: string | null;
  reversesId: string | null;
}

function insertVoucher(db: DatabaseSync, voucher: Voucher, meta: InsertMeta, moment: AuditMoment): void {
  db.prepare(
    `INSERT INTO vouchers
       (id, type, number, fy, date, narration, revision, status, parent_id, reverses_id, created_at, created_by)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
  ).run(
    voucher.id,
    voucher.type,
    voucher.number,
    meta.fy,
    voucher.date,
    voucher.narration ?? null,
    meta.revision,
    meta.status,
    meta.parentId,
    meta.reversesId,
    moment.at,
    moment.actor,
  );

  const entryStmt = db.prepare(
    "INSERT INTO voucher_entries (id, voucher_id, ledger_id, dr_paise, cr_paise) VALUES (?, ?, ?, ?, ?)",
  );
  for (const entry of voucher.entries) {
    entryStmt.run(randomUUID(), voucher.id, entry.ledgerId, entry.dr, entry.cr);
  }

  const movementStmt = db.prepare(
    "INSERT INTO stock_movements (id, voucher_id, item_id, godown_id, direction, qty_milli, rate_paise) VALUES (?, ?, ?, ?, ?, ?, ?)",
  );
  for (const movement of voucher.stock) {
    movementStmt.run(
      randomUUID(),
      voucher.id,
      movement.itemId,
      movement.godownId,
      movement.direction,
      movement.qty,
      movement.rate,
    );
  }

  const billStmt = db.prepare(
    "INSERT INTO bill_allocations (id, voucher_id, ledger_id, bill_type, reference, bill_date, due_date, amount_paise) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
  );
  for (const bill of voucher.bills ?? []) {
    billStmt.run(
      randomUUID(),
      voucher.id,
      bill.ledgerId,
      bill.type,
      bill.reference.trim(),
      bill.billDate ?? voucher.date,
      bill.dueDate ?? null,
      bill.amount,
    );
  }
}

function assertPostable(db: DatabaseSync, company: Company, voucher: Voucher, excludeVoucherId?: string): void {
  const state: PostingsState = {
    company,
    groups: listGroups(db),
    ledgers: listLedgers(db),
    items: listStockItems(db),
    godowns: listGodowns(db),
    vouchers: [],
  };
  const issues = [
    ...validateVoucher(voucher, state),
    ...billIssues(db, voucher, state.ledgers, excludeVoucherId),
    ...duplicateBillIssues(db, voucher, excludeVoucherId),
  ];
  if (issues.length === 0) return;
  const first = issues[0];
  const more = issues.length > 1 ? ` (+${issues.length - 1} more)` : "";
  throw new StoreError("voucher.invalid", `voucher rejected: ${first?.message ?? "invalid voucher"}${more}`, {
    issues,
  });
}

function mustVoucher(db: DatabaseSync, id: string): VoucherRecord {
  const record = getVoucher(db, id);
  if (!record) throw new StoreError("voucher.not-found", `voucher ${id} does not exist`);
  return record;
}

function setStatus(db: DatabaseSync, id: string, status: VoucherStatus): void {
  const result = db.prepare("UPDATE vouchers SET status = ? WHERE id = ? AND status = 'POSTED'").run(status, id);
  if (Number(result.changes) !== 1) {
    throw new StoreError("voucher.status", `voucher ${id} is not in a state that can move to ${status}`);
  }
}

function mapVoucher(db: DatabaseSync, row: VoucherRow): VoucherRecord {
  const narration = row.narration;
  const bills = loadBillAllocations(db, row.id);
  return {
    id: row.id,
    type: requireType(row.type),
    number: row.number,
    date: row.date,
    entries: loadEntries(db, row.id),
    stock: loadMovements(db, row.id),
    ...(bills.length > 0 ? { bills } : {}),
    fy: row.fy,
    revision: asInteger(row.revision, "vouchers.revision"),
    status: asStatus(row.status),
    parentId: row.parent_id,
    reversesId: row.reverses_id,
    createdBy: row.created_by,
    createdAt: row.created_at,
    ...(narration ? { narration } : {}),
  };
}

function loadEntries(db: DatabaseSync, voucherId: string): VoucherEntry[] {
  const rows = db
    .prepare("SELECT ledger_id, dr_paise, cr_paise FROM voucher_entries WHERE voucher_id = ? ORDER BY rowid")
    .all(voucherId) as unknown as EntryRow[];
  return rows.map((row) => ({
    ledgerId: row.ledger_id,
    dr: asInteger(row.dr_paise, "voucher_entries.dr_paise"),
    cr: asInteger(row.cr_paise, "voucher_entries.cr_paise"),
  }));
}

function loadMovements(db: DatabaseSync, voucherId: string): StockMovement[] {
  const rows = db
    .prepare(
      "SELECT item_id, godown_id, direction, qty_milli, rate_paise FROM stock_movements WHERE voucher_id = ? ORDER BY rowid",
    )
    .all(voucherId) as unknown as MovementRow[];
  return rows.map((row) => ({
    itemId: row.item_id,
    godownId: row.godown_id,
    direction: asDirection(row.direction),
    qty: asInteger(row.qty_milli, "stock_movements.qty_milli"),
    rate: asInteger(row.rate_paise, "stock_movements.rate_paise"),
  }));
}

function requireType(value: string): VoucherTypeId {
  const type = VOUCHER_TYPES.find((candidate) => candidate === value);
  if (!type) throw new StoreError("schema.corrupt", `vouchers.type has unknown value "${value}"`);
  return type;
}

function asDirection(value: string): "IN" | "OUT" {
  if (value === "IN" || value === "OUT") return value;
  throw new StoreError("schema.corrupt", `stock_movements.direction has unknown value "${value}"`);
}

function asStatus(value: string): VoucherStatus {
  if (value === "POSTED" || value === "SUPERSEDED" || value === "REVERSED") return value;
  throw new StoreError("schema.corrupt", `vouchers.status has unknown value "${value}"`);
}

function asInteger(value: number, column: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value)) {
    throw new StoreError("schema.corrupt", `${column} must be a safe integer`);
  }
  return value;
}
