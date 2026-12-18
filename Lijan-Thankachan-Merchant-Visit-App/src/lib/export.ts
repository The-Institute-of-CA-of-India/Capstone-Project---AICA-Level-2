import { supabase, PHOTO_BUCKET } from "./supabase";
import { fmtDateTime, minutesBetween } from "./dates";
import type { DashVisit } from "./dashboard";
import type { MasterData } from "./data";
import type { Plan } from "./types";

/** Excel workbook: one row per visit + one row per stock check, with 7-day photo links. */
export async function exportVisitsXlsx(visits: DashVisit[], md: MasterData, from: string, to: string, plans: Plan[] = []) {
  const ExcelJS = (await import("exceljs")).default;
  const wb = new ExcelJS.Workbook();
  wb.creator = "Merch Visits";
  const branch = new Map(md.branches.map((b) => [b.id, b]));
  const chain = new Map(md.chains.map((c) => [c.id, c]));
  const product = new Map(md.products.map((p) => [p.id, p]));

  const paths = visits.flatMap((v) => v.visit_photos.map((p) => p.storage_path));
  const urls = new Map<string, string>();
  for (let i = 0; i < paths.length; i += 100) {
    const { data } = await supabase.storage.from(PHOTO_BUCKET).createSignedUrls(paths.slice(i, i + 100), 60 * 60 * 24 * 7);
    data?.forEach((d) => d.signedUrl && d.path && urls.set(d.path, d.signedUrl));
  }

  const head = { font: { bold: true, color: { argb: "FFFFFFFF" } }, fill: { type: "pattern" as const, pattern: "solid" as const, fgColor: { argb: "FF0F766E" } } };

  const ws = wb.addWorksheet("Visits", { views: [{ state: "frozen", ySplit: 1 }] });
  const maxPhotos = Math.max(0, ...visits.map((v) => v.visit_photos.length));
  ws.columns = [
    { header: "Date", key: "date", width: 12 },
    { header: "Check-in", key: "in", width: 18 },
    { header: "Check-out", key: "out", width: 18 },
    { header: "Minutes", key: "min", width: 9 },
    { header: "Salesman", key: "sm", width: 22 },
    { header: "Chain", key: "chain", width: 18 },
    { header: "Branch", key: "branch", width: 26 },
    ...md.products.map((p) => ({ header: p.name, key: `p_${p.id}`, width: 14 })),
    { header: "Shelf rating", key: "rating", width: 11 },
    { header: "Promo display", key: "promo", width: 12 },
    { header: "Competitor", key: "comp", width: 30 },
    { header: "Manager feedback", key: "mgr", width: 30 },
    { header: "Director review", key: "rev", width: 30 },
    { header: "In plan", key: "inplan", width: 9 },
    { header: "GPS status", key: "gps", width: 12 },
    { header: "Distance (m)", key: "dist", width: 12 },
    { header: "Map", key: "map", width: 12 },
    { header: "Notes", key: "notes", width: 40 },
    ...Array.from({ length: maxPhotos }, (_, i) => ({ header: `Photo ${i + 1}`, key: `ph${i}`, width: 12 })),
  ];
  ws.getRow(1).eachCell((c) => Object.assign(c, head));

  for (const v of visits) {
    const b = branch.get(v.branch_id);
    const row: Record<string, unknown> = {
      date: v.visit_date, in: fmtDateTime(v.checkin_at), out: v.checkout_at ? fmtDateTime(v.checkout_at) : "",
      min: minutesBetween(v.checkin_at, v.checkout_at), sm: v.profiles?.full_name ?? "",
      chain: b ? chain.get(b.chain_id)?.name : "", branch: b?.name ?? "",
      gps: v.location_status, dist: v.distance_m != null ? Math.round(v.distance_m) : "",
      map: v.checkin_lat != null ? { text: "Open", hyperlink: `https://www.google.com/maps?q=${v.checkin_lat},${v.checkin_lng}` } : "",
      notes: v.notes ?? "", rating: v.shelf_rating ?? "", promo: v.promo_display == null ? "" : v.promo_display ? "Yes" : "No",
      comp: v.competitor_notes ?? "", mgr: v.manager_feedback ?? "", rev: v.director_comment ?? "", inplan: v.plan_id ? "Yes" : "No",
    };
    v.stock_checks.forEach((s) => { row[`p_${s.product_id}`] = s.status.replace(/_/g, " ") + (s.facings != null ? ` (${s.facings})` : ""); });
    v.visit_photos.forEach((p, i) => { const u = urls.get(p.storage_path); if (u) row[`ph${i}`] = { text: p.kind, hyperlink: u }; });
    const r = ws.addRow(row);
    v.stock_checks.forEach((s) => {
      const cell = r.getCell(`p_${s.product_id}`);
      const color = s.status === "available" ? "FFD1FAE5" : s.status === "low" ? "FFFEF3C7" : "FFFEE2E2";
      cell.fill = { type: "pattern", pattern: "solid", fgColor: { argb: color } };
    });
  }

  const ws2 = wb.addWorksheet("Stock checks", { views: [{ state: "frozen", ySplit: 1 }] });
  ws2.columns = [
    { header: "Date", key: "date", width: 12 }, { header: "Chain", key: "chain", width: 18 }, { header: "Branch", key: "branch", width: 26 },
    { header: "Product", key: "prod", width: 14 }, { header: "Status", key: "st", width: 14 }, { header: "Facings", key: "f", width: 9 },
    { header: "Shelf packs", key: "sp", width: 11 }, { header: "Store packs", key: "stp", width: 11 }, { header: "Order packs", key: "op", width: 11 },
    { header: "Nearest expiry", key: "exp", width: 13 }, { header: "Shelf price KD", key: "price", width: 13 },
    { header: "Salesman", key: "sm", width: 22 },
  ];
  ws2.getRow(1).eachCell((c) => Object.assign(c, head));
  for (const v of visits) for (const s of v.stock_checks) {
    const b = branch.get(v.branch_id);
    ws2.addRow({ date: v.visit_date, chain: b ? chain.get(b.chain_id)?.name : "", branch: b?.name, prod: product.get(s.product_id)?.name, st: s.status, f: s.facings,
      sp: s.shelf_packs, stp: s.store_packs, op: s.order_packs, exp: s.nearest_expiry, price: s.shelf_price, sm: v.profiles?.full_name });
  }
  ws2.autoFilter = { from: "A1", to: "L1" };

  if (plans.length) {
    const done = new Set(visits.map((v) => `${v.visit_date}|${v.salesman_id}|${v.branch_id}`));
    const names = new Map(visits.map((v) => [v.salesman_id, v.profiles?.full_name ?? ""]));
    const ws3 = wb.addWorksheet("Plan vs actual", { views: [{ state: "frozen", ySplit: 1 }] });
    ws3.columns = [
      { header: "Date", key: "d", width: 12 }, { header: "Salesman", key: "sm", width: 22 }, { header: "#", key: "seq", width: 5 },
      { header: "Chain", key: "chain", width: 18 }, { header: "Branch", key: "branch", width: 28 }, { header: "Visited", key: "ok", width: 9 }, { header: "Note", key: "note", width: 30 },
    ];
    ws3.getRow(1).eachCell((c) => Object.assign(c, head));
    for (const p of plans) {
      const b = branch.get(p.branch_id);
      const ok = done.has(`${p.plan_date}|${p.salesman_id}|${p.branch_id}`);
      const r = ws3.addRow({ d: p.plan_date, sm: names.get(p.salesman_id) ?? p.salesman_id.slice(0, 8), seq: p.seq, chain: b ? chain.get(b.chain_id)?.name : "", branch: b?.name, ok: ok ? "Yes" : "No", note: p.note ?? "" });
      r.getCell("ok").fill = { type: "pattern", pattern: "solid", fgColor: { argb: ok ? "FFD1FAE5" : "FFFEE2E2" } };
    }
  }

  const buf = await wb.xlsx.writeBuffer();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([buf], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
  a.download = `merch-visits_${from}_to_${to}.xlsx`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
