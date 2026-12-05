/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Agent loop: model ko tools dete hain, woh tool calls maangta hai, hum unhe asli registry par
 * chalate hain aur observation wapas bhejte hain — jab tak final text na aaye. Step cap aur
 * observation cap isliye ki ek model infinite loop ya giant output se app ko block na kare.
 */
import type { ConversationMessage, LlmClient, LlmMessage, ToolCall, ToolSpec, ToolTrace } from "./types.js";

export const MAX_STEPS = 6;
const MAX_OBSERVATION_CHARS = 12_000;
const MAX_TOOL_NAME_CHARS = 64;

export interface AgentTurnResult {
  reply: string;
  traces: ToolTrace[];
  messages: ConversationMessage[];
}

export interface ExecuteTool {
  (name: string, args: unknown): Promise<string>;
}

export interface RunTurnOptions {
  llm: LlmClient;
  tools: ToolSpec[];
  execute: ExecuteTool;
  system: string;
  history?: ConversationMessage[];
  maxSteps?: number;
}

export async function runAgentTurn(prompt: string, options: RunTurnOptions): Promise<AgentTurnResult> {
  const maxSteps = options.maxSteps ?? MAX_STEPS;
  const messages: ConversationMessage[] = [
    { role: "system", content: options.system },
    ...(options.history ?? []).slice(-24),
    { role: "user", content: prompt },
  ];
  const traces: ToolTrace[] = [];

  for (let step = 0; step < maxSteps; step += 1) {
    const reply = await options.llm.chat(messages, options.tools);
    if (reply.toolCalls.length === 0) {
      const assistant: LlmMessage = { role: "assistant", content: reply.content };
      messages.push(assistant);
      return {
        reply: reply.content.trim() === "" ? "(the model returned an empty reply)" : reply.content,
        traces,
        messages,
      };
    }

    messages.push({ role: "assistant", content: reply.content, toolCalls: reply.toolCalls });
    for (const call of reply.toolCalls) {
      const started = Date.now();
      let content: string;
      let ok = true;
      try {
        content = await options.execute(call.name, parseArgs(call));
      } catch (error) {
        ok = false;
        content = `tool failed: ${error instanceof Error ? error.message : String(error)}`;
      }
      const clipped = clip(content, MAX_OBSERVATION_CHARS);
      messages.push({ role: "tool", toolCallId: call.id, name: call.name, content: clipped });
      traces.push({ name: call.name, ok, ms: Date.now() - started, summary: summarize(clipped) });
    }
  }

  // Cap hit: model ko batate hain, aur jo tak mila woh return — chup-chaap adhoora jawab nahi.
  const note = `Stopped after ${maxSteps} tool steps. Ask again to continue.`;
  messages.push({ role: "assistant", content: note });
  return { reply: note, traces, messages };
}

function parseArgs(call: ToolCall): unknown {
  if (call.arguments.trim() === "") return {};
  try {
    return JSON.parse(call.arguments) as unknown;
  } catch {
    throw new Error(`arguments for ${call.name} are not valid JSON`);
  }
}

export function safeToolName(name: string): string {
  const cleaned = name.replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, MAX_TOOL_NAME_CHARS);
  return cleaned === "" ? "tool" : cleaned;
}

function clip(text: string, max: number): string {
  return text.length <= max ? text : `${text.slice(0, max)}\n…[truncated ${text.length - max} chars]`;
}

function summarize(text: string): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > 160 ? `${clean.slice(0, 160)}…` : clean;
}
