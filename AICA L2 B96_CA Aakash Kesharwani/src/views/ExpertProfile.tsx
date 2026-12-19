import { Link, useParams } from "@/lib/router-compat";
import { BellRing, Briefcase, Languages, MapPin, MessageCircle, Phone, Star } from "lucide-react";
import { Avatar, DemoNote, EmptyState, Stars, StatusPill, VerifiedBadge } from "@/components/ct/misc";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { getCategory } from "@/config";
import { useAuth } from "@/lib/auth";
import { getExpert, getExpertReviews, getPosts } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";
import { formatINRShort, timeAgo } from "@/lib/utils";

export default function ExpertProfile() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  useStoreVersion();
  const e = id ? getExpert(id) : undefined;
  if (!e) return <EmptyState title="Expert not found" hint="This profile does not exist or is not yet published." action={<Button asChild><Link to="/experts">Browse experts</Link></Button>} />;
  const posts = getPosts().filter((p) => p.authorId === e.id);
  const reviews = getExpertReviews(e.id).filter((r) => r.review);
  const isClient = user?.role === "client";
  const busy = e.status === "Busy";
  const cat = getCategory(e.category);
  const name = e.name.replace(/\s*\(Demo\)/, "");

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <section className="card overflow-hidden">
        <div className="hero-bg h-24 md:h-28" />
        <div className="-mt-12 px-5 pb-5 md:px-7">
          <div className="flex flex-wrap items-end gap-4">
            <div className="rounded-full bg-white p-1"><Avatar name={e.name} size={96} online={!busy} /></div>
            <div className="min-w-0 flex-1 pb-1">
              <div className="flex flex-wrap items-center gap-2"><h1 className="font-heading text-2xl font-extrabold text-emerald-950">{name}</h1><VerifiedBadge size={18} /><StatusPill status={e.status} /></div>
              <p className="text-sm font-semibold text-emerald-600">{cat.name}</p>
            </div>
          </div>
          <p className="mt-3 text-sm font-medium text-slate-700">{e.headline}</p>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat k="Rating" v={<span className="flex items-center gap-1">{e.rating.toFixed(1)}<Star size={14} className="fill-amber-400 text-amber-400" /></span>} sub={`${e.reviews.toLocaleString("en-IN")} reviews`} />
            <Stat k="Sessions" v={e.orders.toLocaleString("en-IN")} sub="chats + calls" />
            <Stat k="Experience" v={`${e.yearsExp} yrs`} sub={e.city} />
            <Stat k="Price" v={`${formatINRShort(e.rate)}/min`} sub="per started minute" />
          </div>
          <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            <span className="flex items-center gap-1"><MapPin size={12} />{e.city}</span>
            <span className="flex items-center gap-1"><Languages size={12} />{e.languages.join(", ")}</span>
            <span className="font-mono">{e.badge}</span>
          </p>
          {isClient && (
            <div className="mt-5 flex gap-3">
              {busy ? (
                <Button size="lg" variant="outline" className="flex-1" onClick={() => toast(`We'll let you know when ${name} is online (demo).`, "info")}><BellRing size={18} />Notify me when online</Button>
              ) : (<>
                <Button size="lg" variant="chat" className="flex-1" asChild><Link to={`/chat/${e.id}`}><MessageCircle size={18} />Chat · {formatINRShort(e.rate)}/min</Link></Button>
                <Button size="lg" variant="call" className="flex-1" asChild><Link to={`/call/${e.id}`}><Phone size={18} />Call · {formatINRShort(e.rate)}/min</Link></Button>
              </>)}
            </div>
          )}
          {cat.note && <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800">{cat.note}</p>}
        </div>
      </section>

      <DemoNote>Demo data: this profile is fictional. “Verified” shows demo verification only.</DemoNote>

      <div className="grid gap-4 md:grid-cols-[1.4fr_1fr]">
        <section className="card p-5">
          <h2 className="font-heading text-lg font-extrabold text-emerald-950">About</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-700">{e.bio}</p>
          <div className="mt-3 flex flex-wrap gap-1.5">{e.specializations.map((s) => <span key={s} className="chip">{s}</span>)}</div>
        </section>
        <section className="card p-5">
          <h2 className="mb-3 flex items-center gap-2 font-heading text-lg font-extrabold text-emerald-950"><Briefcase size={16} />Experience</h2>
          <ol className="space-y-3 border-l-2 border-emerald-100 pl-4">
            {e.experience.map((x, i) => (
              <li key={i} className="relative"><span className="absolute -left-[22px] top-1.5 h-2.5 w-2.5 rounded-full bg-amber-400 ring-4 ring-amber-100" />
                <p className="text-sm font-semibold">{x.title}</p><p className="text-xs text-slate-500">{x.org} · {x.period}</p></li>
            ))}
          </ol>
        </section>
      </div>

      {reviews.length > 0 && (
        <section className="card p-5">
          <h2 className="mb-3 font-heading text-lg font-extrabold text-emerald-950">Client reviews</h2>
          <ul className="space-y-3">{reviews.slice(0, 6).map((r) => (
            <li key={r.receiptNo} className="rounded-2xl bg-slate-50 p-3"><Stars value={r.stars ?? 0} size={12} /><p className="mt-1 text-sm">{r.review}</p><p className="mt-1 text-[11px] text-slate-400">{r.callType} · {timeAgo(r.startedAt)}</p></li>
          ))}</ul>
        </section>
      )}

      <section>
        <h2 className="mb-2 font-heading text-lg font-extrabold text-emerald-950">Knowledge posts</h2>
        {posts.length === 0 ? <EmptyState title="No posts yet" /> : (
          <div className="grid gap-3 md:grid-cols-2">{posts.map((p) => (
            <article key={p.id} className="card p-4"><span className="chip-amber">{p.tag}</span>
              <h3 className="mt-2 font-heading font-bold text-emerald-950">{p.title}</h3>
              <p className="mt-1 line-clamp-3 whitespace-pre-line text-sm text-slate-600">{p.body}</p>
              <p className="mt-2 text-xs text-slate-500">{timeAgo(p.createdAt)} · {p.helpful.length} found helpful</p></article>))}</div>
        )}
      </section>
    </div>
  );
}

function Stat({ k, v, sub }: { k: string; v: React.ReactNode; sub: string }) {
  return <div className="rounded-2xl bg-slate-50 p-3 ring-1 ring-slate-200/70"><p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">{k}</p><p className="font-heading text-lg font-extrabold text-emerald-950">{v}</p><p className="truncate text-[11px] text-slate-500">{sub}</p></div>;
}
