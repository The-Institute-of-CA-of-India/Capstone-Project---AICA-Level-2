import { canonicalCity } from "@/lib/city";
import { vendorGrouper } from "@/lib/vendor";
import jsPDF from "jspdf";
import autoTable from "jspdf-autotable";
import type { Expense, Trip } from "./types";
import { moneyExact, prettyDate } from "./format";
import { currencyTotals, formatCurrencyTotalsExact } from "./currency";

function sumBy(expenses: Expense[], key: (e: Expense) => string) {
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

function finalY(doc: jsPDF) {
  return (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY;
}

export type Invoice = { expense: Expense; dataUrl: string; format: "JPEG" | "PNG" };

export type ClaimPdfOptions = {
  from: string;
  to: string;
  invoices?: Invoice[];
};

export function fileSlug(trip: Trip, from: string, to: string) {
  return `${trip.name.replace(/[^a-z0-9]+/gi, "-").toLowerCase()}-${from}_${to}`;
}

export function buildClaimPdf(trip: Trip, expenses: Expense[], opts: ClaimPdfOptions) {
  const doc = new jsPDF({ unit: "pt", format: "a4", compress: true });
  const cur = trip.currency;
  const totals = currencyTotals(expenses, cur);
  const totalLine = totals.length
    ? totals.map(([c, v]) => moneyExact(v.total, c)).join("   ·   ")
    : moneyExact(0, cur);

  doc.setFontSize(18);
  doc.text("Travel Reimbursement Claim", 40, 50);
  doc.setFontSize(11);
  doc.setTextColor(90);
  doc.text(trip.name, 40, 70);
  const period = `${prettyDate(trip.start_date)}${trip.end_date ? ` – ${prettyDate(trip.end_date)}` : " – ongoing"}`;
  doc.text(`${trip.destination ? `${trip.destination} · ` : ""}${period}`, 40, 86);
  doc.text(`Claim period: ${prettyDate(opts.from)} – ${prettyDate(opts.to)}`, 40, 102);
  doc.setTextColor(20);
  doc.setFontSize(13);
  doc.text(`Total claimed: ${totalLine}`, 40, 126);
  doc.setFontSize(10);
  doc.setTextColor(90);
  doc.text(
    `Bills: ${expenses.length}   ·   Trip currency: ${cur}${
      totals.length > 1 ? "   ·   currencies reported separately, never combined" : ""
    }`,
    40,
    142,
  );
  doc.setTextColor(20);

  const byDay = sumBy(expenses, (e) => e.expense_date).sort((a, b) => a[0].localeCompare(b[0]));
  autoTable(doc, {
    startY: 160,
    head: [["Day-wise summary", "Bills", "Amount"]],
    body: byDay.map(([day, v]) => [prettyDate(day), String(v.count), formatCurrencyTotalsExact(v.rows, cur)]),
    headStyles: { fillColor: [109, 40, 217] },
    styles: { fontSize: 9 },
  });

  const byVendor = sumBy(expenses, vendorGrouper(expenses));
  autoTable(doc, {
    startY: finalY(doc) + 24,
    head: [["Vendor-wise summary", "Bills", "Amount"]],
    body: byVendor.map(([v, x]) => [v, String(x.count), formatCurrencyTotalsExact(x.rows, cur)]),
    headStyles: { fillColor: [6, 182, 212] },
    styles: { fontSize: 9 },
  });

  const byCategory = sumBy(expenses, (e) => e.category);
  autoTable(doc, {
    startY: finalY(doc) + 24,
    head: [["Category-wise summary", "Bills", "Amount"]],
    body: byCategory.map(([c, x]) => [c, String(x.count), formatCurrencyTotalsExact(x.rows, cur)]),
    headStyles: { fillColor: [52, 211, 153] },
    styles: { fontSize: 9 },
  });

  const byCity = sumBy(expenses, (e) => [canonicalCity(e.city, e.address), e.country].filter(Boolean).join(", ") || "Location not captured");
  autoTable(doc, {
    startY: finalY(doc) + 24,
    head: [["Location-wise summary", "Bills", "Amount"]],
    body: byCity.map(([c, x]) => [c, String(x.count), formatCurrencyTotalsExact(x.rows, cur)]),
    headStyles: { fillColor: [99, 102, 241] },
    styles: { fontSize: 9 },
  });

  const byCurrency = sumBy(expenses, (e) => e.currency || cur);
  autoTable(doc, {
    startY: finalY(doc) + 24,
    head: [["Currency-wise summary", "Bills", "Amount (as billed)"]],
    body: byCurrency.map(([c, x]) => [c, String(x.count), moneyExact(x.rows.reduce((s2, e) => s2 + Number(e.amount), 0), c)]),
    headStyles: { fillColor: [234, 138, 96] },
    styles: { fontSize: 9 },
  });

  doc.addPage();
  doc.setFontSize(14);
  doc.text("Bill-wise detail", 40, 50);
  autoTable(doc, {
    startY: 66,
    head: [["Date", "Vendor", "Category", "Bill no.", "Paid by", "City", "Country", "Location (GPS)", "Currency", "Amount"]],
    body: [...expenses]
      .sort((a, b) => a.expense_date.localeCompare(b.expense_date))
      .map((e) => [
        prettyDate(e.expense_date),
        e.vendor,
        e.category,
        e.bill_number ?? "—",
        e.payment_method ?? "—",
        canonicalCity(e.city, e.address) || e.city || "—",
        e.country ?? "—",
        e.latitude != null && e.longitude != null
          ? `${e.latitude.toFixed(5)}, ${e.longitude.toFixed(5)}`
          : "—",
        e.currency || cur,
        moneyExact(Number(e.amount), e.currency || cur),
      ]),
    foot: totals.map(([c, v]) => ["", "", "", "", "", "", "", "", `Total ${c}`, moneyExact(v.total, c)]),
    headStyles: { fillColor: [26, 14, 46] },
    footStyles: { fillColor: [245, 239, 255], textColor: 20 },
    styles: { fontSize: 9 },
  });

  for (const inv of opts.invoices ?? []) {
    const e = inv.expense;
    doc.addPage();
    doc.setFontSize(13);
    doc.setTextColor(20);
    doc.text(`Invoice · ${e.vendor}`, 40, 50);
    doc.setFontSize(10);
    doc.setTextColor(90);
    doc.text(
      `${prettyDate(e.expense_date)} · ${e.category} · bill ${e.bill_number ?? "—"} · ${moneyExact(
        Number(e.amount),
        e.currency || cur,
      )}`,
      40,
      68,
    );
    const place = [e.address, e.city, e.country].filter(Boolean).join(", ");
    const gps =
      e.latitude != null && e.longitude != null
        ? `GPS ${e.latitude.toFixed(5)}, ${e.longitude.toFixed(5)}`
        : "";
    if (place || gps) {
      doc.text([place, gps].filter(Boolean).join(" · ").slice(0, 150), 40, 82);
    }
    doc.setTextColor(20);
    try {
      const props = doc.getImageProperties(inv.dataUrl);
      const maxW = 515;
      const maxH = 700;
      const scale = Math.min(maxW / props.width, maxH / props.height, 1);
      doc.addImage(inv.dataUrl, inv.format, 40, 96, props.width * scale, props.height * scale, undefined, "NONE");
    } catch {
      doc.setFontSize(10);
      doc.text("Receipt image could not be embedded.", 40, 110);
    }
  }

  doc.save(`${fileSlug(trip, opts.from, opts.to)}-claim.pdf`);
}
