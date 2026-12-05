/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Core accounting tests — pehla seam. Yahan jo green hai, wahi store aur UI ka base hai.
 */
import { describe, expect, it } from "vitest";
import { applyRateBp, allocateProportionally, formatIndian, formatQuantity, parseQuantity, parseRupees } from "../src/money.js";
import { validateVoucher } from "../src/posting.js";
import { balanceSheet, gstSplit, ledgerStatement, profitAndLoss, stockSummary, trialBalance } from "../src/reports.js";
import type { PostingsState, Voucher } from "../src/types.js";

const state: PostingsState = {
  company: {
    id: "c1",
    name: "Acme Traders",
    fyStart: "2026-04-01",
    booksBegin: "2026-04-01",
    gstin: "27AAAAA0000A1Z5",
    stateCode: "27",
    currency: "INR",
  },
  groups: [
    { id: "g-assets", name: "Current Assets", nature: "ASSETS", parentId: null, isPrimary: false },
    { id: "g-sales", name: "Sales Accounts", nature: "INCOME", parentId: null, isPrimary: false },
    { id: "g-purchase", name: "Purchase Accounts", nature: "EXPENSES", parentId: null, isPrimary: false },
    { id: "g-duties", name: "Duties & Taxes", nature: "LIABILITIES", parentId: null, isPrimary: false },
    { id: "g-capital", name: "Capital Account", nature: "LIABILITIES", parentId: null, isPrimary: false },
  ],
  ledgers: [
    { id: "l-customer", name: "Ravi Traders", groupId: "g-assets", opening: 0, isBank: false, isCash: false },
    { id: "l-sales", name: "Sales", groupId: "g-sales", opening: 0, isBank: false, isCash: false },
    { id: "l-purchase", name: "Purchases", groupId: "g-purchase", opening: 0, isBank: false, isCash: false },
    { id: "l-cgst", name: "Output CGST", groupId: "g-duties", opening: 0, isBank: false, isCash: false },
    { id: "l-sgst", name: "Output SGST", groupId: "g-duties", opening: 0, isBank: false, isCash: false },
    { id: "l-cash", name: "Cash", groupId: "g-assets", opening: parseRupees("10000"), isBank: false, isCash: true },
    { id: "l-capital", name: "Capital", groupId: "g-capital", opening: parseRupees("-10000"), isBank: false, isCash: false },
  ],
  items: [
    { id: "i-pen", name: "Pen", unit: "NOS", gstRateBp: 1800, openingQty: 0, openingRate: 0 },
  ],
  godowns: [{ id: "gd-main", name: "Main Location" }],
  vouchers: [],
};

function salesVoucher(overrides: Partial<Voucher> = {}): Voucher {
  return {
    id: "v1",
    type: "SALES",
    number: "SAL-0001",
    date: "2026-04-10",
    narration: "Counter sale",
    entries: [
      { ledgerId: "l-customer", dr: parseRupees("1180.00"), cr: 0 },
      { ledgerId: "l-sales", dr: 0, cr: parseRupees("1000.00") },
      { ledgerId: "l-cgst", dr: 0, cr: parseRupees("90.00") },
      { ledgerId: "l-sgst", dr: 0, cr: parseRupees("90.00") },
    ],
    stock: [{ itemId: "i-pen", godownId: "gd-main", direction: "OUT", qty: parseQuantity("10"), rate: parseRupees("60") }],
    ...overrides,
  };
}

describe("money", () => {
  it("parses rupees into integer paise and rejects sub-paisa input", () => {
    expect(parseRupees("1234.56")).toBe(123456);
    expect(parseRupees("0.05")).toBe(5);
    expect(() => parseRupees("1.234")).toThrow(/not a rupee amount/);
  });

  it("groups digits the Indian way", () => {
    expect(formatIndian(parseRupees("12345678.90"))).toBe("1,23,45,678.90");
    expect(formatIndian(parseRupees("100000"))).toBe("1,00,000.00");
    expect(formatIndian(parseRupees("999.5"))).toBe("999.50");
    expect(formatIndian(parseRupees("-1234.5"))).toBe("-1,234.50");
  });

  it("keeps quantities in milli units", () => {
    expect(parseQuantity("2.5")).toBe(2500);
    expect(formatQuantity(2500)).toBe("2.5");
    expect(formatQuantity(2000)).toBe("2");
  });

  it("applies GST rates with half-up rounding", () => {
    expect(applyRateBp(100000, 1800)).toBe(18000);
    expect(applyRateBp(1, 1800)).toBe(0); // 0.18 paise rounds to 0
    expect(applyRateBp(3, 1800)).toBe(1); // 0.54 -> 1
  });

  it("allocates a total without losing a paisa", () => {
    const parts = allocateProportionally(100, [1, 1, 1]);
    expect(parts.reduce((a, b) => a + b, 0)).toBe(100);
    expect(parts).toEqual([34, 33, 33]);
  });

  it("splits intra-state GST into equal halves that tie", () => {
    const split = gstSplit(99999, 1800, false);
    expect(split.cgst + split.sgst).toBe(applyRateBp(99999, 1800));
    expect(gstSplit(100000, 1800, true).igst).toBe(18000);
  });
});

describe("voucher posting rules", () => {
  it("accepts a balanced sales voucher", () => {
    expect(validateVoucher(salesVoucher(), state)).toEqual([]);
  });

  it("rejects an unbalanced voucher and says by how much", () => {
    const broken = salesVoucher({
      entries: [
        { ledgerId: "l-customer", dr: parseRupees("1180"), cr: 0 },
        { ledgerId: "l-sales", dr: 0, cr: parseRupees("1000") },
      ],
    });
    const issues = validateVoucher(broken, state);
    expect(issues.map((issue) => issue.code)).toContain("voucher.unbalanced");
    expect(issues.find((issue) => issue.code === "voucher.unbalanced")?.message).toContain("18000");
  });

  it("rejects a voucher dated before books begin", () => {
    const early = salesVoucher({ date: "2026-03-31" });
    expect(validateVoucher(early, state).map((i) => i.code)).toContain("voucher.period");
  });

  it("rejects a line with both debit and credit, and unknown ledgers", () => {
    const bad = salesVoucher({
      entries: [
        { ledgerId: "l-customer", dr: 100, cr: 100 },
        { ledgerId: "l-missing", dr: 0, cr: 100 },
      ],
    });
    const codes = validateVoucher(bad, state).map((i) => i.code);
    expect(codes).toContain("entry.both-sides");
    expect(codes).toContain("entry.ledger");
  });

  it("rejects a zero-quantity stock movement", () => {
    const bad = salesVoucher({ stock: [{ itemId: "i-pen", godownId: "gd-main", direction: "OUT", qty: 0, rate: 0 }] });
    expect(validateVoucher(bad, state).map((i) => i.code)).toContain("stock.qty");
  });
});

describe("reports from postings", () => {
  const posted: PostingsState = {
    ...state,
    items: [{ ...state.items[0]!, openingQty: parseQuantity("20"), openingRate: parseRupees("50") }],
    vouchers: [salesVoucher()],
  };
  const range = { from: "2026-04-01", to: "2027-03-31" };

  it("ties the trial balance", () => {
    const tb = trialBalance(posted, range);
    expect(tb.difference).toBe(0);
    expect(tb.totalDr).toBe(tb.totalCr);
  });

  it("produces a balance sheet that tallies and a correct profit", () => {
    const bs = balanceSheet(posted, "2027-03-31");
    expect(bs.difference).toBe(0);
    const pnl = profitAndLoss(posted, range);
    expect(pnl.netProfit).toBe(parseRupees("1000"));
  });

  it("builds a ledger statement with a running balance", () => {
    const statement = ledgerStatement(posted, "l-customer", range);
    expect(statement.rows).toHaveLength(1);
    expect(statement.closing).toBe(parseRupees("1180"));
  });

  it("values closing stock with moving average", () => {
    const rows = stockSummary(posted, "2027-03-31");
    const pen = rows.find((row) => row.itemId === "i-pen")!;
    expect(pen.closingQty).toBe(parseQuantity("10"));
    // 20 @ 50 = 1000, sale of 10 @ avg 50 leaves 500.
    expect(pen.closingValue).toBe(parseRupees("500"));
  });

  it("refuses to build a statement for an unknown ledger", () => {
    expect(() => ledgerStatement(posted, "l-missing", range)).toThrow(/does not exist/);
  });
});
