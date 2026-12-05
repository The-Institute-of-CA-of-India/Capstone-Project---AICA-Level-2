/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Domain types — OpenTally ka contract. Ledger/voucher/inventory ka shape yahan tay hota hai,
 * aur baaki sab packages isi par depend karte hain (kabhi ulta nahi).
 */
import type { Milli, Paise } from "./money.js";

export type Id = string;

/** Tally ke paanch nature: assets, liabilities, income, expenses (+ equity liabilities me hi aata hai). */
export type Nature = "ASSETS" | "LIABILITIES" | "INCOME" | "EXPENSES";

export interface Group {
  id: Id;
  name: string;
  nature: Nature;
  /** Predefined groups ka parent; primary groups ka null. */
  parentId: Id | null;
  isPrimary: boolean;
}

export interface Ledger {
  id: Id;
  name: string;
  groupId: Id;
  /** Opening balance: positive = debit, negative = credit (Tally convention). */
  opening: Paise;
  isBank: boolean;
  isCash: boolean;
  /** Tally ka "Maintain balances bill-by-bill"; sirf in ledgers par bill allocations allowed hain. */
  billWise?: boolean | undefined;
  /** GSTIN as entered, uppercase, no spaces; validation alag hoti hai. */
  gstin?: string | undefined;
}

export type Unit = "NOS" | "KG" | "GMS" | "LTR" | "MTR" | "BOX" | "DOZ" | "PKT";

export interface StockItem {
  id: Id;
  name: string;
  unit: Unit;
  hsn?: string | undefined;
  /** GST rate in basis points (18% => 1800). */
  gstRateBp: number;
  openingQty: Milli;
  /** Per-unit opening rate in paise. */
  openingRate: Paise;
}

export interface Godown {
  id: Id;
  name: string;
}

export type VoucherTypeId =
  | "SALES"
  | "PURCHASE"
  | "PAYMENT"
  | "RECEIPT"
  | "CONTRA"
  | "JOURNAL"
  | "CREDIT_NOTE"
  | "DEBIT_NOTE"
  | "STOCK_JOURNAL";

export interface VoucherEntry {
  ledgerId: Id;
  /** Debit amount in paise; exactly one of dr/cr is non-zero per entry. */
  dr: Paise;
  cr: Paise;
}

export interface StockMovement {
  itemId: Id;
  godownId: Id;
  direction: "IN" | "OUT";
  qty: Milli;
  /** Per-unit rate in paise. */
  rate: Paise;
}

/** Bill-wise allocation ka ek line. `AGAINST_REF` purane bill ko settle karta hai, baaki naya kholte hain. */
export interface BillAllocation {
  ledgerId: Id;
  type: "NEW" | "AGAINST_REF" | "ADVANCE" | "ON_ACCOUNT" | "OPENING";
  /** Bill number/reference; settlement isi reference se hota hai. */
  reference: string;
  /** Bill ki asli date; na di jaye to voucher date use hoti hai. */
  billDate?: string | undefined;
  dueDate?: string | undefined;
  /** Hamesha positive integer paise; direction allocation type se aata hai. */
  amount: Paise;
}

export interface Voucher {
  id: Id;
  type: VoucherTypeId;
  /** Display number, e.g. "SAL-0001". Uniqueness per type+FY is enforced by the store. */
  number: string;
  /** ISO date, company timezone assumed; time part optional. */
  date: string;
  narration?: string | undefined;
  entries: VoucherEntry[];
  stock: StockMovement[];
  bills?: BillAllocation[] | undefined;
  /** Audit trail anchor: who created it and when (ISO). */
  createdBy?: string | undefined;
  createdAt?: string | undefined;
}

export interface Company {
  id: Id;
  name: string;
  /** Financial year start, ISO date. */
  fyStart: string;
  /** Books beginning, ISO date; vouchers before this are rejected. */
  booksBegin: string;
  gstin?: string | undefined;
  stateCode?: string | undefined;
  currency: "INR";
}

export interface PostingsState {
  company: Company;
  groups: Group[];
  ledgers: Ledger[];
  items: StockItem[];
  godowns: Godown[];
  vouchers: Voucher[];
}
