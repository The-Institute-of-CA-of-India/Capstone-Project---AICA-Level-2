/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Agent service: BYOK connection lifecycle, MCP manager aur chat turns. Jab AI connected nahi hai
 * (ya network gir gaya) tab ye wahi registry actions se deterministic jawab banata hai — koi
 * nakli number nahi, sirf asli store ka data. AI bhi inhi actions ko tools ke roop me chalata hai,
 * isliye UI aur assistant ka raasta ek hi hai.
 */
import { formatIndian } from "@opentally/core";
import type { ActionRegistry, ActionResult } from "../actions/registry.js";
import { requireApproval, type Approve } from "./approval.js";
import { AgentConfigStore } from "./config.js";
import { AgentError } from "./config.js";
import { sameBaseUrl, type EnvDefaults } from "./env.js";
import { buildActionTools, actionOfTool, NAV_SCREENS, NAV_TOOL, navigateTool, type NavScreen } from "./catalog.js";
import { runAgentTurn, safeToolName } from "./engine.js";
import { createLlmClient } from "./llm.js";
import { connectMcp } from "./mcp.js";
import type {
  AgentStatus,
  ChatResult,
  ConversationMessage,
  LlmClient,
  LlmConfig,
  McpConnection,
  McpServerConfig,
  McpServerStatus,
  McpToolInfo,
  ProviderId,
  ToolSpec,
  ToolTrace,
} from "./types.js";

const MAX_PROMPT_CHARS = 4000;
const MAX_HISTORY_MESSAGES = 12;

export interface AgentServiceOptions {
  registry: ActionRegistry;
  config: AgentConfigStore;
  navigate?: ((screen: NavScreen) => void) | undefined;
  now?: (() => Date) | undefined;
  fetchImpl?: typeof fetch | undefined;
  /** `.env` se mile defaults; sirf unke apne base URL par, aur sirf jab koi aur key na ho. */
  envDefaults?: EnvDefaults | undefined;
  /** User se write ki haan; na ho to AI ka har write refuse hota hai. */
  approve?: Approve | undefined;
}

export interface DiscoverInput {
  provider: ProviderId;
  baseUrl: string;
  apiKey?: string | undefined;
}

export interface DiscoverResult {
  models: string[];
  status: AgentStatus;
}

export interface McpInput {
  id: string;
  name: string;
  transport: "stdio" | "http";
  command?: string | undefined;
  args?: string[] | undefined;
  url?: string | undefined;
  headers?: Record<string, string> | undefined;
  enabled?: boolean | undefined;
}

export interface AgentService {
  status(): AgentStatus;
  discover(input: DiscoverInput): Promise<DiscoverResult>;
  connect(model: string): Promise<AgentStatus>;
  disconnect(): void;
  chat(prompt: string, view?: string): Promise<ChatResult>;
  mcpList(): McpServerStatus[];
  mcpUpsert(input: McpInput): McpServerStatus;
  mcpRemove(id: string): boolean;
  mcpTest(id: string): Promise<McpServerStatus>;
  mcpToggle(id: string, enabled: boolean): McpServerStatus;
  close(): void;
}

interface McpSlot {
  connection?: McpConnection;
  tools: McpToolInfo[];
  error?: string;
}

export function createAgentService(options: AgentServiceOptions): AgentService {
  const { registry, config } = options;
  const navigate = options.navigate;
  const now = options.now ?? (() => new Date());
  const actionTools = buildActionTools(registry.list());

  let llm: LlmClient | undefined;
  let connectedModel: string | undefined;
  let latencyMs: number | undefined;
  let lastError: string | undefined;
  let history: ConversationMessage[] = [];
  const mcp = new Map<string, McpSlot>();
  let mcpIndex = new Map<string, { serverId: string; tool: string }>();

  const clientOptions = { fetchImpl: options.fetchImpl, safetyIdentifier: () => config.safetyIdentifier() };

  const envKeyFor = (baseUrl: string): string | undefined => {
    const env = options.envDefaults;
    return env !== undefined && sameBaseUrl(env.baseUrl, baseUrl) ? env.apiKey : undefined;
  };

  /** User ki key pehle; na ho to usi base URL ki env key. */
  const resolveCredentials = (): LlmConfig | undefined => {
    const own = config.credentials();
    if (own !== undefined) return own;
    const stored = config.llm();
    if (stored === undefined) return undefined;
    const apiKey = envKeyFor(stored.baseUrl);
    if (apiKey === undefined) return undefined;
    return { provider: stored.provider, baseUrl: stored.baseUrl, model: stored.model, apiKey };
  };

  const MakeClient = (): LlmClient | undefined => {
    if (llm !== undefined) return llm;
    const credentials = resolveCredentials();
    if (credentials === undefined) return undefined;
    if (credentials.model === "") return undefined;
    llm = createLlmClient(credentials, clientOptions);
    return llm;
  };

  const mcpStatusFor = (server: McpServerConfig): McpServerStatus => {
    const slot = mcp.get(server.id);
    const status: McpServerStatus = {
      id: server.id,
      name: server.name,
      transport: server.transport,
      enabled: server.enabled,
      connected: slot?.connection !== undefined,
      toolCount: slot?.tools.length ?? 0,
    };
    if (slot?.error !== undefined) status.error = slot.error;
    return status;
  };

  const status = (): AgentStatus => {
    let saved = false;
    let models: string[] = [];
    let mcpServers: McpServerConfig[] = [];
    let note: string | undefined;
    try {
      saved = config.apiKeySaved();
      const stored = config.llm();
      models = stored?.models ?? [];
      mcpServers = config.mcpServers();
      if (saved && stored?.apiKeyEnc === undefined) note = "API key is held in memory only on this build.";
      else if (saved && stored?.apiKeyEnc !== undefined && !config.canDecrypt()) {
        note = "A saved API key exists but this build cannot decrypt it; enter the key again.";
      }
    } catch (error) {
      lastError = messageOf(error);
      note = lastError;
    }
    if (lastError !== undefined && note === undefined) note = lastError;

    const base = actionTools.length + 1 + [...mcp.values()].reduce((sum, slot) => sum + slot.tools.length, 0);
    const result: AgentStatus = {
      state: connectedModel !== undefined ? "connected" : "disconnected",
      apiKeySaved: saved,
      models,
      mcp: mcpServers.map(mcpStatusFor),
      toolCount: base,
    };
    const stored = safeLlm(config);
    if (stored !== undefined) {
      result.provider = stored.provider;
      result.baseUrl = stored.baseUrl;
      if (stored.model !== "") result.model = stored.model;
    }
    if (connectedModel !== undefined) result.model = connectedModel;
    if (latencyMs !== undefined) result.latencyMs = latencyMs;
    if (note !== undefined) result.note = note;
    if (options.envDefaults !== undefined) result.env = { baseUrl: options.envDefaults.baseUrl };
    return result;
  };

  const discover = async (input: DiscoverInput): Promise<DiscoverResult> => {
    const provider: ProviderId = input.provider;
    if (provider !== "openai" && provider !== "anthropic") {
      throw new AgentError("agent.provider", 'provider must be "openai" or "anthropic"');
    }
    let url: URL;
    try {
      url = new URL(input.baseUrl.trim());
    } catch {
      throw new AgentError("agent.url", "base URL is not a valid URL");
    }
    if (url.protocol !== "https:" && url.protocol !== "http:") {
      throw new AgentError("agent.url", "base URL must be http or https");
    }
    const key = input.apiKey?.trim() ?? "";
    if (key === "" && !config.hasKeyFor(url.toString()) && envKeyFor(url.toString()) === undefined) {
      throw new AgentError("agent.key", "an API key is required for this base URL");
    }

    config.setLlm({ provider, baseUrl: url.toString(), apiKey: key });
    llm = undefined;
    connectedModel = undefined;
    latencyMs = undefined;
    const credentials = resolveCredentials();
    if (credentials === undefined) throw new AgentError("agent.key", "no usable API key is configured");
    // Model list ke liye model ki zaroorat nahi; placeholder sirf request body ke liye hai.
    const client = createLlmClient(
      { ...credentials, model: credentials.model === "" ? "__discovery__" : credentials.model },
      clientOptions,
    );
    llm = client;

    try {
      const models = await client.listModels();
      if (models.length === 0) throw new AgentError("agent.models", "the endpoint returned no models");
      config.setModels(models);
      lastError = undefined;
      return { models, status: status() };
    } catch (error) {
      llm = undefined;
      lastError = messageOf(error);
      throw error;
    }
  };

  const connect = async (model: string): Promise<AgentStatus> => {
    if (model.trim() === "") throw new AgentError("agent.model", "choose a model first");
    config.setModel(model);
    llm = undefined;
    const client = MakeClient();
    if (client === undefined) throw new AgentError("agent.key", "configure a provider before connecting");
    const started = Date.now();
    try {
      const reply = await client.chat([{ role: "user", content: "Reply with the single word OK." }], []);
      if (reply.content.trim() === "" && reply.toolCalls.length === 0) {
        throw new AgentError("agent.ping", "the model returned an empty test reply");
      }
      latencyMs = Date.now() - started;
      connectedModel = model;
      lastError = undefined;
      history = [];
      return status();
    } catch (error) {
      connectedModel = undefined;
      latencyMs = undefined;
      lastError = messageOf(error);
      throw error;
    }
  };

  const disconnect = (): void => {
    connectedModel = undefined;
    latencyMs = undefined;
    llm = undefined;
    history = [];
  };

  const ensureMcp = async (): Promise<ToolSpec[]> => {
    const servers = safeMcpServers(config);
    mcpIndex = new Map();
    const specs: ToolSpec[] = [];
    for (const server of servers) {
      if (!server.enabled) continue;
      let slot = mcp.get(server.id);
      if (slot === undefined) {
        slot = { tools: [] };
        mcp.set(server.id, slot);
      }
      if (slot.connection === undefined) {
        try {
          const connection = await connectMcp(server);
          slot.connection = connection;
          slot.tools = connection.listTools();
          delete slot.error;
        } catch (error) {
          slot.error = messageOf(error);
          slot.tools = [];
          continue;
        }
      }
      for (const tool of slot.tools) {
        const exposed = safeToolName(`mcp__${server.id}__${tool.name}`);
        mcpIndex.set(exposed, { serverId: server.id, tool: tool.name });
        specs.push({ name: exposed, description: `[MCP ${server.name}] ${tool.description}`, parameters: tool.parameters });
      }
    }
    return specs;
  };

  const executeTool = async (name: string, args: unknown): Promise<string> => {
    if (name === NAV_TOOL) {
      const screen = typeof args === "object" && args !== null ? (args as { screen?: unknown }).screen : undefined;
      const match = NAV_SCREENS.find((candidate) => candidate === screen);
      if (match === undefined) throw new AgentError("agent.screen", `unknown screen ${String(screen)}`);
      if (navigate === undefined) throw new AgentError("agent.screen", "this window cannot be navigated");
      navigate(match);
      return JSON.stringify({ ok: true, screen: match });
    }

    const mcpTarget = mcpIndex.get(name);
    if (mcpTarget !== undefined) {
      const slot = mcp.get(mcpTarget.serverId);
      if (slot?.connection === undefined) throw new AgentError("mcp.offline", `MCP server ${mcpTarget.serverId} is not connected`);
      const payload = typeof args === "object" && args !== null ? (args as Record<string, unknown>) : {};
      return await slot.connection.callTool(mcpTarget.tool, payload);
    }

    const action = actionOfTool(name);
    if (action === undefined) throw new AgentError("agent.tool", `unknown tool ${name}`);
    await requireApproval(registry, action, args, options.approve);
    return JSON.stringify(registry.invoke(action, args));
  };

  const chat = async (prompt: string, view?: string): Promise<ChatResult> => {
    const text = prompt.trim();
    if (text === "") throw new AgentError("agent.prompt", "ask something first");
    if (text.length > MAX_PROMPT_CHARS) throw new AgentError("agent.prompt", `prompt is longer than ${MAX_PROMPT_CHARS} characters`);

    if (connectedModel === undefined) return offlineTurn(text, view);

    const client = MakeClient();
    if (client === undefined) return offlineTurn(text, view);

    let mcpSpecs: ToolSpec[] = [];
    try {
      mcpSpecs = await ensureMcp();
    } catch (error) {
      mcpSpecs = [];
      lastError = messageOf(error);
    }

    const tools = [...actionTools, navigateTool(), ...mcpSpecs];
    try {
      const result = await runAgentTurn(text, {
        llm: client,
        tools,
        execute: executeTool,
        system: systemPrompt(view, iso(now())),
        history,
      });
      history = result.messages.filter((message) => message.role !== "system").slice(-MAX_HISTORY_MESSAGES);
      return { reply: result.reply, mode: "ai", traces: result.traces, tools: tools.map((tool) => tool.name) };
    } catch (error) {
      // Network/auth failure: feature ko band nahi karte — local deterministic planner se jawab,
      // aur user ko saaf batate hain ki AI unavailable tha.
      const fallback = offlineTurn(text, view);
      const reason = messageOf(error);
      lastError = reason;
      return {
        ...fallback,
        reply: `AI request failed (${reason}).\n\n${fallback.reply}`,
      };
    }
  };

  const offlineTurn = (prompt: string, view?: string): ChatResult => {
    const traces: ToolTrace[] = [];
    const call = <T,>(name: string, input?: unknown): ActionResult<T> => {
      const started = Date.now();
      const result = registry.invoke(name, input) as ActionResult<T>;
      traces.push({
        name: actionTool(name),
        ok: result.ok,
        ms: Date.now() - started,
        summary: result.ok ? "ok" : `${result.error.code}: ${result.error.message}`,
      });
      return result;
    };

    const text = prompt.toLowerCase();
    const company = (() => {
      const result = call<{ id: string; name: string; fyStart: string } | null>("company.current");
      return result.ok ? result.data : null;
    })();

    const say = (reply: string): ChatResult => ({ reply, mode: "offline", traces, tools: traces.map((trace) => trace.name) });
    const needCompany = (): ChatResult | null =>
      company === null
        ? say("No company is open. Open or create one first (Alt+C), then ask again — I will not invent figures.")
        : null;

    const period = (): { from: string; to: string } | null => {
      const result = call<{ from: string; to: string }>("reports.fiscalYear");
      return result.ok ? result.data : null;
    };
    const asOf = (): string => {
      const fy = period();
      const today = iso(now());
      if (fy === null) return today;
      if (today < fy.from) return fy.from;
      if (today > fy.to) return fy.to;
      return today;
    };

    if (/^(hi|hello|hey|namaste)\b/.test(text) || /\bhelp\b|what can you do|commands/.test(text)) {
      return say(offlineHelp(company !== null));
    }

    if (/\b(navigate|go to|open the|show me the)\b/.test(text) && /\b(chart|day book|trial|balance sheet|profit|stock|bills)\b/.test(text)) {
      const screen = screenOf(text);
      if (screen !== undefined && navigate !== undefined) {
        navigate(screen);
        return say(`Moved to ${screen}.`);
      }
    }

    if (/\b(bills?|receivable|payable|outstanding|ageing|aging)\b/.test(text)) {
      const missing = needCompany();
      if (missing) return missing;
      const date = asOf();
      const result = call<OutstandingBills>("reports.outstandingBills", { asOf: date });
      if (!result.ok) return say(`${result.error.code}: ${result.error.message}`);
      const report = result.data;
      if (report.rows.length === 0) {
        return say(
          `No open bills as on ${date}. Bill-wise tracking needs a party ledger created with billWise=true and bills allocated on its vouchers.`,
        );
      }
      const lines = report.rows
        .slice(0, 8)
        .map(
          (row) =>
            `  ${row.ledgerName} · ${row.reference} · ${row.kind} · ${money(row.outstanding)}${row.overdueDays > 0 ? ` · ${row.overdueDays}d overdue` : ""}`,
        );
      return say(
        `Bills as on ${date}: ${report.totals.bills} open.\nReceivable ${money(report.totals.receivable)} (overdue ${money(report.totals.overdueReceivable)}), payable ${money(report.totals.payable)} (overdue ${money(report.totals.overduePayable)}).\n${lines.join("\n")}`,
      );
    }

    if (/\btrial balance\b/.test(text)) {
      const missing = needCompany();
      if (missing) return missing;
      const fy = period();
      if (fy === null) return say("I could not read the financial year.");
      const result = call<TrialBalance>("reports.trialBalance", fy);
      if (!result.ok) return say(`${result.error.code}: ${result.error.message}`);
      const data = result.data;
      return say(
        `Trial balance ${fy.from} to ${fy.to}: ${data.rows.length} ledgers. Debit ${money(data.totalDr)}, credit ${money(data.totalCr)}, difference ${money(data.difference)}.${data.difference === 0 ? " The books tie." : " The books do NOT tie."}`,
      );
    }

    if (/\bday ?book\b/.test(text)) {
      const missing = needCompany();
      if (missing) return missing;
      const fy = period();
      if (fy === null) return say("I could not read the financial year.");
      const result = call<DayBookRow[]>("reports.dayBook", fy);
      if (!result.ok) return say(`${result.error.code}: ${result.error.message}`);
      const rows = result.data;
      const tail = rows.slice(-5).map((row) => `  ${row.date} · ${row.type} ${row.number} · ${money(row.amount)}`);
      return say(`${rows.length} voucher(s) in ${fy.from}..${fy.to}.${tail.length > 0 ? `\n${tail.join("\n")}` : ""}`);
    }

    if (/\bbalance sheet\b/.test(text)) {
      const missing = needCompany();
      if (missing) return missing;
      const date = asOf();
      const result = call<BalanceSheet>("reports.balanceSheet", { asOf: date });
      if (!result.ok) return say(`${result.error.code}: ${result.error.message}`);
      const data = result.data;
      return say(
        `Balance sheet as on ${date}: assets ${money(data.assets)}, liabilities ${money(data.liabilities)}, profit ${money(data.netProfit)}, difference ${money(data.difference)}.`,
      );
    }

    if (/\bprofit\b|\bp&l\b|\bprofit and loss\b/.test(text)) {
      const missing = needCompany();
      if (missing) return missing;
      const fy = period();
      if (fy === null) return say("I could not read the financial year.");
      const result = call<ProfitLoss>("reports.profitAndLoss", fy);
      if (!result.ok) return say(`${result.error.code}: ${result.error.message}`);
      const data = result.data;
      return say(`Profit & loss ${fy.from}..${fy.to}: income ${money(data.income)}, expenses ${money(data.expenses)}, net ${money(data.netProfit)}.`);
    }

    if (/\bstock\b|\binventory\b/.test(text)) {
      const missing = needCompany();
      if (missing) return missing;
      const date = asOf();
      const result = call<StockRow[]>("reports.stockSummary", { asOf: date });
      if (!result.ok) return say(`${result.error.code}: ${result.error.message}`);
      const rows = result.data;
      const value = rows.reduce((sum, row) => sum + row.closingValue, 0);
      return say(`Stock as on ${date}: ${rows.length} item(s), closing value ${money(value)}.`);
    }

    if (/\b(companies|company list|list companies)\b/.test(text)) {
      const result = call<{ id: string; name: string }[]>("company.list");
      if (!result.ok) return say(`${result.error.code}: ${result.error.message}`);
      const rows = result.data;
      return say(rows.length === 0 ? "No companies yet." : `Companies:\n${rows.map((row) => `  ${row.name}`).join("\n")}`);
    }

    const openMatch = /^open\s+(.+)$/.exec(text);
    if (openMatch !== null && openMatch[1] !== undefined) {
      const wanted = openMatch[1].trim().toLowerCase();
      const list = call<{ id: string; name: string }[]>("company.list");
      if (!list.ok) return say(`${list.error.code}: ${list.error.message}`);
      const found = list.data.find((row) => row.name.toLowerCase() === wanted) ?? list.data.find((row) => row.name.toLowerCase().includes(wanted));
      if (found === undefined) return say(`No company matches "${openMatch[1]}".`);
      const opened = call("company.open", { id: found.id });
      return opened.ok ? say(`Opened ${found.name}.`) : say(`${opened.error.code}: ${opened.error.message}`);
    }

    return say(
      `${offlineHelp(company !== null)}\n\nI did not match "${prompt.trim()}" to a local command, and no AI is connected. Current view: ${view ?? "unknown"}.`,
    );
  };

  const mcpUpsert = (input: McpInput): McpServerStatus => {
    const id = input.id.trim();
    if (!/^[a-z0-9][a-z0-9_-]{1,40}$/.test(id)) throw new AgentError("mcp.id", "server id must be 2-41 chars of a-z, 0-9, - or _");
    if (input.transport === "stdio" && (input.command === undefined || input.command.trim() === "")) {
      throw new AgentError("mcp.command", "a stdio server needs a command");
    }
    if (input.transport === "http" && (input.url === undefined || input.url.trim() === "")) {
      throw new AgentError("mcp.url", "an http server needs a URL");
    }
    const existing = config.mcpServers().find((server) => server.id === id);
    const server: McpServerConfig = {
      id,
      name: input.name.trim() === "" ? id : input.name.trim(),
      transport: input.transport,
      enabled: input.enabled ?? existing?.enabled ?? true,
    };
    if (input.command !== undefined) server.command = input.command;
    if (input.args !== undefined) server.args = input.args;
    if (input.url !== undefined) server.url = input.url;
    if (input.headers !== undefined) server.headers = input.headers;
    config.upsertMcp(server);
    mcp.get(id)?.connection?.close();
    mcp.delete(id);
    return mcpStatusFor(server);
  };

  const mcpRemove = (id: string): boolean => {
    mcp.get(id)?.connection?.close();
    mcp.delete(id);
    return config.removeMcp(id);
  };

  const mcpTest = async (id: string): Promise<McpServerStatus> => {
    const server = config.mcpServers().find((candidate) => candidate.id === id);
    if (server === undefined) throw new AgentError("mcp.not-found", `MCP server ${id} is not configured`);
    mcp.get(id)?.connection?.close();
    const slot: McpSlot = { tools: [] };
    mcp.set(id, slot);
    try {
      const connection = await connectMcp(server);
      slot.connection = connection;
      slot.tools = connection.listTools();
      delete slot.error;
    } catch (error) {
      slot.error = messageOf(error);
      throw error;
    }
    return mcpStatusFor(server);
  };

  const mcpToggle = (id: string, enabled: boolean): McpServerStatus => {
    if (!config.setMcpEnabled(id, enabled)) throw new AgentError("mcp.not-found", `MCP server ${id} is not configured`);
    if (!enabled) {
      mcp.get(id)?.connection?.close();
      mcp.delete(id);
    }
    const server = config.mcpServers().find((candidate) => candidate.id === id);
    if (server === undefined) throw new AgentError("mcp.not-found", `MCP server ${id} is not configured`);
    return mcpStatusFor(server);
  };

  return {
    status,
    discover,
    connect,
    disconnect,
    chat,
    mcpList: () => safeMcpServers(config).map(mcpStatusFor),
    mcpUpsert,
    mcpRemove,
    mcpTest,
    mcpToggle,
    close: () => {
      for (const slot of mcp.values()) slot.connection?.close();
      mcp.clear();
    },
  };
}

// ---------- helpers ----------

function systemPrompt(view: string | undefined, today: string): string {
  return [
    "You are the assistant inside OpenTally, an offline-first accounting and inventory application for Indian businesses.",
    "Rules:",
    "- Any figure you state must come from a tool result in this conversation. Never guess a balance, total or count.",
    "- If no company is open, use company.list and company.open (or say what is missing); company-scoped tools fail otherwise.",
    "- Anything that changes the books is shown to the user for approval first. If they reject it, do not retry.",
    "- Vouchers are append-only: use vouchers.alter or vouchers.reverse rather than trying to edit posted rows.",
    "- A voucher must balance to the paisa. Amounts are integer paise, quantities integer milli-units.",
    "- Bill-wise tracking: the party ledger must have billWise=true; a NEW allocation opens a bill, AGAINST_REF settles one.",
    "- Use ui__navigate to show a screen when the user asks to see something; available screens: " + NAV_SCREENS.join(", ") + ".",
    "- Keep replies short and factual. Say plainly when a tool failed.",
    `- Today is ${today}. Current view: ${view ?? "unknown"}.`,
  ].join("\n");
}

function offlineHelp(hasCompany: boolean): string {
  return [
    "Local deterministic mode (no AI connected). I can answer from the open company:",
    "  bills / outstanding / receivable / payable · trial balance · day book · balance sheet · profit & loss · stock",
    "  companies · open <company name> · help",
    hasCompany ? "A company is open." : "No company is open yet — create or open one first (Alt+C).",
    "Connect an AI (BYOK or MCP) in AI Setup to ask free-form questions.",
  ].join("\n");
}

function screenOf(text: string): NavScreen | undefined {
  if (/chart/.test(text)) return "chart";
  if (/day ?book/.test(text)) return "dayBook";
  if (/trial/.test(text)) return "trialBalance";
  if (/balance sheet/.test(text)) return "balanceSheet";
  if (/profit|p&l/.test(text)) return "profitAndLoss";
  if (/stock|inventory/.test(text)) return "stockSummary";
  if (/bills?|receivable|payable/.test(text)) return "outstandingBills";
  return undefined;
}

function actionTool(action: string): string {
  return `tally__${action.replace(/\./g, "__")}`;
}

function money(paise: number): string {
  return `₹${formatIndian(paise)}`;
}

/** User ke calendar ki tareekh: UTC lene se IST me subah 5:30 se pehle "aaj" kal ban jata tha. */
function iso(date: Date): string {
  const two = (value: number): string => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}

function safeLlm(config: AgentConfigStore): { provider: ProviderId; baseUrl: string; model: string } | undefined {
  try {
    return config.llm();
  } catch {
    return undefined;
  }
}

function safeMcpServers(config: AgentConfigStore): McpServerConfig[] {
  try {
    return config.mcpServers();
  } catch {
    return [];
  }
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** Offline planner aur tests ke liye sirf zaroori shapes; poora payload registry se aata hai. */
interface OutstandingBills {
  rows: { ledgerName: string; reference: string; kind: string; outstanding: number; overdueDays: number }[];
  totals: { receivable: number; payable: number; overdueReceivable: number; overduePayable: number; bills: number };
}

interface TrialBalance {
  rows: unknown[];
  totalDr: number;
  totalCr: number;
  difference: number;
}

interface BalanceSheet {
  assets: number;
  liabilities: number;
  netProfit: number;
  difference: number;
}

interface ProfitLoss {
  income: number;
  expenses: number;
  netProfit: number;
}

interface DayBookRow {
  date: string;
  type: string;
  number: string;
  amount: number;
}

interface StockRow {
  closingValue: number;
}
