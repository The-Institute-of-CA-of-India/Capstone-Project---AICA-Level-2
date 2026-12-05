/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { describe, expect, it } from "vitest";
import type { ActionResult } from "../src/index.js";
import { invokeAction } from "../renderer/run.js";

const ok = (data: unknown): ActionResult => ({ ok: true, data, traceId: "abcdef1234567890" });
const failed = (code: string, message: string): ActionResult => ({
  ok: false,
  traceId: "0123456789abcdef",
  error: { code, message },
});

describe("renderer invoke path", () => {
  it("returns action data and a short trace id in the log", async () => {
    const outcome = await invokeAction<{ groups: number }>(async () => ok({ groups: 28 }), "masters.groups.list");

    expect(outcome).toMatchObject({ ok: true, data: { groups: 28 }, traceId: "abcdef1234567890" });
    expect(outcome.log).toBe("masters.groups.list → ok (abcdef12)");
  });

  it("passes a registry error through with its code and trace id", async () => {
    const outcome = await invokeAction(async () => failed("action.no-company", "open a company first"), "masters.ledgers.list");

    expect(outcome).toMatchObject({ ok: false, code: "action.no-company", message: "open a company first" });
    expect(outcome.log).toBe("masters.ledgers.list → action.no-company (01234567)");
  });

  it("surfaces a rejected IPC call instead of leaving the screen loading", async () => {
    const outcome = await invokeAction(
      async () => {
        throw new Error("No handler registered for 'opentally:invoke'");
      },
      "company.list",
    );

    expect(outcome).toMatchObject({
      ok: false,
      code: "ipc.transport",
      message: "No handler registered for 'opentally:invoke'",
    });
    expect(outcome.log).toBe("company.list → ipc failed");
  });
});
