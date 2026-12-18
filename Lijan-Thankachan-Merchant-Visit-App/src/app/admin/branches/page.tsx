"use client";
import { useMemo, useRef, useState } from "react";
import { Crosshair, MapPin, Pencil, Plus, Upload } from "lucide-react";
import { supabase } from "@/lib/supabase";
import { useI18n, pickName } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { getPosition, mapsUrl } from "@/lib/geo";
import type { Branch } from "@/lib/types";
import { Badge, Button, Card, Input, Select } from "@/components/ui";

type Form = Partial<Branch> & { chain_id: string; name: string };

export default function Branches() {
  const { t, lang } = useI18n();
  const { data: md, reload } = useMasterData(true);
  const [edit, setEdit] = useState<Form | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const addChain = async () => {
    const name = prompt(t("addChain") + " (English)");
    if (!name?.trim()) return;
    const name_ar = prompt(t("nameAr")) || null;
    const palette = ["#0891b2", "#65a30d", "#b45309", "#4f46e5", "#be123c", "#0f766e"];
    const { error } = await supabase.from("chains").insert({ name: name.trim(), name_ar, color: palette[(md?.chains.length ?? 0) % palette.length], sort_order: (md?.chains.length ?? 0) + 1 });
    setMsg(error ? error.message : `✓ ${name}`);
    reload();
  };

  const grouped = useMemo(() => md?.chains.map((c) => ({ c, bs: md.branches.filter((b) => b.chain_id === c.id) })) ?? [], [md]);

  const save = async () => {
    if (!edit) return;
    setBusy(true);
    const row = {
      chain_id: edit.chain_id, name: edit.name.trim(), name_ar: edit.name_ar || null, area: edit.area || null,
      lat: edit.lat ?? null, lng: edit.lng ?? null, radius_m: edit.radius_m || 200, active: edit.active ?? true,
    };
    const { error } = edit.id ? await supabase.from("branches").update(row).eq("id", edit.id) : await supabase.from("branches").insert(row);
    setBusy(false);
    if (error) return setMsg(error.message);
    setEdit(null); reload();
  };

  const here = async () => {
    try { const f = await getPosition(); setEdit((e) => e && { ...e, lat: f.lat, lng: f.lng }); } catch { setMsg(t("locationDenied")); }
  };

  // CSV columns: chain,name,name_ar,area,lat,lng,radius_m
  const importCsv = async (file: File) => {
    if (!md) return;
    const lines = (await file.text()).split(/\r?\n/).filter(Boolean);
    const [header, ...rows] = lines;
    const cols = header.split(",").map((s) => s.trim().toLowerCase());
    const idx = (k: string) => cols.indexOf(k);
    const byName = new Map(md.chains.map((c) => [c.name.toLowerCase(), c.id]));
    const out = rows.map((line) => {
      const f = line.split(",").map((s) => s.trim());
      const num = (k: string) => (idx(k) >= 0 && f[idx(k)] ? Number(f[idx(k)]) : null);
      return {
        chain_id: byName.get((f[idx("chain")] ?? "").toLowerCase()), name: f[idx("name")],
        name_ar: f[idx("name_ar")] || null, area: f[idx("area")] || null,
        lat: num("lat"), lng: num("lng"), radius_m: num("radius_m") ?? 200,
      };
    }).filter((r) => r.chain_id && r.name);
    const { error } = await supabase.from("branches").upsert(out, { onConflict: "chain_id,name" });
    setMsg(error ? error.message : `✓ ${out.length} branches imported`);
    reload();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="me-auto text-2xl font-bold">{t("branches")}</h1>
        <Button variant="outline" size="sm" onClick={addChain}><Plus className="h-4 w-4" />{t("addChain")}</Button>
        <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()}><Upload className="h-4 w-4" />{t("importCsv")}</Button>
        <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
        <Button size="sm" onClick={() => md && setEdit({ chain_id: md.chains[0]?.id, name: "", radius_m: 200, active: true })}><Plus className="h-4 w-4" />{t("add")}</Button>
      </div>
      {msg && <p className="rounded-xl bg-slate-100 p-3 text-sm">{msg}</p>}

      {grouped.map(({ c, bs }) => (
        <Card key={c.id} className="overflow-hidden">
          <div className="flex items-center gap-2 border-b p-4 font-bold"><span className="h-3 w-3 rounded-full" style={{ background: c.color }} />{pickName(lang, c)}<span className="text-sm font-medium text-slate-400">({bs.length})</span>
            <button onClick={() => setEdit({ chain_id: c.id, name: "", radius_m: 200, active: true })} className="ms-auto text-sm font-semibold text-brand-700 hover:underline">+ {t("add")}</button></div>
          <ul className="divide-y divide-slate-100">
            {bs.map((b) => (
              <li key={b.id} className="flex items-center gap-3 p-3 text-sm">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{pickName(lang, b)} {!b.active && <Badge>off</Badge>}</p>
                  <p className="text-xs text-slate-500">{b.area}</p>
                </div>
                {b.lat != null && b.lng != null
                  ? <a href={mapsUrl(b.lat, b.lng)} target="_blank" rel="noreferrer"><Badge tone="green"><MapPin className="h-3 w-3" />{b.radius_m} m</Badge></a>
                  : <Badge tone="amber">{t("noPin")}</Badge>}
                <Button size="sm" variant="ghost" onClick={() => setEdit(b)} aria-label="Edit"><Pencil className="h-4 w-4" /></Button>
              </li>
            ))}
          </ul>
        </Card>
      ))}

      {edit && md && (
        <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-4" onClick={() => setEdit(null)}>
          <div onClick={(e) => e.stopPropagation()} className="w-full max-w-md">
          <Card className="space-y-3 p-5">
            <div className="space-y-3">
              <h2 className="text-lg font-bold">{edit.id ? edit.name : t("add")}</h2>
              <label className="block text-sm">{t("chain")}
                <Select className="mt-1 w-full" value={edit.chain_id} onChange={(e) => setEdit({ ...edit, chain_id: e.target.value })}>
                  {md.chains.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </Select>
              </label>
              <label className="block text-sm">{t("name")}<Input className="mt-1" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
              <label className="block text-sm">{t("nameAr")}<Input className="mt-1" dir="rtl" value={edit.name_ar ?? ""} onChange={(e) => setEdit({ ...edit, name_ar: e.target.value })} /></label>
              <label className="block text-sm">{t("area")}<Input className="mt-1" value={edit.area ?? ""} onChange={(e) => setEdit({ ...edit, area: e.target.value })} /></label>
              <div className="grid grid-cols-3 gap-2">
                <label className="block text-sm">Lat<Input className="mt-1" inputMode="decimal" value={edit.lat ?? ""} onChange={(e) => setEdit({ ...edit, lat: e.target.value === "" ? null : Number(e.target.value) })} /></label>
                <label className="block text-sm">Lng<Input className="mt-1" inputMode="decimal" value={edit.lng ?? ""} onChange={(e) => setEdit({ ...edit, lng: e.target.value === "" ? null : Number(e.target.value) })} /></label>
                <label className="block text-sm">{t("radius")}<Input className="mt-1" inputMode="numeric" value={edit.radius_m ?? 200} onChange={(e) => setEdit({ ...edit, radius_m: Number(e.target.value) })} /></label>
              </div>
              <Button variant="outline" size="sm" onClick={here}><Crosshair className="h-4 w-4" />{t("useMyLocation")}</Button>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.active ?? true} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />{t("active")}</label>
              <div className="flex justify-end gap-2 pt-2">
                <Button variant="ghost" onClick={() => setEdit(null)}>{t("close")}</Button>
                <Button onClick={save} loading={busy} disabled={!edit.name.trim()}>{t("save")}</Button>
              </div>
            </div>
          </Card>
          </div>
        </div>
      )}
    </div>
  );
}
