"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import {
  AlertTriangle, Camera, CalendarCheck, CheckCircle2, Clock, Download, ExternalLink, MapPin, Radio, Star, Store, Users, X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import type { Plan } from "@/lib/types";
import { supabase, PHOTO_BUCKET } from "@/lib/supabase";
import { useI18n, pickName, type DictKey } from "@/lib/i18n";
import { useMasterData, type MasterData } from "@/lib/data";
import { loadOpenAlerts, loadPlans, loadVisits, planStats, type DashAlert, type DashVisit } from "@/lib/dashboard";
import { exportVisitsXlsx } from "@/lib/export";
import { addDays, fmtDateTime, fmtTime, kuwaitDate, minutesBetween } from "@/lib/dates";
import { mapsUrl } from "@/lib/geo";
import { Badge, Button, Card, Select } from "@/components/ui";

type Range = "today" | "yesterday" | "7" | "30";

export default function Dashboard() {
  const { t, lang } = useI18n();
  const { data: md } = useMasterData(true);
  const { profile } = useAuth();
  const isDirector = profile?.role === "director";
  const [plans, setPlans] = useState<Plan[]>([]);
  const [range, setRange] = useState<Range>("today");
  const [chainF, setChainF] = useState("all");
  const [smF, setSmF] = useState("all");
  const [visits, setVisits] = useState<DashVisit[] | null>(null);
  const [alerts, setAlerts] = useState<DashAlert[]>([]);
  const [open, setOpen] = useState<DashVisit | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const today = kuwaitDate();
  const [from, to] = useMemo<[string, string]>(() => {
    if (range === "today") return [today, today];
    if (range === "yesterday") return [addDays(today, -1), addDays(today, -1)];
    return [addDays(today, -(Number(range) - 1)), today];
  }, [range, today]);

  const reload = useCallback(async () => {
    const [v, a, p] = await Promise.all([loadVisits(from, to), loadOpenAlerts(), loadPlans(from, to)]);
    setVisits(v); setAlerts(a); setPlans(p);
  }, [from, to]);

  useEffect(() => { setVisits(null); reload(); }, [reload]);

  // Live updates: new visits and out-of-stock alerts appear without refreshing
  useEffect(() => {
    if (typeof Notification !== "undefined" && Notification.permission === "default") Notification.requestPermission().catch(() => {});
    const ch = supabase.channel("live-dashboard")
      .on("postgres_changes", { event: "*", schema: "public", table: "visits" }, () => setTimeout(reload, 1500))
      .on("postgres_changes", { event: "INSERT", schema: "public", table: "alerts" }, () => {
        setToast(t("alerts"));
        if (typeof Notification !== "undefined" && Notification.permission === "granted") new Notification("⚠️ " + t("alerts"));
        setTimeout(reload, 1500);
      })
      .subscribe();
    return () => { supabase.removeChannel(ch); };
  }, [reload, t]);

  useEffect(() => { if (toast) { const id = setTimeout(() => setToast(null), 6000); return () => clearTimeout(id); } }, [toast]);

  const branchMap = useMemo(() => new Map(md?.branches.map((b) => [b.id, b]) ?? []), [md]);
  const chainMap = useMemo(() => new Map(md?.chains.map((c) => [c.id, c]) ?? []), [md]);
  const productMap = useMemo(() => new Map(md?.products.map((p) => [p.id, p]) ?? []), [md]);

  const filtered = useMemo(() => (visits ?? []).filter((v) =>
    (chainF === "all" || branchMap.get(v.branch_id)?.chain_id === chainF) && (smF === "all" || v.salesman_id === smF)), [visits, chainF, smF, branchMap]);

  const salesmen = useMemo(() => {
    const m = new Map<string, string>();
    (visits ?? []).forEach((v) => m.set(v.salesman_id, v.profiles?.full_name ?? "—"));
    return [...m.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [visits]);

  const activeBranches = (md?.branches ?? []).filter((b) => b.active && (chainF === "all" || b.chain_id === chainF));
  const covered = new Set(filtered.map((v) => v.branch_id));
  const durations = filtered.map((v) => minutesBetween(v.checkin_at, v.checkout_at)).filter((x): x is number => x != null);
  const avgMin = durations.length ? Math.round(durations.reduce((a, b) => a + b, 0) / durations.length) : 0;
  const photoCount = filtered.reduce((n, v) => n + v.visit_photos.length, 0);
  const fPlans = plans.filter((p) => (smF === "all" || p.salesman_id === smF) && (chainF === "all" || branchMap.get(p.branch_id)?.chain_id === chainF));
  const ps = planStats(fPlans, filtered);

  const doExport = async () => {
    if (!md) return;
    setExporting(true);
    try { await exportVisitsXlsx(filtered, md, from, to, fPlans); } finally { setExporting(false); }
  };

  const resolve = async (id: string) => {
    await supabase.from("alerts").update({ resolved_at: new Date().toISOString() }).eq("id", id);
    setAlerts((a) => a.filter((x) => x.id !== id));
  };

  return (
    <div className="space-y-5">
      {/* toolbar */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex rounded-xl bg-white p-1 shadow-card ring-1 ring-slate-900/5">
          {(["today", "yesterday", "7", "30"] as Range[]).map((r) => (
            <button key={r} onClick={() => setRange(r)}
              className={clsx("h-8 rounded-lg px-3 text-sm font-semibold", range === r ? "bg-ink text-white" : "text-slate-600")}>
              {t(r === "today" ? "today" : r === "yesterday" ? "yesterday" : r === "7" ? "last7" : "last30")}
            </button>
          ))}
        </div>
        <Select value={chainF} onChange={(e) => setChainF(e.target.value)}>
          <option value="all">{t("allChains")}</option>
          {md?.chains.map((c) => <option key={c.id} value={c.id}>{pickName(lang, c)}</option>)}
        </Select>
        <Select value={smF} onChange={(e) => setSmF(e.target.value)}>
          <option value="all">{t("allSalesmen")}</option>
          {salesmen.map(([id, n]) => <option key={id} value={id}>{n}</option>)}
        </Select>
        <span className="ms-auto inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600"><Radio className="h-4 w-4 animate-pulse" />{t("live")}</span>
        <Button variant="outline" size="sm" onClick={doExport} loading={exporting} disabled={!filtered.length}><Download className="h-4 w-4" />{t("exportExcel")}</Button>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
        <Kpi icon={CheckCircle2} label={t("visits")} value={filtered.length} />
        <Kpi icon={CalendarCheck} label={t("compliance")} value={ps.pct == null ? "–" : `${ps.pct}%`} sub={`${ps.completed}/${ps.planned} · ${t("missed")} ${ps.missed}`} />
        <Kpi icon={Store} label={t("coverage")} value={`${covered.size}/${activeBranches.length}`} sub={activeBranches.length ? `${Math.round((covered.size / activeBranches.length) * 100)}%` : ""} />
        <Kpi icon={AlertTriangle} label={t("alerts")} value={alerts.length} tone={alerts.length ? "red" : undefined} />
        <Kpi icon={Clock} label={t("avgDuration")} value={`${avgMin} ${t("min")}`} />
        <Kpi icon={Camera} label={t("photos")} value={photoCount} />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        {/* coverage per chain */}
        <Card className="p-5 lg:col-span-2">
          <h2 className="mb-4 font-bold">{t("coverage")}</h2>
          <div className="space-y-5">
            {md?.chains.filter((c) => chainF === "all" || c.id === chainF).map((c) => {
              const bs = md.branches.filter((b) => b.chain_id === c.id && b.active);
              const done = bs.filter((b) => covered.has(b.id)).length;
              return (
                <div key={c.id}>
                  <div className="mb-2 flex items-center justify-between text-sm">
                    <span className="flex items-center gap-2 font-semibold"><span className="h-2.5 w-2.5 rounded-full" style={{ background: c.color }} />{pickName(lang, c)}</span>
                    <span className="tabular text-slate-500">{done}/{bs.length}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {bs.map((b) => (
                      <span key={b.id} title={pickName(lang, b)}
                        className={clsx("h-6 w-6 rounded-md transition", covered.has(b.id) ? "" : "bg-slate-100 ring-1 ring-inset ring-slate-200")}
                        style={covered.has(b.id) ? { background: c.color } : undefined} />
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>

        {/* alerts */}
        <Card className="p-5">
          <h2 className="mb-4 flex items-center gap-2 font-bold"><AlertTriangle className="h-4 w-4 text-red-600" />{t("alerts")}</h2>
          {!alerts.length && <p className="text-sm text-slate-400">—</p>}
          <ul className="max-h-72 space-y-2 overflow-y-auto">
            {alerts.map((a) => {
              const b = branchMap.get(a.branch_id);
              const p = productMap.get(a.product_id);
              return (
                <li key={a.id} className="flex items-center gap-3 rounded-xl bg-red-50 p-3">
                  <div className="min-w-0 flex-1 text-sm">
                    <p className="font-bold text-red-800">{p && pickName(lang, p)} — {t("outOfStock")}</p>
                    <p className="truncate text-red-700/80">{b && `${pickName(lang, chainMap.get(b.chain_id)!)} · ${pickName(lang, b)}`}</p>
                    <p className="text-xs text-red-700/60">{fmtDateTime(a.created_at, lang)}</p>
                  </div>
                  {isDirector && <Button size="sm" variant="outline" onClick={() => resolve(a.id)}>{t("resolve")}</Button>}
                </li>
              );
            })}
          </ul>
        </Card>
      </div>

      {/* team */}
      <Card className="p-5">
        <h2 className="mb-4 flex items-center gap-2 font-bold"><Users className="h-4 w-4" />{t("team")}</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {salesmen.map(([id, name]) => {
            const vs = filtered.filter((v) => v.salesman_id === id);
            const last = vs[0];
            const mine = planStats(fPlans.filter((p) => p.salesman_id === id), vs);
            return (
              <button key={id} onClick={() => setSmF(smF === id ? "all" : id)}
                className={clsx("rounded-xl p-3 text-start ring-1 transition", smF === id ? "bg-brand-50 ring-brand-500" : "ring-slate-200 hover:bg-slate-50")}>
                <p className="font-semibold">{name}</p>
                <p className="tabular text-2xl font-bold">{vs.length} <span className="text-sm font-medium text-slate-400">{t("visits")}</span>
                  {mine.planned > 0 && <span className="ms-2 align-middle"><Badge tone={mine.pct! >= 90 ? "green" : mine.pct! >= 70 ? "amber" : "red"}>{mine.completed}/{mine.planned} {t("planned").toLowerCase()}</Badge></span>}</p>
                <p className="text-xs text-slate-500">{t("lastVisit")}: {last ? `${fmtTime(last.checkin_at, lang)} · ${pickName(lang, branchMap.get(last.branch_id) ?? { name: "" })}` : t("never")}</p>
              </button>
            );
          })}
          {!salesmen.length && <p className="text-sm text-slate-400">{t("noVisits")}</p>}
        </div>
      </Card>

      {/* visits table */}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="p-3 text-start">{t("time")}</th>
                <th className="p-3 text-start">{t("salesman")}</th>
                <th className="p-3 text-start">{t("branch")}</th>
                <th className="p-3 text-start">{t("stock")}</th>
                <th className="p-3 text-start">{t("photos")}</th>
                <th className="p-3 text-start">{t("location")}</th>
                <th className="p-3 text-start">{t("duration")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visits === null && <tr><td colSpan={7} className="p-8 text-center text-slate-400">{t("loading")}</td></tr>}
              {visits !== null && !filtered.length && <tr><td colSpan={7} className="p-8 text-center text-slate-400">{t("noVisits")}</td></tr>}
              {filtered.map((v) => {
                const b = branchMap.get(v.branch_id);
                const c = b && chainMap.get(b.chain_id);
                return (
                  <tr key={v.id} onClick={() => setOpen(v)} className="cursor-pointer hover:bg-slate-50">
                    <td className="tabular p-3 font-semibold">{range === "today" ? fmtTime(v.checkin_at, lang) : fmtDateTime(v.checkin_at, lang)}</td>
                    <td className="p-3">{v.profiles?.full_name}</td>
                    <td className="p-3"><span className="me-2 inline-block h-2 w-2 rounded-full" style={{ background: c?.color }} />{b && pickName(lang, b)}</td>
                    <td className="p-3"><StockPills v={v} md={md} /></td>
                    <td className="p-3"><span className="inline-flex items-center gap-1"><Camera className="h-4 w-4 text-slate-400" />{v.visit_photos.length}</span></td>
                    <td className="p-3"><GpsBadge v={v} /></td>
                    <td className="tabular p-3">{minutesBetween(v.checkin_at, v.checkout_at) ?? "–"} {t("min")} {v.reviewed_at && <CheckCircle2 className="ms-1 inline h-4 w-4 text-brand-600" />}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      {open && md && <VisitDrawer v={open} md={md} canReview={isDirector} onClose={() => setOpen(null)} onSaved={reload} />}

      {toast && (
        <div className="fixed bottom-6 start-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-2xl bg-red-600 px-5 py-3 font-semibold text-white shadow-2xl rtl:translate-x-1/2">
          <AlertTriangle className="h-5 w-5" />{toast}
        </div>
      )}
    </div>
  );
}

function Kpi({ icon: Icon, label, value, sub, tone }: { icon: typeof MapPin; label: string; value: React.ReactNode; sub?: string; tone?: "red" }) {
  return (
    <Card className="p-4">
      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500"><Icon className={clsx("h-4 w-4", tone === "red" ? "text-red-600" : "text-brand-600")} />{label}</div>
      <p className={clsx("tabular mt-2 text-3xl font-bold", tone === "red" && "text-red-600")}>{value}</p>
      {sub && <p className="text-xs font-semibold text-brand-600">{sub}</p>}
    </Card>
  );
}

function StockPills({ v, md }: { v: DashVisit; md: MasterData | null }) {
  const { lang } = useI18n();
  return (
    <div className="flex flex-wrap gap-1">
      {v.stock_checks.map((s) => {
        const p = md?.products.find((x) => x.id === s.product_id);
        return <Badge key={s.product_id} tone={s.status === "available" ? "green" : s.status === "low" ? "amber" : "red"}>{p ? pickName(lang, p) : "?"}{s.status === "out_of_stock" ? " ✕" : s.status === "low" ? " !" : " ✓"}</Badge>;
      })}
    </div>
  );
}

function GpsBadge({ v }: { v: DashVisit }) {
  const { t } = useI18n();
  if (v.location_status === "verified") return <Badge tone="green"><MapPin className="h-3 w-3" />{v.distance_m != null ? `${Math.round(v.distance_m)} m` : t("verified")}</Badge>;
  if (v.location_status === "first_pin") return <Badge tone="blue"><MapPin className="h-3 w-3" />1st pin</Badge>;
  return <Badge tone="amber">{t("unverified")}</Badge>;
}

function VisitDrawer({ v, md, onClose, canReview, onSaved }: { v: DashVisit; md: MasterData; onClose: () => void; canReview: boolean; onSaved: () => void }) {
  const { t, lang } = useI18n();
  const [urls, setUrls] = useState<Record<string, string>>({});
  const [zoom, setZoom] = useState<string | null>(null);
  const [comment, setComment] = useState(v.director_comment ?? "");
  const [savedMsg, setSavedMsg] = useState("");
  const saveReview = async () => {
    const { data } = await supabase.auth.getUser();
    const { error } = await supabase.from("visits").update({ director_comment: comment || null, reviewed_by: data.user?.id, reviewed_at: new Date().toISOString() }).eq("id", v.id);
    setSavedMsg(error ? error.message : "✓ " + t("reviewed"));
    if (!error) onSaved();
  };
  const b = md.branches.find((x) => x.id === v.branch_id);
  const c = b && md.chains.find((x) => x.id === b.chain_id);

  useEffect(() => {
    if (!v.visit_photos.length) return;
    supabase.storage.from(PHOTO_BUCKET).createSignedUrls(v.visit_photos.map((p) => p.storage_path), 3600).then(({ data }) => {
      const m: Record<string, string> = {};
      data?.forEach((d) => { if (d.path && d.signedUrl) m[d.path] = d.signedUrl; });
      setUrls(m);
    });
  }, [v]);

  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && (zoom ? setZoom(null) : onClose());
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose, zoom]);

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/40" onClick={onClose}>
      <aside onClick={(e) => e.stopPropagation()} className="safe-top h-full w-full max-w-xl overflow-y-auto bg-white shadow-2xl">
        <div className="sticky top-0 z-10 flex items-start gap-3 border-b bg-white p-5">
          <div className="flex-1">
            <p className="flex items-center gap-2 text-xs font-semibold text-slate-500"><span className="h-2 w-2 rounded-full" style={{ background: c?.color }} />{c && pickName(lang, c)}</p>
            <h2 className="text-xl font-bold">{b && pickName(lang, b)}</h2>
            <p className="text-sm text-slate-500">{v.profiles?.full_name} · {fmtDateTime(v.checkin_at, lang)} → {v.checkout_at ? fmtTime(v.checkout_at, lang) : "–"} ({minutesBetween(v.checkin_at, v.checkout_at)} {t("min")})</p>
          </div>
          <button onClick={onClose} className="grid h-9 w-9 place-items-center rounded-full hover:bg-slate-100" aria-label={t("close")}><X className="h-5 w-5" /></button>
        </div>

        <div className="space-y-6 p-5">
          <section>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">{t("stock")}</h3>
            <div className="grid grid-cols-2 gap-2">
              {v.stock_checks.map((s) => {
                const p = md.products.find((x) => x.id === s.product_id);
                return (
                  <div key={s.product_id} className={clsx("rounded-xl p-3", s.status === "available" ? "bg-emerald-50" : s.status === "low" ? "bg-amber-50" : "bg-red-50")}>
                    <p className="text-lg font-bold">{p && pickName(lang, p)}</p>
                    <p className="text-sm font-semibold">{t(s.status === "available" ? "available" : s.status === "low" ? "low" : "outOfStock")}{s.facings != null && ` · ${s.facings} ${t("facings").toLowerCase()}`}</p>
                    <dl className="tabular mt-2 grid grid-cols-2 gap-x-2 text-xs text-slate-600">
                      <dt>{t("shelfPacks")}</dt><dd className="text-end font-bold">{s.shelf_packs ?? "–"}</dd>
                      <dt>{t("storePacks")}</dt><dd className="text-end font-bold">{s.store_packs ?? "–"}</dd>
                      <dt>{t("orderPacks")}</dt><dd className="text-end font-bold">{s.order_packs ?? "–"}</dd>
                      <dt>{t("expiry")}</dt><dd className="text-end font-bold">{s.nearest_expiry ?? "–"}</dd>
                      <dt>{t("shelfPrice")}</dt><dd className="text-end font-bold">{s.shelf_price ?? "–"}</dd>
                    </dl>
                  </div>
                );
              })}
            </div>
          </section>

          <section>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">{t("location")}</h3>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <GpsBadge v={v} />
              {v.checkin_accuracy_m != null && <span className="text-slate-500">±{Math.round(v.checkin_accuracy_m)} m</span>}
              {v.checkin_lat != null && v.checkin_lng != null && (
                <a href={mapsUrl(v.checkin_lat, v.checkin_lng)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:underline">
                  {t("openMap")}<ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
              {v.synced_offline && <Badge>offline sync</Badge>}
            </div>
          </section>

          <section>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">{t("photos")} ({v.visit_photos.length})</h3>
            <div className="grid grid-cols-2 gap-2">
              {v.visit_photos.map((p) => (
                <figure key={p.id} className="overflow-hidden rounded-xl bg-slate-100">
                  {urls[p.storage_path]
                    // eslint-disable-next-line @next/next/no-img-element
                    ? <img src={urls[p.storage_path]} alt={p.kind} className="aspect-[4/3] w-full cursor-zoom-in object-cover" onClick={() => setZoom(urls[p.storage_path])} />
                    : <div className="aspect-[4/3] animate-pulse" />}
                  <figcaption className="flex items-center justify-between p-2 text-xs">
                    <b>{t(p.kind as DictKey)}</b>
                    <span className="tabular text-slate-500">{fmtTime(p.taken_at, lang)}</span>
                    {p.lat != null && p.lng != null && <a href={mapsUrl(p.lat, p.lng)} target="_blank" rel="noreferrer" className="text-brand-700"><MapPin className="h-3.5 w-3.5" /></a>}
                  </figcaption>
                </figure>
              ))}
            </div>
          </section>

          <section>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">{t("storeReview")}</h3>
            <div className="space-y-2 rounded-xl bg-slate-50 p-3 text-sm">
              <p className="flex items-center gap-2">{t("shelfRating")}:
                <span className="flex">{[1, 2, 3, 4, 5].map((n) => <Star key={n} className={clsx("h-4 w-4", (v.shelf_rating ?? 0) >= n ? "fill-amber-400 text-amber-400" : "text-slate-300")} />)}</span></p>
              <p>{t("promoDisplay")} <b>{v.promo_display == null ? "–" : t(v.promo_display ? "yes" : "no")}</b></p>
              {v.competitor_notes && <p><b>{t("competitor")}:</b> {v.competitor_notes}</p>}
              {v.manager_feedback && <p><b>{t("managerFeedback")}:</b> {v.manager_feedback}</p>}
              <p className="text-xs text-slate-500">{v.plan_id ? `✓ ${t("planned")}` : t("outOfPlan")}</p>
            </div>
          </section>

          {v.notes && (
            <section>
              <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">{t("notesTitle")}</h3>
              <p className="whitespace-pre-wrap rounded-xl bg-slate-50 p-3 text-sm">{v.notes}</p>
            </section>
          )}
          <section>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">{t("directorReview")} {v.reviewed_at && <Badge tone="green">{t("reviewed")}</Badge>}</h3>
            {canReview ? (
              <>
                <textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={3} className="w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-brand-500" />
                <div className="mt-2 flex items-center gap-3"><Button size="sm" onClick={saveReview}>{t("markReviewed")}</Button><span className="text-sm text-slate-500">{savedMsg}</span></div>
              </>
            ) : <p className="rounded-xl bg-slate-50 p-3 text-sm">{v.director_comment || "–"}</p>}
          </section>
        </div>
      </aside>
      {zoom && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/90 p-4" onClick={(e) => { e.stopPropagation(); setZoom(null); }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={zoom} alt="" className="max-h-full max-w-full rounded-lg" />
        </div>
      )}
    </div>
  );
}
