/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * IPC contract: renderer sirf action registry aur agent bridge se baat karta hai. Agent calls bhi
 * envelope me aate hain, isliye UI ko Electron ke wrapped error strings parse nahi karne padte.
 */
import type { ActionInfo, ActionResult } from "./actions/registry.js";
import type {
  AgentStatus,
  ApprovalRequest,
  ChatResult,
  McpServerStatus,
  ProviderId,
} from "./agent/types.js";

export const INVOKE_CHANNEL = "opentally:invoke";
export const LIST_CHANNEL = "opentally:list";
export const READY_CHANNEL = "opentally:ready";

export const AGENT_CHANNELS = {
  status: "opentally:agent:status",
  discover: "opentally:agent:discover",
  connect: "opentally:agent:connect",
  disconnect: "opentally:agent:disconnect",
  chat: "opentally:agent:chat",
  mcpList: "opentally:agent:mcp:list",
  mcpUpsert: "opentally:agent:mcp:upsert",
  mcpRemove: "opentally:agent:mcp:remove",
  mcpTest: "opentally:agent:mcp:test",
  mcpToggle: "opentally:agent:mcp:toggle",
  /** Main -> renderer push: agent ne screen badalne ko kaha. */
  navigate: "opentally:agent:navigate",
  /** Main -> renderer: AI ka write approval maang raha hai; jawab `respond` par aata hai. */
  approval: "opentally:agent:approval",
  respond: "opentally:agent:approval:respond",
} as const;

export interface ActionRequest {
  action: string;
  input?: unknown;
}

export function isActionRequest(value: unknown): value is ActionRequest {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return typeof candidate.action === "string" && candidate.action.length > 0;
}

export type AgentEnvelope<T> =
  | { ok: true; data: T }
  | { ok: false; error: { code: string; message: string } };

export interface DiscoverInput {
  provider: ProviderId;
  baseUrl: string;
  apiKey?: string;
}

export interface McpUpsertInput {
  id: string;
  name: string;
  transport: "stdio" | "http";
  command?: string;
  args?: string[];
  url?: string;
  headers?: Record<string, string>;
  enabled?: boolean;
}

export type ApprovalPrompt = ApprovalRequest & { id: string };

export interface AgentBridge {
  status(): Promise<AgentEnvelope<AgentStatus>>;
  discover(input: DiscoverInput): Promise<AgentEnvelope<{ models: string[]; status: AgentStatus }>>;
  connect(model: string): Promise<AgentEnvelope<AgentStatus>>;
  disconnect(): Promise<AgentEnvelope<null>>;
  chat(prompt: string, view?: string): Promise<AgentEnvelope<ChatResult>>;
  mcpList(): Promise<AgentEnvelope<McpServerStatus[]>>;
  mcpUpsert(input: McpUpsertInput): Promise<AgentEnvelope<McpServerStatus>>;
  mcpRemove(id: string): Promise<AgentEnvelope<boolean>>;
  mcpTest(id: string): Promise<AgentEnvelope<McpServerStatus>>;
  mcpToggle(id: string, enabled: boolean): Promise<AgentEnvelope<McpServerStatus>>;
  /** Agent ke navigate push ko subscribe karta hai; unsubscribe return hota hai. */
  onNavigate(handler: (screen: string) => void): () => void;
  onApproval(handler: (prompt: ApprovalPrompt) => void): () => void;
  respondApproval(id: string, approved: boolean): Promise<void>;
}

/** Preload contextBridge par yahi shape expose hota hai. */
export interface OpenTallyBridge {
  invoke(action: string, input?: unknown): Promise<ActionResult>;
  list(): Promise<ActionInfo[]>;
  ready(): void;
  agent: AgentBridge;
}
