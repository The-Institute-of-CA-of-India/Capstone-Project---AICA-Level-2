import { describe, expect, it } from "vitest";
import { createDispatcher, type DispatchPorts, type SendResult } from "../src/background/dispatcher";
import type { VaultData } from "../src/storage/encryptedStore";
import type { DispatchQueueItem, QueueStatus } from "../src/shared/types";

// Test fixtures: in-memory vault aur fake WhatsApp port, sirf tests ke liye
function item(id: string, status: QueueStatus): DispatchQueueItem {
  return {
    id, dedupKey: id, targetSetId: "s", targetSetName: id, dispatchMode: "BROADCAST_CHAT", broadcastExists: true,
    obligation: { category: "TDS", title: "t", dueDateIso: "2026-12-07", daysRemaining: 3, urgency: "URGENT", periodKey: "2026-12", dedupKey: id, confidence: "HIGH" },
    setDiff: { status: "UNVERIFIED", expectedCount: 1, observedCount: 0, missing: [], extra: [] },
    recipients: [{ name: id }], messageText: `msg ${id}`, status, createdAt: 1, updatedAt: 1,
  };
}

function setup(items: DispatchQueueItem[], send?: DispatchPorts["send"]) {
  const data: VaultData = { sets: [], rules: [], queue: items, dedupKeys: [], audit: [], trash: [] };
  const sent: string[] = [];
  const sleeps: number[] = [];
  const tested: string[] = [];
  const ports: DispatchPorts = {
    store: {
      isUnlocked: async () => true,
      readData: async () => structuredClone(data),
      update: async (fn) => fn(data),
    },
    findTabId: async () => 1,
    send: send ?? (async (_tab, target): Promise<SendResult> => { sent.push(target); return { status: "SENT" }; }),
    test: async (_tab, target) => { tested.push(target); return { status: "TEST_OK" }; },
    canSendToday: async () => true,
    countSend: async () => {},
    sleep: async (ms) => void sleeps.push(ms),
    now: () => 1_000,
    onQueueChanged: async () => {},
  };
  return { data, sent, sleeps, tested, dispatcher: createDispatcher(ports) };
}

describe("dispatcher", () => {
  it("sends a second approval made during a running send, in order and paced", async () => {
    const t = setup([item("a", "PENDING_APPROVAL"), item("b", "PENDING_APPROVAL")]);
    await Promise.all([t.dispatcher.approve("a"), t.dispatcher.approve("b")]);
    expect(t.sent).toEqual(["a", "b"]);
    expect(t.data.queue.map((q) => q.status)).toEqual(["SENT", "SENT"]);
    expect(t.sleeps).toEqual([8500]);
  });

  it("never re-sends an item that is not waiting for approval", async () => {
    const t = setup([item("a", "SENT")]);
    expect(await t.dispatcher.approve("a")).toBe(false);
    expect(t.sent).toEqual([]);
  });

  it("keeps data added while a send was running", async () => {
    const t = setup([item("a", "PENDING_APPROVAL")], async () => {
      t.data.dedupKeys.push("added-meanwhile");
      return { status: "SENT" };
    });
    await t.dispatcher.approve("a");
    expect(t.data.dedupKeys).toEqual(["added-meanwhile"]);
    expect(t.data.queue[0]!.status).toBe("SENT");
  });

  it("marks a lost reply as VERIFICATION_PENDING and carries on with the next item", async () => {
    const t = setup([item("a", "PENDING_APPROVAL"), item("b", "PENDING_APPROVAL")], async (_tab, target) => {
      if (target === "a") throw new Error("port closed");
      return { status: "SENT" };
    });
    await Promise.all([t.dispatcher.approve("a"), t.dispatcher.approve("b")]);
    expect(t.data.queue.map((q) => q.status)).toEqual(["VERIFICATION_PENDING", "SENT"]);
  });

  it("recovers stranded items without sending anything", async () => {
    const t = setup([item("a", "APPROVED"), item("b", "DISPATCHING")]);
    await t.dispatcher.recover();
    expect(t.data.queue.map((q) => q.status)).toEqual(["PENDING_APPROVAL", "VERIFICATION_PENDING"]);
    expect(t.sent).toEqual([]);
  });

  it("test run touches only the first recipient and changes nothing", async () => {
    const t = setup([item("a", "PENDING_APPROVAL")]);
    expect(await t.dispatcher.dryRun("a")).toEqual({ status: "TEST_OK" });
    expect(t.tested).toEqual(["a"]);
    expect(t.sent).toEqual([]);
    expect(t.data.queue[0]!.status).toBe("PENDING_APPROVAL");
  });
});
