"use client";
import { useState } from "react";
import { Plus } from "lucide-react";
import { supabase } from "@/lib/supabase";
import { useI18n } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { Button, Card, Input } from "@/components/ui";

export default function Products() {
  const { t } = useI18n();
  const { data: md, reload } = useMasterData(true);
  const [name, setName] = useState(""); const [nameAr, setNameAr] = useState(""); const [size, setSize] = useState("330"); const [pack, setPack] = useState("20");
  const [err, setErr] = useState("");

  const add = async () => {
    const { error } = await supabase.from("products").insert({ name, name_ar: nameAr || null, size_ml: Number(size), pack_size: Number(pack) || 20, sort_order: (md?.products.length ?? 0) + 1 });
    if (error) return setErr(error.message);
    setName(""); setNameAr(""); reload();
  };
  const toggle = async (id: string, active: boolean) => { await supabase.from("products").update({ active }).eq("id", id); reload(); };

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">{t("products")}</h1>
      <Card className="grid gap-2 p-4 sm:grid-cols-[1fr_1fr_100px_100px_auto]">
        <Input placeholder={t("name") + " (e.g. 330 ml × 20)"} value={name} onChange={(e) => setName(e.target.value)} />
        <Input placeholder={t("nameAr")} dir="rtl" value={nameAr} onChange={(e) => setNameAr(e.target.value)} />
        <Input placeholder={t("size")} inputMode="numeric" value={size} onChange={(e) => setSize(e.target.value)} />
        <Input placeholder="× pack" inputMode="numeric" value={pack} onChange={(e) => setPack(e.target.value)} />
        <Button onClick={add} disabled={!name.trim()}><Plus className="h-4 w-4" />{t("add")}</Button>
      </Card>
      {err && <p className="text-sm text-red-600">{err}</p>}
      <Card className="divide-y divide-slate-100">
        {md?.products.map((p) => (
          <div key={p.id} className="flex items-center gap-3 p-4">
            <span className="tabular grid h-12 w-12 place-items-center rounded-xl bg-brand-50 text-sm font-bold text-brand-700">{p.size_ml}</span>
            <div className="flex-1"><p className="font-semibold">{p.name}</p><p className="text-xs text-slate-500">{t("pack20").replace("20", String(p.pack_size))}</p><p className="text-sm text-slate-500" dir="rtl">{p.name_ar}</p></div>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={p.active} onChange={(e) => toggle(p.id, e.target.checked)} />{t("active")}</label>
          </div>
        ))}
      </Card>
    </div>
  );
}
