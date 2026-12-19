import { useState } from "react";
import { Link } from "@/lib/router-compat";
import { PenSquare } from "lucide-react";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { Avatar, StatusPill, VerifiedBadge } from "@/components/ct/misc";
import { CATEGORIES, LANGUAGES, MIN_RATE, getCategory } from "@/config";
import { useAuth } from "@/lib/auth";
import { getPosts, saveUser } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";

export default function ExpertDashboard() {
  const { user } = useAuth();
  const toast = useToast();
  useStoreVersion();
  const [d, setD] = useState(() => ({
    headline: user?.headline ?? "", bio: user?.bio ?? "", city: user?.city ?? "", rate: user?.rate ?? 30,
    category: user?.category ?? "ca", yearsExp: user?.yearsExp ?? 0,
    specs: user?.specializations ?? [], langs: user?.languages ?? [],
  }));
  if (!user) return null;
  const posts = getPosts().filter((p) => p.authorId === user.id);
  const tog = (a: string[], v: string) => (a.includes(v) ? a.filter((x) => x !== v) : [...a, v]);

  function save() {
    if (d.bio.trim().length < 80) return toast("Bio needs at least 80 characters.", "error");
    if (!Number.isFinite(d.rate) || d.rate < MIN_RATE) return toast(`Rate must be at least ₹${MIN_RATE} per minute (no upper limit).`, "error");
    if (!d.specs.length || !d.langs.length) return toast("Select at least one specialization and language.", "error");
    saveUser({ ...user!, headline: d.headline.trim(), bio: d.bio.trim(), city: d.city.trim(), rate: Math.round(d.rate), category: d.category, yearsExp: Math.max(0, Math.round(d.yearsExp || 0)), specializations: d.specs, languages: d.langs });
    toast("Profile updated.");
  }
  const setStatus = (s: "Online" | "Busy") => { saveUser({ ...user, status: s }); toast(`You are now ${s}.`, "info"); };

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <section className="hero-bg relative overflow-hidden rounded-3xl p-5 text-white shadow-xl shadow-emerald-950/20">
        <div className="flex flex-wrap items-center gap-4">
          <Avatar name={user.name} size={60} online={user.status !== "Busy"} ring />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2"><h1 className="font-heading text-2xl font-extrabold">{user.name}</h1><VerifiedBadge /></div>
            <p className="text-sm text-white/70">{getCategory(user.category).name} · {user.membershipBadge} · demo verification approved</p>
          </div>
          <div className="flex items-center gap-2" role="group" aria-label="Availability">
            <StatusPill status={user.status ?? "Online"} />
            <Button size="sm" variant="accent" onClick={() => setStatus(user.status === "Busy" ? "Online" : "Busy")}>Go {user.status === "Busy" ? "Online" : "Busy"}</Button>
          </div>
        </div>
        <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {[["Rate", `₹${user.rate ?? 0}/min`], ["Rating", `${(user.rating ?? 0).toFixed(1)} ★ (${user.reviews ?? 0})`], ["Sessions", (user.orders ?? 0).toLocaleString("en-IN")], ["Posts", String(posts.length)]].map(([k, v]) => (
            <div key={k} className="rounded-2xl bg-white/10 p-3 ring-1 ring-white/10"><p className="text-[11px] font-semibold uppercase tracking-wide text-white/60">{k}</p><p className="font-heading text-lg font-extrabold">{v}</p></div>
          ))}
        </div>
      </section>

      <section className="card space-y-3 p-5">
        <h2 className="font-heading text-lg font-extrabold text-emerald-950">Edit profile</h2>
        <div><label className="label" htmlFor="h">Headline</label><input id="h" className="input" value={d.headline} onChange={(e) => setD({ ...d, headline: e.target.value })} /></div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div><label className="label" htmlFor="c">City</label><input id="c" className="input" value={d.city} onChange={(e) => setD({ ...d, city: e.target.value })} /></div>
          <div><label className="label" htmlFor="r">Rate (₹/min, no upper limit)</label><input id="r" type="number" min={MIN_RATE} step={1} inputMode="numeric" className="input" value={Number.isFinite(d.rate) ? d.rate : ""} onChange={(e) => setD({ ...d, rate: e.target.value === "" ? NaN : +e.target.value })} /></div>
          <div><label className="label" htmlFor="fc">Field of expertise</label><select id="fc" className="input" value={d.category} onChange={(e) => setD({ ...d, category: e.target.value, specs: [] })}>{CATEGORIES.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
          <div><label className="label" htmlFor="ye">Years of experience</label><input id="ye" type="number" min={0} max={70} className="input" value={d.yearsExp} onChange={(e) => setD({ ...d, yearsExp: +e.target.value })} /></div>
        </div>
        <div><label className="label" htmlFor="b">Bio</label><textarea id="b" rows={5} className="input" value={d.bio} onChange={(e) => setD({ ...d, bio: e.target.value })} /></div>
        <fieldset><legend className="label">Specializations</legend><div className="flex flex-wrap gap-2">{getCategory(d.category).specializations.map((s) => <Pill key={s} on={d.specs.includes(s)} onClick={() => setD({ ...d, specs: tog(d.specs, s) })}>{s}</Pill>)}</div></fieldset>
        <fieldset><legend className="label">Languages</legend><div className="flex flex-wrap gap-2">{LANGUAGES.map((s) => <Pill key={s} on={d.langs.includes(s)} onClick={() => setD({ ...d, langs: tog(d.langs, s) })}>{s}</Pill>)}</div></fieldset>
        <div className="flex gap-2"><Button variant="accent" onClick={save}>Save changes</Button><Button variant="outline" asChild><Link to={`/expert/${user.id}`}>View public profile</Link></Button></div>
      </section>

      <section className="card flex items-center justify-between p-4">
        <div><h2 className="font-bold text-emerald-800">Share knowledge</h2><p className="text-sm text-slate-600">Write an educational post in Post Studio.</p></div>
        <Button asChild><Link to="/studio"><PenSquare size={16} />Open Studio</Link></Button>
      </section>
    </div>
  );
}
function Pill({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return <button type="button" aria-pressed={on} onClick={onClick} className={`rounded-full border px-3 py-1.5 text-sm font-medium transition ${on ? "border-emerald-800 bg-emerald-800 text-white" : "border-slate-200 bg-white text-slate-700 hover:border-emerald-300"}`}>{children}</button>;
}
