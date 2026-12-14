/** Money is added up in paise so that rounding errors cannot creep in. */
import type { IsoDate } from "./dates";

export type Bill = {
  id: string;
  kind: "opening" | "fee" | "other";
  bill_date: IsoDate;
  amount: number;
  description: string | null;
};
export type Receipt = {
  id: string;
  received_on: IsoDate;
  amount: number;
  mode: string | null;
  reference: string | null;
};

export type LedgerLine = {
  id: string;
  type: "bill" | "receipt";
  date: IsoDate;
  label: string;
  amount: number;
  balance: number;
};

const paise = (rupees: number) => Math.round(Number(rupees) * 100);

export const sumMoney = (amounts: readonly number[]) =>
  amounts.reduce((total, a) => total + paise(a), 0) / 100;

/** Oldest first: opening balance, then bills before receipts on the same day. */
export function buildLedger(bills: readonly Bill[], receipts: readonly Receipt[]): LedgerLine[] {
  const lines = [
    ...bills.map((b) => ({
      id: b.id,
      type: "bill" as const,
      date: b.bill_date,
      order: b.kind === "opening" ? 0 : 1,
      label: b.kind === "opening" ? "Opening balance" : b.description || (b.kind === "fee" ? "Fee" : "Bill"),
      amount: Number(b.amount),
    })),
    ...receipts.map((r) => ({
      id: r.id,
      type: "receipt" as const,
      date: r.received_on,
      order: 2,
      label: ["Received", r.mode, r.reference].filter(Boolean).join(" · "),
      amount: Number(r.amount),
    })),
  ].sort(
    (a, b) =>
      Number(a.order !== 0) - Number(b.order !== 0) || a.date.localeCompare(b.date) || a.order - b.order,
  );

  let balance = 0;
  return lines.map(({ order: _, ...line }) => {
    balance += line.type === "bill" ? paise(line.amount) : -paise(line.amount);
    return { ...line, balance: balance / 100 };
  });
}

/** 1,50,000 or 1,500.50 */
export function formatMoney(amount: number): string {
  const decimals = paise(amount) % 100 ? 2 : 0;
  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(amount);
}

export const balanceLabel = (net: number) =>
  net > 0 ? `₹${formatMoney(net)} due` : net < 0 ? `₹${formatMoney(-net)} advance` : "Nothing due";
