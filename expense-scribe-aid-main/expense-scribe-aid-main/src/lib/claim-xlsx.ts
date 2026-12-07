import { canonicalCity } from "@/lib/city";
import { vendorGrouper } from "@/lib/vendor";
import * as XLSX from "xlsx";
import type { Expense, Trip } from "./types";
import { fileSlug } from "./claim-pdf";
import { currencyTotals } from "./currency";

function summarise(expenses: Expense[], key: (e: Expense) => string) {
  const map = new Map<string, { count: number; rows: Expense[] }>();
  for (const e of expenses) {
    const k = key(e);
    const prev = map.get(k) ?? { count: 0, rows: [] as Expense[] };
    map.set(k, { count: prev.count + 1, rows: [...prev.rows, e] });
  }
  return [...map.entries()].sort(
    (a, b) =>
      b[1].rows.reduce((s, e) => s + Number(e.amount), 0) -
      a[1].rows.reduce((s, e) => s + Number(e.amount), 0),
  );
}

export function buildClaimWorkbook(
  trip: Trip,
  expenses: Expense[],
  range: { from: string; to: string },
) {
  const cur = trip.currency;
  const totals = currencyTotals(expenses, cur);
  const wb = XLSX.utils.book_new();

  const overview = XLSX.utils.aoa_to_sheet([
    ["Travel Reimbursement Claim"],
    ["Trip", trip.name],
    ["Destination", trip.destination ?? "—"],
    ["Trip duration", `${trip.start_date} to ${trip.end_date ?? "ongoing"}`],
    ["Claim period", `${range.from} to ${range.to}`],
    ["Trip currency", cur],
    ["Bills", expenses.length],
    ["Note", "Amounts are reported per currency and are never added together"],
    ...totals.map(([c, v]) => [`Total claimed (${c})`, v.total, `${v.count} bills`]),
    ["Status", trip.status],
  ]);
  overview["!cols"] = [{ wch: 18 }, { wch: 44 }];
  XLSX.utils.book_append_sheet(wb, overview, "Overview");

  const detail = XLSX.utils.json_to_sheet(
    [...expenses]
      .sort((a, b) => a.expense_date.localeCompare(b.expense_date))
      .map((e) => ({
        Date: e.expense_date,
        Vendor: e.vendor,
        Category: e.category,
        "Bill number": e.bill_number ?? "",
        "Paid by": e.payment_method ?? "",
        City: canonicalCity(e.city, e.address) || (e.city ?? ""),
        Country: e.country ?? "",
        Address: e.address ?? "",
        Latitude: e.latitude ?? "",
        Longitude: e.longitude ?? "",
        "Captured via": e.captured_via ?? "",
        Currency: e.currency || cur,
        Amount: Number(e.amount),
        Notes: e.notes ?? "",
        "Receipt file": e.receipt_path ?? "",
        "Captured at": e.created_at,
      })),
  );
  detail["!cols"] = [
    { wch: 12 },
    { wch: 26 },
    { wch: 14 },
    { wch: 16 },
    { wch: 14 },
    { wch: 18 },
    { wch: 16 },
    { wch: 40 },
    { wch: 12 },
    { wch: 12 },
    { wch: 14 },
    { wch: 10 },
    { wch: 12 },
    { wch: 30 },
    { wch: 34 },
    { wch: 22 },
  ];
  XLSX.utils.book_append_sheet(wb, detail, "Bill-wise");

  const sheets: [string, string, (e: Expense) => string][] = [
    ["Day-wise", "Date", (e) => e.expense_date],
    ["Vendor-wise", "Vendor", vendorGrouper(expenses)],
    ["Category-wise", "Category", (e) => e.category],
    ["Currency-wise", "Currency", (e) => e.currency || cur],
    [
      "Location-wise",
      "Location",
      (e) => [canonicalCity(e.city, e.address), e.country].filter(Boolean).join(", ") || "Location not captured",
    ],
  ];
  for (const [name, header, key] of sheets) {
    const rows = summarise(expenses, key);
    const body: (string | number)[][] = [];
    for (const [k, v] of rows) {
      for (const [c, cv] of currencyTotals(v.rows, cur)) {
        body.push([k, c, cv.count, cv.total]);
      }
    }
    const ws = XLSX.utils.aoa_to_sheet([
      [header, "Currency", "Bills", "Amount"],
      ...body,
      [],
      ...totals.map(([c, v]) => ["Total", c, v.count, v.total]),
    ]);
    ws["!cols"] = [{ wch: 26 }, { wch: 10 }, { wch: 8 }, { wch: 14 }];
    XLSX.utils.book_append_sheet(wb, ws, name);
  }

  XLSX.writeFile(wb, `${fileSlug(trip, range.from, range.to)}-claim.xlsx`);
}
