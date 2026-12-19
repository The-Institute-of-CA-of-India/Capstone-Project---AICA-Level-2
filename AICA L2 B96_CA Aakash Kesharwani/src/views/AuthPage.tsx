import { useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "@/lib/router-compat";
import { AlertCircle, ArrowLeft, KeyRound, MessageCircle, Phone, ShieldCheck, Sparkles, Timer } from "lucide-react";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { Logo } from "@/components/ct/misc";
import CategoryIcon from "@/components/CategoryIcon";
import { CATEGORIES, LANGUAGES, WELCOME_BALANCE, getCategory } from "@/config";
import { DEMO_CA_ID, DEMO_CLIENT_ID } from "@/data/seed";
import { hashPassword, randomSalt } from "@/lib/crypto";
import { checkResetOtp, clearResetOtp, createResetOtp, creditWelcome, getUsers, saveUser, setSession } from "@/lib/storage";
import { formatINRShort, uid } from "@/lib/utils";
import type { Role, User } from "@/types";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const normalize = (s: string) => s.trim().toLowerCase();
const findUser = (ident: string) => {
  const key = normalize(ident);
  return getUsers().find((u) => (u.email && normalize(u.email) === key) || (u.mobile && u.mobile === ident.trim()));
};

export default function AuthPage() {
  const nav = useNavigate();
  const toast = useToast();
  const [mode, setMode] = useState<"login" | "signup" | "forgot">("login");
  const [role, setRole] = useState<Role>("client");
  const [f, setF] = useState({ name: "", city: "", language: "Hindi", category: "ca", credential: "", ident: "", password: "" });
  const [err, setErr] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }));

  function identKind(v: string): "email" | "mobile" | null {
    const s = v.trim();
    if (EMAIL_RE.test(s)) return "email";
    if (/^\d{10}$/.test(s)) return "mobile";
    return null;
  }
  const home = (u: User) => (u.role === "expert" ? (u.wizardComplete ? "/dashboard" : "/setup") : "/experts");

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errors: Record<string, string> = {};
    const kind = identKind(f.ident);
    if (!f.ident.trim()) errors["ident"] = "Enter your email or 10-digit mobile number.";
    else if (!kind) errors["ident"] = /^\d+$/.test(f.ident.trim()) ? "Mobile number must be exactly 10 digits." : "Enter a valid email address.";
    if (f.password.length < 8) errors["password"] = "Password must be at least 8 characters.";
    if (mode === "signup") {
      if (!f.name.trim()) errors["name"] = "Please enter your name.";
      if (role === "client" && !f.city.trim()) errors["city"] = "Please enter your city.";
      if (role === "expert" && !f.credential.trim()) errors["credential"] = `Enter your ${getCategory(f.category).credentialLabel}.`;
    }
    setErr(errors);
    if (Object.keys(errors).length) return;
    setBusy(true);
    try {
      const existing = findUser(f.ident);
      if (mode === "login") {
        if (!existing || !existing.passwordHash) return setErr({ ident: "No account found with these details." });
        const h = await hashPassword(f.password, existing.salt);
        if (h !== existing.passwordHash) return setErr({ password: "Incorrect password. Use “Forgot password?” to reset it." });
        setSession({ userId: existing.id });
        nav(home(existing));
        return;
      }
      if (existing) return setErr({ ident: "This email/mobile is already registered. Please log in." });
      const salt = randomSalt();
      const user: User = {
        id: uid(role), role, name: f.name.trim(), salt, passwordHash: await hashPassword(f.password, salt),
        ...(kind === "email" ? { email: normalize(f.ident) } : { mobile: f.ident.trim() }),
        createdAt: Date.now(),
        ...(role === "client"
          ? { city: f.city.trim(), language: f.language }
          : { category: f.category, credential: f.credential.trim(), verification: "pending" as const, wizardComplete: false, status: "Online" as const, rating: 0, reviews: 0, orders: 0 }),
      };
      saveUser(user);
      setSession({ userId: user.id });
      if (role === "client") {
        creditWelcome(user.id);
        toast(`Welcome, ${user.name}! ${formatINRShort(WELCOME_BALANCE)} demo welcome balance added to your wallet.`);
      } else toast("Account created. Verification pending (demo: auto-approved after the profile wizard).", "info");
      nav(home(user));
    } finally { setBusy(false); }
  }

  const quick = (id: string) => { setSession({ userId: id }); nav(id === DEMO_CA_ID ? "/dashboard" : "/experts"); };

  return (
    <div className="grid overflow-hidden rounded-3xl border border-slate-200/80 bg-white shadow-xl shadow-emerald-950/10 lg:min-h-[calc(100dvh-8rem)] lg:grid-cols-[1.1fr_1fr]">
      {/* Brand panel */}
      <section className="hero-bg relative overflow-hidden px-6 py-10 text-white md:px-12 lg:py-16">
        <div className="pointer-events-none absolute -right-24 top-10 h-80 w-80 rounded-full bg-amber-400/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 -left-10 h-80 w-80 rounded-full bg-emerald-400/30 blur-3xl" />
        <div className="relative max-w-xl">
          <Logo light />
          <h1 className="mt-8 font-heading text-4xl font-extrabold leading-[1.1] md:text-5xl">
            हर सवाल का <span className="gold-text">एक्सपर्ट</span>,<br />आपकी भाषा में।
          </h1>
          <p className="mt-4 text-base text-white/75">Chat or call verified CAs, lawyers, architects, engineers, SEBI advisers, doctors, agri experts and more — in Hindi, Chhattisgarhi and 11 more languages. Pay only per minute.</p>
          <div className="mt-6 flex flex-wrap gap-2">
            {CATEGORIES.filter((c) => c.id !== "other").slice(0, 10).map((c) => (
              <span key={c.id} className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5 text-xs font-semibold ring-1 ring-white/15"><CategoryIcon name={c.icon} size={13} className="text-amber-300" />{c.short}</span>
            ))}
            <span className="rounded-full bg-amber-300 px-3 py-1.5 text-xs font-bold text-emerald-950">+ more</span>
          </div>
          <div className="mt-8 grid gap-3 sm:grid-cols-3">
            {[[MessageCircle, "Chat or Call", "Text, voice or video"], [Timer, "Per-minute billing", "Never per second"], [Sparkles, "AI intake", "Expert knows your issue"]].map(([I, a, b]) => {
              const Icon = I as typeof Timer;
              return <div key={a as string} className="rounded-2xl bg-white/10 p-3 ring-1 ring-white/10"><Icon size={18} className="text-amber-300" /><p className="mt-1.5 text-sm font-bold">{a as string}</p><p className="text-xs text-white/60">{b as string}</p></div>;
            })}
          </div>
        </div>
      </section>

      {/* Auth card */}
      <section className="flex items-start justify-center bg-alabaster/60 px-4 py-8 lg:items-center lg:py-12">
        <div className="w-full max-w-md rounded-2xl bg-white p-6 md:p-7 lg:border lg:border-slate-200/80 lg:shadow-[0_10px_30px_-18px_rgba(20,20,60,0.25)]">
          {mode === "forgot" ? (
            <Forgot onBack={() => { setMode("login"); setErr({}); }} onDone={(ident) => { setF((s) => ({ ...s, ident, password: "" })); setMode("login"); }} />
          ) : (<>
            <h2 className="font-heading text-2xl font-extrabold text-emerald-950">{mode === "login" ? "Welcome back" : "Create your account"}</h2>
            <p className="mt-1 text-sm text-slate-500">{mode === "login" ? "Log in to chat or call an expert." : "Join as a client or as an expert."}</p>
            <div className="mt-5 grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-sm font-semibold" role="tablist">
              {(["login", "signup"] as const).map((m) => (
                <button key={m} role="tab" aria-selected={mode === m} onClick={() => { setMode(m); setErr({}); }} className={`rounded-lg py-2 transition ${mode === m ? "bg-white text-emerald-900 shadow-sm" : "text-slate-500"}`}>{m === "login" ? "Log in" : "Sign up"}</button>
              ))}
            </div>

            <form onSubmit={submit} noValidate className="mt-5 space-y-3.5">
              {mode === "signup" && (
                <fieldset>
                  <legend className="label">I am a</legend>
                  <div className="grid grid-cols-2 gap-2">
                    {(["client", "expert"] as const).map((r) => (
                      <label key={r} className={`cursor-pointer rounded-xl border px-3 py-2.5 text-center text-sm font-semibold transition ${role === r ? "border-emerald-700 bg-emerald-50 text-emerald-900 ring-4 ring-emerald-100" : "border-slate-200 text-slate-600"}`}>
                        <input type="radio" className="sr-only" name="role" checked={role === r} onChange={() => setRole(r)} />{r === "client" ? "Client — need advice" : "Expert — give advice"}
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
              {mode === "signup" && <Field id="name" label="Full name" error={err["name"]}><input id="name" className="input" value={f.name} onChange={set("name")} autoComplete="name" /></Field>}
              {mode === "signup" && role === "client" && (
                <div className="grid grid-cols-2 gap-3">
                  <Field id="city" label="City" error={err["city"]}><input id="city" className="input" value={f.city} onChange={set("city")} placeholder="e.g. Raipur" /></Field>
                  <Field id="lang" label="Language"><select id="lang" className="input" value={f.language} onChange={set("language")}>{LANGUAGES.map((l) => <option key={l}>{l}</option>)}</select></Field>
                </div>
              )}
              {mode === "signup" && role === "expert" && (<>
                <Field id="cat" label="Your field of expertise">
                  <select id="cat" className="input" value={f.category} onChange={set("category")}>{CATEGORIES.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
                </Field>
                <Field id="cred" label={`Credential — ${getCategory(f.category).credentialLabel}`} error={err["credential"]}>
                  <input id="cred" className="input" value={f.credential} onChange={set("credential")} placeholder="Used for (demo) verification" />
                </Field>
              </>)}
              <Field id="ident" label="Email or mobile (10 digits)" error={err["ident"]}>
                <input id="ident" className="input" value={f.ident} onChange={set("ident")} inputMode="email" autoComplete="username" />
              </Field>
              <Field id="pw" label="Password (min 8 characters)" error={err["password"]}
                right={mode === "login" ? <button type="button" onClick={() => { setMode("forgot"); setErr({}); }} className="text-xs font-semibold text-emerald-700 hover:underline">Forgot password?</button> : undefined}>
                <input id="pw" type="password" className="input" value={f.password} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} />
              </Field>
              {mode === "signup" && <p className="flex items-center gap-1.5 text-xs font-medium text-amber-700"><AlertCircle size={14} />Prototype — do not use real passwords.</p>}
              <Button type="submit" variant="accent" size="lg" className="w-full" disabled={busy}>{mode === "login" ? "Log in" : "Create account"}</Button>
            </form>

            <div className="mt-6 rounded-2xl bg-slate-50 p-3 text-center ring-1 ring-slate-200/70">
              <p className="text-xs font-semibold text-slate-500">Quick demo login (no password)</p>
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Button size="sm" variant="outline" onClick={() => quick(DEMO_CLIENT_ID)}><Phone size={13} />Demo Client</Button>
                <Button size="sm" variant="outline" onClick={() => quick(DEMO_CA_ID)}><ShieldCheck size={13} />Demo Expert</Button>
              </div>
            </div>
          </>)}
        </div>
      </section>
    </div>
  );
}

/** Forgot password: identify account → OTP (shown on screen in this prototype) → new password. Works for clients and experts. */
function Forgot({ onBack, onDone }: { onBack: () => void; onDone: (ident: string) => void }) {
  const toast = useToast();
  const [step, setStep] = useState<"ident" | "otp">("ident");
  const [ident, setIdent] = useState("");
  const [userId, setUserId] = useState("");
  const [demoOtp, setDemoOtp] = useState("");
  const [otp, setOtp] = useState("");
  const [pw, setPw] = useState({ next: "", confirm: "" });
  const [err, setErr] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  async function sendOtp(e?: FormEvent) {
    e?.preventDefault();
    const u = findUser(ident);
    if (!ident.trim()) return setErr({ ident: "Enter the email or mobile you signed up with." });
    if (!u) return setErr({ ident: "No account found with these details." });
    if (!u.passwordHash) return setErr({ ident: "Demo accounts have no password — use Quick demo login." });
    setBusy(true);
    const code = await createResetOtp(u.id);
    setBusy(false);
    setUserId(u.id); setDemoOtp(code); setErr({}); setStep("otp"); setOtp("");
  }

  async function reset(e: FormEvent) {
    e.preventDefault();
    const errors: Record<string, string> = {};
    if (!/^\d{6}$/.test(otp.trim())) errors["otp"] = "Enter the 6-digit OTP.";
    if (pw.next.length < 8) errors["next"] = "New password must be at least 8 characters.";
    if (pw.next !== pw.confirm) errors["confirm"] = "Passwords do not match.";
    setErr(errors);
    if (Object.keys(errors).length) return;
    setBusy(true);
    try {
      const res = await checkResetOtp(userId, otp);
      if (res === "wrong") return setErr({ otp: "Incorrect OTP. Please check and try again." });
      if (res === "expired") return setErr({ otp: "OTP expired or too many attempts. Request a new one." });
      const u = getUsers().find((x) => x.id === userId);
      if (!u) return setErr({ otp: "Account not found." });
      const salt = randomSalt();
      saveUser({ ...u, salt, passwordHash: await hashPassword(pw.next, salt) });
      clearResetOtp();
      toast("Password reset. Please log in with your new password.");
      onDone(ident.trim());
    } finally { setBusy(false); }
  }

  return (
    <div>
      <button onClick={onBack} className="flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-emerald-800"><ArrowLeft size={14} />Back to log in</button>
      <span className="mt-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-100 text-amber-700"><KeyRound size={22} /></span>
      <h2 className="mt-3 font-heading text-2xl font-extrabold text-emerald-950">Reset your password</h2>
      {step === "ident" ? (
        <form onSubmit={sendOtp} noValidate className="mt-4 space-y-3.5">
          <p className="text-sm text-slate-500">Enter the email or mobile number of your account (client or expert). We'll send a 6-digit OTP.</p>
          <Field id="fi" label="Email or mobile (10 digits)" error={err["ident"]}><input id="fi" className="input" value={ident} onChange={(e) => setIdent(e.target.value)} autoComplete="username" /></Field>
          <Button type="submit" variant="accent" size="lg" className="w-full" disabled={busy}>Send OTP</Button>
        </form>
      ) : (
        <form onSubmit={reset} noValidate className="mt-4 space-y-3.5">
          <div className="rounded-2xl border border-dashed border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="status">
            <p className="text-xs font-semibold">Prototype — no SMS/email service is connected, so the OTP is shown here:</p>
            <p className="mt-1 font-mono text-2xl font-extrabold tracking-[0.3em]">{demoOtp}</p>
            <p className="text-[11px] text-amber-700">Valid for 10 minutes · max 5 attempts. In the live app it is sent to {ident.trim()}.</p>
          </div>
          <Field id="otp" label="OTP" error={err["otp"]}><input id="otp" className="input font-mono tracking-[0.3em]" inputMode="numeric" maxLength={6} value={otp} onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))} autoComplete="one-time-code" /></Field>
          <Field id="np" label="New password (min 8 characters)" error={err["next"]}><input id="np" type="password" className="input" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} autoComplete="new-password" /></Field>
          <Field id="cp" label="Confirm new password" error={err["confirm"]}><input id="cp" type="password" className="input" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} autoComplete="new-password" /></Field>
          <Button type="submit" variant="accent" size="lg" className="w-full" disabled={busy}>Reset password</Button>
          <button type="button" onClick={() => sendOtp()} className="w-full text-center text-xs font-semibold text-emerald-700 hover:underline">Resend OTP</button>
        </form>
      )}
    </div>
  );
}

function Field({ id, label, error, right, children }: { id: string; label: string; error?: string | undefined; right?: ReactNode; children: ReactNode }) {
  return (
    <div>
      <div className="flex items-center justify-between"><label htmlFor={id} className="label">{label}</label>{right}</div>
      {children}
      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}
