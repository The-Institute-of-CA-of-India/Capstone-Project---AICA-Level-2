/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { describe, expect, it } from "vitest";
import { runAgentTurn } from "../src/agent/engine.js";
import type { LlmClient, LlmReply } from "../src/agent/types.js";

function scripted(replies: LlmReply[]): { llm: LlmClient; seen: number } {
  const state = { seen: 0 };
  const llm: LlmClient = {
    listModels: async () => [],
    chat: async () => {
      const reply = replies[state.seen] ?? { content: "done", toolCalls: [] };
      state.seen += 1;
      return reply;
    },
  };
  return { llm, get seen() { return state.seen; } } as { llm: LlmClient; seen: number };
}

describe("agent engine", () => {
  it("executes tool calls and returns the final text", async () => {
    const scriptedLlm = scripted([
      {
        content: "",
        toolCalls: [{ id: "c1", name: "tally__company__list", arguments: '{"x":1}' }],
      },
      { content: "There is one company.", toolCalls: [] },
    ]);
    const executed: { name: string; args: unknown }[] = [];

    const result = await runAgentTurn("list companies", {
      llm: scriptedLlm.llm,
      tools: [],
      system: "sys",
      execute: async (name, args) => {
        executed.push({ name, args });
        return '{"ok":true}';
      },
    });

    expect(executed).toEqual([{ name: "tally__company__list", args: { x: 1 } }]);
    expect(result.reply).toBe("There is one company.");
    expect(result.traces).toEqual([
      expect.objectContaining({ name: "tally__company__list", ok: true }),
    ]);
    expect(result.messages.some((message) => message.role === "tool")).toBe(true);
  });

  it("turns a failing tool and bad JSON into observations, not crashes", async () => {
    const scriptedLlm = scripted([
      {
        content: "",
        toolCalls: [
          { id: "c1", name: "tally__company__list", arguments: "not-json" },
          { id: "c2", name: "tally__company__create", arguments: "{}" },
        ],
      },
      { content: "Both failed.", toolCalls: [] },
    ]);

    const result = await runAgentTurn("do it", {
      llm: scriptedLlm.llm,
      tools: [],
      system: "sys",
      execute: async () => {
        throw new Error("store rejected");
      },
    });

    expect(result.reply).toBe("Both failed.");
    expect(result.traces.map((trace) => trace.ok)).toEqual([false, false]);
    const toolMessages = result.messages.filter((message) => message.role === "tool");
    expect(toolMessages[0]).toMatchObject({ content: expect.stringContaining("not valid JSON") });
    expect(toolMessages[1]).toMatchObject({ content: expect.stringContaining("store rejected") });
  });

  it("stops at the step cap and says so", async () => {
    const llm: LlmClient = {
      listModels: async () => [],
      chat: async () => ({ content: "", toolCalls: [{ id: "x", name: "loop", arguments: "{}" }] }),
    };
    const result = await runAgentTurn("loop", {
      llm,
      tools: [],
      system: "sys",
      execute: async () => "ok",
      maxSteps: 2,
    });
    expect(result.reply).toContain("Stopped after 2 tool steps");
    expect(result.traces).toHaveLength(2);
  });
});
