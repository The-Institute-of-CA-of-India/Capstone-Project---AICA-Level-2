"use client";
import { useEffect, useState } from "react";
import { KeyRound, UserPlus } from "lucide-react";
import { supabase, DEMO } from "@/lib/supabase";
import { useI18n } from "@/lib/i18n";
import type { Profile } from "@/lib/types";
import { Badge, Button, Card, Input } from "@/components/ui";

/** Creates logins / resets passwords via the "admin-users" Supabase Edge Function (service key stays in Supabase). */
async function api(method: "POST" | "PATCH", body: Record<string, unknown>) {
  const { data, error } = await supabase.functions.invoke("admin-users", { body: { action: method === "POST" ? "create" : "reset", ...body } });
  if (error) {
    let msg = error.message;
    try { const j = await (error as { context?: Response }).context?.json(); if (j?.error) msg = j.error; } catch {}
    throw new Error(msg);
  }
  if (data?.error) throw new Error(data.error);
  return data;
}

export default function Team() {
  const { t } = useI18n();
  const [people, setPeople] = useState<Profile[]>([]);
  const [f, setF] = useState({ full_name: "", email: "", phone: "", password: "", role: "salesman" });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const load = () => supabase.from("profiles").select("*").order("full_name").then(({ data }) => setPeople((data ?? []) as Profile[]));
  useEffect(() => { load(); }, []);

  // Bulk: one person per line → "Name, email, phone, password"
  const [bulk, setBulk] = useState("");
  const [bulkLog, setBulkLog] = useState<string[]>([]);
  const addBulk = async () => {
    setBusy(true); setBulkLog([]);
    const lines = bulk.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    for (const line of lines) {
      const [full_name, email, phone, password] = line.split(/[,;\t]/).map((x) => x?.trim() ?? "");
      if (!full_name || !email || (password ?? "").length < 8) { setBulkLog((l) => [...l, `✗ ${line} — name, email and 8+ character password needed`]); continue; }
      try {
        if (DEMO) {
          const { error } = await supabase.from("profiles").insert({ full_name, phone: phone || null, role: "salesman", active: true, email: email.toLowerCase() });
          if (error) throw error;
        } else await api("POST", { full_name, email, phone, password, role: "salesman" });
        setBulkLog((l) => [...l, `✓ ${full_name} — ${email}`]);
      } catch (e) { setBulkLog((l) => [...l, `✗ ${full_name} — ${(e as Error).message}`]); }
    }
    setBusy(false); load();
  };

  const add = async () => {
    setBusy(true); setMsg("");
    if (DEMO) {
      const { error } = await supabase.from("profiles").insert({ full_name: f.full_name, phone: f.phone || null, role: f.role, active: true, email: f.email.trim().toLowerCase() });
      setMsg(error ? error.message : `✓ ${f.full_name} — ${f.email} (demo: any password works)`); load(); setBusy(false); return;
    }
    try { await api("POST", f); setMsg(`✓ ${f.full_name} — ${f.email}`); setF({ full_name: "", email: "", phone: "", password: "", role: "salesman" }); load(); }
    catch (e) { setMsg((e as Error).message); }
    setBusy(false);
  };
  const toggle = async (p: Profile) => { await supabase.from("profiles").update({ active: !p.active }).eq("id", p.id); load(); };
  const reset = async (p: Profile) => {
    const pw = prompt(`New password for ${p.full_name} (min 8 characters)`);
    if (!pw) return;
    try { await api("PATCH", { id: p.id, password: pw }); setMsg("✓ Password updated"); } catch (e) { setMsg((e as Error).message); }
  };

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">{t("team")}</h1>
      <Card className="space-y-3 p-5">
        <h2 className="flex items-center gap-2 font-bold"><UserPlus className="h-4 w-4" />{t("addSalesman")}</h2>
        <div className="grid gap-2 sm:grid-cols-2">
          <Input placeholder={t("name")} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
          <Input placeholder="+965…" inputMode="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
          <Input placeholder={t("email")} type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          <Input placeholder={t("password") + " (min 8)"} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
          <label className="text-sm text-slate-600">{t("role")}
            <select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })} className="ms-2 h-10 rounded-xl border border-slate-200 px-3 text-sm">
              <option value="salesman">{t("salesman")}</option>
              <option value="viewer">{t("viewer")}</option>
            </select>
          </label>
        </div>
        <Button onClick={add} loading={busy} disabled={!f.full_name || !f.email || f.password.length < 8}>{t("add")}</Button>
        {msg && <p className="text-sm">{msg}</p>}
      </Card>
      <Card className="space-y-3 p-5">
        <h2 className="flex items-center gap-2 font-bold"><UserPlus className="h-4 w-4" />{t("bulkAdd")}</h2>
        <p className="text-sm text-slate-500">{t("bulkHelp")}</p>
        <textarea value={bulk} onChange={(e) => setBulk(e.target.value)} rows={6} dir="ltr"
          placeholder={"Ahmed Hassan, ahmed@company.com, +965 5000 1001, Kuwait2026!\nRakesh Nair, rakesh@company.com, +965 5000 1002, Kuwait2026!"}
          className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs outline-none focus:border-brand-500" />
        <Button onClick={addBulk} loading={busy} disabled={!bulk.trim()}>{t("add")} ({bulk.split(/\n/).filter((l) => l.trim()).length})</Button>
        {bulkLog.length > 0 && <pre className="max-h-48 overflow-y-auto rounded-xl bg-slate-50 p-3 text-xs">{bulkLog.join("\n")}</pre>}
      </Card>
      <Card className="divide-y divide-slate-100">
        {people.map((p) => (
          <div key={p.id} className="flex items-center gap-3 p-4">
            <div className="grid h-10 w-10 place-items-center rounded-full bg-brand-50 font-bold text-brand-700">{p.full_name.slice(0, 1).toUpperCase()}</div>
            <div className="flex-1"><p className="font-semibold">{p.full_name}</p><p className="text-sm text-slate-500">{p.phone}</p></div>
            <Badge tone={p.role === "director" ? "blue" : p.role === "viewer" ? "amber" : "slate"}>{p.role === "viewer" ? t("viewer") : p.role}</Badge>
            {p.role !== "director" && <>
              <Button size="sm" variant="ghost" onClick={() => reset(p)} aria-label="Reset password"><KeyRound className="h-4 w-4" /></Button>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={p.active} onChange={() => toggle(p)} />{t("active")}</label>
            </>}
          </div>
        ))}
      </Card>
    </div>
  );
}
