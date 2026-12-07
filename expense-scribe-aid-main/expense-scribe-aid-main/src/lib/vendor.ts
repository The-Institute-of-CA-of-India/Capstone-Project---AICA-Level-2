import type { Expense } from "./types";

const SUFFIXES: [RegExp, string][] = [
  [/\bprivate\b|\bpvt\b|\bpte\b|\bprv\b/g, "pvt"],
  [/\blimited\b|\bltd\b/g, "ltd"],
  [/\bcorporation\b|\bcorp\b/g, "corp"],
  [/\bcompany\b|\bco\b/g, "co"],
  [/\bincorporated\b|\binc\b/g, "inc"],
  [/\b(and)\b/g, "&"],
];

/** Canonical key so "Beijing Hotels Private Limited" == "Beijing Hotels Pvt. Ltd." */
export function vendorKey(name: string): string {
  let s = (name || "").toLowerCase().replace(/[.,'"()\-_/]+/g, " ");
  for (const [re, rep] of SUFFIXES) s = s.replace(re, rep);
  return s.replace(/\s+/g, " ").trim() || "unknown vendor";
}

/** Group key returning a display name (the most common original spelling). */
export function vendorGrouper(expenses: Expense[]) {
  const counts = new Map<string, Map<string, number>>();
  for (const e of expenses) {
    const k = vendorKey(e.vendor);
    const m = counts.get(k) ?? new Map<string, number>();
    const label = e.vendor.trim() || "Unknown vendor";
    m.set(label, (m.get(label) ?? 0) + 1);
    counts.set(k, m);
  }
  const display = new Map<string, string>();
  for (const [k, m] of counts) {
    display.set(k, [...m.entries()].sort((a, b) => b[1] - a[1] || b[0].length - a[0].length)[0]?.[0] ?? k);
  }
  return (e: Expense) => display.get(vendorKey(e.vendor)) ?? e.vendor;
}
