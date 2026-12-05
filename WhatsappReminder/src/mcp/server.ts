import { createInterface } from "node:readline";
import { markSentInLedger, refreshAndFindNewDeadlines } from "./api";

/**
 * @fileoverview Zero-dependency local MCP stdio server (JSON-RPC 2.0).
 * Official GST & Income Tax sources refresh karke 7-day window ke new deadlines
 * aur sent-ledger state AI agents ko expose karta hai.
 */

interface JsonRpcReq {
  jsonrpc?: string;
  id?: string | number | null;
  method: string;
  params?: Record<string, unknown>;
}

function sendResult(id: string | number | null | undefined, result: unknown): void {
  process.stdout.write(`${JSON.stringify({ jsonrpc: "2.0", id: id ?? null, result })}\n`);
}

function sendError(id: string | number | null | undefined, code: number, message: string): void {
  process.stdout.write(`${JSON.stringify({ jsonrpc: "2.0", id: id ?? null, error: { code, message } })}\n`);
}

const TOOLS = [
  {
    name: "refresh_and_find_deadlines",
    description:
      "Refreshes official GST and Income Tax portal APIs, filters strictly to the 7-day upcoming timespan, checks the sent ledger, and returns new unsent deadlines with context.",
    inputSchema: {
      type: "object",
      properties: {
        targetSetId: { type: "string", description: "Optional Recipient Set ID for dedup key scoping." },
        windowDays: { type: "number", description: "Days ahead to check (default 7, max 7)." },
      },
    },
  },
  {
    name: "mark_deadline_sent",
    description: "Records a deadline dedupKey in the local sent ledger so it will not be re-sent.",
    inputSchema: {
      type: "object",
      properties: {
        dedupKey: { type: "string", description: "The obligation dedupKey (category:dueDate:setId)." },
      },
      required: ["dedupKey"],
    },
  },
];

async function handleRequest(req: JsonRpcReq): Promise<void> {
  if (req.method === "initialize") {
    sendResult(req.id, {
      protocolVersion: "2024-11-05",
      capabilities: { tools: {} },
      serverInfo: { name: "whatsapp-compliance-reminder-mcp", version: "0.1.0" },
    });
    return;
  }

  if (req.method === "notifications/initialized") {
    return;
  }

  if (req.method === "tools/list") {
    sendResult(req.id, { tools: TOOLS });
    return;
  }

  if (req.method === "tools/call") {
    const name = req.params?.name;
    const args = (req.params?.arguments ?? {}) as Record<string, unknown>;

    if (name === "refresh_and_find_deadlines") {
      const targetSetId = typeof args.targetSetId === "string" ? args.targetSetId : "default";
      const requestedDays = typeof args.windowDays === "number" ? args.windowDays : 7;
      // Hard cap: max 7 days taaki purane/door ke items kabhi na aayein
      const windowDays = Math.min(Math.max(1, requestedDays), 7);
      const summary = await refreshAndFindNewDeadlines({ targetSetId, windowDays });
      sendResult(req.id, {
        content: [{ type: "text", text: JSON.stringify(summary, null, 2) }],
      });
      return;
    }

    if (name === "mark_deadline_sent") {
      const dedupKey = args.dedupKey;
      if (typeof dedupKey !== "string" || dedupKey.trim().length === 0) {
        sendError(req.id, -32602, "dedupKey is required");
        return;
      }
      const sentKeys = await markSentInLedger(dedupKey.trim());
      sendResult(req.id, {
        content: [{ type: "text", text: JSON.stringify({ ok: true, recorded: dedupKey.trim(), totalSent: sentKeys.length }) }],
      });
      return;
    }

    sendError(req.id, -32601, `Unknown tool: ${String(name)}`);
    return;
  }

  sendError(req.id, -32601, `Method not found: ${req.method}`);
}

const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  try {
    const req = JSON.parse(trimmed) as JsonRpcReq;
    void handleRequest(req);
  } catch {
    sendError(null, -32700, "Parse error");
  }
});
