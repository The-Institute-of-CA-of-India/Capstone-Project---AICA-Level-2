/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import { connectMcp } from "../src/agent/mcp.js";
import type { McpConnection } from "../src/agent/types.js";

const fixture = fileURLToPath(new URL("./fixtures/fake-mcp-server.mjs", import.meta.url));
const open: McpConnection[] = [];

afterEach(() => {
  for (const connection of open.splice(0)) connection.close();
});

describe("MCP stdio client", () => {
  it("initialises, lists tools and calls one", async () => {
    const connection = await connectMcp({
      id: "fake",
      name: "Fake",
      transport: "stdio",
      command: process.execPath,
      args: [fixture],
      enabled: true,
    });
    open.push(connection);

    expect(connection.listTools()).toEqual([
      expect.objectContaining({
        name: "echo",
        description: "Echo back the given text.",
        parameters: expect.objectContaining({ type: "object" }),
      }),
    ]);

    expect(await connection.callTool("echo", { text: "hello" })).toBe("echo:hello");
  });

  it("fails honestly for an unknown tool", async () => {
    const connection = await connectMcp({
      id: "fake2",
      name: "Fake",
      transport: "stdio",
      command: process.execPath,
      args: [fixture],
      enabled: true,
    });
    open.push(connection);
    await expect(connection.callTool("nope", {})).rejects.toMatchObject({ code: "mcp.rpc" });
  });

  it("reports a missing command instead of hanging", async () => {
    await expect(
      connectMcp({
        id: "missing",
        name: "Missing",
        transport: "stdio",
        command: "opentally-no-such-binary-xyz",
        enabled: true,
      }),
    ).rejects.toMatchObject({ code: expect.stringMatching(/^mcp\.(spawn|exit)$/) });
  });
});
