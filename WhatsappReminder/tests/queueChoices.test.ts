import { describe, expect, it } from "vitest";
import { createDispatcher, type DispatchPorts, type SendResult } from "../src/background/dispatcher";
import { groupChanges } from "../src/analyzer/setDiff";
import { parseRuleText } from "../src/shared/ruleText";
import { validateDeadlineRule } from "../src/shared/schemas";
import type { VaultData } from "../src/storage/encryptedStore";
import type { ChatResolution, DispatchQueueItem } from "../src/shared/types";

// Test fixtures: in-memory vault aur fake WhatsApp port
function item(): DispatchQueueItem {
  return {
    id: "q", dedupKey: "q", targetSetId: "s", targetSetName: "s", dispatchMode: "INDIVIDUAL_SET", broadcastExists: false,
    obligation: { category: "TDS", title: "t", dueDateIso: "2026-12-07", daysRemaining: 2, urgency: "URGENT", periodKey: "2026-12", dedupKey: "q", confidence: "HIGH" },
    setDiff: { status: "UNVERIFIED", expectedCount: 3, observedCount: 0, missing: [], extra: [] },
    recipients: [{ name: "a" }, { name: "b" }, { name: "c" }], messageText: "hi", status: "PENDING_APPROVAL", createdAt: 1, updatedAt: 1,
  };
}

function setup(reply: (target: string, resolution?: ChatResolution) => SendResult, tab: number | "CHOOSE" = 1) {
  const data: VaultData = { sets: [], rules: [], queue: [item()], dedupKeys: [], audit: [], trash: [] };
  const calls: [string, ChatResolution | undefined][] = [];
  const ports: DispatchPorts = {
    store: { isUnlocked: async () => true, readData: async () => structuredClone(data), update: async (fn) => fn(data) },
    findTabId: async () => tab,
    send: async (_t, target, _m, resolution) => { calls.push([target, resolution]); return reply(target, resolution); },
    test: async () => ({ status: "TEST_OK" }),
    canSendToday: async () => true, countSend: async () => {}, sleep: async () => {}, now: () => 1000, onQueueChanged: async () => {},
  };
  return { data, calls, d: createDispatcher(ports), q: () => data.queue[0]! };
}

const stopAtB = (target: string, r?: ChatResolution): SendResult =>
  target === "b" && !r?.draftAction ? { status: "ABORTED", errorCode: "USER_DRAFT_PRESENT" } : { status: "SENT" };

describe("choices after a stopped send", () => {
  it("continues from the stopped person and never re-sends earlier ones", async () => {
    const t = setup(stopAtB);
    await t.d.approve("q");
    expect(t.q()).toMatchObject({ status: "ABORTED", done: 1 });
    expect(await t.d.resolve("q", { draftAction: "restore" })).toBe(true);
    expect(t.calls.map((c) => c[0])).toEqual(["a", "b", "b", "c"]);
    expect(t.calls[2]![1]).toEqual({ draftAction: "restore" });
    expect(t.calls[3]![1]).toBeUndefined();
    expect(t.q()).toMatchObject({ status: "SENT", done: 3 });
  });

  it("can skip the stopped person", async () => {
    const t = setup(stopAtB);
    await t.d.approve("q");
    await t.d.resolve("q", { skip: true });
    expect(t.calls.map((c) => c[0])).toEqual(["a", "b", "c"]);
    expect(t.q()).toMatchObject({ status: "SENT", skipped: ["b"] });
  });

  it("refuses to resume an unclear send", async () => {
    const t = setup(() => ({ status: "VERIFICATION_PENDING", errorCode: "COMPOSER_NOT_CLEARED" }));
    await t.d.approve("q");
    expect(await t.d.resolve("q", { skip: true })).toBe(false);
    expect(t.calls).toHaveLength(1);
  });

  it("asks which tab when several are open, and sends nothing", async () => {
    const t = setup(() => ({ status: "SENT" }), "CHOOSE");
    await t.d.approve("q");
    expect(t.calls).toEqual([]);
    expect(t.q()).toMatchObject({ status: "ABORTED", errorCode: "CHOOSE_TAB" });
  });

  it("keeps a removed draft in the vault", async () => {
    const t = setup(() => ({ status: "SENT", draftBackup: "old draft" }));
    await t.d.approve("q");
    expect(t.q().draftBackup).toBe("old draft");
  });
});

describe("group membership changes", () => {
  it("separates your edits from changes in the group", () => {
    const m = (...names: string[]) => names.map((name) => ({ name }));
    expect(groupChanges(m("a", "x"), m("a", "b"), m("a", "b", "c"))).toEqual({
      addedByYou: m("x"), removedByYou: m("b"), joinedGroup: m("c"), leftGroup: [],
    });
  });
});

describe("rules written by hand or by an AI", () => {
  it("reads filing, keywords and a multi-line message", () => {
    expect(parseRuleText("Filing: gstr-3b\nKeywords: monthly, nov\nMessage:\nHello,\n{{category}} is due.")).toEqual({
      category: "GSTR-3B", keywords: ["monthly", "nov"], message: "Hello,\n{{category}} is due.",
    });
  });

  it("returns null when filing or message is missing", () => {
    expect(parseRuleText("Message: hi")).toBeNull();
    expect(parseRuleText("Filing: TDS")).toBeNull();
  });

  it("keeps line breaks when a rule is saved", () => {
    const rule = validateDeadlineRule({
      id: "r", targetSetId: "s", categories: ["TDS"], keywords: [], autoSend: false, messageTemplate: "a\n\nb", createdAt: 1,
    });
    expect(rule?.messageTemplate).toBe("a\n\nb");
  });
});
