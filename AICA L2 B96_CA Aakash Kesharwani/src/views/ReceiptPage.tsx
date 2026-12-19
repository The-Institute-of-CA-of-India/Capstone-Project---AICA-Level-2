import { useState } from "react";
import { Link, useParams } from "@/lib/router-compat";
import { CheckCircle2, Copy, MessageCircle, Phone, Printer, Star } from "lucide-react";
import { Button } from "@/components/ct/button";
import { AiDisclaimer, Avatar, DemoAiChip, EmptyState } from "@/components/ct/misc";
import { useToast } from "@/components/ct/toast";
import { AttachmentBubble } from "@/components/AttachmentView";
import { GST_RATE } from "@/config";
import { getReceipt, rateSession, saveReceipt } from "@/lib/storage";
import { cn, formatINR, formatMMSS } from "@/lib/utils";

export default function ReceiptPage() {
  const { no } = useParams();
  const toast = useToast();
  const [r, setR] = useState(() => (no ? getReceipt(no) : undefined));
  const [stars, setStars] = useState(r?.stars ?? 0);
  const [review, setReview] = useState(r?.review ?? "");
  if (!r) return <EmptyState title="Receipt not found" action={<Button asChild><Link to="/history">Back to history</Link></Button>} />;
  const s = r.summary;
  const kind = r.callType === "Chat" ? "chat" : r.callType === "Video" ? "video call" : "call";

  const toggle = (i: number) => {
    const done = (r.actionDone ?? []).map((d, j) => (j === i ? !d : d));
    const next = { ...r, actionDone: done }; saveReceipt(next); setR(next);
  };
  const copy = () => {
    if (!s) return;
    const txt = `${s.summary}\n\nKey points:\n${s.key_points.map((k) => `- ${k}`).join("\n")}\n\nAction plan:\n${s.action_plan.map((a) => `- [${a.owner}] ${a.task} (${a.due_hint})`).join("\n")}\n\nDocuments to arrange:\n${s.documents_to_arrange.map((d) => `- ${d}`).join("\n")}\n\n${s.disclaimer}`;
    navigator.clipboard?.writeText(txt).then(() => toast("Summary copied."));
  };
  const submitRating = () => {
    if (!stars) return toast("Please choose 1–5 stars.", "error");
    rateSession(r.receiptNo, stars, review);
    setR(getReceipt(r.receiptNo));
    toast("Thanks for rating!");
  };

  return (
    <div className="print-area mx-auto max-w-3xl space-y-4">
      <section className="hero-bg no-print flex flex-wrap items-center gap-4 rounded-3xl p-5 text-white">
        <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-green-500/90"><CheckCircle2 size={26} /></span>
        <div className="flex-1"><p className="text-xs font-semibold uppercase tracking-[0.18em] text-amber-200">Consultation complete</p>
          <p className="font-heading text-xl font-extrabold">{r.billedMinutes} min {kind} · {formatINR(r.total)}</p></div>
        <div className="flex gap-2"><Button variant="outline" size="sm" className="border-white/20 bg-white/10 text-white hover:bg-white/20" onClick={copy}><Copy size={14} />Copy</Button>
          <Button variant="outline" size="sm" className="border-white/20 bg-white/10 text-white hover:bg-white/20" onClick={() => window.print()}><Printer size={14} />PDF</Button></div>
      </section>

      {/* rating */}
      <section className="card no-print p-5">
        <div className="flex items-center gap-3"><Avatar name={r.expertName} size={44} /><div><p className="font-heading font-bold text-emerald-950">How was your {kind} with {r.expertName.replace(/\s*\(Demo\)/, "")}?</p><p className="text-xs text-slate-500">Your rating updates the expert's public rating.</p></div></div>
        <div className="mt-3 flex items-center gap-1" role="radiogroup" aria-label="Star rating">
          {[1, 2, 3, 4, 5].map((i) => (
            <button key={i} role="radio" aria-checked={stars === i} aria-label={`${i} star${i > 1 ? "s" : ""}`} onClick={() => setStars(i)} className="p-0.5 transition hover:scale-110">
              <Star size={30} className={i <= stars ? "fill-amber-400 text-amber-400" : "fill-slate-100 text-slate-300"} />
            </button>
          ))}
          {r.stars ? <span className="ml-2 text-xs font-semibold text-green-700">Rated {r.stars}★</span> : null}
        </div>
        <div className="mt-3 flex gap-2">
          <input className="input" value={review} onChange={(e) => setReview(e.target.value.slice(0, 200))} placeholder="Write a short review (optional)" aria-label="Review" />
          <Button variant="accent" onClick={submitRating}>{r.stars ? "Update" : "Submit"}</Button>
        </div>
        <div className="mt-3 flex gap-2">
          <Button size="sm" variant="chat" asChild><Link to={`/chat/${r.expertId}`}><MessageCircle size={13} />Chat again</Link></Button>
          <Button size="sm" variant="call" asChild><Link to={`/call/${r.expertId}`}><Phone size={13} />Call again</Link></Button>
        </div>
      </section>

      <section className="card space-y-2 p-5">
        <div className="flex flex-wrap items-center gap-2"><h2 className="font-heading text-lg font-extrabold text-emerald-950">AI Summary &amp; Action Plan</h2><DemoAiChip source={r.summarySource} /></div>
        {!s ? <p className="text-sm text-slate-500">Summary is still being prepared…</p> : (<>
          <p className="text-sm">{s.summary}</p>
          <H>Key points</H><ul className="list-disc space-y-0.5 pl-5 text-sm">{s.key_points.map((k, i) => <li key={i}>{k}</li>)}</ul>
          <H>Action plan</H>
          <ul className="space-y-1.5">{s.action_plan.map((a, i) => (
            <li key={i}><label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-emerald-700" checked={r.actionDone?.[i] ?? false} onChange={() => toggle(i)} />
              <span className={r.actionDone?.[i] ? "text-slate-400 line-through" : ""}><span className="chip mr-1">{a.owner}</span>{a.task} <span className="text-xs text-slate-500">({a.due_hint})</span></span></label></li>))}</ul>
          <H>Documents to arrange</H><ul className="list-disc pl-5 text-sm">{s.documents_to_arrange.map((d, i) => <li key={i}>{d}</li>)}</ul>
          <H>Follow-up questions</H><ul className="list-disc pl-5 text-sm">{s.follow_up_questions.map((d, i) => <li key={i}>{d}</li>)}</ul>
          <AiDisclaimer text={s.disclaimer} />
        </>)}
      </section>

      {r.chat && r.chat.length > 0 && (
        <section className="card p-5">
          <h2 className="mb-3 font-heading text-lg font-extrabold text-emerald-950">Chat transcript</h2>
          <div className="max-h-96 space-y-2 overflow-y-auto rounded-2xl bg-slate-50 p-3">
            {r.chat.map((m) => m.from === "system"
              ? <p key={m.id} className="text-center text-[11px] text-slate-400">{m.text}</p>
              : <div key={m.id} className={cn("flex", m.from === "client" ? "justify-end" : "justify-start")}>
                  <div className={cn("max-w-[85%] rounded-2xl px-3 py-1.5 text-sm", m.from === "client" ? "bg-emerald-800 text-white" : "border border-slate-200 bg-white")}>
                    {m.attachment && <AttachmentBubble a={m.attachment} dark={m.from === "client"} />}{m.text}
                  </div>
                </div>)}
          </div>
          <p className="mt-2 text-[11px] text-slate-400">Expert replies in this prototype were AI-simulated.</p>
        </section>
      )}

      <section className="card p-5">
        <h2 className="mb-2 font-heading text-lg font-extrabold text-emerald-950">Itemized receipt <span className="text-xs font-normal text-slate-500">(demo — no real payment)</span></h2>
        <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5 text-sm">
          <Row k="Receipt no." v={r.receiptNo} /><Row k="Expert" v={r.expertName} /><Row k="Date / time" v={new Date(r.startedAt).toLocaleString("en-IN")} />
          <Row k="Type" v={r.callType === "Video" ? "Video call" : r.callType === "Chat" ? "Chat" : "Voice call"} />
          <Row k="Actual duration (mm:ss)" v={formatMMSS(r.durationSec)} />
          <Row k="Billed minutes (per started minute)" v={`${r.billedMinutes} min`} />
          <Row k="Rate" v={`₹${r.rate}/min`} />
          <Row k={`Expert fee (${r.billedMinutes} × ₹${r.rate})`} v={formatINR(r.fee)} /><Row k={`GST @ ${Math.round(GST_RATE * 100)}% (demo — verify applicability)`} v={formatINR(r.gst)} />
          <Row k="Total" v={formatINR(r.total)} bold /><Row k="Wallet before" v={formatINR(r.balanceBefore)} /><Row k="Wallet after" v={formatINR(r.balanceAfter)} />
        </dl>
      </section>
      <Button asChild className="no-print"><Link to="/history">Back to history</Link></Button>
    </div>
  );
}
const H = ({ children }: { children: React.ReactNode }) => <p className="pt-2 text-xs font-bold uppercase tracking-wide text-amber-600">{children}</p>;
const Row = ({ k, v, bold }: { k: string; v: string; bold?: boolean }) => (<><dt className={bold ? "font-bold" : "text-slate-500"}>{k}</dt><dd className={`text-right ${bold ? "font-extrabold text-emerald-950" : ""}`}>{v}</dd></>);
