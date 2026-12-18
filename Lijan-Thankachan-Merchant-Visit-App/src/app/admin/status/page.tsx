"use client";
import { useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import { useI18n, pickName } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { loadVisits, type DashVisit } from "@/lib/dashboard";
import { addDays, daysBetween, fmtDateTime, kuwaitDate } from "@/lib/dates";
import { Badge, Card } from "@/components/ui";

/** Every branch of a chain: who visited last, when, and what stock they found. */
export default function BranchStatus() {
  const { t, lang } = useI18n();
  const { data: md } = useMasterData();
  const [chainId, setChainId] = useState("");
  const [visits, setVisits] = useState<DashVisit[] | null>(null);
  const today = kuwaitDate();

  useEffect(() => { loadVisits(addDays(today, -89), today).then(setVisits); }, [today]);
  useEffect(() => { if (md && !chainId) setChainId(md.chains[0]?.id ?? ""); }, [md, chainId]);

  const rows = useMemo(() => {
    if (!md || !visits) return [];
    return md.branches.filter((b) => b.chain_id === chainId).map((b) => {
      const vs = visits.filter((v) => v.branch_id === b.id); // newest first
      const last = vs[0];
      const days = last ? daysBetween(last.visit_date, today) : null;
      const v30 = vs.filter((v) => daysBetween(v.visit_date, today) < 30).length;
      const expiries = last?.stock_checks.map((s) => s.nearest_expiry).filter(Boolean).sort() as string[] | undefined;
      return { b, last, days, v30, expiry: expiries?.[0] ?? null };
    }).sort((x, y) => (y.days ?? 999) - (x.days ?? 999));
  }, [md, visits, chainId, today]);

  const visitedThisWeek = rows.filter((r) => r.days != null && r.days < 7).length;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{t("branchStatus")}</h1>
      <div className="no-scrollbar flex gap-2 overflow-x-auto">
        {md?.chains.map((c) => {
          const n = md.branches.filter((b) => b.chain_id === c.id).length;
          return (
            <button key={c.id} onClick={() => setChainId(c.id)}
              className={clsx("flex h-10 shrink-0 items-center gap-2 rounded-xl px-4 text-sm font-semibold ring-1", chainId === c.id ? "bg-ink text-white ring-ink" : "bg-white ring-slate-200")}>
              <span className="h-2.5 w-2.5 rounded-full" style={{ background: c.color }} />{pickName(lang, c)}<span className="opacity-60">{n}</span>
            </button>
          );
        })}
      </div>
      <p className="text-sm text-slate-600"><b className="tabular">{visitedThisWeek}/{rows.length}</b> {t("visited").toLowerCase()} · 7 {lang === "ar" ? "أيام" : "days"}</p>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="p-3 text-start">{t("branch")}</th>
                <th className="p-3 text-start">{t("lastVisit")}</th>
                <th className="p-3 text-start">{t("daysSince")}</th>
                <th className="p-3 text-start">{t("salesman")}</th>
                <th className="p-3 text-start">{t("lastStock")}</th>
                <th className="p-3 text-start">{t("expiry")}</th>
                <th className="p-3 text-start">{t("visits30")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visits === null && <tr><td colSpan={7} className="p-8 text-center text-slate-400">{t("loading")}</td></tr>}
              {rows.map(({ b, last, days, v30, expiry }) => (
                <tr key={b.id} className={clsx(days == null || days >= 7 ? "bg-red-50/40" : "")}>
                  <td className="p-3"><p className="font-semibold">{pickName(lang, b)}</p><p className="text-xs text-slate-500">{b.area}</p></td>
                  <td className="tabular p-3">{last ? fmtDateTime(last.checkin_at, lang) : <span className="text-slate-400">{t("never")}</span>}</td>
                  <td className="p-3">{days == null ? <Badge tone="red">90+</Badge> : <Badge tone={days < 3 ? "green" : days < 7 ? "amber" : "red"}>{days}</Badge>}</td>
                  <td className="p-3">{last?.profiles?.full_name ?? "–"}</td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-1">
                      {last?.stock_checks.map((s) => {
                        const p = md?.products.find((x) => x.id === s.product_id);
                        return <Badge key={s.product_id} tone={s.status === "available" ? "green" : s.status === "low" ? "amber" : "red"}>{p ? pickName(lang, p).split(" ")[0] : ""} · {s.shelf_packs ?? "–"} {t("packs")}</Badge>;
                      })}
                    </div>
                  </td>
                  <td className="tabular p-3">{expiry ? <span className={clsx(daysBetween(today, expiry) < 60 && "font-bold text-red-600")}>{expiry}</span> : "–"}</td>
                  <td className="tabular p-3 font-semibold">{v30}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
