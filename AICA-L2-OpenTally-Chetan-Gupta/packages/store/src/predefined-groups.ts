/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * TallyPrime ke 28 predefined groups: 15 primary + 13 subgroups. Nature aur parent wahi hain
 * jo TallyHelp ke chart of accounts me documented hain, taki import/export aur reports match karein.
 * Array ka order hi seed order hai — parent apne child se pehle aata hai.
 */
import type { Nature } from "@opentally/core";

export interface PredefinedGroup {
  name: string;
  nature: Nature;
  /** Predefined parent ka naam; primary group ka null. */
  parent: string | null;
  isPrimary: boolean;
}

export const PREDEFINED_GROUPS: readonly PredefinedGroup[] = [
  // 15 primary groups
  { name: "Branch / Divisions", nature: "LIABILITIES", parent: null, isPrimary: true },
  { name: "Capital Account", nature: "LIABILITIES", parent: null, isPrimary: true },
  { name: "Current Assets", nature: "ASSETS", parent: null, isPrimary: true },
  { name: "Current Liabilities", nature: "LIABILITIES", parent: null, isPrimary: true },
  { name: "Direct Expenses", nature: "EXPENSES", parent: null, isPrimary: true },
  { name: "Direct Incomes", nature: "INCOME", parent: null, isPrimary: true },
  { name: "Fixed Assets", nature: "ASSETS", parent: null, isPrimary: true },
  { name: "Indirect Expenses", nature: "EXPENSES", parent: null, isPrimary: true },
  { name: "Indirect Incomes", nature: "INCOME", parent: null, isPrimary: true },
  { name: "Investments", nature: "ASSETS", parent: null, isPrimary: true },
  { name: "Loans (Liability)", nature: "LIABILITIES", parent: null, isPrimary: true },
  { name: "Misc. Expenses (ASSET)", nature: "ASSETS", parent: null, isPrimary: true },
  { name: "Purchase Accounts", nature: "EXPENSES", parent: null, isPrimary: true },
  { name: "Sales Accounts", nature: "INCOME", parent: null, isPrimary: true },
  { name: "Suspense A/c", nature: "LIABILITIES", parent: null, isPrimary: true },

  // 13 predefined subgroups
  { name: "Bank Accounts", nature: "ASSETS", parent: "Current Assets", isPrimary: false },
  { name: "Bank OD A/c", nature: "LIABILITIES", parent: "Loans (Liability)", isPrimary: false },
  { name: "Cash-in-Hand", nature: "ASSETS", parent: "Current Assets", isPrimary: false },
  { name: "Deposits (Asset)", nature: "ASSETS", parent: "Current Assets", isPrimary: false },
  { name: "Duties & Taxes", nature: "LIABILITIES", parent: "Current Liabilities", isPrimary: false },
  { name: "Loans & Advances (Asset)", nature: "ASSETS", parent: "Current Assets", isPrimary: false },
  { name: "Provisions", nature: "LIABILITIES", parent: "Current Liabilities", isPrimary: false },
  { name: "Reserves & Surplus", nature: "LIABILITIES", parent: "Capital Account", isPrimary: false },
  { name: "Secured Loans", nature: "LIABILITIES", parent: "Loans (Liability)", isPrimary: false },
  { name: "Stock-in-Hand", nature: "ASSETS", parent: "Current Assets", isPrimary: false },
  { name: "Sundry Creditors", nature: "LIABILITIES", parent: "Current Liabilities", isPrimary: false },
  { name: "Sundry Debtors", nature: "ASSETS", parent: "Current Assets", isPrimary: false },
  { name: "Unsecured Loans", nature: "LIABILITIES", parent: "Loans (Liability)", isPrimary: false },
];

/** Seed ke baad ka expected count — tests aur docs isi par assert karte hain. */
export const PREDEFINED_GROUP_COUNT = PREDEFINED_GROUPS.length;
