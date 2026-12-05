/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * SIRF TEST HARNESS: localhost par ek nakli OpenAI-compatible model, taaki journey bina network aur
 * bina paise ke approval dialog check kar sake. Production bundle me ye kabhi nahi jata.
 */
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";

export async function startFakeModel(
  ledgers: () => { id: string; name: string }[],
): Promise<{ url: string; close(): Promise<void> }> {
  const idOf = (name: string): string => ledgers().find((ledger) => ledger.name === name)?.id ?? "missing";
  const server = createServer((request, response) => {
    let text = "";
    request.on("data", (chunk) => (text += String(chunk)));
    request.on("end", () => {
      const send = (body: unknown): void => {
        response.writeHead(200, { "content-type": "application/json" });
        response.end(JSON.stringify(body));
      };
      if (request.method === "GET") return send({ data: [{ id: "journey-model" }] });
      const { messages, tools } = JSON.parse(text) as { messages: { role: string }[]; tools?: unknown[] };
      if (tools === undefined || messages[messages.length - 1]?.role === "tool") {
        return send({ choices: [{ message: { content: "journey done" } }] });
      }
      const input = {
        type: "PAYMENT",
        date: "2026-04-06",
        entries: [
          { ledgerId: idOf("Rent"), dr: 100, cr: 0 },
          { ledgerId: idOf("Cash"), dr: 0, cr: 100 },
        ],
      };
      return send({
        choices: [
          {
            message: {
              content: null,
              tool_calls: [{ id: "c1", type: "function", function: { name: "tally__vouchers__post", arguments: JSON.stringify(input) } }],
            },
          },
        ],
      });
    });
  });
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  const { port } = server.address() as AddressInfo;
  return {
    url: `http://127.0.0.1:${port}/v1`,
    close: () =>
      new Promise<void>((done) => {
        server.closeAllConnections();
        server.close(() => done());
      }),
  };
}
