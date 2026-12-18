"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import clsx from "clsx";
import { CalendarCheck, CheckCircle2, ChevronRight, LogOut, MapPin, MessageSquare, Navigation, Search } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useI18n, pickName } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { supabase, DEMO } from "@/lib/supabase";
import { getQueue, onQueueChange } from "@/lib/offline";
import { kuwaitDate } from "@/lib/dates";
import { distanceM, getPosition, type Fix } from "@/lib/geo";
import { loadMyPlan } from "@/lib/plans";
import type { Plan } from "@/lib/types";
import { SyncBadge } from "@/components/SyncBadge";
import { LangToggle } from "@/components/LangToggle";
import { Card } from "@/components/ui";

export default function SalesHome() {
  const { profile, session, signOut } = useAuth();
  const { t, lang } = useI18n();
  const { data } = useMasterData();
  const [chainId, setChainId] = useState<string>("all");
  const [q, setQ] = useState("");
  const [fix, setFix] = useState<Fix | null>(null);
  const [visited, setVisited] = useState<Set<string>>(new Set());
  const today = kuwaitDate();
  const [plan, setPlan] = useState<Plan[] | null>(null);
  useEffect(() => { loadMyPlan(session!.user.id, today).then(setPlan); }, [session, today]);

  useEffect(() => {
    if (DEMO) { setFix({ lat: 29.2985, lng: 47.9325, accuracy: 10 }); return; } // demo: pretend we are in Al Rai
    getPosition(15000).then(setFix).catch(() => {});
  }, []);

  useEffect(() => {
    const load = async () => {
      const set = new Set<string>();
      (await getQueue()).forEach((p) => p.visit.visit_date === today && set.add(p.visit.branch_id));
      const { data: rows } = await supabase.from("visits").select("branch_id")
        .eq("salesman_id", session!.user.id).eq("visit_date", today);
      rows?.forEach((r) => set.add(r.branch_id));
      setVisited(set);
    };
    load();
    return onQueueChange(load);
  }, [session, today]);

  const chainById = useMemo(() => new Map(data?.chains.map((c) => [c.id, c]) ?? []), [data]);

  const list = useMemo(() => {
    if (!data) return [];
    const needle = q.trim().toLowerCase();
    return data.branches
      .filter((b) => chainId === "all" || b.chain_id === chainId)
      .filter((b) => !needle || b.name.toLowerCase().includes(needle) || (b.name_ar ?? "").includes(needle) || (b.area ?? "").toLowerCase().includes(needle))
      .map((b) => ({ b, d: fix && b.lat != null && b.lng != null ? distanceM(fix.lat, fix.lng, b.lat, b.lng) : null }))
      .sort((x, y) => (x.d ?? 1e12) - (y.d ?? 1e12) || x.b.name.localeCompare(y.b.name));
  }, [data, chainId, q, fix]);

  const fmtDist = (d: number) => (d < 1000 ? `${Math.round(d)} ${t("m")}` : `${(d / 1000).toFixed(1)} ${t("km")}`);

  return (
    <div className="pb-10">
      <header className="safe-top bg-gradient-to-br from-brand-900 to-brand-600 px-5 pb-16 text-white">
        <div className="flex items-center justify-between pt-4">
          <SyncBadge />
          <div className="flex items-center gap-2">
            <LangToggle dark />
            <button onClick={signOut} className="grid h-9 w-9 place-items-center rounded-full bg-white/15" aria-label={t("logout")}><LogOut className="h-4 w-4" /></button>
          </div>
        </div>
        <p className="mt-6 text-white/70">{t("hello")},</p>
        <h1 className="text-2xl font-bold">{profile?.full_name || "…"}</h1>
      </header>

      <div className="-mt-11 px-4">
        <Card className="flex items-center justify-between p-4">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{t("todayVisits")}</p>
            <p className="tabular text-3xl font-bold text-ink">{visited.size}<span className="text-base font-medium text-slate-400"> / {data?.branches.length ?? "–"}</span></p>
          </div>
          <div className="h-14 w-14">
            <Ring value={data?.branches.length ? visited.size / data.branches.length : 0} />
          </div>
        </Card>
      </div>

      {/* Today's plan from the director */}
      <section className="mt-5 px-4">
        <h2 className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide text-slate-500">
          <CalendarCheck className="h-4 w-4" />{t("todaysPlan")}
          {plan && plan.length > 0 && <span className="tabular ms-auto rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-700">{plan.filter((p) => visited.has(p.branch_id)).length}/{plan.length} {t("planDone")}</span>}
        </h2>
        {plan && plan.length === 0 && <p className="rounded-2xl bg-white p-4 text-sm text-slate-500 ring-1 ring-slate-900/5">{t("noPlanToday")}</p>}
        <ol className="space-y-2">
          {plan?.map((p, i) => {
            const b = data?.branches.find((x) => x.id === p.branch_id);
            if (!b) return null;
            const chain = chainById.get(b.chain_id);
            const done = visited.has(b.id);
            return (
              <li key={p.id}>
                <Link href={`/app/visit?b=${b.id}`} className={clsx("flex items-start gap-3 rounded-2xl p-3.5 shadow-card ring-1 active:bg-slate-50", done ? "bg-emerald-50 ring-emerald-200" : "bg-white ring-brand-500/30")}>
                  <span className={clsx("tabular grid h-9 w-9 shrink-0 place-items-center rounded-full text-sm font-bold", done ? "bg-emerald-600 text-white" : "bg-brand-600 text-white")}>
                    {done ? <CheckCircle2 className="h-5 w-5" /> : i + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{pickName(lang, b)}</p>
                    <p className="flex items-center gap-1.5 text-xs text-slate-500"><span className="h-2 w-2 rounded-full" style={{ background: chain?.color }} />{chain && pickName(lang, chain)}{b.area && ` · ${b.area}`}</p>
                    {p.note && <p className="mt-1 flex items-start gap-1 text-xs font-medium text-amber-700"><MessageSquare className="mt-0.5 h-3 w-3 shrink-0" />{p.note}</p>}
                  </div>
                  {!done && <ChevronRight className="mt-2 h-5 w-5 text-slate-300 rtl:rotate-180" />}
                </Link>
              </li>
            );
          })}
        </ol>
        <h2 className="mt-6 text-sm font-bold uppercase tracking-wide text-slate-500">{t("allBranches")}</h2>
      </section>

      <div className="sticky top-0 z-10 mt-1 space-y-3 bg-[#f4f6f8]/95 px-4 py-3 backdrop-blur">
        <div className="relative">
          <Search className="pointer-events-none absolute start-3 top-3 h-5 w-5 text-slate-400" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")}
            className="h-11 w-full rounded-xl border border-slate-200 bg-white ps-10 pe-3 text-sm outline-none focus:border-brand-500" />
        </div>
        <div className="no-scrollbar flex gap-2 overflow-x-auto">
          {[{ id: "all", name: t("all"), name_ar: null, color: "#0f766e" }, ...(data?.chains ?? [])].map((c) => (
            <button key={c.id} onClick={() => setChainId(c.id)}
              className={clsx("h-9 shrink-0 rounded-full px-4 text-sm font-semibold transition",
                chainId === c.id ? "bg-ink text-white" : "bg-white text-slate-600 ring-1 ring-slate-200")}>
              {c.id !== "all" && <span className="me-1.5 inline-block h-2 w-2 rounded-full" style={{ background: c.color }} />}
              {pickName(lang, c)}
            </button>
          ))}
        </div>
      </div>

      <ul className="space-y-2 px-4">
        {!data && <li className="p-6 text-center text-slate-400">{t("loading")}</li>}
        {list.map(({ b, d }) => {
          const chain = chainById.get(b.chain_id);
          const done = visited.has(b.id);
          return (
            <li key={b.id}>
              <Link href={`/app/visit?b=${b.id}`} className="flex items-center gap-3 rounded-2xl bg-white p-3.5 shadow-card ring-1 ring-slate-900/5 active:bg-slate-50">
                <div className="grid h-11 w-11 shrink-0 place-items-center rounded-xl text-white" style={{ background: chain?.color }}>
                  {done ? <CheckCircle2 className="h-6 w-6" /> : <MapPin className="h-5 w-5" />}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-ink">{pickName(lang, b)}</p>
                  <p className="flex items-center gap-1.5 text-xs text-slate-500">
                    {chain && pickName(lang, chain)}
                    {d != null && <><span>·</span><Navigation className="h-3 w-3" />{fmtDist(d)}</>}
                    {b.lat == null && <><span>·</span>{t("noPin")}</>}
                  </p>
                </div>
                {done ? <span className="text-xs font-semibold text-emerald-600">{t("visitedToday")}</span>
                  : <ChevronRight className="h-5 w-5 text-slate-300 rtl:rotate-180" />}
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Ring({ value }: { value: number }) {
  const r = 24, c = 2 * Math.PI * r;
  return (
    <svg viewBox="0 0 56 56" className="h-full w-full -rotate-90">
      <circle cx="28" cy="28" r={r} fill="none" stroke="#e2e8f0" strokeWidth="6" />
      <circle cx="28" cy="28" r={r} fill="none" stroke="#0d9488" strokeWidth="6" strokeLinecap="round"
        strokeDasharray={c} strokeDashoffset={c * (1 - Math.min(1, value))} className="transition-all duration-700" />
    </svg>
  );
}
