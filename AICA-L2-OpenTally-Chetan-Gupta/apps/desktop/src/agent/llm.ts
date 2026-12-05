/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * BYOK LLM client: OpenAI-compatible aur Anthropic-compatible dono ek hi contract par. Yahan koi
 * mock nahi — fetch asli endpoint par jata hai, timeout lagta hai, aur HTTP error typed code ke
 * saath aata hai. UI model list aur latency isi client se dikhata hai.
 */
import type {
  ConversationMessage,
  JsonSchema,
  LlmClient,
  LlmConfig,
  LlmReply,
  ProviderId,
  ToolCall,
  ToolSpec,
} from "./types.js";
import { AgentError } from "./config.js";

const DEFAULT_TIMEOUT_MS = 30_000;
const ANTHROPIC_VERSION = "2023-06-01";

type FetchLike = typeof fetch;

export interface LlmClientOptions {
  fetchImpl?: FetchLike | undefined;
  timeoutMs?: number | undefined;
  /** Anonymous, stable install hash; sirf tab bheja jata hai jab provider maange. */
  safetyIdentifier?: (() => string) | undefined;
}

export function createLlmClient(config: LlmConfig, options: LlmClientOptions = {}): LlmClient {
  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const urls = endpoints(config.provider, config.baseUrl);

  const call = async (url: string, init: RequestInit, label: string): Promise<unknown> => {
    const signal = AbortSignal.timeout(timeoutMs);
    let response: Response;
    try {
      response = await fetchImpl(url, { ...init, signal });
    } catch (error) {
      const reason = error instanceof Error ? error.message : String(error);
      throw new AgentError("llm.network", `${label} could not reach ${url}: ${reason}`);
    }
    const text = await response.text();
    if (!response.ok) {
      throw new AgentError("llm.http", `${label} returned HTTP ${response.status}: ${snippet(text)}`);
    }
    if (text.trim() === "") return {};
    try {
      return JSON.parse(text) as unknown;
    } catch {
      throw new AgentError("llm.response", `${label} returned non-JSON: ${snippet(text)}`);
    }
  };

  const headers = (): Record<string, string> =>
    config.provider === "openai"
      ? { "content-type": "application/json", authorization: `Bearer ${config.apiKey}` }
      : {
          "content-type": "application/json",
          "x-api-key": config.apiKey,
          "anthropic-version": ANTHROPIC_VERSION,
        };

  // Kuch OpenAI-compatible providers ye field maangte hain aur kuch anjaan field reject karte hain,
  // isliye pehle bina iske bhejo; provider naam le tabhi jodo aur yaad rakho.
  let identify = false;
  const completion = async (payload: Record<string, unknown>): Promise<unknown> => {
    const send = (): Promise<unknown> =>
      call(
        urls.chat,
        {
          method: "POST",
          headers: headers(),
          body: JSON.stringify(
            identify && options.safetyIdentifier !== undefined
              ? { ...payload, safety_identifier: options.safetyIdentifier() }
              : payload,
          ),
        },
        "chat completion",
      );
    try {
      return await send();
    } catch (error) {
      const asked = error instanceof AgentError && error.code === "llm.http" && error.message.includes("safety_identifier");
      if (!asked || identify || options.safetyIdentifier === undefined) throw error;
      identify = true;
      return send();
    }
  };

  return {
    async listModels(): Promise<string[]> {
      const body = await call(urls.models, { method: "GET", headers: headers() }, "model list");
      return parseModelList(body);
    },

    async chat(messages: ConversationMessage[], tools: ToolSpec[]): Promise<LlmReply> {
      if (config.provider === "openai") {
        const body = await completion({
          model: config.model,
          messages: toOpenAiMessages(messages),
          ...(tools.length > 0
            ? {
                tools: tools.map((tool) => ({
                  type: "function",
                  function: { name: tool.name, description: tool.description, parameters: tool.parameters },
                })),
                tool_choice: "auto",
              }
            : {}),
        });
        return parseOpenAiReply(body);
      }

      const { system, converted } = toAnthropicMessages(messages);
      const body = await call(
        urls.chat,
        {
          method: "POST",
          headers: headers(),
          body: JSON.stringify({
            model: config.model,
            max_tokens: 1024,
            ...(system === "" ? {} : { system }),
            messages: converted,
            ...(tools.length > 0
              ? {
                  tools: tools.map((tool) => ({
                    name: tool.name,
                    description: tool.description,
                    input_schema: tool.parameters,
                  })),
                }
              : {}),
          }),
        },
        "messages",
      );
      return parseAnthropicReply(body);
    },
  };
}

export function endpoints(provider: ProviderId, baseUrl: string): { models: string; chat: string } {
  const raw = baseUrl.trim().replace(/\/+$/, "");
  if (raw === "") throw new AgentError("agent.config", "base URL cannot be blank");
  const base = /\/v\d+$/.test(raw) ? raw : `${raw}/v1`;
  return provider === "openai"
    ? { models: `${base}/models`, chat: `${base}/chat/completions` }
    : { models: `${base}/models`, chat: `${base}/messages` };
}

function parseModelList(body: unknown): string[] {
  if (typeof body !== "object" || body === null) return [];
  const data = (body as { data?: unknown }).data;
  if (!Array.isArray(data)) return [];
  const ids = data
    .map((entry) => (typeof entry === "object" && entry !== null ? (entry as { id?: unknown }).id : undefined))
    .filter((id): id is string => typeof id === "string" && id !== "");
  return [...new Set(ids)].sort((a, b) => a.localeCompare(b));
}

interface OpenAiToolCall {
  id?: unknown;
  function?: { name?: unknown; arguments?: unknown };
}

function parseOpenAiReply(body: unknown): LlmReply {
  const choice = Array.isArray((body as { choices?: unknown }).choices)
    ? ((body as { choices: unknown[] }).choices[0] as unknown)
    : undefined;
  if (typeof choice !== "object" || choice === null) {
    throw new AgentError("llm.response", "chat completion had no choices");
  }
  const message = (choice as { message?: unknown }).message;
  if (typeof message !== "object" || message === null) {
    throw new AgentError("llm.response", "chat completion had no message");
  }
  const content = (message as { content?: unknown }).content;
  const rawCalls = (message as { tool_calls?: unknown }).tool_calls;
  const toolCalls: ToolCall[] = Array.isArray(rawCalls)
    ? rawCalls.map((entry, index) => {
        const call = entry as OpenAiToolCall;
        const name = call.function?.name;
        return {
          id: typeof call.id === "string" && call.id !== "" ? call.id : `call_${index}`,
          name: typeof name === "string" ? name : "",
          arguments: typeof call.function?.arguments === "string" ? call.function.arguments : "{}",
        };
      })
    : [];
  return {
    content: typeof content === "string" ? content : "",
    toolCalls: toolCalls.filter((call) => call.name !== ""),
  };
}

function parseAnthropicReply(body: unknown): LlmReply {
  const content = (body as { content?: unknown }).content;
  if (!Array.isArray(content)) throw new AgentError("llm.response", "messages response had no content blocks");
  let text = "";
  const toolCalls: ToolCall[] = [];
  content.forEach((block, index) => {
    if (typeof block !== "object" || block === null) return;
    const typed = block as { type?: unknown; text?: unknown; id?: unknown; name?: unknown; input?: unknown };
    if (typed.type === "text" && typeof typed.text === "string") text += typed.text;
    if (typed.type === "tool_use" && typeof typed.name === "string") {
      toolCalls.push({
        id: typeof typed.id === "string" && typed.id !== "" ? typed.id : `toolu_${index}`,
        name: typed.name,
        arguments: JSON.stringify(typed.input ?? {}),
      });
    }
  });
  return { content: text, toolCalls };
}

function toOpenAiMessages(messages: ConversationMessage[]): unknown[] {
  return messages.map((message) => {
    if (message.role === "tool") {
      return { role: "tool", tool_call_id: message.toolCallId, content: message.content };
    }
    if (message.role === "assistant") {
      return {
        role: "assistant",
        content: message.content,
        ...(message.toolCalls !== undefined && message.toolCalls.length > 0
          ? {
              tool_calls: message.toolCalls.map((call) => ({
                id: call.id,
                type: "function",
                function: { name: call.name, arguments: call.arguments },
              })),
            }
          : {}),
      };
    }
    return { role: message.role, content: message.content };
  });
}

interface AnthropicBlock {
  type: string;
  [key: string]: unknown;
}

function toAnthropicMessages(messages: ConversationMessage[]): {
  system: string;
  converted: { role: "user" | "assistant"; content: string | AnthropicBlock[] }[];
} {
  const system = messages
    .filter((message) => message.role === "system")
    .map((message) => message.content)
    .join("\n\n");
  const converted: { role: "user" | "assistant"; content: string | AnthropicBlock[] }[] = [];
  let lastWasToolResult = false;

  for (const message of messages) {
    if (message.role === "system") continue;
    if (message.role === "tool") {
      const block: AnthropicBlock = { type: "tool_result", tool_use_id: message.toolCallId, content: message.content };
      const last = converted[converted.length - 1];
      if (lastWasToolResult && last?.role === "user" && Array.isArray(last.content)) {
        last.content.push(block);
      } else {
        converted.push({ role: "user", content: [block] });
      }
      lastWasToolResult = true;
      continue;
    }
    lastWasToolResult = false;
    if (message.role === "assistant") {
      const blocks: AnthropicBlock[] = [];
      if (message.content !== "") blocks.push({ type: "text", text: message.content });
      for (const call of message.toolCalls ?? []) {
        blocks.push({ type: "tool_use", id: call.id, name: call.name, input: safeJson(call.arguments) });
      }
      converted.push({ role: "assistant", content: blocks.length > 0 ? blocks : message.content });
      continue;
    }
    converted.push({ role: "user", content: message.content });
  }
  return { system, converted };
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return {};
  }
}

function snippet(text: string): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > 300 ? `${clean.slice(0, 300)}…` : clean || "(empty body)";
}

export type { JsonSchema };
