import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "@/lib/router-compat";
import { ChevronDown, Clock, Languages, Loader2, MessageCircle, Phone, Plus, ShieldCheck, Video, X } from "lucide-react";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { Avatar, EmptyState, Stars, VerifiedBadge } from "@/components/ct/misc";
import Triage from "@/components/Triage";
import BriefCardView from "@/components/BriefCardView";
import CallRoom, { type CallResult } from "@/components/CallRoom";
import ChatRoom, { type ChatResult } from "@/components/ChatRoom";
import { DEMO_SPEED_DEFAULT, GST_RATE, MIN_SESSION_MINUTES, getCategory, type DemoSpeed } from "@/config";
import { useAuth } from "@/lib/auth";
import { summarizeCall } from "@/lib/ai";
import { canStartSession, grossPerMinute, maxAffordableMinutes, receipt as calcReceipt, receiptNo } from "@/lib/billing";
import { addTxn, getBalance, getBrief, getExpert, getLastProblem, recordOrder, saveBrief, saveReceipt } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";
import { persistable } from "@/lib/attachments";
import { cn, formatINR, formatINRShort } from "@/lib/utils";
import type { BriefCard, Receipt, SessionType } from "@/types";

type Stage = "prep" | "connecting" | "session" | "wrap";

export default function Consult({ mode = "call" }: { mode?: "chat" | "call" }) {
  const { expertId } = useParams();
  const { user, balance } = useAuth();
  const nav = useNavigate();
  const toast = useToast();
  useStoreVersion();
  const expert = expertId ? getExpert(expertId) : undefined;
  const [stage, setStage] = useState<Stage>("prep");
  const [kind, setKind] = useState<SessionType>(mode === "chat" ? "Chat" : "Call");
  const [brief, setBrief] = useState<BriefCard | null>(() => (user && expertId ? getBrief(user.id, expertId) : null));
  // Open the free intake straight away when the client has just described a problem (e.g. from AI Match).
  const [showIntake, setShowIntake] = useState(() => { const lp = getLastProblem(); return !!lp && Date.now() - lp.at < 60 * 60_000; });
  const [speed, setSpeed] = useState<DemoSpeed>(DEMO_SPEED_DEFAULT);
  const [startBal, setStartBal] = useState(0);
  const [startedAt, setStartedAt] = useState(0);
  const [wrapMsg, setWrapMsg] = useState("");

  useEffect(() => {
    if (stage !== "connecting") return;
    const t = setTimeout(() => { setStartBal(getBalance(user!.id)); setStartedAt(Date.now()); setStage("session"); }, 2600);
    return () => clearTimeout(t);
  }, [stage, user]);

  if (!user || !expert) return <EmptyState title="Expert not found" action={<Button asChild><Link to="/experts">Browse experts</Link></Button>} />;
  if (expert.status === "Busy" && stage === "prep")
    return <EmptyState title={`${expert.name.replace(/\s*\(Demo\)/, "")} is busy right now`} hint="Please try another expert or come back later." action={<Button asChild><Link to="/experts">Find another expert</Link></Button>} />;

  const cat = getCategory(expert.category);
  const enough = canStartSession(balance, expert.rate, MIN_SESSION_MINUTES);
  const affordable = maxAffordableMinutes(balance, expert.rate);
  const need = grossPerMinute(expert.rate) * MIN_SESSION_MINUTES;
  const shortBy = Math.max(0, Math.ceil(need - balance));

  function start() {
    if (!canStartSession(getBalance(user!.id), expert!.rate, MIN_SESSION_MINUTES)) return toast("Wallet too low — please recharge to start.", "error");
    setStage("connecting");
  }

  async function finish(r: { durationSec: number; billedMs: number; notes?: string; checklist?: { id: string; text: string; done: boolean }[]; chat?: ChatResult["chat"] }, reason: "user" | "balance") {
    setStage("wrap");
    setWrapMsg(reason === "balance" ? "Wallet balance reached its limit — session ended automatically." : `${kind === "Chat" ? "Chat" : "Call"} ended.`);
    const calc = calcReceipt(expert!.rate, r.billedMs);
    const mm = `${Math.floor(r.durationSec / 60)}m ${r.durationSec % 60}s`;
    const label = kind === "Chat" ? "Chat" : kind === "Video" ? "Video call" : "Call";
    addTxn(user!.id, "debit", calc.fee, `${label} with ${expert!.name} — ${calc.billedMinutes} min × ₹${expert!.rate}/min (${mm})`);
    addTxn(user!.id, "gst", calc.gst, `GST @ ${Math.round(GST_RATE * 100)}% on ${label.toLowerCase()} (demo — verify applicability)`);
    recordOrder(expert!.id);
    const no = receiptNo();
    const chat = r.chat?.map((m) => (m.attachment ? { ...m, attachment: persistable(m.attachment) } : m));
    const notes = r.notes ?? (chat ?? []).filter((m) => m.from !== "system").map((m) => `${m.from === "client" ? "Client" : "Expert"}: ${m.text}${m.attachment ? ` [attached ${m.attachment.name}]` : ""}`).join("\n");
    const rec: Receipt = {
      receiptNo: no, expertId: expert!.id, expertName: expert!.name, clientId: user!.id, callType: kind,
      startedAt, durationSec: r.durationSec, billedMinutes: calc.billedMinutes, rate: expert!.rate,
      fee: calc.fee, gst: calc.gst, total: calc.total, balanceBefore: startBal, balanceAfter: getBalance(user!.id),
      brief, notes: r.notes ?? "", ...(chat ? { chat } : {}),
    };
    saveReceipt(rec);
    const s = await summarizeCall({ brief, notes, checklist: r.checklist ?? [], durationSec: r.durationSec, kind });
    saveReceipt({ ...rec, summary: s.data, summarySource: s.source === "demo" ? "demo" : "gemini", actionDone: s.data.action_plan.map(() => false) });
    nav(`/receipt/${no}`, { replace: true });
  }

  if (stage === "wrap")
    return (
      <div className="mx-auto max-w-md py-20 text-center" role="status">
        <Loader2 className="mx-auto animate-spin text-amber-500" size={40} />
        <p className="mt-3 font-heading text-lg font-bold text-emerald-900">{wrapMsg}</p>
        <p className="text-sm text-slate-500">Preparing your receipt and AI summary…</p>
      </div>
    );

  if (stage === "session")
    return kind === "Chat"
      ? <ChatRoom expert={expert} client={user} startBalance={startBal} speed={speed} brief={brief} onEnd={finish} />
      : <CallRoom expert={expert} startBalance={startBal} speed={speed} callType={kind === "Video" ? "Video" : "Call"} brief={brief} onEnd={finish} />;

  if (stage === "connecting")
    return (
      <div className="hero-bg mx-auto flex max-w-md flex-col items-center rounded-3xl px-6 py-12 text-center text-white shadow-xl" role="status">
        <div className="relative flex h-32 w-32 items-center justify-center">
          <span className="absolute inset-0 animate-ring rounded-full bg-green-400/30" />
          <span className="absolute inset-0 animate-ring rounded-full bg-green-400/20" style={{ animationDelay: "1.2s" }} />
          <Avatar name={expert.name} size={96} ring />
        </div>
        <p className="mt-5 font-heading text-xl font-bold">{kind === "Chat" ? "Requesting chat…" : "Calling…"}</p>
        <p className="mt-1 text-sm text-white/70">Waiting for {expert.name.replace(/\s*\(Demo\)/, "")} to accept. Billing starts only after the expert joins.</p>
        <Button variant="outline" className="mt-6 border-white/30 bg-white/10 text-white hover:bg-white/20" onClick={() => setStage("prep")}><X size={16} />Cancel</Button>
      </div>
    );

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {/* expert header */}
      <section className="card p-5">
        <div className="flex items-center gap-4">
          <Avatar name={expert.name} size={64} online ring />
          <div className="min-w-0 flex-1">
            <Link to={`/expert/${expert.id}`} className="flex items-center gap-1 font-heading text-lg font-extrabold text-emerald-950 hover:text-emerald-700">{expert.name.replace(/\s*\(Demo\)/, "")}<VerifiedBadge /></Link>
            <p className="text-sm font-semibold text-emerald-600">{cat.name}</p>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-slate-500">
              <span className="flex items-center gap-1"><Stars value={expert.rating} size={11} />{expert.rating.toFixed(1)}</span>
              <span className="flex items-center gap-1"><Languages size={12} />{expert.languages.slice(0, 3).join(", ")}</span>
              <span>{expert.yearsExp} yrs exp</span>
            </p>
          </div>
          <div className="text-right"><p className="font-heading text-xl font-extrabold text-emerald-950">{formatINRShort(expert.rate)}</p><p className="text-xs text-slate-500">per minute</p></div>
        </div>
        {cat.note && <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800">{cat.note}</p>}
      </section>

      {/* optional intake — shown first, before paying */}
      <section className="space-y-3">
        {brief ? (
          <>
            <BriefCardView brief={brief} onChange={(b) => { setBrief(b); saveBrief(user.id, expert.id, b); }} />
            <button className="text-xs font-semibold text-emerald-700 underline" onClick={() => { setBrief(null); saveBrief(user.id, expert.id, null); setShowIntake(true); }}>Redo intake brief</button>
          </>
        ) : (
          <>
            <button onClick={() => setShowIntake(!showIntake)} className="card flex w-full items-center gap-3 p-4 text-left">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-100 text-amber-700">✦</span>
              <span className="flex-1"><span className="block font-heading font-bold text-emerald-950">Free AI intake brief (recommended)</span><span className="text-xs text-slate-500">3 quick {cat.short} questions before you pay — attach photos/PDFs too. The expert starts with context.</span></span>
              <ChevronDown className={cn("text-slate-400 transition", showIntake && "rotate-180")} />
            </button>
            {showIntake && <Triage client={user} category={expert.category} field={cat.name} onDone={(b) => { setBrief(b); saveBrief(user.id, expert.id, b); setShowIntake(false); }} />}
          </>
        )}
      </section>
      {/* mode + start */}
      <section className="card space-y-4 p-5">
        <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Consultation type">
          {([["Chat", MessageCircle, "Text chat"], ["Call", Phone, "Voice call"], ["Video", Video, "Video call"]] as const).map(([k, I, d]) => (
            <button key={k} role="radio" aria-checked={kind === k} onClick={() => setKind(k)}
              className={cn("flex flex-col items-center gap-1 rounded-2xl border p-3 text-sm font-bold transition", kind === k ? "border-green-600 bg-green-50 text-green-800 ring-4 ring-green-100" : "border-slate-200 text-slate-600 hover:border-green-300")}>
              <I size={20} />{k}<span className="text-[10px] font-medium text-slate-500">{d}</span>
            </button>
          ))}
        </div>

        <div className="rounded-2xl bg-slate-50 p-4 text-sm ring-1 ring-slate-200/70">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="flex items-center gap-1.5 font-semibold text-emerald-950"><Clock size={15} />Billed per minute</p>
            <p className="text-xs text-slate-500">₹{expert.rate} + {Math.round(GST_RATE * 100)}% GST = <b className="text-emerald-950">{formatINR(grossPerMinute(expert.rate))}</b> / started minute</p>
          </div>
          <p className="mt-1.5 text-xs text-slate-500">
            Wallet {formatINR(balance)} covers <b className="text-emerald-950">{affordable} minute{affordable === 1 ? "" : "s"}</b>. Example: a 3 min 20 s {kind.toLowerCase()} is billed as 4 minutes. Minimum {MIN_SESSION_MINUTES} minutes of balance to start.
          </p>
        </div>

        {!enough && (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4" role="alert">
            <p className="font-semibold text-amber-800">Recharge to start — you need {formatINR(need)} for {MIN_SESSION_MINUTES} minutes (short by ₹{shortBy}).</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {[Math.max(100, Math.ceil(shortBy / 100) * 100), 500, 1000, 2000].filter((v, i, a) => a.indexOf(v) === i).map((n) => (
                <Button key={n} size="sm" variant="accent" onClick={() => { addTxn(user.id, "credit", n, "Wallet recharge (demo money)"); toast(`₹${n} demo money added.`); }}><Plus size={14} />₹{n.toLocaleString("en-IN")}</Button>
              ))}
              <Button size="sm" variant="outline" asChild><Link to="/wallet">Custom amount</Link></Button>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <Button size="lg" variant="call" className="flex-1" disabled={!enough} onClick={start}>
            {kind === "Chat" ? <MessageCircle size={18} /> : kind === "Video" ? <Video size={18} /> : <Phone size={18} />}
            Start {kind === "Chat" ? "Chat" : kind === "Video" ? "Video Call" : "Call"} now
          </Button>
          <label className="flex items-center gap-2 text-xs font-semibold text-slate-500">Demo speed
            <select className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs" value={speed} onChange={(e) => setSpeed(+e.target.value as DemoSpeed)}>
              <option value={1}>1× real time</option><option value={30}>30× fast-forward (2 s = 1 min)</option>
            </select>
          </label>
        </div>
        <p className="flex items-center gap-1.5 text-[11px] text-slate-400"><ShieldCheck size={12} />Demo money only. Billing starts when the expert accepts.</p>
      </section>

    </div>
  );
}
