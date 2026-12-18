"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Database, FlaskConical, RotateCcw } from "lucide-react";
import { createClient } from "@supabase/supabase-js";
import { DEMO, LIVE_URL, saveConfig } from "@/lib/supabase";
import { resetDemo } from "@/lib/demo";
import { useI18n } from "@/lib/i18n";
import { Button, Card, Input } from "@/components/ui";
import { LangToggle } from "@/components/LangToggle";

export default function SettingsPage() {
  const { t } = useI18n();
  const [url, setUrl] = useState("");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const connect = async () => {
    setBusy(true); setMsg(t("testing"));
    try {
      const c = createClient(url.trim(), key.trim(), { auth: { persistSession: false } });
      const { error } = await c.from("chains").select("id").limit(1);
      if (error) throw error;
      saveConfig({ url, anonKey: key });
      localStorage.removeItem("merch-demo-session");
      window.location.href = "/login";
    } catch {
      setMsg(t("connFailed")); setBusy(false);
    }
  };
  const toDemo = () => { saveConfig(null); localStorage.removeItem("merch-auth"); window.location.href = "/login"; };
  const reset = async () => { await resetDemo(); setMsg("✓"); setTimeout(() => (window.location.href = "/"), 400); };

  return (
    <main className="mx-auto min-h-dvh max-w-xl space-y-5 p-5">
      <div className="flex items-center gap-3">
        <Link href="/" className="grid h-10 w-10 place-items-center rounded-full bg-white shadow-card" aria-label={t("back")}><ArrowLeft className="h-5 w-5 rtl:rotate-180" /></Link>
        <h1 className="flex-1 text-2xl font-bold">{t("settings")}</h1>
        <LangToggle />
      </div>

      <Card className="p-5">
        <h2 className="mb-3 flex items-center gap-2 font-bold">{DEMO ? <FlaskConical className="h-5 w-5 text-amber-500" /> : <CheckCircle2 className="h-5 w-5 text-emerald-600" />}{t("connection")}</h2>
        <p className={`rounded-xl p-3 text-sm font-medium ${DEMO ? "bg-amber-50 text-amber-800" : "bg-emerald-50 text-emerald-800"}`}>
          {DEMO ? t("demoMode") : `${t("liveMode")} · ${LIVE_URL}`}
        </p>
        {DEMO && (
          <Button variant="outline" size="sm" className="mt-3" onClick={reset}><RotateCcw className="h-4 w-4" />{t("resetDemo")}</Button>
        )}
      </Card>

      <Card className="space-y-3 p-5">
        <h2 className="flex items-center gap-2 font-bold"><Database className="h-5 w-5 text-brand-600" />Supabase</h2>
        <p className="text-sm text-slate-500">{t("connectHelp")}</p>
        <Input placeholder="https://xxxx.supabase.co" value={url} onChange={(e) => setUrl(e.target.value)} />
        <Input placeholder="anon public key (eyJ…)" value={key} onChange={(e) => setKey(e.target.value)} />
        <div className="flex flex-wrap gap-2">
          <Button onClick={connect} loading={busy} disabled={!url.startsWith("https://") || key.length < 20}>{t("connect")}</Button>
          {!DEMO && <Button variant="outline" onClick={toDemo}>{t("backToDemo")}</Button>}
        </div>
        {msg && <p className="text-sm text-slate-600">{msg}</p>}
      </Card>

      <p className="text-center text-xs text-slate-400">Merch Visits 2.0</p>
    </main>
  );
}
