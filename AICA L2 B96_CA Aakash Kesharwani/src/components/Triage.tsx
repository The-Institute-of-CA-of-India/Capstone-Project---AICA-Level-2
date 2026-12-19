import { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Send, Volume2 } from "lucide-react";
import { Button } from "./ct/button";
import { useToast } from "./ct/toast";
import { DemoAiChip } from "./ct/misc";
import { AttachButton, AttachmentBubble, AttachmentDraft } from "./AttachmentView";
import { LANGUAGES, SPEECH_LANG } from "@/config";
import { makeBrief, speakText, triageGreeting, triageNext, TRIAGE_QUESTION_COUNT } from "@/lib/ai";
import { getLastProblem } from "@/lib/storage";
import type { Attachment, BriefCard, TriageTurn, User } from "@/types";

const TRIAGE_LANGS = ["Hindi", "English", "Hinglish", "Marathi", "Gujarati", "Tamil", "Telugu", "Kannada", "Malayalam", "Bengali", "Punjabi", "Odia", "Chhattisgarhi"];
const CG_BADGE = "Chhattisgarhi Mode (Gemini Vernacular NLU + Sarvam Hindi Acoustic Engine)";

export default function Triage({ client, onDone, category, field }: { client: User; onDone: (b: BriefCard) => void; category?: string; field?: string }) {
  const toast = useToast();
  const last = getLastProblem();
  const initialLang = client.language && TRIAGE_LANGS.includes(client.language) ? client.language : (last?.router.is_chhattisgarhi_likely ? "Chhattisgarhi" : "Hindi");
  const [language, setLanguage] = useState(initialLang);
  const [problem, setProblem] = useState(last?.text ?? "");
  const [turns, setTurns] = useState<TriageTurn[]>([]);
  const [input, setInput] = useState("");
  const [draft, setDraft] = useState<Attachment | null>(null);
  const [typing, setTyping] = useState(false);
  const [asked, setAsked] = useState(0);
  const [demo, setDemo] = useState(false);
  const [started, setStarted] = useState(false);
  const [listening, setListening] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const recRef = useRef<any>(null);
  const SRClass = typeof window !== "undefined" ? ((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition) : null;

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [turns, typing]);
  useEffect(() => () => recRef.current?.stop(), []);

  async function ask(history: TriageTurn[], n: number) {
    setTyping(true);
    const r = await triageNext(language, history, problem, n, category, field);
    await new Promise((res) => setTimeout(res, 500)); // typing indicator
    if (r.source === "demo") setDemo(true);
    setTurns((t) => [...t, { role: "assistant", text: r.data }]);
    setAsked(n + 1);
    setTyping(false);
  }

  async function begin() {
    setStarted(true);
    const greet: TriageTurn = { role: "assistant", text: triageGreeting(language) };
    setTurns([greet]);
    await ask([greet], 0);
  }

  async function send() {
    const text = input.trim();
    if ((!text && !draft) || typing) return;
    setInput("");
    const turn: TriageTurn = { role: "user", text, ...(draft ? { attachment: draft } : {}) };
    setDraft(null);
    const history = [...turns, turn];
    setTurns(history);
    if (asked < TRIAGE_QUESTION_COUNT) return ask(history, asked);
    setTyping(true);
    const r = await makeBrief({ clientName: client.name, city: client.city ?? "—", language, problem, router: last?.router ?? null, history, ...(category ? { category } : {}), ...(field ? { field } : {}) });
    if (r.source === "demo") setDemo(true);
    setTyping(false);
    onDone(r.data);
  }

  function skip() {
    onDone({ clientName: client.name, city: client.city ?? "—", language, issueSummary: "", domainTags: [], keyFacts: [], documentsAvailable: [], urgency: "—", questionsForCA: [], documentChecklist: [], skipped: true, createdAt: Date.now() });
  }

  function mic() {
    if (listening) return recRef.current?.stop();
    const r = new SRClass();
    r.lang = SPEECH_LANG[language] ?? "hi-IN"; r.interimResults = false;
    r.onresult = (e: any) => setInput((v) => `${v} ${e.results[0][0].transcript}`.trim());
    r.onend = () => setListening(false);
    r.onerror = () => { setListening(false); toast("Microphone unavailable — please type.", "error"); };
    recRef.current = r; r.start(); setListening(true);
  }

  async function listen(text: string) {
    const url = await speakText(text, language);
    if (!url) return toast("Voice playback needs the Sarvam key (demo mode).", "info");
    new Audio(url).play().catch(() => toast("Could not play audio.", "error"));
  }

  return (
    <div className="card overflow-hidden">
      <div className="border-b bg-gradient-to-r from-emerald-50 to-amber-50/60 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-heading font-bold text-emerald-900">AI Intake Brief <span className="font-normal text-slate-500">(optional · Powered by Sarvam AI)</span></h2>
          <DemoAiChip source={demo ? "demo" : ""} />
        </div>
        <p className="mt-1 text-xs text-slate-600">Answer 3 quick questions{field ? <> for your <b>{field}</b></> : null} for free — you can attach photos or PDFs too. The expert starts with context and you save paid minutes. You can skip this.</p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="tl">Language</label>
          <select id="tl" className="input w-auto" value={language} disabled={started} onChange={(e) => setLanguage(e.target.value)}>
            {TRIAGE_LANGS.filter((l) => (LANGUAGES as readonly string[]).includes(l)).map((l) => <option key={l}>{l}</option>)}
          </select>
          <span className={`rounded-md px-2 py-1 text-xs font-semibold ${language === "Chhattisgarhi" ? "bg-amber-100 text-amber-700" : "bg-emerald-100 text-emerald-800"}`}>
            {language === "Chhattisgarhi" ? CG_BADGE : "Powered by Sarvam AI"}
          </span>
        </div>
      </div>

      {!started ? (
        <div className="space-y-3 p-4">
          {!last && (<div><label className="label" htmlFor="pp">Briefly describe your issue (optional)</label>
            <textarea id="pp" rows={3} className="input" value={problem} onChange={(e) => setProblem(e.target.value)} /></div>)}
          {last && <p className="rounded-md bg-alabaster p-2 text-sm"><b>Your problem:</b> {last.text}</p>}
          <div className="flex flex-wrap gap-2"><Button variant="accent" onClick={begin}>Start AI brief</Button><Button variant="ghost" onClick={skip}>Skip</Button></div>
        </div>
      ) : (
        <>
          <div className="max-h-80 space-y-2 overflow-y-auto p-4" aria-live="polite">
            {turns.map((m, i) => (
              <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-sm ${m.role === "user" ? "rounded-br-sm bg-emerald-800 text-white" : "rounded-bl-sm bg-slate-100 text-slate-ink"}`}>
                  {m.attachment && <AttachmentBubble a={m.attachment} dark={m.role === "user"} />}
                  {m.text}
                  {m.role === "assistant" && <button onClick={() => listen(m.text)} aria-label="Listen" className="ml-2 inline align-middle text-emerald-700"><Volume2 size={14} /></button>}
                </div>
              </div>))}
            {typing && <div className="flex gap-1 px-3 py-2" aria-label="Assistant is typing">{[0, 1, 2].map((i) => <span key={i} className="h-2 w-2 animate-pulseSoft rounded-full bg-emerald-400" style={{ animationDelay: `${i * 0.2}s` }} />)}</div>}
            <div ref={endRef} />
          </div>
          <div className="border-t p-3">
            {draft && <AttachmentDraft a={draft} onRemove={() => setDraft(null)} />}
            <div className="flex items-center gap-2">
            <AttachButton onPick={setDraft} disabled={typing} />
            <input className="input" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()} placeholder="Type your answer or attach a photo/PDF…" aria-label="Your answer" />
            {SRClass && <Button variant={listening ? "danger" : "outline"} size="icon" onClick={mic} aria-label="Speak answer">{listening ? <MicOff size={16} /> : <Mic size={16} />}</Button>}
            <Button size="icon" variant="accent" onClick={send} aria-label="Send" disabled={typing || (!input.trim() && !draft)}><Send size={16} /></Button>
            </div>
          </div>
          <div className="border-t px-3 py-2 text-right"><button onClick={skip} className="text-xs font-semibold text-slate-500 underline">Skip</button></div>
        </>
      )}
    </div>
  );
}
