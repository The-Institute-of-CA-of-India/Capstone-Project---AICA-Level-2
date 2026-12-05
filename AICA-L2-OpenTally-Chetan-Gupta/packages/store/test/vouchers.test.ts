/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Voucher tests: saare 9 types, per-type/per-FY numbering, transactional rejection, alter revision,
 * reversal netting aur DB triggers. Har test apna temp data root banata hai.
 */
import { afterEach, describe, expect, it } from "vitest";
import {
  balanceSheet,
  ledgerStatement,
  parseRupees,
  stockSummary,
  trialBalance,
  type VoucherEntry,
} from "@opentally/core";
import { fiscalYearOf, StoreError, type VoucherDraft } from "../src/index.js";
import { RANGE, cleanupStoreTest, codeOf, cr, dr, fixture, sample } from "./support.js";

afterEach(cleanupStoreTest);

describe("posting path", () => {
  it("posts every voucher type with its own sequence starting at 1", () => {
    const handle = sample();
    const f = fixture(handle);
    const date = "2026-04-10";

    const drafts: Omit<VoucherDraft, "date">[] = [
      {
        type: "SALES",
        entries: [dr(f.debtor, 118_000), cr(f.sales, 118_000)],
        stock: [{ itemId: f.item, godownId: f.main, direction: "OUT", qty: 1_000, rate: parseRupees("60") }],
      },
      {
        type: "PURCHASE",
        entries: [dr(f.purchases, 50_000), cr(f.creditor, 50_000)],
        stock: [{ itemId: f.item, godownId: f.main, direction: "IN", qty: 1_000, rate: parseRupees("50") }],
      },
      { type: "PAYMENT", entries: [dr(f.creditor, 20_000), cr(f.bank, 20_000)] },
      { type: "RECEIPT", entries: [dr(f.bank, 30_000), cr(f.debtor, 30_000)] },
      { type: "CONTRA", entries: [dr(f.bank, 10_000), cr(f.cash, 10_000)] },
      { type: "JOURNAL", entries: [dr(f.cash, 100), cr(f.capital, 100)] },
      { type: "CREDIT_NOTE", entries: [dr(f.sales, 5_000), cr(f.debtor, 5_000)] },
      { type: "DEBIT_NOTE", entries: [dr(f.creditor, 4_000), cr(f.purchases, 4_000)] },
      {
        type: "STOCK_JOURNAL",
        entries: [],
        stock: [
          { itemId: f.item, godownId: f.main, direction: "OUT", qty: 1_000, rate: parseRupees("60") },
          { itemId: f.item, godownId: f.store, direction: "IN", qty: 1_000, rate: parseRupees("60") },
        ],
      },
    ];

    const posted = drafts.map((draft) => handle.vouchers.post({ ...draft, date }));
    expect(posted).toHaveLength(9);
    expect(new Set(posted.map((voucher) => voucher.type)).size).toBe(9);
    expect(posted.every((voucher) => voucher.number === "1")).toBe(true);
    expect(posted.every((voucher) => voucher.status === "POSTED" && voucher.revision === 1)).toBe(true);

    const sales = posted.find((voucher) => voucher.type === "SALES")!;
    expect(sales.entries).toHaveLength(2);
    expect(sales.stock).toHaveLength(1);
    expect(sales.fy).toBe("2026-27");

    const stockJournal = posted.find((voucher) => voucher.type === "STOCK_JOURNAL")!;
    expect(stockJournal.entries).toEqual([]);
    expect(stockJournal.stock).toHaveLength(2);

    expect(handle.readState().vouchers).toHaveLength(9);
    const postRows = handle.audit.list().filter((row) => row.action === "post");
    expect(postRows).toHaveLength(9);
    expect(postRows.every((row) => row.before === null && row.entityType === "voucher")).toBe(true);
  });

  it("numbers per type and per financial year, and filters by date range", () => {
    const handle = sample();
    const f = fixture(handle);
    const entry: VoucherEntry[] = [dr(f.debtor, 100), cr(f.sales, 100)];
    const post = (date: string) => handle.vouchers.post({ type: "SALES", date, entries: entry });

    expect(post("2026-04-05").number).toBe("1");
    expect(post("2026-07-01").number).toBe("2");
    expect(post("2027-04-05").number).toBe("1");

    expect(fiscalYearOf("2026-04-01", "2026-04-01")).toEqual({
      label: "2026-27",
      from: "2026-04-01",
      to: "2027-03-31",
    });
    expect(fiscalYearOf("2027-03-31", "2026-04-01").label).toBe("2026-27");
    expect(fiscalYearOf("2027-04-01", "2026-04-01")).toEqual({
      label: "2027-28",
      from: "2027-04-01",
      to: "2028-03-31",
    });
    expect(fiscalYearOf("2026-03-31", "2026-04-01").label).toBe("2025-26");

    const sequences = handle.db
      .prepare("SELECT type, fy, next_number FROM sequences ORDER BY fy")
      .all() as unknown as { type: string; fy: string; next_number: number }[];
    expect(sequences).toEqual([
      { type: "SALES", fy: "2026-27", next_number: 3 },
      { type: "SALES", fy: "2027-28", next_number: 2 },
    ]);

    expect(handle.vouchers.list(RANGE)).toHaveLength(2);
    expect(handle.vouchers.list({ from: "2027-04-01", to: "2028-03-31" })).toHaveLength(1);
  });

  it("uses manual numbers and skips them when allocating automatically", () => {
    const handle = sample();
    const f = fixture(handle);
    const entries: VoucherEntry[] = [dr(f.cash, 100), cr(f.capital, 100)];
    const post = (number?: string) =>
      handle.vouchers.post({ type: "JOURNAL", date: "2026-04-10", entries, ...(number ? { number } : {}) });

    expect(post("2").number).toBe("2");
    expect(post().number).toBe("1");
    expect(post().number).toBe("3");
    expect(codeOf(() => post("2"))).toBe("voucher.number");
    expect(codeOf(() => post("A\nB"))).toBe("voucher.number");
    expect(handle.vouchers.list()).toHaveLength(3);
  });

  it("rejects an unbalanced voucher before any write, including the sequence", () => {
    const handle = sample();
    const f = fixture(handle);
    const auditBefore = handle.audit.list().length;

    let caught: unknown;
    try {
      handle.vouchers.post({ type: "JOURNAL", date: "2026-04-10", entries: [dr(f.cash, 100)] });
    } catch (error) {
      caught = error;
    }

    expect(caught).toBeInstanceOf(StoreError);
    const storeError = caught as StoreError;
    expect(storeError.code).toBe("voucher.invalid");
    expect(storeError.issues.map((issue) => issue.code)).toContain("voucher.unbalanced");
    expect(handle.vouchers.list()).toHaveLength(0);
    expect(handle.db.prepare("SELECT COUNT(*) AS count FROM sequences").get()).toMatchObject({ count: 0 });
    expect(handle.audit.list()).toHaveLength(auditBefore);
    expect(codeOf(() => handle.vouchers.post({ type: "JOURNAL", date: "2026-04-10", entries: [dr("missing", 100), cr(f.cash, 100)] }))).toBe(
      "voucher.invalid",
    );
  });

  it("keeps the reports tied after postings", () => {
    const handle = sample();
    const f = fixture(handle);
    handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 118_000), cr(f.sales, 118_000)],
    });

    const state = handle.readState();
    const tb = trialBalance(state, RANGE);
    expect(tb.difference).toBe(0);
    expect(balanceSheet(state, "2027-03-31").difference).toBe(0);
  });
});

describe("alter", () => {
  it("writes a new revision, keeps the number and hides the old row from reports", () => {
    const handle = sample();
    const f = fixture(handle);
    const original = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      narration: "first",
      entries: [dr(f.debtor, 10_000), cr(f.sales, 10_000)],
    });

    const revised = handle.vouchers.alter(original.id, {
      narration: "revised",
      entries: [dr(f.debtor, 15_000), cr(f.sales, 15_000)],
    });

    expect(revised.revision).toBe(2);
    expect(revised.number).toBe(original.number);
    expect(revised.parentId).toBe(original.id);
    expect(revised.narration).toBe("revised");
    expect(handle.vouchers.get(original.id)?.status).toBe("SUPERSEDED");
    expect(handle.vouchers.list().map((voucher) => voucher.id)).toEqual([revised.id]);
    // Purana revision poora mehfooz hai — sirf reports se chhupa hai.
    expect(handle.vouchers.get(original.id)?.entries).toEqual([dr(f.debtor, 10_000), cr(f.sales, 10_000)]);

    const tb = trialBalance(handle.readState(), RANGE);
    expect(tb.rows.find((row) => row.name === "Ravi Traders")?.closing).toBe(15_000);
    expect(tb.rows.find((row) => row.name === "Sales")?.closing).toBe(-15_000);

    const alterRow = handle.audit.list().find((row) => row.action === "alter");
    expect(alterRow?.before).toMatchObject({ id: original.id, status: "POSTED" });
    expect(alterRow?.after).toMatchObject({ id: revised.id, revision: 2, narration: "revised" });

    expect(codeOf(() => handle.vouchers.alter(original.id, { narration: "again" }))).toBe("voucher.superseded");
    expect(codeOf(() => handle.vouchers.alter(revised.id, { date: "2027-04-10" }))).toBe("voucher.fiscal-year");
  });

  it("replaces stock movements in the new revision and keeps the old ones intact", () => {
    const handle = sample();
    const f = fixture(handle);
    const original = handle.vouchers.post({
      type: "PURCHASE",
      date: "2026-04-10",
      entries: [dr(f.purchases, 50_000), cr(f.creditor, 50_000)],
      stock: [{ itemId: f.item, godownId: f.main, direction: "IN", qty: 1_000, rate: parseRupees("50") }],
    });

    const revised = handle.vouchers.alter(original.id, {
      stock: [{ itemId: f.item, godownId: f.main, direction: "IN", qty: 2_000, rate: parseRupees("50") }],
    });

    expect(revised.stock).toEqual([
      { itemId: f.item, godownId: f.main, direction: "IN", qty: 2_000, rate: parseRupees("50") },
    ]);
    expect(handle.vouchers.get(original.id)?.stock).toEqual([
      { itemId: f.item, godownId: f.main, direction: "IN", qty: 1_000, rate: parseRupees("50") },
    ]);
    const pen = stockSummary(handle.readState(), "2027-03-31").find((row) => row.itemId === f.item)!;
    expect(pen.inwardQty).toBe(2_000);
    expect(pen.closingQty).toBe(12_000);
  });
});

describe("reverse", () => {
  it("posts the opposite voucher, restores balances and refuses a second reversal", () => {
    const handle = sample();
    const f = fixture(handle);
    const original = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 60_000), cr(f.sales, 60_000)],
      stock: [{ itemId: f.item, godownId: f.main, direction: "OUT", qty: 10_000, rate: parseRupees("60") }],
    });

    const reversal = handle.vouchers.reverse(original.id, { narration: "customer returned the goods" });

    expect(reversal.number).toBe("2");
    expect(reversal.reversesId).toBe(original.id);
    expect(reversal.entries).toEqual([
      { ledgerId: f.debtor, dr: 0, cr: 60_000 },
      { ledgerId: f.sales, dr: 60_000, cr: 0 },
    ]);
    expect(reversal.stock[0]).toMatchObject({ direction: "IN", qty: 10_000, rate: parseRupees("60") });
    expect(handle.vouchers.get(original.id)?.status).toBe("REVERSED");

    const state = handle.readState();
    expect(ledgerStatement(state, f.debtor, RANGE).closing).toBe(0);
    expect(balanceSheet(state, "2027-03-31").difference).toBe(0);
    const pen = stockSummary(state, "2027-03-31").find((row) => row.itemId === f.item)!;
    expect(pen.closingQty).toBe(10_000);
    expect(pen.closingValue).toBe(60_000);

    const reverseRow = handle.audit.list().find((row) => row.action === "reverse");
    expect(reverseRow?.before).toMatchObject({ id: original.id, status: "POSTED" });
    expect(reverseRow?.after).toMatchObject({ id: reversal.id, status: "POSTED" });

    expect(codeOf(() => handle.vouchers.reverse(original.id))).toBe("voucher.already-reversed");
    expect(codeOf(() => handle.vouchers.alter(original.id, { narration: "x" }))).toBe("voucher.reversed");
  });

  it("numbers the reversal in the financial year of its own date", () => {
    const handle = sample();
    const f = fixture(handle);
    const original = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 100), cr(f.sales, 100)],
    });

    const reversal = handle.vouchers.reverse(original.id, { date: "2027-04-05" });

    expect(reversal.number).toBe("1");
    expect(reversal.fy).toBe("2027-28");
    expect(handle.vouchers.list()).toHaveLength(2);
    const sequences = handle.db
      .prepare("SELECT fy, next_number FROM sequences WHERE type = 'SALES' ORDER BY fy")
      .all() as unknown as { fy: string; next_number: number }[];
    expect(sequences).toEqual([
      { fy: "2026-27", next_number: 2 },
      { fy: "2027-28", next_number: 2 },
    ]);
  });

  it("keeps the reversal link when a reversal revision is altered", () => {
    const handle = sample();
    const f = fixture(handle);
    const original = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 60_000), cr(f.sales, 60_000)],
    });
    const reversal = handle.vouchers.reverse(original.id);

    const revised = handle.vouchers.alter(reversal.id, { narration: "corrected reversal" });

    expect(revised.reversesId).toBe(original.id);
    expect(revised.parentId).toBe(reversal.id);
    expect(revised.revision).toBe(2);
    expect(handle.vouchers.get(reversal.id)?.status).toBe("SUPERSEDED");
    expect(ledgerStatement(handle.readState(), f.debtor, RANGE).closing).toBe(0);
  });

  it("allows reversing a reversal and restores the original effect", () => {
    const handle = sample();
    const f = fixture(handle);
    const original = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 60_000), cr(f.sales, 60_000)],
      stock: [{ itemId: f.item, godownId: f.main, direction: "OUT", qty: 10_000, rate: parseRupees("60") }],
    });
    const reversal = handle.vouchers.reverse(original.id);
    const undo = handle.vouchers.reverse(reversal.id);

    expect(undo.reversesId).toBe(reversal.id);
    expect(handle.vouchers.get(reversal.id)?.status).toBe("REVERSED");
    expect(handle.vouchers.list()).toHaveLength(3);
    expect(ledgerStatement(handle.readState(), f.debtor, RANGE).closing).toBe(60_000);
    expect(balanceSheet(handle.readState(), "2027-03-31").difference).toBe(0);
  });
});

describe("append-only guards", () => {
  it("refuses raw updates, deletes and illegal status changes", () => {
    const handle = sample();
    const f = fixture(handle);
    handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 100), cr(f.sales, 100)],
      stock: [{ itemId: f.item, godownId: f.main, direction: "OUT", qty: 1_000, rate: parseRupees("60") }],
    });

    expect(() => handle.db.exec("UPDATE vouchers SET date = '2026-04-11'")).toThrow(/immutable/);
    expect(() => handle.db.exec("UPDATE vouchers SET narration = 'tampered'")).toThrow(/immutable/);
    expect(() => handle.db.exec("DELETE FROM vouchers")).toThrow(/append-only/);
    expect(() => handle.db.exec("UPDATE voucher_entries SET dr_paise = 1")).toThrow(/append-only/);
    expect(() => handle.db.exec("DELETE FROM voucher_entries")).toThrow(/append-only/);
    expect(() => handle.db.exec("UPDATE stock_movements SET qty_milli = 1")).toThrow(/append-only/);
    expect(() => handle.db.exec("DELETE FROM stock_movements")).toThrow(/append-only/);

    handle.db.exec("UPDATE vouchers SET status = 'REVERSED'");
    expect(() => handle.db.exec("UPDATE vouchers SET status = 'SUPERSEDED'")).toThrow(/status transition/);
    expect(handle.vouchers.get("missing")).toBeUndefined();
  });
});
