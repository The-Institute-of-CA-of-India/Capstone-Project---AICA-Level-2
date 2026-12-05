/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Agent harness ke shared contracts. Renderer, main process aur tests sab inhi types par baat karte
 * hain — isliye UI ko pata nahi hota ki chat offline planner se aaya hai ya live model se.
 */
export type ProviderId = "openai" | "anthropic";

/** Live connection ke liye chahiye values; apiKey kabhi disk par plain nahi jata. */
export interface LlmConfig {
  provider: ProviderId;
  baseUrl: string;
  model: string;
  apiKey: string;
}

export interface StoredLlmConfig {
  provider: ProviderId;
  baseUrl: string;
  model: string;
  /** safeStorage se encrypt hui key (base64). Cipher na ho to field hi nahi hota. */
  apiKeyEnc?: string;
  models?: string[];
}

export type McpTransport = "stdio" | "http";

export interface McpServerConfig {
  id: string;
  name: string;
  transport: McpTransport;
  command?: string;
  args?: string[];
  url?: string;
  headers?: Record<string, string>;
  enabled: boolean;
}

export interface AgentConfigFile {
  llm?: StoredLlmConfig;
  /** Random per-install id; provider ko sirf iska hash jata hai, koi personal data nahi. */
  installId?: string;
  mcp: McpServerConfig[];
}

/** Electron safeStorage ka chhota interface; tests ek fake cipher dete hain. */
export interface Cipher {
  encrypt(text: string): string;
  decrypt(payload: string): string;
}

export interface JsonSchemaProperty {
  type: "string" | "number" | "integer" | "boolean" | "object" | "array";
  description?: string;
  enum?: string[];
  items?: JsonSchemaProperty;
  properties?: Record<string, JsonSchemaProperty>;
  required?: string[];
}

export interface JsonSchema {
  type: "object";
  properties: Record<string, JsonSchemaProperty>;
  required?: string[];
  additionalProperties?: boolean;
}

export interface ToolSpec {
  name: string;
  description: string;
  parameters: JsonSchema;
}

export interface ToolCall {
  id: string;
  name: string;
  arguments: string;
}

export interface LlmMessage {
  role: "system" | "user" | "assistant";
  content: string;
  toolCalls?: ToolCall[];
}

export interface ToolMessage {
  role: "tool";
  toolCallId: string;
  name: string;
  content: string;
}

export type ConversationMessage = LlmMessage | ToolMessage;

export interface LlmReply {
  content: string;
  toolCalls: ToolCall[];
}

export interface LlmClient {
  listModels(): Promise<string[]>;
  chat(messages: ConversationMessage[], tools: ToolSpec[]): Promise<LlmReply>;
}

export interface McpToolInfo {
  name: string;
  description: string;
  parameters: JsonSchema;
}

export interface McpConnection {
  listTools(): McpToolInfo[];
  callTool(name: string, args: Record<string, unknown>): Promise<string>;
  close(): void;
}

export interface McpServerStatus {
  id: string;
  name: string;
  transport: McpTransport;
  enabled: boolean;
  connected: boolean;
  toolCount: number;
  error?: string;
}

export interface AgentStatus {
  state: "disconnected" | "connected";
  provider?: ProviderId;
  model?: string;
  baseUrl?: string;
  latencyMs?: number;
  apiKeySaved: boolean;
  models: string[];
  mcp: McpServerStatus[];
  toolCount: number;
  note?: string;
  /** `.env` se defaults mile hain: UI sirf base URL dekhta hai, key kabhi nahi. */
  env?: { baseUrl: string };
}

/** AI ke ek write ka insaani bayan; user isi ko dekh kar haan ya na karta hai. */
export interface ApprovalRequest {
  action: string;
  company: string;
  title: string;
  lines: string[];
  raw: string;
}

export interface ToolTrace {
  name: string;
  ok: boolean;
  ms: number;
  summary: string;
}

export interface ChatResult {
  reply: string;
  mode: "ai" | "offline";
  traces: ToolTrace[];
  tools: string[];
}
