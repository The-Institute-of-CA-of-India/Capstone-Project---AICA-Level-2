/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** `.env` autofill: parsing, source precedence, aur key sirf apne base URL tak. Values fake hain. */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { createActionRegistry } from "../src/index.js";
import { AgentConfigStore } from "../src/agent/config.js";
import { loadEnvDefaults } from "../src/agent/env.js";
import { createAgentService } from "../src/agent/service.js";

const roots: string[] = [];
afterEach(() => {
  for (const root of roots.splice(0)) rmSync(root, { recursive: true, force: true });
});

function tempRoot(): string {
  const root = mkdtempSync(join(tmpdir(), "opentally-agent-env-"));
  roots.push(root);
  return root;
}

const ENV = { baseUrl: "https://env.test/v1", apiKey: "sk-env-fixture" };

function harness() {
  const root = tempRoot();
  const seen: { url: string; auth: string }[] = [];
  const fetchImpl = (async (url: unknown, init?: RequestInit) => {
    const headers = (init?.headers ?? {}) as Record<string, string>;
    seen.push({ url: String(url), auth: headers.authorization ?? "" });
    return new Response(JSON.stringify({ data: [{ id: "m1" }] }), { status: 200 });
  }) as typeof fetch;
  const registry = createActionRegistry({ dataRoot: join(root, "companies") });
  const config = new AgentConfigStore({ filePath: join(root, "agent.json") });
  return { seen, config, service: createAgentService({ registry, config, fetchImpl, envDefaults: ENV }) };
}

describe(".env AI defaults", () => {
  it("reads both values from a .env file and prefers process env", () => {
    const path = join(tempRoot(), ".env");
    writeFileSync(path, '# fixture\nAI_BaseURL="https://file.test/v1"\nAI_APIKey=sk-file\n');
    expect(loadEnvDefaults({}, path)).toEqual({ baseUrl: "https://file.test/v1", apiKey: "sk-file" });
    expect(loadEnvDefaults({ AI_BaseURL: ENV.baseUrl, AI_APIKey: ENV.apiKey }, path)).toEqual(ENV);
    expect(loadEnvDefaults({ AI_BaseURL: "https://other.test" }, undefined)).toBeUndefined();
    expect(loadEnvDefaults({}, join(tempRoot(), "missing"))).toBeUndefined();
  });

  it("uses the env key for its own base URL without exposing or saving it", async () => {
    const { seen, config, service } = harness();
    expect(service.status().env).toEqual({ baseUrl: ENV.baseUrl });

    const result = await service.discover({ provider: "openai", baseUrl: ENV.baseUrl, apiKey: "" });

    expect(seen[0]?.auth).toBe(`Bearer ${ENV.apiKey}`);
    expect(JSON.stringify(result)).not.toContain(ENV.apiKey);
    expect(JSON.stringify(config.load())).not.toContain(ENV.apiKey);
  });

  it("never sends the env key or a saved key to a different base URL", async () => {
    const { seen, service } = harness();
    await expect(
      service.discover({ provider: "openai", baseUrl: "https://elsewhere.test/v1", apiKey: "" }),
    ).rejects.toMatchObject({ code: "agent.key" });

    await service.discover({ provider: "openai", baseUrl: "https://mine.test/v1", apiKey: "sk-typed" });
    await expect(
      service.discover({ provider: "openai", baseUrl: "https://elsewhere.test/v1", apiKey: "" }),
    ).rejects.toMatchObject({ code: "agent.key" });
    await service.discover({ provider: "openai", baseUrl: ENV.baseUrl, apiKey: "" });

    expect(seen.map((call) => call.auth)).toEqual(["Bearer sk-typed", `Bearer ${ENV.apiKey}`]);
  });
});
