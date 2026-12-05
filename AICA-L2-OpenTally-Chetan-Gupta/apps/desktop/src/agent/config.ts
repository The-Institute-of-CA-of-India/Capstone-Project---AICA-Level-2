/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Agent config store: provider/base/model aur MCP servers ek JSON file me. API key sirf encrypt
 * hokar likhi jati hai; cipher na mile to key memory me rehti hai aur status saaf batata hai.
 */
import { createHash, randomUUID } from "node:crypto";
import { existsSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { mkdirSync } from "node:fs";
import { sameBaseUrl } from "./env.js";
import type { AgentConfigFile, Cipher, LlmConfig, McpServerConfig, ProviderId, StoredLlmConfig } from "./types.js";

export class AgentError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = "AgentError";
    this.code = code;
  }
}

const PROVIDERS: readonly ProviderId[] = ["openai", "anthropic"];

export interface AgentConfigStoreOptions {
  filePath: string;
  cipher?: Cipher | undefined;
}

export class AgentConfigStore {
  private data: AgentConfigFile = { mcp: [] };
  private loaded = false;
  /** Key jo disk par encrypt nahi ho sakti (no cipher) — sirf is process ki memory me. */
  private volatileKey: string | undefined;

  constructor(private readonly options: AgentConfigStoreOptions) {}

  load(): AgentConfigFile {
    if (this.loaded) return this.data;
    const path = this.options.filePath;
    if (!existsSync(path)) {
      this.data = { mcp: [] };
      this.loaded = true;
      return this.data;
    }
    let parsed: unknown;
    try {
      parsed = JSON.parse(readFileSync(path, "utf8"));
    } catch (error) {
      throw new AgentError("agent.config", `cannot read ${path}: ${messageOf(error)}`);
    }
    this.data = normalizeFile(parsed);
    this.loaded = true;
    return this.data;
  }

  private persist(): void {
    const path = this.options.filePath;
    mkdirSync(dirname(path), { recursive: true });
    // Temp file + rename: aadha likha config agla start corrupt na kare.
    const temp = join(dirname(path), `.${Date.now()}-agent.json`);
    writeFileSync(temp, `${JSON.stringify(this.data, null, 2)}\n`, "utf8");
    renameSync(temp, path);
  }

  /** Install ki pehchan ke bina stable hash: pehli zaroorat par banta hai, phir wahi rehta hai. */
  safetyIdentifier(): string {
    this.load();
    if (this.data.installId === undefined) {
      this.data.installId = randomUUID();
      this.persist();
    }
    return createHash("sha256").update(this.data.installId).digest("hex");
  }

  llm(): StoredLlmConfig | undefined {
    return this.load().llm;
  }

  setLlm(input: { provider: ProviderId; baseUrl: string; apiKey: string; model?: string }): void {
    const previous = this.load().llm;
    const apiKey = input.apiKey.trim();
    // Key apne base URL se bandhi hai: URL badla aur nayi key nahi di to purani key bhool jao.
    const moved = previous !== undefined && !sameBaseUrl(previous.baseUrl, input.baseUrl);
    if (moved && apiKey === "") this.volatileKey = undefined;
    const encrypted = this.options.cipher !== undefined && apiKey !== "" ? this.options.cipher.encrypt(apiKey) : undefined;
    const next: StoredLlmConfig = {
      provider: input.provider,
      baseUrl: input.baseUrl.trim(),
      model: input.model ?? previous?.model ?? "",
    };
    if (encrypted !== undefined) next.apiKeyEnc = encrypted;
    else if (!moved && previous?.apiKeyEnc !== undefined && apiKey === "" && this.volatileKey === undefined) {
      // Key badalne ke liye khaali chhodi gayi: purani key hi rakho.
      next.apiKeyEnc = previous.apiKeyEnc;
    }
    if (previous?.models !== undefined) next.models = previous.models;
    this.volatileKey = apiKey === "" ? this.volatileKey : apiKey;
    this.data.llm = next;
    this.persist();
  }

  setModels(models: string[]): void {
    this.load();
    if (this.data.llm === undefined) throw new AgentError("agent.config", "configure a provider before listing models");
    this.data.llm.models = [...models];
    this.persist();
  }

  setModel(model: string): void {
    this.load();
    if (this.data.llm === undefined) throw new AgentError("agent.config", "configure a provider first");
    this.data.llm.model = model;
    this.persist();
  }

  /** Configured credentials, decrypt karke. Key na ho to undefined. */
  credentials(): LlmConfig | undefined {
    const stored = this.load().llm;
    if (stored === undefined) return undefined;
    const apiKey = this.volatileKey ?? this.decrypt(stored);
    if (apiKey === undefined || apiKey === "") return undefined;
    return { provider: stored.provider, baseUrl: stored.baseUrl, model: stored.model, apiKey };
  }

  /** Saved ya memory wali key isi base URL ki hai? */
  hasKeyFor(baseUrl: string): boolean {
    const stored = this.load().llm;
    return stored !== undefined && this.apiKeySaved() && sameBaseUrl(stored.baseUrl, baseUrl);
  }

  apiKeySaved(): boolean {
    return this.load().llm?.apiKeyEnc !== undefined || this.volatileKey !== undefined;
  }

  /** Kya is process me saved key decrypt ho sakti hai (cipher present)? */
  canDecrypt(): boolean {
    return this.options.cipher !== undefined;
  }

  private decrypt(stored: StoredLlmConfig): string | undefined {
    if (stored.apiKeyEnc === undefined) return undefined;
    if (this.options.cipher === undefined) return undefined;
    try {
      return this.options.cipher.decrypt(stored.apiKeyEnc);
    } catch {
      throw new AgentError("agent.config", "the saved API key cannot be decrypted on this machine; enter it again");
    }
  }

  mcpServers(): McpServerConfig[] {
    return [...this.load().mcp];
  }

  upsertMcp(server: McpServerConfig): void {
    this.load();
    const index = this.data.mcp.findIndex((candidate) => candidate.id === server.id);
    if (index === -1) this.data.mcp.push(server);
    else this.data.mcp[index] = server;
    this.persist();
  }

  removeMcp(id: string): boolean {
    this.load();
    const before = this.data.mcp.length;
    this.data.mcp = this.data.mcp.filter((server) => server.id !== id);
    if (this.data.mcp.length === before) return false;
    this.persist();
    return true;
  }

  setMcpEnabled(id: string, enabled: boolean): boolean {
    this.load();
    const server = this.data.mcp.find((candidate) => candidate.id === id);
    if (server === undefined) return false;
    server.enabled = enabled;
    this.persist();
    return true;
  }
}

/** Public settings shape ke liye file validate: galat provider/transport reject, guess nahi. */
function normalizeFile(value: unknown): AgentConfigFile {
  if (typeof value !== "object" || value === null) throw new AgentError("agent.config", "agent config must be a JSON object");
  const candidate = value as Record<string, unknown>;
  const file: AgentConfigFile = { mcp: [] };

  const llm = candidate.llm;
  if (llm !== undefined) {
    if (typeof llm !== "object" || llm === null) throw new AgentError("agent.config", "llm config must be an object");
    const raw = llm as Record<string, unknown>;
    const provider = PROVIDERS.find((item) => item === raw.provider);
    if (provider === undefined) throw new AgentError("agent.config", `unknown provider ${String(raw.provider)}`);
    if (typeof raw.baseUrl !== "string" || typeof raw.model !== "string") {
      throw new AgentError("agent.config", "llm config needs baseUrl and model strings");
    }
    const stored: StoredLlmConfig = { provider, baseUrl: raw.baseUrl, model: raw.model };
    if (typeof raw.apiKeyEnc === "string") stored.apiKeyEnc = raw.apiKeyEnc;
    if (Array.isArray(raw.models)) stored.models = raw.models.filter((item): item is string => typeof item === "string");
    file.llm = stored;
  }

  if (typeof candidate.installId === "string" && candidate.installId !== "") file.installId = candidate.installId;

  if (Array.isArray(candidate.mcp)) {
    for (const entry of candidate.mcp) {
      if (typeof entry !== "object" || entry === null) continue;
      const raw = entry as Record<string, unknown>;
      if (typeof raw.id !== "string" || typeof raw.name !== "string") continue;
      const transport = raw.transport === "stdio" || raw.transport === "http" ? raw.transport : undefined;
      if (transport === undefined) continue;
      const server: McpServerConfig = {
        id: raw.id,
        name: raw.name,
        transport,
        enabled: raw.enabled !== false,
      };
      if (typeof raw.command === "string") server.command = raw.command;
      if (Array.isArray(raw.args)) server.args = raw.args.filter((item): item is string => typeof item === "string");
      if (typeof raw.url === "string") server.url = raw.url;
      if (typeof raw.headers === "object" && raw.headers !== null) {
        const headers: Record<string, string> = {};
        for (const [key, header] of Object.entries(raw.headers)) {
          if (typeof header === "string") headers[key] = header;
        }
        server.headers = headers;
      }
      file.mcp.push(server);
    }
  }
  return file;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
