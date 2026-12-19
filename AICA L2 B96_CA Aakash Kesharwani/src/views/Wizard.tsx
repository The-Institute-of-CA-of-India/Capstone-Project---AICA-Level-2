import { useState } from "react";
import { useNavigate } from "@/lib/router-compat";
import { Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { useAuth } from "@/lib/auth";
import { CATEGORIES, LANGUAGES, MIN_RATE, getCategory } from "@/config";
import { getUsers, saveUser } from "@/lib/storage";
import type { ExperienceEntry } from "@/types";

const STEPS = ["Headline", "Bio", "Specializations & languages", "Rate & experience"];

export default function Wizard() {
  const { user } = useAuth();
  const nav = useNavigate();
  const toast = useToast();
  const [step, setStep] = useState(0);
  const [headline, setHeadline] = useState(user?.headline ?? "");
  const [bio, setBio] = useState(user?.bio ?? "");
  const [city, setCity] = useState(user?.city ?? "");
  const [specs, setSpecs] = useState<string[]>(user?.specializations ?? []);
  const [langs, setLangs] = useState<string[]>(user?.languages ?? []);
  const [rate, setRate] = useState(user?.rate ?? 30);
  const [category, setCategory] = useState(user?.category ?? "ca");
  const [yearsExp, setYearsExp] = useState(user?.yearsExp ?? 1);
  const cat = getCategory(category);
  const [exp, setExp] = useState<ExperienceEntry[]>(user?.experience?.length ? user.experience : [{ title: "", org: "", period: "" }]);
  const [err, setErr] = useState("");
  if (!user) return null;

  const toggle = (arr: string[], v: string, setter: (a: string[]) => void) => setter(arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);

  function validate(): string {
    if (step === 0 && headline.trim().length < 10) return "Headline should be at least 10 characters.";
    if (step === 0 && !city.trim()) return "Please enter your city.";
    if (step === 1 && bio.trim().length < 80) return `Bio needs at least 80 characters (${bio.trim().length}/80).`;
    if (step === 2 && (!specs.length || !langs.length)) return "Select at least one specialization and one language.";
    if (step === 3 && (!Number.isFinite(rate) || rate < MIN_RATE)) return `Rate must be at least ₹${MIN_RATE} per minute (no upper limit).`;
    if (step === 3 && (!Number.isFinite(yearsExp) || yearsExp < 0 || yearsExp > 70)) return "Enter years of experience (0–70).";
    return "";
  }

  function next() {
    const e = validate(); setErr(e);
    if (e) return;
    if (step < 3) return setStep(step + 1);
    const nums = getUsers().filter((u) => u.membershipBadge).length + 1;
    saveUser({
      ...user!, headline: headline.trim(), bio: bio.trim(), city: city.trim(), specializations: specs, languages: langs, rate: Math.round(rate),
      category, yearsExp: Math.round(yearsExp), rating: user!.rating ?? 0, reviews: user!.reviews ?? 0, orders: user!.orders ?? 0,
      experience: exp.filter((x) => x.title.trim()), verification: "approved", wizardComplete: true, status: "Online",
      membershipBadge: user!.membershipBadge ?? `DEMO-${cat.badgePrefix}-${String(100 + nums).padStart(4, "0")}`,
    });
    toast("Profile complete. Demo verification approved — you are now listed for chats and calls!");
    nav("/dashboard");
  }

  return (
    <div className="mx-auto max-w-xl">
      <h1 className="font-heading text-2xl font-extrabold text-emerald-950">Set up your expert profile</h1>
      <p className="mt-1 text-sm text-slate-600">Verification pending — demo: auto-approved after this wizard.</p>
      <div className="mt-4" role="progressbar" aria-valuenow={step + 1} aria-valuemin={1} aria-valuemax={4} aria-label="Wizard progress">
        <div className="h-2 overflow-hidden rounded-full bg-emerald-100"><div className="h-full bg-amber-500 transition-all" style={{ width: `${((step + 1) / 4) * 100}%` }} /></div>
        <p className="mt-1 text-xs text-slate-500">Step {step + 1} of 4 — {STEPS[step]}</p>
      </div>

      <div className="card mt-4 space-y-4 p-5">
        {step === 0 && (<>
          <div><label className="label" htmlFor="h">Headline</label><input id="h" className="input" value={headline} onChange={(e) => setHeadline(e.target.value)} placeholder="e.g. House naksha & building permission in Hindi" /></div>
          <div><label className="label" htmlFor="c">City</label><input id="c" className="input" value={city} onChange={(e) => setCity(e.target.value)} /></div>
          <div><label className="label" htmlFor="cat">Field of expertise</label>
            <select id="cat" className="input" value={category} onChange={(e) => { setCategory(e.target.value); setSpecs([]); }}>{CATEGORIES.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
        </>)}
        {step === 1 && (
          <div><label className="label" htmlFor="b">Bio (min 80 characters)</label>
            <textarea id="b" rows={6} className="input" value={bio} onChange={(e) => setBio(e.target.value)} />
            <p className="mt-1 text-xs text-slate-500">{bio.trim().length}/80 minimum. Keep it educational — no advertising or claims of being “best”.</p></div>
        )}
        {step === 2 && (<>
          <fieldset><legend className="label">Specializations</legend>
            <div className="flex flex-wrap gap-2">{cat.specializations.map((s) => <Chip key={s} on={specs.includes(s)} onClick={() => toggle(specs, s, setSpecs)}>{s}</Chip>)}</div></fieldset>
          <fieldset><legend className="label">Languages spoken</legend>
            <div className="flex flex-wrap gap-2">{LANGUAGES.map((s) => <Chip key={s} on={langs.includes(s)} onClick={() => toggle(langs, s, setLangs)}>{s}</Chip>)}</div></fieldset>
        </>)}
        {step === 3 && (<>
          <div className="grid gap-3 sm:grid-cols-2">
            <div><label className="label" htmlFor="r">Per-minute rate (₹, no upper limit)</label>
              <input id="r" type="number" min={MIN_RATE} step={1} inputMode="numeric" className="input" value={Number.isFinite(rate) ? rate : ""} onChange={(e) => setRate(e.target.value === "" ? NaN : +e.target.value)} />
              <p className="mt-1 text-xs text-slate-500">Clients are charged per started minute.</p></div>
            <div><label className="label" htmlFor="y">Years of experience</label>
              <input id="y" type="number" min={0} max={70} className="input" value={Number.isFinite(yearsExp) ? yearsExp : ""} onChange={(e) => setYearsExp(e.target.value === "" ? NaN : +e.target.value)} /></div>
          </div>
          <fieldset><legend className="label">Experience timeline</legend>
            {exp.map((x, i) => (
              <div key={i} className="mb-2 grid grid-cols-[1fr_1fr_auto] gap-2 sm:grid-cols-[1fr_1fr_8rem_auto]">
                <input aria-label="Role" className="input" placeholder="Role" value={x.title} onChange={(e) => setExp(exp.map((y, j) => j === i ? { ...y, title: e.target.value } : y))} />
                <input aria-label="Organisation" className="input" placeholder="Organisation" value={x.org} onChange={(e) => setExp(exp.map((y, j) => j === i ? { ...y, org: e.target.value } : y))} />
                <input aria-label="Period" className="input col-span-2 sm:col-span-1" placeholder="2019 – Present" value={x.period} onChange={(e) => setExp(exp.map((y, j) => j === i ? { ...y, period: e.target.value } : y))} />
                <Button variant="ghost" size="icon" aria-label="Remove entry" onClick={() => setExp(exp.filter((_, j) => j !== i))}><Trash2 size={16} /></Button>
              </div>))}
            <Button variant="outline" size="sm" onClick={() => setExp([...exp, { title: "", org: "", period: "" }])}><Plus size={14} />Add entry</Button>
          </fieldset>
        </>)}
        {err && <p className="field-error" role="alert">{err}</p>}
        <div className="flex justify-between pt-2">
          <Button variant="ghost" disabled={step === 0} onClick={() => { setErr(""); setStep(step - 1); }}>Back</Button>
          <Button variant="accent" onClick={next}>{step === 3 ? "Finish" : "Next"}</Button>
        </div>
      </div>
    </div>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return <button type="button" aria-pressed={on} onClick={onClick} className={`rounded-full border px-3 py-1.5 text-sm font-medium transition ${on ? "border-emerald-800 bg-emerald-800 text-white" : "border-slate-200 bg-white text-slate-700 hover:border-emerald-300"}`}>{children}</button>;
}
