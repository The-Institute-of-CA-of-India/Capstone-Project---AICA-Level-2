#!/usr/bin/env node
/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
// Test fixture: ek chhota par asli MCP stdio server. JSON-RPC 2.0, newline-delimited.
// Sirf tests me use hota hai — production bundle me nahi jata.
import { createInterface } from "node:readline";

const tools = [
  {
    name: "echo",
    description: "Echo back the given text.",
    inputSchema: {
      type: "object",
      properties: { text: { type: "string", description: "Text to echo" } },
      required: ["text"],
    },
  },
];

const reader = createInterface({ input: process.stdin });

reader.on("line", (line) => {
  let message;
  try {
    message = JSON.parse(line);
  } catch {
    return;
  }
  if (message.id === undefined) return; // notifications ka jawab nahi hota

  let payload;
  switch (message.method) {
    case "initialize":
      payload = {
        protocolVersion: "2024-11-05",
        capabilities: { tools: {} },
        serverInfo: { name: "fake-mcp", version: "1.0.0" },
      };
      break;
    case "tools/list":
      payload = { tools };
      break;
    case "tools/call": {
      const args = message.params?.arguments ?? {};
      if (message.params?.name !== "echo") {
        process.stdout.write(
          JSON.stringify({ jsonrpc: "2.0", id: message.id, error: { code: -32602, message: "unknown tool" } }) + "\n",
        );
        return;
      }
      payload = { content: [{ type: "text", text: `echo:${String(args.text ?? "")}` }] };
      break;
    }
    default:
      process.stdout.write(
        JSON.stringify({ jsonrpc: "2.0", id: message.id, error: { code: -32601, message: "method not found" } }) + "\n",
      );
      return;
  }
  process.stdout.write(`${JSON.stringify({ jsonrpc: "2.0", id: message.id, result: payload })}\n`);
});
