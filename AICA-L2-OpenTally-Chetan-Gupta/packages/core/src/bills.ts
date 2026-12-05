/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Bill-wise tracking: har party ledger par bills (invoice/advance/on-account) allocate hote hain
 * aur settlement unhi references ke against hota hai. Ye module sirf pure rules rakhta hai —
 * store ke andar "kya bill pehle se open hai" wali check alag hoti hai (uske liye DB chahiye).
 */
import type { Issue } from "./posting.js";
import type { BillAllocation, Ledger, Voucher } from "./types.js";

export const BILL_TYPES = ["NEW", "AGAINST_REF", "ADVANCE", "ON_ACCOUNT", "OPENING"] as const;

/** +1 bill kholta hai, -1 kisi open bill ko settle karta hai. */
export function billEffect(allocation: Pick<BillAllocation, "type" | "amount">): number {
  return allocation.type === "AGAINST_REF" ? -allocation.amount : allocation.amount;
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

function isRealDate(value: string): boolean {
  if (!ISO_DATE.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00.000Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

/**
 * Voucher ke bill allocations ka shape check. Ledger bill-wise enabled hona chahiye, har
 * allocation usi voucher ki entry par ho, aur ek ledger ke allocations entry amount ke barabar
 * hone chahiye — warna baaki paisa chup-chaap "on account" ban jata aur report galat dikhti.
 */
export function validateBillAllocations(voucher: Voucher, ledgers: readonly Ledger[]): Issue[] {
  const bills = voucher.bills ?? [];
  if (bills.length === 0) return [];

  const issues: Issue[] = [];
  const ledgerById = new Map(ledgers.map((ledger) => [ledger.id, ledger]));
  const entryAmount = new Map<string, number>();
  for (const entry of voucher.entries) {
    entryAmount.set(entry.ledgerId, (entryAmount.get(entry.ledgerId) ?? 0) + entry.dr + entry.cr);
  }
  const allocated = new Map<string, number>();

  bills.forEach((bill, index) => {
    const field = `bills.${index}`;
    const ledger = ledgerById.get(bill.ledgerId);
    if (!ledger) {
      issues.push({ code: "bill.ledger", message: `bill ${index + 1}: ledger ${bill.ledgerId} does not exist`, field });
      return;
    }
    if (!ledger.billWise) {
      issues.push({
        code: "bill.not-enabled",
        message: `bill ${index + 1}: ledger ${ledger.name} does not maintain bill-wise details`,
        field,
      });
    }
    if (!entryAmount.has(bill.ledgerId)) {
      issues.push({
        code: "bill.entry",
        message: `bill ${index + 1}: ${ledger.name} has no entry in this voucher`,
        field,
      });
      return;
    }
    if (!BILL_TYPES.includes(bill.type)) {
      issues.push({ code: "bill.type", message: `bill ${index + 1}: unknown bill type ${String(bill.type)}`, field });
    }
    if (!Number.isSafeInteger(bill.amount) || bill.amount <= 0) {
      issues.push({ code: "bill.amount", message: `bill ${index + 1}: amount must be a positive integer in paise`, field });
      return;
    }
    const reference = bill.reference.trim();
    if (reference === "") {
      issues.push({ code: "bill.reference", message: `bill ${index + 1}: reference is required`, field });
    } else if (reference.length > 64) {
      issues.push({ code: "bill.reference", message: `bill ${index + 1}: reference is longer than 64 characters`, field });
    } else if (/[\u0000-\u001f\u007f]/.test(reference)) {
      issues.push({ code: "bill.reference", message: `bill ${index + 1}: reference contains control characters`, field });
    }
    if (bill.billDate !== undefined && !isRealDate(bill.billDate)) {
      issues.push({ code: "bill.date", message: `bill ${index + 1}: bill date must be a real YYYY-MM-DD date`, field });
    }
    if (bill.dueDate !== undefined && !isRealDate(bill.dueDate)) {
      issues.push({ code: "bill.date", message: `bill ${index + 1}: due date must be a real YYYY-MM-DD date`, field });
    }
    // Bill date na di jaye to voucher date hi effective bill date hai; due date usse pehle nahi ho sakti.
    const effectiveBillDate = bill.billDate ?? voucher.date;
    if (bill.dueDate !== undefined && isRealDate(bill.dueDate) && isRealDate(effectiveBillDate)) {
      if (bill.dueDate < effectiveBillDate) {
        issues.push({ code: "bill.date", message: `bill ${index + 1}: due date is before the bill date`, field });
      }
    }
    allocated.set(bill.ledgerId, (allocated.get(bill.ledgerId) ?? 0) + bill.amount);
  });

  for (const [ledgerId, total] of allocated) {
    const amount = entryAmount.get(ledgerId);
    if (amount === undefined) continue;
    if (total !== amount) {
      const name = ledgerById.get(ledgerId)?.name ?? ledgerId;
      issues.push({
        code: "bill.total",
        message: `bill allocations for ${name} total ${total} paise but the voucher entry is ${amount} paise`,
        field: "bills",
      });
    }
  }

  return issues;
}
