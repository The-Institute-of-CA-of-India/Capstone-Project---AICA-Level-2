/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { AgentConfigStore, AgentError } from "../src/agent/config.js";
import type { Cipher } from "../src/agent/types.js";

const roots: string[] = [];

function tempFile(): string {
  const root = mkdtempSync(join(tmpdir(), "opentally-agent-config-"));
  roots.push(root);
  return join(root, "agent.json");
}

afterEach(() => {
  for (const root of roots.splice(0)) rmSync(root, { recursive: true, force: true });
});

const cipher: Cipher = {
  encrypt: (text) => `enc:${Buffer.from(text, "utf8").toString("base64")}`,
  decrypt: (payload) => Buffer.from(payload.slice(4), "base64").toString("utf8"),
};

describe("agent config", () => {
  it("persists the key encrypted and reads it back", () => {
    const filePath = tempFile();
    const store = new AgentConfigStore({ filePath, cipher });
    store.setLlm({ provider: "openai", baseUrl: "https://api.example.test/v1", apiKey: "sk-secret-123" });

    const raw = readFileSync(filePath, "utf8");
    expect(raw).not.toContain("sk-secret-123");
    expect(raw).toContain("apiKeyEnc");

    const reopened = new AgentConfigStore({ filePath, cipher });
    expect(reopened.apiKeySaved()).toBe(true);
    expect(reopened.canDecrypt()).toBe(true);
    expect(reopened.credentials()).toMatchObject({
      provider: "openai",
      baseUrl: "https://api.example.test/v1",
      apiKey: "sk-secret-123",
    });
  });

  it("keeps the key in memory only when no OS cipher exists", () => {
    const filePath = tempFile();
    const store = new AgentConfigStore({ filePath });
    store.setLlm({ provider: "anthropic", baseUrl: "https://api.anthropic.com/v1", apiKey: "sk-live" });

    expect(store.apiKeySaved()).toBe(true);
    expect(store.credentials()?.apiKey).toBe("sk-live");
    const raw = readFileSync(filePath, "utf8");
    expect(raw).not.toContain("sk-live");
    expect(raw).not.toContain("apiKeyEnc");

    // Naya process: memory-only key gaya, par provider settings bachi rahi.
    const reopened = new AgentConfigStore({ filePath });
    expect(reopened.apiKeySaved()).toBe(false);
    expect(reopened.credentials()).toBeUndefined();
    expect(reopened.llm()?.provider).toBe("anthropic");
  });

  it("stores model list and MCP servers additively", () => {
    const filePath = tempFile();
    const store = new AgentConfigStore({ filePath, cipher });
    store.setLlm({ provider: "openai", baseUrl: "https://api.example.test/v1", apiKey: "k" });
    store.setModels(["b-model", "a-model"]);
    store.upsertMcp({ id: "files", name: "Files", transport: "stdio", command: "npx", args: ["-y", "server"], enabled: true });

    const reopened = new AgentConfigStore({ filePath, cipher });
    expect(reopened.llm()?.models).toEqual(["b-model", "a-model"]);
    expect(reopened.mcpServers()).toHaveLength(1);
    expect(reopened.setMcpEnabled("files", false)).toBe(true);
    expect(reopened.mcpServers()[0]?.enabled).toBe(false);
    expect(reopened.removeMcp("files")).toBe(true);
    expect(reopened.mcpServers()).toHaveLength(0);
  });

  it("reports a corrupt config instead of guessing", () => {
    const filePath = tempFile();
    writeFileSync(filePath, "{not json", "utf8");
    const store = new AgentConfigStore({ filePath, cipher });
    expect(() => store.load()).toThrow(AgentError);
    try {
      store.load();
    } catch (error) {
      expect((error as AgentError).code).toBe("agent.config");
    }
  });
});
