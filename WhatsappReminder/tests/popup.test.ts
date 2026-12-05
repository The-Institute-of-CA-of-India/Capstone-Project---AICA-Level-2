// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import { approveConfirm, exampleNotice, explainIngest, explainProblem, memberNameProblem } from "../src/popup/copy";
import { openSheet } from "../src/popup/sheet";
import type { DispatchQueueItem } from "../src/shared/types";

// Test fixture: synthetic queue item
function item(overrides: Partial<DispatchQueueItem> = {}): DispatchQueueItem {
  return {
    id: "q-1",
    dedupKey: "k",
    obligation: {
      category: "GSTR-3B", title: "t", dueDateIso: "2026-12-10", daysRemaining: 6,
      urgency: "UPCOMING", periodKey: "2026-12", dedupKey: "k", confidence: "HIGH",
    },
    targetSetId: "s",
    targetSetName: "Test list",
    dispatchMode: "INDIVIDUAL_SET",
    broadcastExists: false,
    setDiff: { status: "UNVERIFIED", expectedCount: 2, observedCount: 0, missing: [], extra: [] },
    recipients: [{ name: "Asha" }, { name: "Ravi" }],
    messageText: "GSTR-3B due",
    status: "PENDING_APPROVAL",
    createdAt: 1,
    updatedAt: 1,
    ...overrides,
  };
}

describe("popup copy", () => {
  it("names every chat a send will reach and shows the exact message", () => {
    const spec = approveConfirm(item());
    expect(spec.recipients).toEqual(["Asha", "Ravi"]);
    expect(spec.preview).toBe("GSTR-3B due");
    expect(spec.confirmLabel).toBe("Send 2 messages");
    expect(spec.acknowledge).toBeTruthy();
  });

  it("warns that a single named chat may be a group", () => {
    const spec = approveConfirm(item({ dispatchMode: "BROADCAST_CHAT" }));
    expect(spec.recipients).toEqual(["Test list"]);
    expect(spec.confirmLabel).toBe("Send 1 message");
    expect(spec.effects.join(" ")).toMatch(/group/i);
  });

  it("explains why nothing was queued", () => {
    expect(explainIngest({ ok: true, queuedCount: 0, skipped: "NO_RULE" })).toMatch(/rule/i);
    expect(explainIngest({ ok: true, queuedCount: 0, skipped: "NO_DUE_DATE" })).toMatch(/date/i);
    expect(explainIngest({ ok: true, queuedCount: 0, skipped: "OUTSIDE_7_DAYS" })).toMatch(/7 days/);
    expect(explainIngest({ ok: true, queuedCount: 0, skipped: "ALREADY_QUEUED" })).toMatch(/already/i);
    expect(explainIngest({ ok: true, queuedCount: 1 })).toMatch(/1 reminder added/i);
  });

  it("turns error codes into a next step and keeps unknown codes visible", () => {
    expect(explainProblem("USER_DRAFT_PRESENT")).toMatch(/clear/i);
    expect(explainProblem("SOMETHING_NEW")).toContain("SOMETHING_NEW");
  });

  it("suggests an example date that is inside the 7 day window", () => {
    expect(exampleNotice(new Date(2026, 11, 30))).toBe("GSTR-3B is due on 04/01/2027");
  });

  it("rejects a message pasted into the names box", () => {
    expect(memberNameProblem("Reminder: {{category}} is due")).toBeTruthy();
    expect(memberNameProblem("Asha Jain")).toBeNull();
  });
});

describe("confirmation sheet", () => {
  beforeEach(() => document.body.replaceChildren());
  const spec = { title: "Delete this?", effects: ["It is removed."], confirmLabel: "Delete", tone: "danger" as const };
  const button = (label: string) => [...document.querySelectorAll("button")].find((b) => b.textContent === label)!;

  it("does nothing until confirmed, and nothing on cancel", () => {
    let runs = 0;
    openSheet(document, spec, () => runs++);
    expect(runs).toBe(0);
    button("Cancel").click();
    expect(runs).toBe(0);
    expect(document.querySelector("dialog")).toBeNull();
  });

  it("runs the action inside the confirm click itself (permission prompts need the gesture)", () => {
    let runs = 0;
    openSheet(document, spec, () => runs++);
    const confirm = button("Delete");
    confirm.click();
    expect(runs).toBe(1);
    confirm.click();
    expect(runs).toBe(1);
  });

  it("keeps confirm disabled until the checkbox is ticked", () => {
    let runs = 0;
    openSheet(document, { ...spec, acknowledge: "I checked" }, () => runs++);
    const confirm = button("Delete");
    confirm.click();
    expect(runs).toBe(0);
    document.querySelector<HTMLInputElement>("dialog input[type=checkbox]")!.click();
    confirm.click();
    expect(runs).toBe(1);
  });

  it("allows only one sheet at a time", () => {
    openSheet(document, spec, () => {});
    openSheet(document, spec, () => {});
    expect(document.querySelectorAll("dialog")).toHaveLength(1);
  });

  it("shows untrusted text as text, not markup", () => {
    openSheet(document, { ...spec, preview: "<img src=x onerror=alert(1)>" }, () => {});
    expect(document.querySelector("dialog img")).toBeNull();
  });
});
