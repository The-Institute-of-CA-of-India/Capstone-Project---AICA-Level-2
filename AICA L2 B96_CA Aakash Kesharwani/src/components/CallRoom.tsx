import { useRef, useState } from "react";
import { Mic, MicOff, PhoneOff, Plus, Video, VideoOff, Volume2 } from "lucide-react";
import { Button } from "./ct/button";
import { Modal } from "./ct/modal";
import { Avatar, VerifiedBadge } from "./ct/misc";
import SessionMeter from "./SessionMeter";
import BriefCardView from "./BriefCardView";
import { getCategory, type DemoSpeed } from "@/config";
import { useMinuteBilling, type SessionEnd } from "@/lib/useMinuteBilling";
import { cn, uid } from "@/lib/utils";
import type { BriefCard, ChecklistItem, Expert } from "@/types";

export interface CallResult extends SessionEnd { notes: string; checklist: ChecklistItem[] }

export default function CallRoom({ expert, startBalance, speed, callType, brief, onEnd }: {
  expert: Expert; startBalance: number; speed: DemoSpeed; callType: "Call" | "Video"; brief: BriefCard | null; onEnd: (r: CallResult, reason: "user" | "balance") => void;
}) {
  const [confirm, setConfirm] = useState(false);
  const [tab, setTab] = useState<"notes" | "brief">("notes");
  const [muted, setMuted] = useState(false);
  const [speaker, setSpeaker] = useState(true);
  const [cam, setCam] = useState(callType === "Video");
  const [notes, setNotes] = useState("");
  const [items, setItems] = useState<ChecklistItem[]>(() => (brief?.documentChecklist ?? []).map((t) => ({ id: uid("c"), text: t, done: false })));
  const [newItem, setNewItem] = useState("");
  const latest = useRef({ notes, items });
  latest.current = { notes, items };
  const meter = useMinuteBilling(expert.rate, startBalance, speed, (r) => onEnd({ ...r, notes: latest.current.notes, checklist: latest.current.items }, "balance"));
  const end = () => { const r = meter.stop(); if (r) onEnd({ ...r, notes, checklist: items }, "user"); };
  const add = () => { if (newItem.trim()) { setItems([...items, { id: uid("c"), text: newItem.trim(), done: false }]); setNewItem(""); } };

  return (
    <div className="mx-auto grid max-w-5xl gap-4 lg:grid-cols-[1.05fr_1fr]">
      <section className="hero-bg relative overflow-hidden rounded-3xl p-5 text-center text-white shadow-xl shadow-emerald-950/20" aria-label="Call in progress">
        <div className="pointer-events-none absolute -right-20 -top-20 h-60 w-60 rounded-full bg-amber-400/15 blur-3xl" />
        <p className="relative text-xs font-semibold uppercase tracking-[0.2em] text-amber-200">{callType === "Video" ? "Video consult" : "Voice call"} · connected</p>
        <div className="relative mx-auto mt-6 flex h-36 w-36 items-center justify-center">
          <span className="absolute inset-0 animate-ring rounded-full bg-amber-300/30" />
          <span className="absolute inset-0 animate-ring rounded-full bg-amber-300/20" style={{ animationDelay: "1.2s" }} />
          <Avatar name={expert.name} size={112} ring />
        </div>
        <p className="relative mt-4 flex items-center justify-center gap-1 font-heading text-xl font-bold">{expert.name.replace(/\s*\(Demo\)/, "")}<VerifiedBadge /></p>
        <p className="relative text-xs text-white/60">{getCategory(expert.category).name} · {expert.city}</p>
        <div className="relative mx-auto mt-4 flex h-7 items-end justify-center gap-1" aria-hidden>
          {Array.from({ length: 16 }).map((_, i) => <span key={i} className={cn("w-1 rounded bg-amber-300/90", !muted && "animate-bar")} style={{ animationDelay: `${(i % 8) * 0.11}s`, height: "25%" }} />)}
        </div>
        <div className="relative mt-5"><SessionMeter m={meter} rate={expert.rate} dark /></div>
        <div className="relative mt-6 flex items-center justify-center gap-4">
          <RoundBtn on={!muted} onClick={() => setMuted(!muted)} label={muted ? "Unmute" : "Mute"}>{muted ? <MicOff size={20} /> : <Mic size={20} />}</RoundBtn>
          <button onClick={() => setConfirm(true)} aria-label="End call" className="flex h-16 w-16 items-center justify-center rounded-full bg-brick-500 text-white shadow-lg shadow-brick-600/40 transition hover:bg-brick-600 active:scale-95"><PhoneOff size={26} /></button>
          {callType === "Video"
            ? <RoundBtn on={cam} onClick={() => setCam(!cam)} label={cam ? "Camera off" : "Camera on"}>{cam ? <Video size={20} /> : <VideoOff size={20} />}</RoundBtn>
            : <RoundBtn on={speaker} onClick={() => setSpeaker(!speaker)} label="Speaker"><Volume2 size={20} /></RoundBtn>}
        </div>
        <p className="relative mt-4 text-[10px] text-white/50">Prototype: simulated call — no real audio/video. Billing logic is real (demo money).</p>
      </section>

      <section className="card flex flex-col overflow-hidden">
        <div className="grid grid-cols-2 border-b border-slate-200 text-sm font-semibold" role="tablist">
          {(["notes", "brief"] as const).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={cn("py-3", tab === t ? "border-b-2 border-amber-400 text-emerald-900" : "text-slate-500")}>{t === "notes" ? "Notes & checklist" : "Intake brief"}</button>
          ))}
        </div>
        <div className="flex-1 space-y-4 p-4">
          {tab === "brief" ? (brief ? <BriefCardView brief={brief} readOnly /> : <p className="text-sm text-slate-500">No intake brief for this call.</p>) : (<>
            <div><label className="label" htmlFor="ln">Live notes</label><textarea id="ln" rows={6} className="input" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Type key points during the call…" /></div>
            <div>
              <p className="label">Document checklist</p>
              <ul className="space-y-1.5">{items.map((it) => (
                <li key={it.id}><label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-emerald-700" checked={it.done} onChange={() => setItems(items.map((x) => x.id === it.id ? { ...x, done: !x.done } : x))} /><span className={it.done ? "text-slate-400 line-through" : ""}>{it.text}</span></label></li>))}</ul>
              <div className="mt-2 flex gap-2"><input className="input" aria-label="Add checklist item" value={newItem} onChange={(e) => setNewItem(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} placeholder="Add item" />
                <Button variant="outline" size="icon" aria-label="Add item" onClick={add}><Plus size={16} /></Button></div>
            </div>
          </>)}
        </div>
      </section>

      <Modal open={confirm} onClose={() => setConfirm(false)} title="End this call?">
        <p className="text-sm text-slate-600">Billing stops now. You have used {meter.minutes} minute{meter.minutes === 1 ? "" : "s"} (charged per started minute). You'll get an itemized receipt and an AI summary.</p>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirm(false)}>Keep talking</Button><Button variant="danger" onClick={() => { setConfirm(false); end(); }}>End call</Button></div>
      </Modal>
    </div>
  );
}

function RoundBtn({ on, onClick, label, children }: { on: boolean; onClick: () => void; label: string; children: React.ReactNode }) {
  return <button onClick={onClick} aria-label={label} aria-pressed={on} className={cn("flex h-12 w-12 items-center justify-center rounded-full ring-1 transition active:scale-95", on ? "bg-white/15 text-white ring-white/20 hover:bg-white/25" : "bg-white text-emerald-900 ring-white")}>{children}</button>;
}
