import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "@/lib/router-compat";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { Avatar, DemoNote } from "@/components/ct/misc";
import { LANGUAGES } from "@/config";
import { useAuth } from "@/lib/auth";
import { hashPassword, randomSalt } from "@/lib/crypto";
import { getUsers, saveUser } from "@/lib/storage";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ClientProfile() {
  const { user } = useAuth();
  const toast = useToast();
  const [f, setF] = useState(() => ({
    name: user?.name ?? "", city: user?.city ?? "", language: user?.language ?? "Hindi",
    email: user?.email ?? "", mobile: user?.mobile ?? "",
  }));
  const [pw, setPw] = useState({ current: "", next: "", confirm: "" });
  type DetailErr = Partial<Record<"name" | "city" | "email" | "mobile", string>>;
  type PwErr = Partial<Record<"current" | "next" | "confirm", string>>;
  const [err, setErr] = useState<DetailErr>({});
  const [pwErr, setPwErr] = useState<PwErr>({});
  if (!user) return null;
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }));

  function save(e: FormEvent) {
    e.preventDefault();
    const errors: DetailErr = {};
    const email = f.email.trim().toLowerCase();
    const mobile = f.mobile.trim();
    if (!f.name.trim()) errors.name = "Please enter your name.";
    if (!f.city.trim()) errors.city = "Please enter your city.";
    if (!email && !mobile) errors.email = "Keep at least one: email or 10-digit mobile.";
    if (email && !EMAIL_RE.test(email)) errors.email = "Enter a valid email address.";
    if (mobile && !/^\d{10}$/.test(mobile)) errors.mobile = "Mobile number must be exactly 10 digits.";
    const others = getUsers().filter((u) => u.id !== user!.id);
    if (!errors.email && email && others.some((u) => u.email?.toLowerCase() === email)) errors.email = "This email is already registered to another account.";
    if (!errors.mobile && mobile && others.some((u) => u.mobile === mobile)) errors.mobile = "This mobile number is already registered to another account.";
    setErr(errors);
    if (Object.keys(errors).length) return;
    const { email: _e, mobile: _m, ...rest } = user!;
    saveUser({ ...rest, name: f.name.trim(), city: f.city.trim(), language: f.language, ...(email ? { email } : {}), ...(mobile ? { mobile } : {}) });
    toast("Profile updated.");
  }

  async function changePassword(e: FormEvent) {
    e.preventDefault();
    const errors: PwErr = {};
    if (user!.isSeed || !user!.passwordHash) {
      return setPwErr({ current: "Demo accounts use Quick Demo Login and have no password." });
    }
    if (await hashPassword(pw.current, user!.salt) !== user!.passwordHash) errors.current = "Current password is incorrect.";
    if (pw.next.length < 8) errors.next = "New password must be at least 8 characters.";
    if (pw.next !== pw.confirm) errors.confirm = "Passwords do not match.";
    setPwErr(errors);
    if (Object.keys(errors).length) return;
    const salt = randomSalt();
    saveUser({ ...user!, salt, passwordHash: await hashPassword(pw.next, salt) });
    setPw({ current: "", next: "", confirm: "" });
    toast("Password changed.");
  }

  return (
    <div className="mx-auto max-w-xl space-y-4">
      <div className="flex items-center gap-3">
        <Avatar name={user.name} size={52} />
        <div><h1 className="font-heading text-2xl font-extrabold text-emerald-950">My profile</h1><p className="text-xs text-slate-500">Client account · {user.city}</p></div>
      </div>

      <form onSubmit={save} noValidate className="card space-y-3 p-5">
        <h2 className="font-heading text-lg font-extrabold text-emerald-950">Edit details</h2>
        <Field id="pn" label="Full name" error={err.name}><input id="pn" className="input" value={f.name} onChange={set("name")} autoComplete="name" /></Field>
        <Field id="pc" label="City" error={err.city}><input id="pc" className="input" value={f.city} onChange={set("city")} /></Field>
        <Field id="pl" label="Preferred language">
          <select id="pl" className="input" value={f.language} onChange={set("language")}>{LANGUAGES.map((l) => <option key={l}>{l}</option>)}</select>
        </Field>
        <Field id="pe" label="Email" error={err.email}><input id="pe" className="input" value={f.email} onChange={set("email")} inputMode="email" autoComplete="email" /></Field>
        <Field id="pm" label="Mobile (10 digits)" error={err.mobile}><input id="pm" className="input" value={f.mobile} onChange={set("mobile")} inputMode="numeric" maxLength={10} autoComplete="tel" /></Field>
        <div className="flex gap-2"><Button type="submit" variant="accent">Save changes</Button><Button variant="outline" asChild><Link to="/experts">Back</Link></Button></div>
      </form>

      <form onSubmit={changePassword} noValidate className="card space-y-3 p-5">
        <h2 className="font-heading text-lg font-extrabold text-emerald-950">Change password</h2>
        <DemoNote>Prototype — do not use real passwords.</DemoNote>
        <Field id="cp" label="Current password" error={pwErr.current}><input id="cp" type="password" className="input" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} autoComplete="current-password" /></Field>
        <Field id="np" label="New password (min 8 characters)" error={pwErr.next}><input id="np" type="password" className="input" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} autoComplete="new-password" /></Field>
        <Field id="cf" label="Confirm new password" error={pwErr.confirm}><input id="cf" type="password" className="input" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} autoComplete="new-password" /></Field>
        <Button type="submit" variant="outline">Update password</Button>
      </form>
    </div>
  );
}

function Field({ id, label, error, children }: { id: string; label: string; error?: string | undefined; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="label">{label}</label>
      {children}
      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}
