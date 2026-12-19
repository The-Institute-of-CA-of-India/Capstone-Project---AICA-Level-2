import { useEffect, useRef, useState } from "react";
import { FileText, Info, Send, X } from "lucide-react";
import { Button } from "./ct/button";
import { Modal } from "./ct/modal";
import { Avatar, VerifiedBadge } from "./ct/misc";
import SessionMeter from "./SessionMeter";
import { AttachButton, AttachmentBubble, AttachmentDraft } from "./AttachmentView";
import BriefCardView from "./BriefCardView";
import { getCategory, type DemoSpeed } from "@/config";
import { expertReply } from "@/lib/ai";
import { useMinuteBilling, type SessionEnd } from "@/lib/useMinuteBilling";
import { cn, uid } from "@/lib/utils";
import type { Attachment, BriefCard, ChatMsg, Expert, User } from "@/types";

export interface ChatResult extends SessionEnd { chat: ChatMsg[] }

export default function ChatRoom({ expert, client, startBalance, speed, brief, onEnd }: {
  expert: Expert; client: User; startBalance: number; speed: DemoSpeed; brief: BriefCard | null;
  onEnd: (r: ChatResult, reason: "user" | "balance") => void;
}) {
  const cat = getCategory(expert.category);
  const language = brief?.language ?? client.language ?? "Hindi";
  const [msgs, setMsgs] = useState<ChatMsg[]>(() => [
    { id: uid("m"), from: "system", at: Date.now(), text: `Chat started with ${expert.name}. ₹${expert.rate}/min + GST, charged per started minute.` },
    ...(brief && !brief.skipped ? [{ id: uid("m"), from: "system" as const, at: Date.now(), text: "Your intake brief has been shared with the expert." }] : []),
  ]);
  const [input, setInput] = useState("");
  const [draft, setDraft] = useState<Attachment | null>(null);
  const [typing, setTyping] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [showBrief, setShowBrief] = useState(false);
  const msgsRef = useRef(msgs);
  msgsRef.current = msgs;
  const endRef = useRef<HTMLDivElement>(null);
  const meter = useMinuteBilling(expert.rate, startBalance, speed, (r) => onEnd({ ...r, chat: msgsRef.current }, "balance"));

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, typing]);

  // The expert greets first, like a real chat app.
  useEffect(() => {
    const t = setTimeout(() => reply([...msgsRef.current, { id: "seed", from: "client", at: Date.now(), text: brief?.issueSummary || "Hello" }], true), 900);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function reply(history: ChatMsg[], greeting = false) {
    setTyping(true);
    const r = await expertReply({ expertName: expert.name, category: cat.name, language, brief, history: history.filter((m) => m.from !== "system") });
    await new Promise((res) => setTimeout(res, greeting ? 400 : 700));
    setTyping(false);
    setMsgs((m) => [...m, { id: uid("m"), from: "expert", text: r.data, at: Date.now(), source: r.source === "demo" ? "demo" : "gemini" }]);
  }

  function send() {
    const text = input.trim();
    if ((!text && !draft) || typing) return;
    const msg: ChatMsg = { id: uid("m"), from: "client", text, at: Date.now(), ...(draft ? { attachment: draft } : {}) };
    const next = [...msgs, msg];
    setMsgs(next); setInput(""); setDraft(null);
    void reply(next);
  }

  function end() {
    const r = meter.stop();
    if (r) onEnd({ ...r, chat: msgsRef.current }, "user");
  }

  return (
    <div className="mx-auto flex h-[calc(100dvh-9rem)] max-w-3xl flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-xl shadow-emerald-950/10 md:h-[calc(100dvh-8rem)]">
      {/* header */}
      <header className="hero-bg px-4 pb-3 pt-4 text-white">
        <div className="flex items-center gap-3">
          <Avatar name={expert.name} size={44} online />
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-1 truncate font-heading font-bold">{expert.name.replace(/\s*\(Demo\)/, "")}<VerifiedBadge size={14} /></p>
            <p className="text-xs text-white/70">{typing ? <span className="text-green-300">typing…</span> : <>{cat.short} · Chat in progress</>}</p>
          </div>
          {brief && !brief.skipped && <button onClick={() => setShowBrief(true)} className="rounded-lg p-2 text-white/80 hover:bg-white/10" aria-label="View intake brief"><FileText size={18} /></button>}
          <Button size="sm" variant="danger" onClick={() => setConfirm(true)}><X size={14} />End</Button>
        </div>
        <div className="mt-3"><SessionMeter m={meter} rate={expert.rate} dark /></div>
      </header>

      {/* messages */}
      <div className="flex-1 space-y-3 overflow-y-auto bg-[radial-gradient(circle_at_1px_1px,oklch(0.92_0.01_275)_1px,transparent_0)] bg-[length:18px_18px] px-3 py-4 md:px-5" aria-live="polite">
        {msgs.map((m) => m.from === "system" ? (
          <p key={m.id} className="mx-auto w-fit max-w-[90%] rounded-full bg-emerald-50 px-3 py-1 text-center text-[11px] font-medium text-emerald-700">{m.text}</p>
        ) : (
          <div key={m.id} className={cn("flex animate-rise", m.from === "client" ? "justify-end" : "justify-start")}>
            <div className={cn("max-w-[82%] rounded-2xl px-3.5 py-2 text-sm leading-relaxed shadow-sm",
              m.from === "client" ? "rounded-br-sm bg-emerald-800 text-white" : "rounded-bl-sm border border-slate-200 bg-white text-slate-ink")}>
              {m.attachment && <AttachmentBubble a={m.attachment} dark={m.from === "client"} />}
              {m.text && <p className="whitespace-pre-wrap">{m.text}</p>}
              <p className={cn("mt-0.5 text-right text-[10px]", m.from === "client" ? "text-white/60" : "text-slate-400")}>
                {m.from === "expert" && <span className="mr-1">{m.source === "demo" ? "Demo AI-simulated" : "AI-simulated"} ·</span>}
                {new Date(m.at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}
              </p>
            </div>
          </div>
        ))}
        {typing && (
          <div className="flex justify-start"><div className="flex gap-1 rounded-2xl rounded-bl-sm border border-slate-200 bg-white px-4 py-3" aria-label="Expert is typing">
            {[0, 1, 2].map((i) => <span key={i} className="h-2 w-2 animate-pulseSoft rounded-full bg-emerald-400" style={{ animationDelay: `${i * 0.2}s` }} />)}
          </div></div>
        )}
        <div ref={endRef} />
      </div>

      {/* composer */}
      <div className="border-t border-slate-200 bg-white p-3">
        {draft && <AttachmentDraft a={draft} onRemove={() => setDraft(null)} />}
        <div className="flex items-end gap-2">
          <AttachButton onPick={setDraft} />
          <textarea rows={1} value={input} onChange={(e) => setInput(e.target.value)} aria-label="Type a message"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
            className="input max-h-32 min-h-11 resize-none rounded-2xl" placeholder={`Message in ${language}, or attach a photo/PDF…`} />
          <Button size="icon" variant="call" className="h-11 w-11 shrink-0 rounded-full" onClick={send} disabled={(!input.trim() && !draft) || typing} aria-label="Send"><Send size={17} /></Button>
        </div>
        <p className="mt-1.5 flex items-center gap-1 text-[10px] text-slate-400"><Info size={11} />Prototype: experts are fictional and replies are AI-simulated. Never share OTPs, passwords or card numbers in chat.</p>
      </div>

      <Modal open={confirm} onClose={() => setConfirm(false)} title="End this chat?">
        <p className="text-sm text-slate-600">Billing stops now. You have used {meter.minutes} minute{meter.minutes === 1 ? "" : "s"} (charged per started minute). You'll get a receipt, the chat transcript and an AI summary.</p>
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirm(false)}>Keep chatting</Button><Button variant="danger" onClick={() => { setConfirm(false); end(); }}>End chat</Button></div>
      </Modal>
      <Modal open={showBrief} onClose={() => setShowBrief(false)} title="Intake brief shared with expert" wide>
        {brief && <BriefCardView brief={brief} readOnly />}
      </Modal>
    </div>
  );
}
