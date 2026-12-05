/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { createActionRegistry, type ActionRegistry, type ActionResult } from "../src/index.js";
import { AgentConfigStore } from "../src/agent/config.js";
import { createAgentService, type AgentService } from "../src/agent/service.js";
import type { Cipher } from "../src/agent/types.js";

const roots: string[] = [];
const registries: ActionRegistry[] = [];
const services: AgentService[] = [];
const NOW = () => new Date("2026-06-30T00:00:00.000Z");

const cipher: Cipher = {
  encrypt: (text) => `enc:${Buffer.from(text, "utf8").toString("base64")}`,
  decrypt: (payload) => Buffer.from(payload.slice(4), "base64").toString("utf8"),
};

afterEach(() => {
  for (const service of services.splice(0)) service.close();
  for (const registry of registries.splice(0)) registry.invoke("company.close");
  for (const root of roots.splice(0)) rmSync(root, { recursive: true, force: true });
});

function ok<T>(result: ActionResult): T {
  if (!result.ok) throw new Error(`expected ok, got ${result.error.code}: ${result.error.message}`);
  return result.data as T;
}

interface Setup {
  registry: ActionRegistry;
  root: string;
}

function withBills(): Setup {
  const root = mkdtempSync(join(tmpdir(), "opentally-agent-service-"));
  roots.push(root);
  const registry = createActionRegistry({ dataRoot: join(root, "companies"), actor: "test", now: NOW });
  registries.push(registry);
  ok(registry.invoke("company.create", { name: "AI Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }));

  const groups = ok<{ id: string; name: string }[]>(registry.invoke("masters.groups.list"));
  const groupId = (name: string): string => {
    const group = groups.find((candidate) => candidate.name === name);
    if (!group) throw new Error(`missing group ${name}`);
    return group.id;
  };
  const party = ok<{ id: string }>(
    registry.invoke("masters.ledgers.create", {
      name: "Bill Party",
      groupId: groupId("Sundry Debtors"),
      billWise: true,
    }),
  ).id;
  const sales = ok<{ id: string }>(
    registry.invoke("masters.ledgers.create", { name: "Sales", groupId: groupId("Sales Accounts") }),
  ).id;

  ok(
    registry.invoke("vouchers.post", {
      type: "SALES",
      date: "2026-04-10",
      entries: [
        { ledgerId: party, dr: 118_000, cr: 0 },
        { ledgerId: sales, dr: 0, cr: 118_000 },
      ],
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: 118_000, dueDate: "2026-05-10" }],
    }),
  );
  return { registry, root };
}

function makeService(setup: Setup, fetchImpl?: typeof fetch): { service: AgentService; navigations: string[] } {
  const config = new AgentConfigStore({ filePath: join(setup.root, "agent.json"), cipher });
  const navigations: string[] = [];
  const service = createAgentService({
    registry: setup.registry,
    config,
    navigate: (screen) => navigations.push(screen),
    now: NOW,
    ...(fetchImpl !== undefined ? { fetchImpl } : {}),
  });
  services.push(service);
  return { service, navigations };
}

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
}

function queueFetch(steps: (() => Response)[]): typeof fetch {
  const copy = [...steps];
  return (async () => {
    const next = copy.shift();
    if (next === undefined) throw new Error("unexpected request");
    return next();
  }) as unknown as typeof fetch;
}

describe("agent service (offline deterministic)", () => {
  it("answers bills and reports from the real store", async () => {
    const setup = withBills();
    const { service } = makeService(setup);

    expect(service.status().state).toBe("disconnected");

    const bills = await service.chat("outstanding bills");
    expect(bills.mode).toBe("offline");
    expect(bills.reply).toContain("INV-1");
    expect(bills.reply).toContain("₹1,180.00");
    expect(bills.traces.some((trace) => trace.name === "tally__reports__outstandingBills" && trace.ok)).toBe(true);

    const trial = await service.chat("trial balance");
    expect(trial.reply).toContain("difference ₹0.00");
    expect(trial.reply).toContain("The books tie.");

    const dayBook = await service.chat("day book");
    expect(dayBook.reply).toContain("1 voucher(s)");
  });

  it("dates answers by the local calendar, not UTC", async () => {
    const setup = withBills();
    const config = new AgentConfigStore({ filePath: join(setup.root, "agent.json") });
    // Local aadhi raat ke turant baad: UTC me ye pichla din ho sakta hai (jaise IST).
    const service = createAgentService({ registry: setup.registry, config, now: () => new Date(2026, 5, 30, 0, 30) });
    services.push(service);
    expect((await service.chat("outstanding bills")).reply).toContain("Bills as on 2026-06-30");
  });

  it("navigates the window and refuses to invent without a company", async () => {
    const setup = withBills();
    const { service, navigations } = makeService(setup);

    await service.chat("show me the bills");
    expect(navigations).toEqual(["outstandingBills"]);

    ok(setup.registry.invoke("company.close"));
    const answer = await service.chat("balance sheet");
    expect(answer.reply).toContain("No company is open");
  });

  it("does not pretend to understand an unmatched command", async () => {
    const setup = withBills();
    const { service } = makeService(setup);
    const answer = await service.chat("what is the weather in Mumbai");
    expect(answer.reply).toContain("no AI is connected");
    expect(answer.reply).toContain("did not match");
  });
});

describe("agent service (BYOK)", () => {
  it("runs discover -> connect -> a real tool turn", async () => {
    const setup = withBills();
    const fetchImpl = queueFetch([
      () => json({ data: [{ id: "m1" }, { id: "m2" }] }),
      () => json({ choices: [{ message: { content: "OK" } }] }),
      () =>
        json({
          choices: [
            {
              message: {
                content: null,
                tool_calls: [
                  {
                    id: "call_1",
                    type: "function",
                    function: { name: "tally__reports__outstandingBills", arguments: '{"asOf":"2026-06-30"}' },
                  },
                ],
              },
            },
          ],
        }),
      () => json({ choices: [{ message: { content: "One bill INV-1 is open." } }] }),
    ]);
    const { service } = makeService(setup, fetchImpl);

    const discovered = await service.discover({ provider: "openai", baseUrl: "https://api.test/v1", apiKey: "sk-x" });
    expect(discovered.models).toEqual(["m1", "m2"]);

    const connected = await service.connect("m1");
    expect(connected.state).toBe("connected");
    expect(connected.latencyMs).toBeGreaterThanOrEqual(0);

    const answer = await service.chat("how many bills are open?");
    expect(answer.mode).toBe("ai");
    expect(answer.reply).toBe("One bill INV-1 is open.");
    expect(answer.traces[0]).toMatchObject({ name: "tally__reports__outstandingBills", ok: true });
    expect(answer.tools).toContain("tally__reports__outstandingBills");
  });

  it("falls back to the deterministic answer when the network fails", async () => {
    const setup = withBills();
    const fetchImpl = queueFetch([
      () => json({ data: [{ id: "m1" }] }),
      () => json({ choices: [{ message: { content: "OK" } }] }),
      () => {
        throw new Error("ECONNREFUSED");
      },
    ]);
    const { service } = makeService(setup, fetchImpl);
    await service.discover({ provider: "openai", baseUrl: "https://api.test/v1", apiKey: "sk-x" });
    await service.connect("m1");

    const answer = await service.chat("outstanding bills");
    expect(answer.mode).toBe("offline");
    expect(answer.reply).toContain("AI request failed");
    expect(answer.reply).toContain("INV-1");
  });

  it("rejects a bad key at discovery time", async () => {
    const setup = withBills();
    const { service } = makeService(setup, (async () => new Response("bad key", { status: 401 })) as unknown as typeof fetch);
    await expect(service.discover({ provider: "openai", baseUrl: "https://api.test/v1", apiKey: "bad" })).rejects.toMatchObject({
      code: "llm.http",
    });
    expect(service.status().state).toBe("disconnected");
  });
});
