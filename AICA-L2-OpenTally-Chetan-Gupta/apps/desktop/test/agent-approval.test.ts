/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** AI writes sirf user ki haan par: nakli model, asli registry aur store. */
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { createActionRegistry, type ActionRegistry, type ActionResult } from "../src/index.js";
import { READ_ONLY_ACTIONS, type ApprovalRequest, type Approve } from "../src/agent/approval.js";
import { AgentConfigStore } from "../src/agent/config.js";
import { createAgentService } from "../src/agent/service.js";

const cleanups: (() => void)[] = [];
afterEach(() => {
  for (const cleanup of cleanups.splice(0).reverse()) cleanup();
});

function ok<T>(result: ActionResult): T {
  if (!result.ok) throw new Error(`${result.error.code}: ${result.error.message}`);
  return result.data as T;
}

function books() {
  const root = mkdtempSync(join(tmpdir(), "opentally-agent-approval-"));
  const registry = createActionRegistry({ dataRoot: join(root, "companies") });
  cleanups.push(() => rmSync(root, { recursive: true, force: true }));
  cleanups.push(() => void registry.invoke("company.close"));
  ok(registry.invoke("company.create", { name: "Approval Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }));
  const groups = ok<{ id: string; name: string }[]>(registry.invoke("masters.groups.list"));
  const ledger = (name: string, group: string): string =>
    ok<{ id: string }>(
      registry.invoke("masters.ledgers.create", { name, groupId: groups.find((g) => g.name === group)!.id }),
    ).id;
  return { root, registry, cash: ledger("Cash", "Cash-in-Hand"), rent: ledger("Rent", "Indirect Expenses") };
}

/** Model ek tool call maangta hai, phir jo observation mila usi ko jawab banata hai. */
function modelCalling(tool: string, args: unknown): typeof fetch {
  return (async (_url: unknown, init?: RequestInit) => {
    const json = (body: unknown): Response => new Response(JSON.stringify(body), { status: 200 });
    if (init?.method === "GET") return json({ data: [{ id: "m1" }] });
    const { messages, tools } = JSON.parse(String(init?.body)) as {
      messages: { role: string; content: string }[];
      tools?: unknown[];
    };
    const last = messages[messages.length - 1]!;
    if (last.role === "tool") return json({ choices: [{ message: { content: last.content } }] });
    if (tools === undefined) return json({ choices: [{ message: { content: "OK" } }] });
    return json({
      choices: [
        { message: { content: null, tool_calls: [{ id: "c1", type: "function", function: { name: tool, arguments: JSON.stringify(args) } }] } },
      ],
    });
  }) as typeof fetch;
}

async function assistant(setup: { root: string; registry: ActionRegistry }, tool: string, args: unknown, approve?: Approve) {
  const service = createAgentService({
    registry: setup.registry,
    config: new AgentConfigStore({ filePath: join(setup.root, "agent.json") }),
    fetchImpl: modelCalling(tool, args),
    ...(approve !== undefined ? { approve } : {}),
  });
  await service.discover({ provider: "openai", baseUrl: "https://api.test/v1", apiKey: "sk-x" });
  await service.connect("m1");
  return service.chat("do it");
}

const payment = (b: { cash: string; rent: string }) => ({
  type: "PAYMENT",
  date: "2026-04-05",
  narration: "April rent",
  entries: [
    { ledgerId: b.rent, dr: 500_000, cr: 0 },
    { ledgerId: b.cash, dr: 0, cr: 500_000 },
  ],
});

const vouchers = (registry: ActionRegistry): unknown[] => ok(registry.invoke("vouchers.list", {}));

describe("AI write approval", () => {
  it("posts only after the user approves, showing readable details", async () => {
    const b = books();
    const asked: ApprovalRequest[] = [];
    const result = await assistant(b, "tally__vouchers__post", payment(b), async (request) => {
      asked.push(request);
      expect(vouchers(b.registry)).toHaveLength(0);
      return true;
    });

    expect(result.traces[0]?.ok).toBe(true);
    expect(vouchers(b.registry)).toHaveLength(1);
    expect(asked[0]).toMatchObject({ action: "vouchers.post", company: "Approval Co", title: "Post a new PAYMENT voucher" });
    expect(asked[0]?.lines).toEqual(["Date: 2026-04-05", "Dr  Rent  ₹5,000.00", "Cr  Cash  ₹5,000.00", "Narration: April rent"]);
    expect(asked[0]?.raw).toContain(b.rent);
  });

  it("writes nothing when the user rejects, when there is no way to ask, or when asking fails", async () => {
    const b = books();
    const approvers: (Approve | undefined)[] = [async () => false, undefined, async () => Promise.reject(new Error("window gone"))];
    for (const approve of approvers) {
      const result = await assistant(b, "tally__vouchers__post", payment(b), approve);
      expect(result.traces[0]?.ok).toBe(false);
      expect(result.reply).toContain("nothing was changed");
    }
    expect(vouchers(b.registry)).toHaveLength(0);
  });

  it("refuses an approval that arrives after the open company changed", async () => {
    const b = books();
    const result = await assistant(b, "tally__vouchers__post", payment(b), async () => {
      ok(b.registry.invoke("company.create", { name: "Other Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }));
      return true;
    });
    expect(result.reply).toContain("company changed");
    expect(vouchers(b.registry)).toHaveLength(0);
  });

  it("never asks for reads, and treats every unlisted action as a write", async () => {
    const b = books();
    const result = await assistant(b, "tally__masters__ledgers__list", {}, async () => {
      throw new Error("must not ask");
    });
    expect(result.traces[0]?.ok).toBe(true);

    const names = b.registry.list().map((action) => action.name);
    expect(READ_ONLY_ACTIONS.filter((name) => !names.includes(name))).toEqual([]);
    expect(names.filter((name) => !READ_ONLY_ACTIONS.includes(name)).sort()).toEqual([
      "company.create",
      "masters.godowns.create",
      "masters.groups.create",
      "masters.items.create",
      "masters.ledgers.create",
      "vouchers.alter",
      "vouchers.post",
      "vouchers.reverse",
    ]);
  });
});
