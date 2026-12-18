"use client";
import { useState } from "react";
import { BarChart3, Briefcase, MapPin, Settings, Smartphone } from "lucide-react";
import Link from "next/link";
import { supabase, DEMO } from "@/lib/supabase";
import { useI18n } from "@/lib/i18n";
import { Button, Input } from "@/components/ui";
import { LangToggle } from "@/components/LangToggle";

export default function Login() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const demo = async (em: string) => {
    setBusy(true);
    await supabase.auth.signInWithPassword({ email: em, password: "demo" });
    window.location.href = "/";
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr("");
    const { error } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    setBusy(false);
    if (error) setErr(t("loginFailed"));
    else window.location.href = "/";
  };

  return (
    <main className="min-h-dvh bg-gradient-to-b from-brand-900 via-brand-700 to-brand-600 safe-top">
      <div className="mx-auto flex min-h-dvh max-w-md flex-col px-6">
        <div className="flex items-center justify-end gap-2 pt-4">
          <Link href="/settings" className="grid h-9 w-9 place-items-center rounded-full bg-white/15 text-white" aria-label={t("settings")}><Settings className="h-4 w-4" /></Link>
          <LangToggle dark />
        </div>
        <div className={DEMO ? "mt-8 mb-6 text-white" : "mt-16 mb-10 text-white"}>
          <div className="mb-5 grid h-14 w-14 place-items-center rounded-2xl bg-white/15 ring-1 ring-white/25">
            <MapPin className="h-7 w-7" />
          </div>
          <h1 className="text-3xl font-bold tracking-tight">{t("appName")}</h1>
          <p className="mt-2 text-white/75">Lulu · Grand Hyper · City · Al Nasser · HyperMax</p>
        </div>
        {DEMO && (
          <div className="mb-4 space-y-2 rounded-3xl bg-white/10 p-4 ring-1 ring-white/20">
            <p className="text-xs font-semibold uppercase tracking-wide text-amber-200">{t("demoMode")}</p>
            <p className="text-sm text-white/80">{t("demoSignIn")}</p>
            {[
              { em: "director@demo", label: t("asDirector"), Icon: Briefcase },
              { em: "ahmed@demo", label: t("asSalesman"), Icon: Smartphone },
              { em: "finance@demo", label: t("asFinance"), Icon: BarChart3 },
            ].map(({ em, label, Icon }) => (
              <button key={em} onClick={() => demo(em)} disabled={busy}
                className="flex h-12 w-full items-center gap-3 rounded-xl bg-white px-4 text-start font-semibold text-ink shadow hover:bg-brand-50">
                <Icon className="h-5 w-5 text-brand-600" />{label}
              </button>
            ))}
          </div>
        )}
        <form onSubmit={submit} className="space-y-3 rounded-3xl bg-white p-6 shadow-2xl">
          <label className="block text-sm font-medium text-slate-600">{t("email")}
            <Input className="mt-1" type="email" inputMode="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label className="block text-sm font-medium text-slate-600">{t("password")}
            <Input className="mt-1" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          {err && <p className="text-sm font-medium text-red-600">{err}</p>}
          <Button size="lg" type="submit" loading={busy} className="mt-2">{t("login")}</Button>
        </form>
      </div>
    </main>
  );
}
