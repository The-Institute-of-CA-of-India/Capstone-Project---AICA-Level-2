/**
 * POST /api/assistant: one chat turn.
 *
 * Runs on the server only. The Claude API key (ANTHROPIC_API_KEY, from the
 * environment or the repo-root .env) and the Supabase service key never reach
 * the browser. Claude answers with read-only tools (lib/assistant/tools.ts)
 * that query Supabase; this route runs the tool loop and streams NDJSON events:
 * text deltas, each tool call with its input and result ("Data used"), then done.
 */

import Anthropic from "@anthropic-ai/sdk";
import { z } from "zod";

import { DataError, supabaseTables } from "@/lib/assistant/data";
import { TOOL_DEFINITIONS, TOOLS } from "@/lib/assistant/definitions";
import { MAX_MESSAGE_CHARS, MAX_TURNS, type StreamEvent } from "@/lib/assistant/protocol";
import { InputError } from "@/lib/assistant/tools";
import { resolveAsOf } from "@/lib/dashboard/data";
import { serverEnv } from "@/lib/server-env";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 300;

const MODEL = "claude-opus-5-5";
const MAX_TOOL_ROUNDS = 8;
const MAX_TOOL_RESULT_CHARS = 60_000;

const Body = z.object({
  messages: z
    .array(z.object({ role: z.enum(["user", "assistant"]), content: z.string().trim().min(1).max(MAX_MESSAGE_CHARS) }))
    .min(1)
    .max(MAX_TURNS)
    .refine((m) => m[0].role === "user" && m.at(-1)!.role === "user", "The conversation must start and end with a user message."),
});

function systemPrompt(asOf: string): string {
  return `You are the InsureGuard assistant for the risk cell of an Indian company. You answer questions about its insurance programme: policies, renewals, premium, claims and AI analyses of policy wordings. All data is synthetic.

How to answer:
- Get every figure from the tools. Never estimate or invent a number, policy, claim or date. If the tools cannot answer, say so and say what would be needed.
- Use as few tool calls as you need; call independent tools in parallel.
- Amounts are in INR crore: write them like ₹12.50 Cr. Financial years run 1 April to 31 March and are written FY2024-25.
- Today's as-at date is ${asOf}. "Days left" and claim ages are measured to it.
- Draft claims come from incident emails and are not yet notified to insurers; they are not counted in claim totals.
- If a value comes from an AI analysis that is not verified, say so.
- Lead with the direct answer in one or two sentences, then a short table or list where it helps. Keep it brief; no preamble.
- The user can open "Data used" under your answer to see each tool call, so do not repeat raw tool output in full.`;
}

function errorMessage(err: unknown): string {
  if (err instanceof Anthropic.AuthenticationError) return "The Claude API key is missing or invalid. Check ANTHROPIC_API_KEY in the repo-root .env.";
  if (err instanceof Anthropic.PermissionDeniedError) return "The Claude API key does not have access to this model.";
  if (err instanceof Anthropic.RateLimitError) return "The Claude API is rate limiting requests. Wait a moment and try again.";
  if (err instanceof Anthropic.BadRequestError) return `The Claude API rejected the request: ${err.message}`;
  if (err instanceof Anthropic.APIConnectionError) return "Could not reach the Claude API. Check the internet connection and try again.";
  if (err instanceof Anthropic.APIError) return `The Claude API returned an error (${err.status ?? "unknown"}). Try again.`;
  return "Something went wrong while answering. Try again.";
}

/**
 * Only same-site JSON requests. A page on another site could otherwise make the
 * browser POST here (a text/plain body is sent without a CORS check) and spend
 * Claude credits. Browsers send Origin and Sec-Fetch-Site on such requests.
 */
function sameSite(request: Request): string | null {
  const type = (request.headers.get("content-type") ?? "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") return "Send the request as application/json.";
  const site = request.headers.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") return "Requests from other sites are not allowed.";
  const origin = request.headers.get("origin");
  if (origin) {
    const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
    let originHost: string | null = null;
    try {
      originHost = new URL(origin).host;
    } catch {
      originHost = null;
    }
    if (!host || originHost !== host) return "Requests from other sites are not allowed.";
  }
  return null;
}

export async function POST(request: Request) {
  const refused = sameSite(request);
  if (refused) return Response.json({ error: refused }, { status: refused.startsWith("Send") ? 415 : 403 });
  let parsed: z.infer<typeof Body>;
  try {
    parsed = Body.parse(await request.json());
  } catch (e) {
    const message = e instanceof z.ZodError ? e.issues[0]?.message ?? "Invalid request." : "Send JSON: { messages: [{ role, content }] }.";
    return Response.json({ error: message }, { status: 400 });
  }
  const apiKey = serverEnv("ANTHROPIC_API_KEY");
  if (!apiKey) return Response.json({ error: "The assistant is not configured: set ANTHROPIC_API_KEY in the repo-root .env and restart the web app." }, { status: 503 });
  if (!isSupabaseConfigured()) return Response.json({ error: "Supabase is not configured: set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env." }, { status: 503 });

  const { asOf } = resolveAsOf(undefined);
  const client = new Anthropic({ apiKey, maxRetries: 2 });
  const tables = supabaseTables();
  const encoder = new TextEncoder();

  const body = new ReadableStream<Uint8Array>({
    async start(controller) {
      const send = (event: StreamEvent) => controller.enqueue(encoder.encode(JSON.stringify(event) + "\n"));
      // Earlier turns are sent as plain text; each turn re-reads the data it needs.
      const messages: Anthropic.Beta.BetaMessageParam[] = parsed.messages.map((m) => ({ role: m.role, content: m.content }));
      const usage = { input_tokens: 0, output_tokens: 0 };
      let model = MODEL;
      let jsonRetries = 0;

      try {
        for (let round = 0; ; round++) {
          if (round > MAX_TOOL_ROUNDS) {
            send({ type: "text", delta: "\n\nI stopped after several rounds of data lookups without finishing. Try a narrower question." });
            break;
          }
          const stream = client.beta.messages.stream(
            {
              model: MODEL,
              max_tokens: 16_000,
              system: systemPrompt(asOf),
              tools: TOOL_DEFINITIONS,
              messages,
              thinking: { type: "adaptive" },
              output_config: { effort: "medium" },
              betas: ["server-side-fallback-2026-07-01"],
              fallbacks: "default",
            },
            { signal: request.signal },
          );
          stream.on("text", (delta) => send({ type: "text", delta }));

          let message: Anthropic.Beta.BetaMessage;
          try {
            message = await stream.finalMessage();
            jsonRetries = 0;
          } catch (err) {
            // A tool input that could not be parsed, or a dropped connection, is re-tried; API errors are not.
            if (err instanceof Anthropic.APIError || request.signal.aborted || jsonRetries++ >= 2) throw err;
            continue;
          }
          usage.input_tokens += message.usage.input_tokens;
          usage.output_tokens += message.usage.output_tokens;
          model = message.model;

          if (message.stop_reason === "refusal") {
            send({ type: "text", delta: "\n\nI can't help with that request." });
            break;
          }
          if (message.stop_reason === "pause_turn") {
            messages.push({ role: "assistant", content: message.content });
            continue;
          }
          const calls = message.content.filter((b): b is Anthropic.Beta.BetaToolUseBlock => b.type === "tool_use");
          if (message.stop_reason !== "tool_use" || calls.length === 0) {
            if (message.stop_reason === "max_tokens") send({ type: "text", delta: "\n\n(The answer was cut off because it was too long.)" });
            break;
          }

          // The whole assistant turn goes back unchanged (thinking blocks included).
          messages.push({ role: "assistant", content: message.content });
          send({ type: "status", message: `Looking up ${calls.map((c) => c.name.replace(/_/g, " ")).join(", ")}…` });

          const results = await Promise.all(
            calls.map(async (call): Promise<Anthropic.Beta.BetaToolResultBlockParam> => {
              const started = Date.now();
              const spec = TOOLS[call.name];
              const fail = (msg: string): Anthropic.Beta.BetaToolResultBlockParam => {
                send({ type: "tool", id: call.id, name: call.name, input: call.input, ok: false, result: msg, ms: Date.now() - started });
                return { type: "tool_result", tool_use_id: call.id, is_error: true, content: msg };
              };
              if (!spec) return fail(`Unknown tool ${call.name}.`);
              const input = spec.input.safeParse(call.input);
              if (!input.success) return fail(`Invalid input: ${input.error.issues.map((i) => `${i.path.join(".") || "input"} ${i.message}`).join("; ")}`);
              try {
                const result = await spec.run(tables, input.data as never, asOf);
                send({ type: "tool", id: call.id, name: call.name, input: input.data, ok: true, result, ms: Date.now() - started });
                let text = JSON.stringify(result);
                if (text.length > MAX_TOOL_RESULT_CHARS) text = text.slice(0, MAX_TOOL_RESULT_CHARS) + '..."(result truncated)"';
                return { type: "tool_result", tool_use_id: call.id, content: text };
              } catch (err) {
                if (err instanceof InputError) return fail(err.message);
                if (err instanceof DataError) return fail(err.message);
                return fail("The tool failed while reading the data.");
              }
            }),
          );
          // All results go back in one user message.
          messages.push({ role: "user", content: results });
        }
        send({ type: "done", asOf, model, usage });
      } catch (err) {
        if (!request.signal.aborted) send({ type: "error", message: errorMessage(err) });
      } finally {
        controller.close();
      }
    },
  });

  return new Response(body, {
    headers: { "Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" },
  });
}
