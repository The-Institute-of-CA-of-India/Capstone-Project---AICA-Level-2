/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * LIVE test: asli provider par asli requests (paise lag sakte hain). Offline suite me skip hota hai;
 * `OPENTALLY_LIVE_AI=1 npx vitest run apps/desktop/test/agent-live.test.ts` se chalta hai.
 * Sirf temp fictional company ka data bahar jata hai, aur key kabhi print nahi hoti.
 */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { createActionRegistry } from "../src/index.js";
import { AgentConfigStore } from "../src/agent/config.js";
import { loadEnvDefaults } from "../src/agent/env.js";
import { createAgentService } from "../src/agent/service.js";

const live = process.env.OPENTALLY_LIVE_AI === "1";

describe.skipIf(!live)("live AI provider from .env", () => {
  it("lists models, pings one and answers from a real tool call", { timeout: 180_000 }, async () => {
    const env = loadEnvDefaults(process.env, join(__dirname, "..", "..", "..", ".env"));
    if (env === undefined) throw new Error("AI_BaseURL and AI_APIKey are not set");
    const root = mkdtempSync(join(tmpdir(), "opentally-agent-live-"));
    // Provider stable identifier maangta hai: har run me naya id na bane, isliye fixed non-PII value.
    const configPath = join(root, "agent.json");
    writeFileSync(configPath, JSON.stringify({ installId: "opentally-live-test", mcp: [] }));
    const registry = createActionRegistry({ dataRoot: join(root, "companies") });
    const service = createAgentService({
      registry,
      config: new AgentConfigStore({ filePath: configPath }),
      envDefaults: env,
    });
    try {
      registry.invoke("company.create", { name: "Fictional Test Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" });
      const { models } = await service.discover({ provider: "openai", baseUrl: env.baseUrl, apiKey: "" });
      console.log(`LIVE models=${models.length}: ${models.slice(0, 60).join(", ")}`);
      const wanted = process.env.OPENTALLY_LIVE_MODEL;
      if (wanted === undefined) return;

      const status = await service.connect(wanted);
      console.log(`LIVE connected model=${status.model} latencyMs=${status.latencyMs}`);
      const reply = await service.chat("How many account groups does the open company have? Use a tool and answer with the number.");
      console.log(`LIVE mode=${reply.mode} tools=${reply.traces.map((t) => `${t.name}:${t.ok}`).join(",")}`);
      console.log(`LIVE reply=${reply.reply.slice(0, 400)}`);
      expect(reply.mode).toBe("ai");
      expect(reply.traces.some((trace) => trace.ok)).toBe(true);
      expect(reply.reply).toContain("28");
    } finally {
      service.close();
      registry.invoke("company.close");
      rmSync(root, { recursive: true, force: true });
    }
  });
});
