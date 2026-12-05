/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** Vouchers: post/alter/reverse/list/get. Entries aur stock arrays yahan shape-validate hote hain. */
import {
  BILL_TYPES,
  VOUCHER_TYPES,
  type BillAllocation,
  type DateRange,
  type StockMovement,
  type VoucherEntry,
} from "@opentally/core";
import type { AlterVoucherInput, CompanyHandle, VoucherDraft } from "@opentally/store";
import { ActionInputError, fields, isoDate, optionalText, oneOf, text, type Fields } from "./input.js";
import { defineAction, type Session } from "./registry.js";

function companyOf(session: Session): CompanyHandle {
  const handle = session.current();
  if (handle === null) throw new Error("voucher action invoked without an open company");
  return handle;
}

function entriesFrom(value: unknown): VoucherEntry[] {
  if (!Array.isArray(value) || value.length === 0) {
    throw new ActionInputError("entries", "entries must be a non-empty array");
  }
  return value.map((raw, index) => {
    const entry: Fields = fields(raw);
    return {
      ledgerId: entryText(entry, "ledgerId", index),
      dr: integerAt(entry, "dr", index),
      cr: integerAt(entry, "cr", index),
    };
  });
}

function stockFrom(value: unknown): StockMovement[] {
  if (!Array.isArray(value)) throw new ActionInputError("stock", "stock must be an array");
  return value.map((raw, index) => {
    const movement = fields(raw);
    const direction = movement.direction;
    if (direction !== "IN" && direction !== "OUT") {
      throw new ActionInputError(`direction[${index}]`, "stock direction must be IN or OUT");
    }
    return {
      itemId: entryText(movement, "itemId", index),
      godownId: entryText(movement, "godownId", index),
      direction,
      qty: integerAt(movement, "qty", index),
      rate: integerAt(movement, "rate", index),
    };
  });
}

function billsFrom(value: unknown): BillAllocation[] {
  if (value === undefined || value === null) return [];
  if (!Array.isArray(value)) throw new ActionInputError("bills", "bills must be an array");
  return value.map((raw, index) => {
    const bill = fields(raw);
    const billDate = optionalText(bill, "billDate");
    const dueDate = optionalText(bill, "dueDate");
    return {
      ledgerId: entryText(bill, "ledgerId", index),
      type: oneOf(bill, "type", BILL_TYPES),
      reference: entryText(bill, "reference", index),
      amount: integerAt(bill, "amount", index),
      ...(billDate !== undefined ? { billDate: isoDate(billDate, "billDate") } : {}),
      ...(dueDate !== undefined ? { dueDate: isoDate(dueDate, "dueDate") } : {}),
    };
  });
}

function entryText(input: Fields, key: string, index: number): string {
  const value = input[key];
  if (typeof value !== "string" || value.trim() === "") {
    throw new ActionInputError(`${key}[${index}]`, `${key} must be a non-empty string`);
  }
  return value;
}

function integerAt(input: Fields, key: string, index: number): number {
  const value = input[key];
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) {
    throw new ActionInputError(`${key}[${index}]`, `${key} must be a non-negative whole number`);
  }
  return value;
}

function rangeFrom(input: Fields): DateRange | undefined {
  const from = optionalText(input, "from");
  const to = optionalText(input, "to");
  if (from === undefined && to === undefined) return undefined;
  if (from === undefined || to === undefined) {
    throw new ActionInputError("from", "from and to must be given together");
  }
  return { from: isoDateText(input, "from"), to: isoDateText(input, "to") };
}

function isoDateText(input: Fields, key: string): string {
  return isoDate(text(input, key), key);
}

export function voucherActions() {
  return [
    defineAction<{ from?: string; to?: string }, ReturnType<CompanyHandle["vouchers"]["list"]>>({
      name: "vouchers.list",
      title: "List vouchers",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const range = rangeFrom(input);
        return range === undefined ? {} : { from: range.from, to: range.to };
      },
      run: (input, session) => {
        const range = input.from !== undefined && input.to !== undefined ? { from: input.from, to: input.to } : undefined;
        return companyOf(session).vouchers.list(range);
      },
    }),
    defineAction<{ id: string }, ReturnType<CompanyHandle["vouchers"]["get"]> | null>({
      name: "vouchers.get",
      title: "Voucher detail",
      requiresCompany: true,
      parse(raw) {
        return { id: text(fields(raw), "id") };
      },
      run: (input, session) => companyOf(session).vouchers.get(input.id) ?? null,
    }),
    defineAction<VoucherDraft, ReturnType<CompanyHandle["vouchers"]["post"]>>({
      name: "vouchers.post",
      title: "Post voucher",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const draft: VoucherDraft = {
          type: oneOf(input, "type", VOUCHER_TYPES),
          date: isoDateText(input, "date"),
          entries: entriesFrom(input.entries),
          stock: stockFrom(input.stock ?? []),
          bills: billsFrom(input.bills),
        };
        const number = optionalText(input, "number");
        const narration = optionalText(input, "narration");
        return {
          ...draft,
          ...(number !== undefined ? { number } : {}),
          ...(narration !== undefined ? { narration } : {}),
        };
      },
      run: (input, session) => companyOf(session).vouchers.post(input),
    }),
    defineAction<{ id: string; changes: AlterVoucherInput }, ReturnType<CompanyHandle["vouchers"]["alter"]>>({
      name: "vouchers.alter",
      title: "Alter voucher",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const id = text(input, "id");
        const changesInput = fields(input.changes);
        const date = optionalText(changesInput, "date");
        const narration = optionalText(changesInput, "narration");
        const entries = changesInput.entries === undefined ? undefined : entriesFrom(changesInput.entries);
        const stock = changesInput.stock === undefined ? undefined : stockFrom(changesInput.stock);
        const bills = changesInput.bills === undefined ? undefined : billsFrom(changesInput.bills);
        if (date === undefined && narration === undefined && entries === undefined && stock === undefined && bills === undefined) {
          throw new ActionInputError("changes", "alter needs at least one of date, narration, entries, stock, bills");
        }
        return {
          id,
          changes: {
            ...(date !== undefined ? { date: isoDate(date, "date") } : {}),
            ...(narration !== undefined ? { narration } : {}),
            ...(entries !== undefined ? { entries } : {}),
            ...(stock !== undefined ? { stock } : {}),
            ...(bills !== undefined ? { bills } : {}),
          },
        };
      },
      run: (input, session) => companyOf(session).vouchers.alter(input.id, input.changes),
    }),
    defineAction<{ id: string; date?: string; narration?: string }, ReturnType<CompanyHandle["vouchers"]["reverse"]>>({
      name: "vouchers.reverse",
      title: "Reverse voucher",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const id = text(input, "id");
        const date = optionalText(input, "date");
        const narration = optionalText(input, "narration");
        return {
          id,
          ...(date !== undefined ? { date: isoDate(date, "date") } : {}),
          ...(narration !== undefined ? { narration } : {}),
        };
      },
      run: (input, session) => companyOf(session).vouchers.reverse(input.id, input),
    }),
  ];
}
