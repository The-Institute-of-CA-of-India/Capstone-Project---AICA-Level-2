/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Shared test support: temp company factories aur ek standard ledger/item fixture.
 * Yahi file store ke test seams ko ek shape deti hai — tests me setup duplicate nahi hota.
 */
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { parseRupees, type VoucherEntry } from "@opentally/core";
import { createCompany, StoreError, type CompanyHandle } from "../src/index.js";

const roots: string[] = [];
const handles: CompanyHandle[] = [];

export const RANGE = { from: "2026-04-01", to: "2027-03-31" };

export function root(): string {
  const dir = mkdtempSync(join(tmpdir(), "opentally-store-"));
  roots.push(dir);
  return dir;
}

export function track(handle: CompanyHandle): CompanyHandle {
  handles.push(handle);
  return handle;
}

export function sample(): CompanyHandle {
  return track(
    createCompany(root(), {
      name: "TallyCheck",
      fyStart: "2026-04-01",
      booksBegin: "2026-04-01",
    }),
  );
}

export function groupId(handle: CompanyHandle, name: string): string {
  const group = handle.groups.list().find((candidate) => candidate.name === name);
  if (!group) throw new Error(`test setup: group ${name} missing`);
  return group.id;
}

export function codeOf(run: () => unknown): string {
  try {
    run();
  } catch (error) {
    if (error instanceof StoreError) return error.code;
    if (error instanceof Error) return `${error.name}: ${error.message}`;
    return String(error);
  }
  return "no-error";
}

export interface Fixture {
  cash: string;
  capital: string;
  bank: string;
  sales: string;
  purchases: string;
  debtor: string;
  creditor: string;
  item: string;
  main: string;
  store: string;
}

/** Cash/Capital se balanced opening, ek item 10 @ ₹60 aur do godowns. */
export function fixture(handle: CompanyHandle): Fixture {
  const group = (name: string) => groupId(handle, name);
  const cash = handle.ledgers.create({
    name: "Cash",
    groupId: group("Cash-in-Hand"),
    opening: parseRupees("10000"),
    isCash: true,
  }).id;
  const capital = handle.ledgers.create({
    name: "Capital",
    groupId: group("Capital Account"),
    opening: parseRupees("-10000"),
  }).id;
  const bank = handle.ledgers.create({ name: "Bank", groupId: group("Bank Accounts"), isBank: true }).id;
  const sales = handle.ledgers.create({ name: "Sales", groupId: group("Sales Accounts") }).id;
  const purchases = handle.ledgers.create({ name: "Purchases", groupId: group("Purchase Accounts") }).id;
  const debtor = handle.ledgers.create({ name: "Ravi Traders", groupId: group("Sundry Debtors") }).id;
  const creditor = handle.ledgers.create({ name: "Supplier", groupId: group("Sundry Creditors") }).id;
  const item = handle.items.create({
    name: "Pen",
    unit: "NOS",
    gstRateBp: 1800,
    openingQty: 10_000,
    openingRate: parseRupees("60"),
  }).id;
  const main = handle.godowns.list()[0]!.id;
  const store = handle.godowns.create({ name: "Store" }).id;
  return { cash, capital, bank, sales, purchases, debtor, creditor, item, main, store };
}

export const dr = (ledgerId: string, amount: number): VoucherEntry => ({ ledgerId, dr: amount, cr: 0 });
export const cr = (ledgerId: string, amount: number): VoucherEntry => ({ ledgerId, dr: 0, cr: amount });

export function cleanupStoreTest(): void {
  for (const handle of handles.splice(0)) {
    try {
      handle.close();
    } catch {
      // Already closed in the test.
    }
  }
  for (const dir of roots.splice(0)) {
    rmSync(dir, { recursive: true, force: true });
  }
}
