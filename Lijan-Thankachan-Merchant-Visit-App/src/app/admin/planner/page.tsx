"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import { ArrowDown, ArrowUp, CalendarPlus, CheckCircle2, Copy, Plus, Search, Trash2 } from "lucide-react";
import { supabase } from "@/lib/supabase";
import { useI18n, pickName } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { loadSalesmen } from "@/lib/dashboard";
import { addDays, kuwaitDate, WEEKDAY_KEYS } from "@/lib/dates";
import type { Plan, PlanTemplate } from "@/lib/types";
import { Badge, Button, Card, Input, Select } from "@/components/ui";

type Mode = "daily" | "weekly";
type Item = { id: string; branch_id: string; seq: number; note?: string | null };

export default function Planner() {
  const { t, lang } = useI18n();
  const { data: md } = useMasterData();
  const [mode, setMode] = useState<Mode>("daily");
  const [salesmen, setSalesmen] = useState<{ id: string; full_name: string }[]>([]);
  const [sm, setSm] = useState("");
  const [date, setDate] = useState(kuwaitDate());
  const [weekday, setWeekday] = useState(0);
  const [items, setItems] = useState<Item[]>([]);
  const [dayPlans, setDayPlans] = useState<Plan[]>([]);
  const [doneSet, setDoneSet] = useState<Set<string>>(new Set());
  const [q, setQ] = useState("");
  const [msg, setMsg] = useState("");

  useEffect(() => { loadSalesmen().then((s) => { const act = s.filter((x) => x.active); setSalesmen(act); if (act[0]) setSm((cur) => cur || act[0].id); }); }, []);

  const load = useCallback(async () => {
    if (!sm) return;
    if (mode === "daily") {
      const [{ data: all }, { data: vs }] = await Promise.all([
        supabase.from("visit_plans").select("*").eq("plan_date", date).order("seq"),
        supabase.from("visits").select("salesman_id, branch_id").eq("visit_date", date),
      ]);
      const plans = (all ?? []) as Plan[];
      setDayPlans(plans);
      setDoneSet(new Set((vs ?? []).map((v) => `${v.salesman_id}|${v.branch_id}`)));
      setItems(plans.filter((p) => p.salesman_id === sm));
    } else {
      const { data } = await supabase.from("plan_templates").select("*").eq("salesman_id", sm).eq("weekday", weekday).order("seq");
      setItems((data ?? []) as PlanTemplate[]);
    }
  }, [sm, mode, date, weekday]);
  useEffect(() => { load(); }, [load]);

  const table = mode === "daily" ? "visit_plans" : "plan_templates";
  const chosen = new Set(items.map((i) => i.branch_id));

  const add = async (branchIds: string[]) => {
    const start = items.length;
    const rows = branchIds.filter((b) => !chosen.has(b)).map((branch_id, i) =>
      mode === "daily" ? { plan_date: date, salesman_id: sm, branch_id, seq: start + i + 1 } : { weekday, salesman_id: sm, branch_id, seq: start + i + 1 });
    if (!rows.length) return;
    const { error } = await supabase.from(table).insert(rows);
    if (error) setMsg(error.message);
    load();
  };
  const remove = async (id: string) => { await supabase.from(table).delete().eq("id", id); load(); };
  const move = async (idx: number, dir: -1 | 1) => {
    const j = idx + dir;
    if (j < 0 || j >= items.length) return;
    const next = [...items];
    [next[idx], next[j]] = [next[j], next[idx]];
    setItems(next.map((it, k) => ({ ...it, seq: k + 1 })));
    await Promise.all(next.map((it, k) => supabase.from(table).update({ seq: k + 1 }).eq("id", it.id)));
  };
  const saveNote = async (id: string, note: string) => { await supabase.from("visit_plans").update({ note: note || null }).eq("id", id); setMsg(t("saved")); };

  const copyNextWeek = async () => {
    const target = addDays(date, 7);
    const rows = items.map((i) => ({ plan_date: target, salesman_id: sm, branch_id: i.branch_id, seq: i.seq, note: i.note ?? null }));
    const { error } = await supabase.from("visit_plans").upsert(rows, { onConflict: "plan_date,salesman_id,branch_id", ignoreDuplicates: true });
    setMsg(error ? error.message : `✓ ${rows.length} → ${target}`);
  };
  const generate = async () => {
    const from = kuwaitDate();
    const { data, error } = await supabase.rpc("generate_plans", { p_from: from, p_to: addDays(from, 13) });
    setMsg(error ? error.message : `✓ ${data} ${t("planned").toLowerCase()} (${from} → ${addDays(from, 13)})`);
    load();
  };

  const branchById = useMemo(() => new Map(md?.branches.map((b) => [b.id, b]) ?? []), [md]);
  const chainById = useMemo(() => new Map(md?.chains.map((c) => [c.id, c]) ?? []), [md]);
  const needle = q.trim().toLowerCase();
  const filteredChains = (md?.chains ?? []).map((c) => ({
    c, bs: (md?.branches ?? []).filter((b) => b.chain_id === c.id && (!needle || b.name.toLowerCase().includes(needle) || (b.area ?? "").toLowerCase().includes(needle))),
  })).filter((g) => g.bs.length);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="me-auto text-2xl font-bold">{t("planner")}</h1>
        <div className="flex rounded-xl bg-white p-1 shadow-card ring-1 ring-slate-900/5">
          {(["daily", "weekly"] as Mode[]).map((m) => (
            <button key={m} onClick={() => setMode(m)} className={clsx("h-8 rounded-lg px-3 text-sm font-semibold", mode === m ? "bg-ink text-white" : "text-slate-600")}>
              {t(m === "daily" ? "dailyPlan" : "weeklyRoutine")}
            </button>
          ))}
        </div>
      </div>

      <Card className="flex flex-wrap items-end gap-3 p-4">
        <label className="text-sm font-medium text-slate-600">{t("salesman")}
          <Select className="mt-1 block min-w-48" value={sm} onChange={(e) => setSm(e.target.value)}>
            {salesmen.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}
          </Select>
        </label>
        {mode === "daily" ? (
          <>
            <label className="text-sm font-medium text-slate-600">{t("date")}
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="mt-1 block h-10 rounded-xl border border-slate-200 px-3 text-sm" />
            </label>
            <Button variant="outline" size="sm" onClick={copyNextWeek} disabled={!items.length}><Copy className="h-4 w-4" />{t("copyToWeek")}</Button>
          </>
        ) : (
          <>
            <div className="flex flex-wrap gap-1">
              {WEEKDAY_KEYS.map((k, i) => (
                <button key={k} onClick={() => setWeekday(i)} className={clsx("h-9 rounded-lg px-3 text-sm font-semibold", weekday === i ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600")}>{t(k)}</button>
              ))}
            </div>
            <Button size="sm" onClick={generate}><CalendarPlus className="h-4 w-4" />{t("generateWeeks")}</Button>
          </>
        )}
        {msg && <span className="text-sm text-slate-500">{msg}</span>}
      </Card>

      {!salesmen.length && <p className="text-sm text-slate-500">{t("team")}: 0 — {t("addSalesman")}</p>}

      <div className="grid gap-5 lg:grid-cols-5">
        {/* current plan */}
        <Card className="p-4 lg:col-span-2">
          <h2 className="mb-3 font-bold">{mode === "daily" ? `${t("dailyPlan")} · ${date}` : `${t("weeklyRoutine")} · ${t(WEEKDAY_KEYS[weekday])}`} <span className="text-slate-400">({items.length})</span></h2>
          <ol className="space-y-2">
            {items.map((it, i) => {
              const b = branchById.get(it.branch_id);
              const c = b && chainById.get(b.chain_id);
              const done = mode === "daily" && doneSet.has(`${sm}|${it.branch_id}`);
              return (
                <li key={it.id} className={clsx("rounded-xl p-2.5 ring-1", done ? "bg-emerald-50 ring-emerald-200" : "bg-white ring-slate-200")}>
                  <div className="flex items-center gap-2">
                    <span className="tabular grid h-7 w-7 shrink-0 place-items-center rounded-full bg-slate-100 text-xs font-bold">{done ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : i + 1}</span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold">{b ? pickName(lang, b) : "—"}</p>
                      <p className="flex items-center gap-1 text-xs text-slate-500"><span className="h-2 w-2 rounded-full" style={{ background: c?.color }} />{c && pickName(lang, c)}</p>
                    </div>
                    <button onClick={() => move(i, -1)} className="grid h-8 w-8 place-items-center rounded-lg hover:bg-slate-100" aria-label="Up"><ArrowUp className="h-4 w-4" /></button>
                    <button onClick={() => move(i, 1)} className="grid h-8 w-8 place-items-center rounded-lg hover:bg-slate-100" aria-label="Down"><ArrowDown className="h-4 w-4" /></button>
                    <button onClick={() => remove(it.id)} className="grid h-8 w-8 place-items-center rounded-lg text-red-600 hover:bg-red-50" aria-label={t("remove")}><Trash2 className="h-4 w-4" /></button>
                  </div>
                  {mode === "daily" && (
                    <input defaultValue={it.note ?? ""} placeholder={t("noteForSalesman")} onBlur={(e) => e.target.value !== (it.note ?? "") && saveNote(it.id, e.target.value)}
                      className="mt-2 h-8 w-full rounded-lg border border-slate-200 px-2 text-xs" />
                  )}
                </li>
              );
            })}
          </ol>
        </Card>

        {/* branch picker */}
        <Card className="p-4 lg:col-span-3">
          <div className="relative mb-3">
            <Search className="pointer-events-none absolute start-3 top-3 h-4 w-4 text-slate-400" />
            <Input className="ps-9" placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div className="max-h-[60vh] space-y-4 overflow-y-auto pe-1">
            {filteredChains.map(({ c, bs }) => (
              <div key={c.id}>
                <div className="mb-1.5 flex items-center justify-between">
                  <p className="flex items-center gap-2 text-sm font-bold"><span className="h-2.5 w-2.5 rounded-full" style={{ background: c.color }} />{pickName(lang, c)}</p>
                  <button onClick={() => add(bs.map((b) => b.id))} className="text-xs font-semibold text-brand-700 hover:underline">+ {t("all")}</button>
                </div>
                <div className="grid gap-1.5 sm:grid-cols-2">
                  {bs.map((b) => (
                    <button key={b.id} disabled={chosen.has(b.id)} onClick={() => add([b.id])}
                      className={clsx("flex items-center justify-between rounded-lg px-3 py-2 text-start text-sm ring-1",
                        chosen.has(b.id) ? "bg-brand-50 text-brand-700 ring-brand-200" : "bg-white ring-slate-200 hover:bg-slate-50")}>
                      <span className="truncate">{pickName(lang, b)}</span>
                      {chosen.has(b.id) ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <Plus className="h-4 w-4 shrink-0 text-slate-400" />}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {mode === "daily" && (
        <Card className="p-4">
          <h2 className="mb-3 font-bold">{t("teamToday")} · {date}</h2>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {salesmen.map((s) => {
              const ps = dayPlans.filter((p) => p.salesman_id === s.id);
              const done = ps.filter((p) => doneSet.has(`${s.id}|${p.branch_id}`)).length;
              return (
                <button key={s.id} onClick={() => setSm(s.id)} className={clsx("rounded-xl p-3 text-start ring-1", sm === s.id ? "bg-brand-50 ring-brand-500" : "ring-slate-200")}>
                  <p className="font-semibold">{s.full_name}</p>
                  <p className="tabular text-sm text-slate-500">{t("planned")}: {ps.length} · {t("visited")}: {done}</p>
                  {ps.length > 0 && <Badge tone={done === ps.length ? "green" : "amber"}>{Math.round((done / ps.length) * 100)}%</Badge>}
                </button>
              );
            })}
          </div>
        </Card>
      )}
    </div>
  );
}
