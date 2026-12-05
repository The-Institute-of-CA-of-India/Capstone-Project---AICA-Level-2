"use client";

import { AlertTriangle, ArrowUp, Bot, ChevronDown, Database, Loader2, RotateCcw, Square, User } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { Button } from "@/components/ui/button";
import { MAX_MESSAGE_CHARS, STARTER_QUESTIONS, type ChatTurn, type StreamEvent, type ToolEvent } from "@/lib/assistant/protocol";
import { cn } from "@/lib/utils";

type Turn = {
  id: string;
  role: "user" | "assistant";
  text: string;
  tools: ToolEvent[];
  status?: string;
  error?: string;
  pending?: boolean;
  meta?: { model: string; asOf: string; tokens: number };
};

const TOOL_LABEL: Record<string, string> = {
  get_expiring_policies: "Expiring policies",
  get_claim_status: "Claim status",
  premium_trend: "Premium trend",
  claims_summary: "Claims summary",
  analyse_policy_gap: "Policy gap analysis",
  list_claims: "Claims list",
  compare_premium_rates: "Premium rates by class",
};

const MD: Components = {
  p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="mb-2 list-disc space-y-1 pl-5 last:mb-0">{children}</ul>,
  ol: ({ children }) => <ol className="mb-2 list-decimal space-y-1 pl-5 last:mb-0">{children}</ol>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  h1: ({ children }) => <p className="mb-2 font-semibold">{children}</p>,
  h2: ({ children }) => <p className="mb-2 font-semibold">{children}</p>,
  h3: ({ children }) => <p className="mb-1 font-semibold">{children}</p>,
  code: ({ children }) => <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">{children}</code>,
  a: ({ children }) => <span className="underline">{children}</span>,
  table: ({ children }) => (
    <div className="mb-2 max-w-full overflow-x-auto rounded-lg border last:mb-0">
      <table className="w-full border-collapse text-xs sm:text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="whitespace-nowrap border-b bg-muted/50 px-2.5 py-1.5 text-left font-medium">{children}</th>,
  td: ({ children }) => <td className="border-b px-2.5 py-1.5 align-top tabular-nums">{children}</td>,
};

let counter = 0;
const newId = () => `t${Date.now()}-${counter++}`;

function history(turns: Turn[], question: string): ChatTurn[] {
  // Completed exchanges only: a user turn followed by an answered assistant turn.
  const out: ChatTurn[] = [];
  for (let i = 0; i < turns.length - 1; i++) {
    const u = turns[i];
    const a = turns[i + 1];
    if (u.role === "user" && a.role === "assistant" && !a.error && a.text.trim()) {
      out.push({ role: "user", content: u.text }, { role: "assistant", content: a.text.trim().slice(0, MAX_MESSAGE_CHARS) });
      i++;
    }
  }
  return [...out.slice(-38), { role: "user", content: question }];
}

function DataUsed({ tools }: { tools: ToolEvent[] }) {
  if (!tools.length) return null;
  return (
    <details className="group mt-3 rounded-lg border bg-muted/30 text-sm">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-xs font-medium">
        <Database className="h-3.5 w-3.5 text-brand-teal" aria-hidden />
        Data used · {tools.length} lookup{tools.length === 1 ? "" : "s"}
        <span className="truncate font-normal text-muted-foreground">({Array.from(new Set(tools.map((t) => t.name))).join(", ")})</span>
        <ChevronDown className="ml-auto h-3.5 w-3.5 shrink-0 transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <ol className="flex flex-col gap-3 border-t px-3 py-3">
        {tools.map((t, i) => (
          <li key={t.id} className="flex flex-col gap-1.5">
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
              <span className="font-semibold">
                {i + 1}. {TOOL_LABEL[t.name] ?? t.name}
              </span>
              <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px]">{t.name}</code>
              <span className={t.ok ? "text-brand-teal" : "text-brand-coral"}>{t.ok ? "ok" : "error"}</span>
              <span className="text-muted-foreground">{t.ms} ms</span>
            </p>
            <div className="text-[11px] font-medium text-muted-foreground">Input</div>
            <pre className="max-w-full overflow-x-auto rounded-md bg-background px-2 py-1.5 font-mono text-[11px] leading-relaxed">{JSON.stringify(t.input, null, 2)}</pre>
            <div className="text-[11px] font-medium text-muted-foreground">Result</div>
            <pre className="max-h-72 max-w-full overflow-auto rounded-md bg-background px-2 py-1.5 font-mono text-[11px] leading-relaxed">
              {typeof t.result === "string" ? t.result : JSON.stringify(t.result, null, 2)}
            </pre>
          </li>
        ))}
      </ol>
    </details>
  );
}

function Message({ turn }: { turn: Turn }) {
  const isUser = turn.role === "user";
  return (
    <li className={cn("flex gap-3", isUser && "flex-row-reverse")}>
      <span
        className={cn(
          "mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full ring-1",
          isUser ? "bg-brand-violet/10 text-brand-violet ring-brand-violet/30" : "bg-brand-teal/10 text-brand-teal ring-brand-teal/30",
        )}
        aria-hidden
      >
        {isUser ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </span>
      <div className={cn("min-w-0 max-w-[85%] sm:max-w-[80%]", isUser && "flex justify-end")}>
        {isUser ? (
          <p className="whitespace-pre-wrap break-words rounded-2xl rounded-tr-sm bg-brand-violet/10 px-4 py-2.5 text-sm">{turn.text}</p>
        ) : (
          <div className="rounded-2xl rounded-tl-sm border bg-card px-4 py-3 text-sm leading-relaxed">
            {turn.text ? (
              <div className="break-words">
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD}>
                  {turn.text}
                </ReactMarkdown>
              </div>
            ) : null}
            {turn.pending ? (
              <p className="mt-1 flex items-center gap-2 text-xs text-muted-foreground" role="status">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                {turn.status ?? "Thinking…"}
              </p>
            ) : null}
            {turn.error ? (
              <p className="mt-1 flex items-start gap-2 text-sm text-brand-coral" role="alert">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                {turn.error}
              </p>
            ) : null}
            <DataUsed tools={turn.tools} />
            {turn.meta ? (
              <p className="mt-2 text-[11px] text-muted-foreground">
                As at {turn.meta.asOf} · {turn.meta.model} · {turn.meta.tokens.toLocaleString("en-IN")} tokens
              </p>
            ) : null}
          </div>
        )}
      </div>
    </li>
  );
}

export function AssistantChat({ asOfLabel }: { asOfLabel: string }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);
  useEffect(() => () => abortRef.current?.abort(), []);

  const update = (id: string, fn: (t: Turn) => Turn) => setTurns((all) => all.map((t) => (t.id === id ? fn(t) : t)));

  async function ask(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    const userTurn: Turn = { id: newId(), role: "user", text: q.slice(0, MAX_MESSAGE_CHARS), tools: [] };
    const answer: Turn = { id: newId(), role: "assistant", text: "", tools: [], pending: true };
    const messages = history(turns, userTurn.text);
    setTurns((all) => [...all, userTurn, answer]);
    setInput("");
    setBusy(true);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const res = await fetch("/api/assistant", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages }),
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error ?? `The assistant returned an error (${res.status}).`);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";
        for (const line of lines) {
          if (!line.trim()) continue;
          const ev = JSON.parse(line) as StreamEvent;
          if (ev.type === "text") update(answer.id, (t) => ({ ...t, text: t.text + ev.delta, status: undefined }));
          else if (ev.type === "status") update(answer.id, (t) => ({ ...t, status: ev.message }));
          else if (ev.type === "tool") update(answer.id, (t) => ({ ...t, tools: [...t.tools, ev], status: "Reading the results…" }));
          else if (ev.type === "error") update(answer.id, (t) => ({ ...t, error: ev.message, pending: false }));
          else if (ev.type === "done")
            update(answer.id, (t) => ({ ...t, pending: false, meta: { model: ev.model, asOf: ev.asOf, tokens: ev.usage.input_tokens + ev.usage.output_tokens } }));
        }
      }
      update(answer.id, (t) => ({ ...t, pending: false }));
    } catch (err) {
      const stopped = controller.signal.aborted;
      update(answer.id, (t) => ({ ...t, pending: false, error: stopped ? "Stopped." : err instanceof Error ? err.message : "Something went wrong." }));
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="flex gap-2 rounded-lg border border-brand-amber/40 bg-brand-amber/5 px-3 py-2 text-xs text-muted-foreground">
        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-amber" aria-hidden />
        <span>
          Answers come from InsureGuard data through read-only lookups, as at {asOfLabel}. AI can still make mistakes: open{" "}
          <span className="font-medium text-foreground">Data used</span> under an answer to check the figures. All data is synthetic.
        </span>
      </p>

      {turns.length === 0 ? (
        <div className="flex flex-col gap-3 rounded-xl border bg-card p-4 sm:p-6">
          <p className="text-sm font-medium">Try a question</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {STARTER_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => ask(q)}
                className="rounded-lg border bg-background px-3 py-2.5 text-left text-sm transition-colors hover:border-brand-teal/50 hover:bg-brand-teal/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <ol className="flex flex-col gap-4" aria-live="polite">
          {turns.map((t) => (
            <Message key={t.id} turn={t} />
          ))}
        </ol>
      )}
      <div ref={endRef} />

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
        className="sticky bottom-0 flex flex-col gap-2 rounded-xl border bg-background/95 p-2 shadow-sm backdrop-blur supports-[backdrop-filter]:bg-background/80"
      >
        <label htmlFor="assistant-input" className="sr-only">
          Ask about policies, renewals, premium or claims
        </label>
        <textarea
          id="assistant-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              ask(input);
            }
          }}
          rows={2}
          maxLength={MAX_MESSAGE_CHARS}
          placeholder="Ask about policies, renewals, premium or claims…"
          className="w-full resize-none bg-transparent px-2 py-1.5 text-sm placeholder:text-muted-foreground focus-visible:outline-none"
        />
        <div className="flex items-center justify-between gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="gap-1.5 text-xs text-muted-foreground"
            onClick={() => setTurns([])}
            disabled={busy || turns.length === 0}
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden />
            New chat
          </Button>
          {busy ? (
            <Button type="button" size="sm" variant="outline" className="gap-1.5" onClick={() => abortRef.current?.abort()}>
              <Square className="h-3.5 w-3.5" aria-hidden />
              Stop
            </Button>
          ) : (
            <Button type="submit" size="sm" className="gap-1.5" disabled={!input.trim()}>
              <ArrowUp className="h-3.5 w-3.5" aria-hidden />
              Ask
            </Button>
          )}
        </div>
      </form>
    </div>
  );
}
