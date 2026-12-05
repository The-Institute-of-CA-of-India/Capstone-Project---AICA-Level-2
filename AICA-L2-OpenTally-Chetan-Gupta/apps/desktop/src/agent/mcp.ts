/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * MCP client: stdio child process ya HTTP POST par JSON-RPC 2.0. initialize -> tools/list ->
 * tools/call. Har request ka timeout hai aur process crash/timeout typed error deta hai — chat
 * turn isse sirf ek failed tool observation ke roop me dekhta hai, hang nahi hota.
 */
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { createInterface, type Interface } from "node:readline";
import type { JsonSchema, JsonSchemaProperty, McpConnection, McpServerConfig, McpToolInfo } from "./types.js";
import { AgentError } from "./config.js";

const PROTOCOL_VERSION = "2024-11-05";
const REQUEST_TIMEOUT_MS = 20_000;
const CLIENT_INFO = { name: "OpenTally", version: "0.1.0" };

export async function connectMcp(config: McpServerConfig): Promise<McpConnection> {
  const connection = config.transport === "stdio" ? new StdioConnection(config) : new HttpConnection(config);
  try {
    await connection.start();
    return connection;
  } catch (error) {
    connection.close();
    throw error;
  }
}

// ---------- stdio ----------

class StdioConnection implements McpConnection {
  private child: ChildProcessWithoutNullStreams | undefined;
  private reader: Interface | undefined;
  private nextId = 1;
  private readonly pending = new Map<number, { resolve: (value: unknown) => void; reject: (error: Error) => void; timer: NodeJS.Timeout }>();
  private tools: McpToolInfo[] = [];
  private stderrTail = "";
  private exited = false;

  constructor(private readonly config: McpServerConfig) {}

  async start(): Promise<void> {
    const command = this.config.command;
    if (command === undefined || command.trim() === "") {
      throw new AgentError("mcp.config", `MCP server ${this.config.name} has no command`);
    }
    const child = spawn(command, this.config.args ?? [], {
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true,
      env: { ...process.env, ...headersToEnv(this.config.headers) },
    });
    this.child = child;

    child.on("error", (error) => {
      this.failAll(new AgentError("mcp.spawn", `cannot start ${command}: ${error.message}`));
    });
    child.on("exit", (code) => {
      this.exited = true;
      this.failAll(new AgentError("mcp.exit", `${this.config.name} exited with code ${code ?? "unknown"}${this.stderrTail}`));
    });
    child.stderr.on("data", (chunk: Buffer) => {
      // Sirf tail rakhte hain: server ka noisy log error message ko dhak na sake.
      this.stderrTail = `${this.stderrTail}${chunk.toString("utf8")}`.slice(-400);
    });

    const reader = createInterface({ input: child.stdout });
    this.reader = reader;
    reader.on("line", (line) => this.onLine(line));

    await this.request("initialize", {
      protocolVersion: PROTOCOL_VERSION,
      capabilities: {},
      clientInfo: CLIENT_INFO,
    });
    this.notify("notifications/initialized", {});
    await this.reloadTools();
  }

  private onLine(line: string): void {
    const text = line.trim();
    if (text === "") return;
    let message: unknown;
    try {
      message = JSON.parse(text);
    } catch {
      // Kuch servers stdout par log likhte hain; JSON-RPC nahi hai to ignore, par stderr me tail rahe.
      return;
    }
    if (typeof message !== "object" || message === null) return;
    const typed = message as { id?: unknown; result?: unknown; error?: { message?: unknown; code?: unknown } };
    if (typeof typed.id !== "number") return;
    const slot = this.pending.get(typed.id);
    if (slot === undefined) return;
    this.pending.delete(typed.id);
    clearTimeout(slot.timer);
    if (typed.error !== undefined) {
      slot.reject(new AgentError("mcp.rpc", `${this.config.name}: ${String(typed.error.message ?? `error ${String(typed.error.code)}`)}`));
      return;
    }
    slot.resolve(typed.result);
  }

  private send(payload: unknown): void {
    if (this.child === undefined || this.exited) throw new AgentError("mcp.exit", `${this.config.name} is not running`);
    this.child.stdin.write(`${JSON.stringify(payload)}\n`);
  }

  private request(method: string, params: unknown, timeoutMs = REQUEST_TIMEOUT_MS): Promise<unknown> {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new AgentError("mcp.timeout", `${this.config.name} did not answer ${method} within ${timeoutMs / 1000}s`));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      try {
        this.send({ jsonrpc: "2.0", id, method, params });
      } catch (error) {
        clearTimeout(timer);
        this.pending.delete(id);
        reject(error instanceof Error ? error : new Error(String(error)));
      }
    });
  }

  private notify(method: string, params: unknown): void {
    this.send({ jsonrpc: "2.0", method, params });
  }

  private async reloadTools(): Promise<void> {
    const result = await this.request("tools/list", {});
    this.tools = parseTools(result);
  }

  private failAll(error: Error): void {
    for (const [id, slot] of this.pending) {
      clearTimeout(slot.timer);
      slot.reject(error);
      this.pending.delete(id);
    }
  }

  listTools(): McpToolInfo[] {
    return [...this.tools];
  }

  async callTool(name: string, args: Record<string, unknown>): Promise<string> {
    const result = await this.request("tools/call", { name, arguments: args });
    return toolResultText(result, this.config.name);
  }

  close(): void {
    this.failAll(new AgentError("mcp.closed", `${this.config.name} connection closed`));
    this.reader?.close();
    if (this.child !== undefined && !this.exited) this.child.kill();
    this.exited = true;
  }
}

// ---------- HTTP ----------

class HttpConnection implements McpConnection {
  private nextId = 1;
  private tools: McpToolInfo[] = [];

  constructor(private readonly config: McpServerConfig) {}

  async start(): Promise<void> {
    const url = this.config.url;
    if (url === undefined || url.trim() === "") throw new AgentError("mcp.config", `MCP server ${this.config.name} has no URL`);
    await this.request("initialize", { protocolVersion: PROTOCOL_VERSION, capabilities: {}, clientInfo: CLIENT_INFO });
    await this.request("notifications/initialized", {});
    const result = await this.request("tools/list", {});
    this.tools = parseTools(result);
  }

  private async request(method: string, params: unknown): Promise<unknown> {
    const url = this.config.url;
    if (url === undefined) throw new AgentError("mcp.config", `${this.config.name} has no URL`);
    let response: Response;
    try {
      response = await fetch(url, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          accept: "application/json",
          ...(this.config.headers ?? {}),
        },
        body: JSON.stringify({ jsonrpc: "2.0", id: this.nextId++, method, params }),
        signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
      });
    } catch (error) {
      throw new AgentError("mcp.network", `${this.config.name} could not reach ${url}: ${messageOf(error)}`);
    }
    const text = await response.text();
    if (!response.ok) throw new AgentError("mcp.http", `${this.config.name} returned HTTP ${response.status}`);
    let body: unknown;
    try {
      body = JSON.parse(text);
    } catch {
      throw new AgentError("mcp.response", `${this.config.name} returned non-JSON (streaming MCP is not supported)`);
    }
    if (typeof body !== "object" || body === null) throw new AgentError("mcp.response", `${this.config.name} returned an invalid envelope`);
    const typed = body as { result?: unknown; error?: { message?: unknown } };
    if (typed.error !== undefined) throw new AgentError("mcp.rpc", `${this.config.name}: ${String(typed.error.message ?? "RPC error")}`);
    return typed.result;
  }

  listTools(): McpToolInfo[] {
    return [...this.tools];
  }

  async callTool(name: string, args: Record<string, unknown>): Promise<string> {
    const result = await this.request("tools/call", { name, arguments: args });
    return toolResultText(result, this.config.name);
  }

  close(): void {
    // HTTP transport stateless hai; band karne ke liye kuch nahi.
  }
}

// ---------- shared parsing ----------

function parseTools(result: unknown): McpToolInfo[] {
  if (typeof result !== "object" || result === null) return [];
  const tools = (result as { tools?: unknown }).tools;
  if (!Array.isArray(tools)) return [];
  return tools
    .map((entry): McpToolInfo | undefined => {
      if (typeof entry !== "object" || entry === null) return undefined;
      const raw = entry as { name?: unknown; description?: unknown; inputSchema?: unknown };
      if (typeof raw.name !== "string" || raw.name === "") return undefined;
      return {
        name: raw.name,
        description: typeof raw.description === "string" ? raw.description : "",
        parameters: normalizeSchema(raw.inputSchema),
      };
    })
    .filter((tool): tool is McpToolInfo => tool !== undefined);
}

function normalizeSchema(value: unknown): JsonSchema {
  const fallback: JsonSchema = { type: "object", properties: {}, additionalProperties: true };
  if (typeof value !== "object" || value === null) return fallback;
  const raw = value as { properties?: unknown; required?: unknown; additionalProperties?: unknown };
  const properties: Record<string, JsonSchemaProperty> = {};
  if (typeof raw.properties === "object" && raw.properties !== null) {
    for (const [key, prop] of Object.entries(raw.properties as Record<string, unknown>)) {
      properties[key] = normalizeProperty(prop);
    }
  }
  const required = Array.isArray(raw.required) ? raw.required.filter((item): item is string => typeof item === "string") : [];
  return {
    type: "object",
    properties,
    ...(required.length > 0 ? { required } : {}),
    additionalProperties: raw.additionalProperties !== false,
  };
}

function normalizeProperty(value: unknown): JsonSchemaProperty {
  if (typeof value !== "object" || value === null) return { type: "string" };
  const raw = value as { type?: unknown; description?: unknown; enum?: unknown; items?: unknown };
  const allowed = ["string", "number", "integer", "boolean", "object", "array"] as const;
  const type = allowed.find((candidate) => candidate === raw.type) ?? "string";
  const property: JsonSchemaProperty = { type };
  if (typeof raw.description === "string") property.description = raw.description;
  if (Array.isArray(raw.enum)) property.enum = raw.enum.filter((item): item is string => typeof item === "string");
  if (raw.items !== undefined) property.items = normalizeProperty(raw.items);
  return property;
}

function toolResultText(result: unknown, serverName: string): string {
  if (typeof result !== "object" || result === null) return "";
  const typed = result as { content?: unknown; isError?: unknown };
  const parts: string[] = [];
  if (Array.isArray(typed.content)) {
    for (const block of typed.content) {
      if (typeof block === "object" && block !== null && (block as { type?: unknown }).type === "text") {
        const text = (block as { text?: unknown }).text;
        if (typeof text === "string") parts.push(text);
      }
    }
  }
  const text = parts.join("\n");
  if (typed.isError === true) throw new AgentError("mcp.tool", `${serverName}: ${text || "tool failed"}`);
  return text;
}

/** MCP headers ko env me daalna galat hoga; par kuch stdio servers config env maangte hain. */
function headersToEnv(headers: Record<string, string> | undefined): Record<string, string> {
  const env: Record<string, string> = {};
  for (const [key, value] of Object.entries(headers ?? {})) {
    // Sirf safe env-style keys; header names me dash ho sakta hai to uppercase underscore.
    env[key.toUpperCase().replace(/[^A-Z0-9_]/g, "_")] = value;
  }
  return env;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
