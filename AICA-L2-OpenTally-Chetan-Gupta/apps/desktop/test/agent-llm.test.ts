/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { describe, expect, it } from "vitest";
import { AgentError } from "../src/agent/config.js";
import { createLlmClient, endpoints } from "../src/agent/llm.js";
import type { ConversationMessage, ToolSpec } from "../src/agent/types.js";

interface Recorded {
  url: string;
  body: Record<string, unknown> | undefined;
  headers: Record<string, string>;
}

function mockFetch(reply: () => Response): { impl: typeof fetch; calls: Recorded[] } {
  const calls: Recorded[] = [];
  const impl = (async (input: string | URL | Request, init?: RequestInit) => {
    const url = String(input);
    const body = typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : undefined;
    const headers: Record<string, string> = {};
    for (const [key, value] of Object.entries((init?.headers ?? {}) as Record<string, string>)) headers[key.toLowerCase()] = value;
    calls.push({ url, body, headers });
    return reply();
  }) as unknown as typeof fetch;
  return { impl, calls };
}

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
}

const TOOLS: ToolSpec[] = [
  { name: "tally__company__list", description: "List companies", parameters: { type: "object", properties: {} } },
];

describe("LLM client", () => {
  it("normalises base URLs for both formats", () => {
    expect(endpoints("openai", "https://api.openai.com/v1")).toEqual({
      models: "https://api.openai.com/v1/models",
      chat: "https://api.openai.com/v1/chat/completions",
    });
    expect(endpoints("openai", "http://127.0.0.1:1234").chat).toBe("http://127.0.0.1:1234/v1/chat/completions");
    expect(endpoints("anthropic", "https://api.anthropic.com").chat).toBe("https://api.anthropic.com/v1/messages");
  });

  it("lists models over OpenAI-compatible auth and parses tool calls", async () => {
    const models = mockFetch(() => json({ data: [{ id: "gpt-b" }, { id: "gpt-a" }, { id: "gpt-a" }] }));
    const client = createLlmClient(
      { provider: "openai", baseUrl: "https://api.example.test/v1", apiKey: "sk-test", model: "gpt-a" },
      { fetchImpl: models.impl },
    );
    expect(await client.listModels()).toEqual(["gpt-a", "gpt-b"]);
    expect(models.calls[0]?.headers.authorization).toBe("Bearer sk-test");

    const chat = mockFetch(() =>
      json({
        choices: [
          {
            message: {
              content: null,
              tool_calls: [
                { id: "call_1", type: "function", function: { name: "tally__company__list", arguments: "{}" } },
              ],
            },
          },
        ],
      }),
    );
    const reply = await createLlmClient(
      { provider: "openai", baseUrl: "https://api.example.test/v1", apiKey: "sk-test", model: "gpt-a" },
      { fetchImpl: chat.impl },
    ).chat(
      [
        { role: "system", content: "be brief" },
        { role: "assistant", content: "", toolCalls: [{ id: "call_1", name: "tally__company__list", arguments: "{}" }] },
        { role: "tool", toolCallId: "call_1", name: "tally__company__list", content: "[]" },
      ],
      TOOLS,
    );

    expect(reply.toolCalls).toEqual([{ id: "call_1", name: "tally__company__list", arguments: "{}" }]);
    const sent = chat.calls[0]!.body!;
    expect((sent.tools as unknown[]).length).toBe(1);
    expect(sent.messages).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ role: "tool", tool_call_id: "call_1", content: "[]" }),
        expect.objectContaining({ role: "assistant" }),
      ]),
    );
  });

  it("converts to the Anthropic format with system, input_schema and grouped tool results", async () => {
    const chat = mockFetch(() =>
      json({
        content: [
          { type: "text", text: "Checking." },
          { type: "tool_use", id: "toolu_1", name: "tally__company__list", input: {} },
        ],
      }),
    );
    const client = createLlmClient(
      { provider: "anthropic", baseUrl: "https://api.anthropic.com/v1", apiKey: "sk-ant", model: "claude-test" },
      { fetchImpl: chat.impl },
    );
    const messages: ConversationMessage[] = [
      { role: "system", content: "be brief" },
      { role: "user", content: "list companies" },
      { role: "assistant", content: "", toolCalls: [{ id: "toolu_1", name: "tally__company__list", arguments: "{}" }] },
      { role: "tool", toolCallId: "toolu_1", name: "tally__company__list", content: "[]" },
      { role: "tool", toolCallId: "toolu_2", name: "tally__company__list", content: "[]" },
    ];

    const reply = await client.chat(messages, TOOLS);
    expect(reply.content).toBe("Checking.");
    expect(reply.toolCalls[0]).toMatchObject({ id: "toolu_1", name: "tally__company__list" });

    const sent = chat.calls[0]!.body!;
    expect(sent.system).toBe("be brief");
    expect((sent.tools as { input_schema: unknown }[])[0]!.input_schema).toBeDefined();
    const converted = sent.messages as { role: string; content: unknown }[];
    // Do tool results ek hi user message me group hote hain, warna Anthropic alternation reject karta hai.
    const last = converted[converted.length - 1]!;
    expect(last.role).toBe("user");
    expect((last.content as unknown[]).length).toBe(2);
    expect(chat.calls[0]?.headers["x-api-key"]).toBe("sk-ant");
    expect(chat.calls[0]?.headers["anthropic-version"]).toBe("2023-06-01");
  });

  it("surfaces HTTP failures with a typed code", async () => {
    const { impl } = mockFetch(() => new Response("invalid api key", { status: 401 }));
    const client = createLlmClient(
      { provider: "openai", baseUrl: "https://api.example.test/v1", apiKey: "bad", model: "m" },
      { fetchImpl: impl },
    );
    await expect(client.listModels()).rejects.toMatchObject({ code: "llm.http", message: expect.stringContaining("401") });
    await expect(client.listModels()).rejects.toBeInstanceOf(AgentError);
  });
});

describe("providers that require safety_identifier", () => {
  it("adds it only after the provider asks, then keeps sending it", async () => {
    const bodies: Record<string, unknown>[] = [];
    const fetchImpl = (async (_url: unknown, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      bodies.push(body);
      return body.safety_identifier === undefined
        ? new Response('{"error":{"message":"require a stable `safety_identifier`"}}', { status: 400 })
        : new Response(JSON.stringify({ choices: [{ message: { content: "ok" } }] }), { status: 200 });
    }) as typeof fetch;
    const client = createLlmClient(
      { provider: "openai", baseUrl: "https://api.test/v1", apiKey: "sk-x", model: "m" },
      { fetchImpl, safetyIdentifier: () => "hash" },
    );

    await client.chat([{ role: "user", content: "hi" }], []);
    await client.chat([{ role: "user", content: "again" }], []);

    expect(bodies.map((body) => body.safety_identifier)).toEqual([undefined, "hash", "hash"]);
  });
});
