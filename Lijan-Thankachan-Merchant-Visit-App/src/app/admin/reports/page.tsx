"use client";
import { useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import { Download, Star } from "lucide-react";
import { useI18n, pickName } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { loadPlans, loadVisits, planStats, type DashVisit } from "@/lib/dashboard";
import { exportVisitsXlsx } from "@/lib/export";
import { addDays, daysBetween, fmtTime, kuwaitDate, minutesBetween } from "@/lib/dates";
import type { Plan } from "@/lib/types";
import { Badge, Button, Card } from "@/components/ui";

const RANGES = [7, 30, 90] as const;

export default function Reports() {
  const { t, lang } = useI18n();
  const { data: md } = useMasterData(true);
  const [days, setDays] = useState<(typeof RANGES)[number]>(7);
  const [visits, setVisits] = useState<DashVisit[] | null>(null);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [busy, setBusy] = useState(false);
  const to = kuwaitDate(), from = addDays(to, -(days - 1));

  useEffect(() => { setVisits(null); Promise.all([loadVisits(from, to), loadPlans(from, to)]).then(([v, p]) => { setVisits(v); setPlans(p); }); }, [from, to]);

  const people = useMemo(() => {
    const ids = [...new Set([...(visits ?? []).map((v) => v.salesman_id), ...plans.map((p) => p.salesman_id)])];
    return ids.map((id) => {
      const vs = (visits ?? []).filter((v) => v.salesman_id === id);
      const ps = plans.filter((p) => p.salesman_id === id);
      const st = planStats(ps, vs);
      const mins = vs.map((v) => minutesBetween(v.checkin_at, v.checkout_at) ?? 0);
      const byDay = new Map<string, DashVisit[]>();
      vs.forEach((v) => byDay.set(v.visit_date, [...(byDay.get(v.visit_date) ?? []), v]));
      const firstTimes = [...byDay.values()].map((d) => d.map((v) => v.checkin_at).sort()[0]);
      const avgFirst = firstTimes.length ? new Date(firstTimes.reduce((a, x) => a + (new Date(x).getTime() % 86400000), 0) / firstTimes.length).toISOString() : null;
      const ratings = vs.map((v) => v.shelf_rating).filter((x): x is number => x != null);
      return {
        id, name: vs[0]?.profiles?.full_name ?? "—", visits: vs.length, branches: new Set(vs.map((v) => v.branch_id)).size, days: byDay.size,
        ...st, avgMin: mins.length ? Math.round(mins.reduce((a, b) => a + b, 0) / mins.length) : 0,
        hours: (mins.reduce((a, b) => a + b, 0) / 60).toFixed(1), avgFirst,
        oos: vs.reduce((n, v) => n + v.stock_checks.filter((s) => s.status === "out_of_stock").length, 0),
        orders: vs.reduce((n, v) => n + v.stock_checks.reduce((m, s) => m + (s.order_packs ?? 0), 0), 0),
        photos: vs.reduce((n, v) => n + v.visit_photos.length, 0),
        rating: ratings.length ? (ratings.reduce((a, b) => a + b, 0) / ratings.length).toFixed(1) : "–",
      };
    }).sort((a, b) => b.visits - a.visits);
  }, [visits, plans]);

  const chainRows = useMemo(() => (md?.chains ?? []).map((c) => {
    const bs = md!.branches.filter((b) => b.chain_id === c.id && b.active);
    const vs = (visits ?? []).filter((v) => bs.some((b) => b.id === v.branch_id));
    const covered = new Set(vs.map((v) => v.branch_id)).size;
    const orders = md!.products.map((p) => vs.reduce((n, v) => n + (v.stock_checks.find((s) => s.product_id === p.id)?.order_packs ?? 0), 0));
    const oos = vs.reduce((n, v) => n + v.stock_checks.filter((s) => s.status === "out_of_stock").length, 0);
    return { c, total: bs.length, covered, visits: vs.length, orders, oos };
  }), [md, visits]);

  const nearExpiry = useMemo(() => (visits ?? []).flatMap((v) => v.stock_checks.filter((s) => s.nearest_expiry && daysBetween(to, s.nearest_expiry) < 60).map((s) => ({ v, s })))
    .sort((a, b) => a.s.nearest_expiry!.localeCompare(b.s.nearest_expiry!)).slice(0, 30), [visits, to]);

  const exportAll = async () => { if (!md || !visits) return; setBusy(true); try { await exportVisitsXlsx(visits, md, from, to, plans); } finally { setBusy(false); } };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="me-auto text-2xl font-bold">{t("reports")}</h1>
        <div className="flex rounded-xl bg-white p-1 shadow-card ring-1 ring-slate-900/5">
          {RANGES.map((r) => <button key={r} onClick={() => setDays(r)} className={clsx("h-8 rounded-lg px-3 text-sm font-semibold", days === r ? "bg-ink text-white" : "text-slate-600")}>{r} {lang === "ar" ? "يوم" : "days"}</button>)}
        </div>
        <Button variant="outline" size="sm" onClick={exportAll} loading={busy} disabled={!visits?.length}><Download className="h-4 w-4" />{t("exportExcel")}</Button>
      </div>

      <Card className="overflow-hidden">
        <div className="border-b p-4 font-bold">{t("team")} · {from} → {to}</div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>{[t("salesman"), t("planned"), t("visited"), t("compliance"), t("missed"), t("unplanned"), t("branches"), t("avgDuration"), t("timeInStores"), t("firstVisit"), t("outOfStock"), t("orders"), t("photos"), t("shelfRating")].map((h) => <th key={h} className="p-3 text-start">{h}</th>)}</tr>
            </thead>
            <tbody className="tabular divide-y divide-slate-100">
              {visits === null && <tr><td colSpan={14} className="p-8 text-center text-slate-400">{t("loading")}</td></tr>}
              {people.map((p) => (
                <tr key={p.id}>
                  <td className="p-3 font-semibold">{p.name}</td>
                  <td className="p-3">{p.planned}</td>
                  <td className="p-3">{p.completed}</td>
                  <td className="p-3">{p.pct == null ? "–" : <Badge tone={p.pct >= 90 ? "green" : p.pct >= 70 ? "amber" : "red"}>{p.pct}%</Badge>}</td>
                  <td className="p-3 text-red-600">{p.missed || ""}</td>
                  <td className="p-3">{p.unplanned || ""}</td>
                  <td className="p-3">{p.branches}</td>
                  <td className="p-3">{p.avgMin} {t("min")}</td>
                  <td className="p-3">{p.hours} {t("hrs")}</td>
                  <td className="p-3">{p.avgFirst ? fmtTime(p.avgFirst, lang) : "–"}</td>
                  <td className="p-3">{p.oos || ""}</td>
                  <td className="p-3">{p.orders || ""}</td>
                  <td className="p-3">{p.photos}</td>
                  <td className="p-3"><span className="inline-flex items-center gap-1">{p.rating}<Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" /></span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <div className="border-b p-4 font-bold">{t("coverage")} · {t("orders")} ({t("packs")})</div>
          <table className="tabular w-full text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr><th className="p-3 text-start">{t("chain")}</th><th className="p-3 text-start">{t("coverage")}</th><th className="p-3 text-start">{t("visits")}</th>
                {md?.products.map((p) => <th key={p.id} className="p-3 text-start">{pickName(lang, p)}</th>)}<th className="p-3 text-start">OOS</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {chainRows.map((r) => (
                <tr key={r.c.id}>
                  <td className="p-3 font-semibold"><span className="me-2 inline-block h-2 w-2 rounded-full" style={{ background: r.c.color }} />{pickName(lang, r.c)}</td>
                  <td className="p-3">{r.covered}/{r.total} <span className="text-xs text-slate-400">({r.total ? Math.round((r.covered / r.total) * 100) : 0}%)</span></td>
                  <td className="p-3">{r.visits}</td>
                  {r.orders.map((o, i) => <td key={i} className="p-3">{o || ""}</td>)}
                  <td className="p-3 text-red-600">{r.oos || ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card className="overflow-hidden">
          <div className="border-b p-4 font-bold">{t("nearExpiry")}</div>
          <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto text-sm">
            {!nearExpiry.length && <li className="p-4 text-slate-400">—</li>}
            {nearExpiry.map(({ v, s }) => {
              const b = md?.branches.find((x) => x.id === v.branch_id);
              const p = md?.products.find((x) => x.id === s.product_id);
              const d = daysBetween(to, s.nearest_expiry!);
              return (
                <li key={v.id + s.product_id} className="flex items-center gap-3 p-3">
                  <Badge tone={d < 30 ? "red" : "amber"}>{d} {lang === "ar" ? "يوم" : "d"}</Badge>
                  <div className="flex-1"><p className="font-semibold">{b && pickName(lang, b)}</p><p className="text-xs text-slate-500">{p && pickName(lang, p)} · {s.nearest_expiry} · {s.shelf_packs ?? "–"} {t("packs")}</p></div>
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
    </div>
  );
}
