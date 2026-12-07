import { money, moneyExact } from "./format";

export type AmountRow = { amount: number | string; currency?: string | null };

/** Groups rows by their own currency — amounts in different currencies are never added together. */
export function currencyTotals<T extends AmountRow>(rows: T[], fallback: string) {
  const map = new Map<string, { total: number; count: number; rows: T[] }>();
  for (const r of rows) {
    const k = r.currency || fallback;
    const prev = map.get(k) ?? { total: 0, count: 0, rows: [] as T[] };
    map.set(k, { total: prev.total + Number(r.amount), count: prev.count + 1, rows: [...prev.rows, r] });
  }
  return [...map.entries()].sort((a, b) => b[1].total - a[1].total);
}

export function formatCurrencyTotals(rows: AmountRow[], fallback: string, sep = " · ") {
  const t = currencyTotals(rows, fallback);
  return t.length ? t.map(([c, v]) => money(v.total, c)).join(sep) : money(0, fallback);
}

export function formatCurrencyTotalsExact(rows: AmountRow[], fallback: string, sep = "\n") {
  const t = currencyTotals(rows, fallback);
  return t.length ? t.map(([c, v]) => moneyExact(v.total, c)).join(sep) : moneyExact(0, fallback);
}
