import { useMemo, useState } from "react";
import { Link } from "@/lib/router-compat";
import { ArrowRight, MessageCircle, Phone, Search, ShieldCheck, Sparkles, Timer, Wallet } from "lucide-react";
import ExpertCard, { type CardMode } from "@/components/ExpertCard";
import CategoryIcon from "@/components/CategoryIcon";
import { EmptyState } from "@/components/ct/misc";
import { Button } from "@/components/ct/button";
import { CATEGORIES, getCategory } from "@/config";
import { useAuth } from "@/lib/auth";
import { getExperts } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";
import { cn, formatINRShort } from "@/lib/utils";

type Sort = "popular" | "rating" | "price-low" | "price-high" | "experience";

export default function ExpertsPage({ mode = "both" }: { mode?: CardMode }) {
  const { user, balance } = useAuth();
  useStoreVersion();
  const [cat, setCat] = useState<string>("all");
  const [q, setQ] = useState("");
  const [onlineOnly, setOnlineOnly] = useState(false);
  const [sort, setSort] = useState<Sort>("popular");
  const experts = getExperts();
  const isClient = user?.role === "client";

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const list = experts.filter((e) =>
      (cat === "all" || e.category === cat) &&
      (!onlineOnly || e.status === "Online") &&
      (!needle || [e.name, e.city, e.headline, getCategory(e.category).name, ...e.specializations, ...e.languages].join(" ").toLowerCase().includes(needle)));
    const by: Record<Sort, (a: typeof list[number], b: typeof list[number]) => number> = {
      popular: (a, b) => b.orders - a.orders,
      rating: (a, b) => b.rating - a.rating || b.reviews - a.reviews,
      "price-low": (a, b) => a.rate - b.rate,
      "price-high": (a, b) => b.rate - a.rate,
      experience: (a, b) => b.yearsExp - a.yearsExp,
    };
    return [...list].sort((a, b) => (a.status === b.status ? 0 : a.status === "Online" ? -1 : 1) || by[sort](a, b));
  }, [experts, cat, q, onlineOnly, sort]);

  const counts = useMemo(() => Object.fromEntries(CATEGORIES.map((c) => [c.id, experts.filter((e) => e.category === c.id).length])), [experts]);
  const online = experts.filter((e) => e.status === "Online").length;
  const title = mode === "chat" ? "Chat with an Expert" : mode === "call" ? "Talk to an Expert" : "Find your Expert";

  return (
    <div className="space-y-6">
      {/* Hero */}
      <section className="hero-bg relative overflow-hidden rounded-3xl px-5 py-7 text-white md:px-10 md:py-10">
        <div className="pointer-events-none absolute -right-16 -top-16 h-64 w-64 rounded-full bg-amber-400/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-1/3 h-64 w-64 rounded-full bg-emerald-400/30 blur-3xl" />
        <div className="relative grid gap-6 md:grid-cols-[1.4fr_1fr] md:items-center">
          <div>
            <p className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-amber-200 ring-1 ring-white/15">
              <span className="h-1.5 w-1.5 animate-pulseSoft rounded-full bg-green-400" />{online} experts online now
            </p>
            <h1 className="mt-3 font-heading text-3xl font-extrabold leading-tight md:text-4xl">
              {mode === "both" ? <>India's experts, <span className="gold-text">one tap away.</span></> : title}
            </h1>
            <p className="mt-2 max-w-lg text-sm text-white/75 md:text-base">
              {mode === "chat" ? "Type your question in any Indian language. You pay only for the minutes you use." :
                mode === "call" ? "Speak directly in your language — billed per minute from your wallet." :
                "CA, lawyer, architect, engineer, SEBI adviser, doctor and more — chat or call in your language, pay per minute."}
            </p>
            <div className="relative mt-5 max-w-xl">
              <Search size={18} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
              <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search experts"
                className="w-full rounded-2xl border-0 bg-white py-3.5 pl-11 pr-4 text-sm text-slate-ink shadow-xl shadow-black/20 outline-none ring-4 ring-white/10 placeholder:text-slate-400 focus:ring-amber-300/60"
                placeholder="Search: GST notice, naksha, divorce, solar, mutual funds, Raipur…" />
            </div>
          </div>
          <div className="hidden gap-3 md:grid">
            {[[ShieldCheck, "Verified profiles", "Credentials checked (demo verification)"], [Timer, "Pay per minute", "Every started minute billed — never per second"], [Sparkles, "AI intake brief", "Expert knows your issue before you pay"]].map(([I, t, d]) => {
              const Icon = I as typeof ShieldCheck;
              return (
                <div key={t as string} className="flex items-center gap-3 rounded-2xl bg-white/10 p-3 ring-1 ring-white/10 backdrop-blur">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-300 text-emerald-950"><Icon size={18} /></span>
                  <div><p className="text-sm font-bold">{t as string}</p><p className="text-xs text-white/65">{d as string}</p></div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Quick actions (client) */}
      {isClient && mode === "both" && (
        <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <QuickTile to="/chat" icon={<MessageCircle size={20} />} title="Chat with Expert" tone="green" />
          <QuickTile to="/call" icon={<Phone size={20} />} title="Talk to Expert" tone="indigo" />
          <QuickTile to="/dashboard" icon={<Sparkles size={20} />} title="AI Expert Match" tone="gold" />
          <QuickTile to="/wallet" icon={<Wallet size={20} />} title={`Wallet ${formatINRShort(balance)}`} tone="slate" />
        </section>
      )}

      {/* Categories */}
      <section>
        <div className="mb-3 flex items-end justify-between">
          <h2 className="font-heading text-lg font-extrabold text-emerald-950">Browse by expertise</h2>
          <span className="text-xs text-slate-500">{CATEGORIES.length} fields</span>
        </div>
        <div className="scrollbar-none -mx-4 flex gap-2.5 overflow-x-auto px-4 pb-1" role="toolbar" aria-label="Categories">
          <CatChip active={cat === "all"} onClick={() => setCat("all")} icon="LayoutGrid" label="All" count={experts.length} />
          {CATEGORIES.filter((c) => counts[c.id]).map((c) => (
            <CatChip key={c.id} active={cat === c.id} onClick={() => setCat(c.id)} icon={c.icon} label={c.short} count={counts[c.id] ?? 0} />
          ))}
        </div>
      </section>

      {/* Filters */}
      <section className="flex flex-wrap items-center gap-2">
        <button onClick={() => setOnlineOnly(!onlineOnly)} aria-pressed={onlineOnly}
          className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition", onlineOnly ? "border-green-600 bg-green-600 text-white" : "border-slate-200 bg-white text-slate-600 hover:border-green-400")}>
          <span className={cn("h-1.5 w-1.5 rounded-full", onlineOnly ? "bg-white" : "bg-green-500")} />Online now
        </button>
        <label className="ml-auto flex items-center gap-2 text-xs font-semibold text-slate-500">Sort
          <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700">
            <option value="popular">Popularity</option><option value="rating">Rating</option><option value="experience">Experience</option>
            <option value="price-low">Price: low to high</option><option value="price-high">Price: high to low</option>
          </select>
        </label>
      </section>

      {cat !== "all" && getCategory(cat).note && <p className="rounded-xl bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800">{getCategory(cat).note}</p>}

      {shown.length === 0
        ? <EmptyState title="No experts match" hint="Try another category, clear the search, or let AI match you." action={<Button variant="accent" asChild><Link to="/dashboard"><Sparkles size={16} />AI Expert Match</Link></Button>} />
        : <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{shown.map((e) => <ExpertCard key={e.id} expert={e} mode={mode} canConsult={isClient} />)}</div>}

      {isClient && (
        <Link to="/dashboard" className="card card-hover flex items-center gap-4 p-5">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-amber-300 to-amber-500 text-emerald-950"><Sparkles size={22} /></span>
          <div className="min-w-0 flex-1"><p className="font-heading font-bold text-emerald-950">Not sure whom to ask?</p><p className="text-sm text-slate-500">Describe your problem by voice or text in any language — AI picks the right expert.</p></div>
          <ArrowRight className="text-emerald-700" />
        </Link>
      )}
    </div>
  );
}

function CatChip({ active, onClick, icon, label, count }: { active: boolean; onClick: () => void; icon: string; label: string; count: number }) {
  return (
    <button onClick={onClick} aria-pressed={active}
      className={cn("flex shrink-0 flex-col items-center gap-1.5 rounded-2xl border px-3.5 py-3 text-xs font-semibold transition min-w-[84px]",
        active ? "border-emerald-800 bg-emerald-800 text-white shadow-md shadow-emerald-900/20" : "border-slate-200 bg-white text-slate-700 hover:border-emerald-300")}>
      <span className={cn("flex h-9 w-9 items-center justify-center rounded-xl", active ? "bg-amber-300 text-emerald-950" : "bg-emerald-50 text-emerald-700")}><CategoryIcon name={icon} size={18} /></span>
      <span className="whitespace-nowrap">{label}</span>
      <span className={cn("text-[10px]", active ? "text-white/70" : "text-slate-400")}>{count}</span>
    </button>
  );
}

function QuickTile({ to, icon, title, tone }: { to: string; icon: React.ReactNode; title: string; tone: "green" | "indigo" | "gold" | "slate" }) {
  const tones = { green: "bg-green-50 text-green-700", indigo: "bg-emerald-50 text-emerald-700", gold: "bg-amber-50 text-amber-700", slate: "bg-slate-100 text-slate-700" };
  return (
    <Link to={to} className="card card-hover flex items-center gap-3 p-3.5">
      <span className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-xl", tones[tone])}>{icon}</span>
      <span className="text-sm font-bold leading-tight text-emerald-950">{title}</span>
    </Link>
  );
}
