import { describe, expect, it } from "vitest";
import {
  analyzeDeadlineEvent,
  matchRulesForEvent,
  renderReminderMessage,
} from "../src/analyzer/complianceAnalyzer";
import { computeSetDiff } from "../src/analyzer/setDiff";
import type { DeadlineEvent, DeadlineRule } from "../src/shared/types";

describe("complianceAnalyzer", () => {
  const fixedNow = new Date("2026-12-18T00:00:00Z");

  it("parses GSTR-3B notification with Indian DD/MM/YYYY date and computes URGENT", () => {
    const ev: DeadlineEvent = {
      id: "ev-1",
      sourceOrigin: "https://www.gst.gov.in",
      rawText: "Reminder: Due date for filing GSTR-3B for Nov 2026 is 20/12/2026.",
      capturedAt: fixedNow.getTime(),
    };

    const ob = analyzeDeadlineEvent(ev, "set-gst", fixedNow)!;
    expect(ob.category).toBe("GSTR-3B");
    expect(ob.dueDateIso).toBe("2026-12-20");
    expect(ob.daysRemaining).toBe(2);
    expect(ob.urgency).toBe("URGENT");
    expect(ob.dedupKey).toBe("GSTR-3B:2026-12-20:set-gst");
    expect(ob.confidence).toBe("HIGH");
  });

  it("parses ITR notification with DD Mon YYYY date and DUE_TODAY", () => {
    const ev: DeadlineEvent = {
      id: "ev-2",
      sourceOrigin: "https://www.incometax.gov.in",
      rawText: "Last day to file belated ITR-4 is 18 Dec 2026.",
      capturedAt: fixedNow.getTime(),
    };

    const ob = analyzeDeadlineEvent(ev, "set-itr", fixedNow)!;
    expect(ob.category).toBe("ITR");
    expect(ob.dueDateIso).toBe("2026-12-18");
    expect(ob.daysRemaining).toBe(0);
    expect(ob.urgency).toBe("DUE_TODAY");
  });

  it("matches rules by category + keywords and renders template", () => {
    const rules: DeadlineRule[] = [
      {
        id: "r1",
        categories: ["GSTR-3B"],
        keywords: ["nov"],
        targetSetId: "set-gst",
        autoSend: false,
        messageTemplate: "Reminder: {{category}} due on {{dueDate}} ({{urgency}}).",
        createdAt: 1,
      },
      {
        id: "r2",
        categories: ["ITR"],
        keywords: [],
        targetSetId: "set-itr",
        autoSend: false,
        messageTemplate: "ITR due {{dueDate}}",
        createdAt: 1,
      },
    ];

    const ev: DeadlineEvent = {
      id: "ev-3",
      sourceOrigin: "https://www.gst.gov.in",
      rawText: "GSTR-3B for Nov 2026 due 20-12-2026",
      capturedAt: fixedNow.getTime(),
    };

    const matched = matchRulesForEvent(ev, rules);
    expect(matched.map((r) => r.id)).toEqual(["r1"]);
    const ob = analyzeDeadlineEvent(ev, "set-gst", fixedNow)!;
    expect(renderReminderMessage(matched[0]!.messageTemplate, ob)).toBe(
      "Reminder: GSTR-3B due on 2026-12-20 (URGENT)."
    );
  });
});

describe("computeSetDiff", () => {
  it("reports SAME when members match by phone or normalized name", () => {
    const diff = computeSetDiff(
      [{ name: "Ramesh Shah", phone: "+91 98765-43210" }, { name: "Anita Jain" }],
      [{ name: "Ramesh", phone: "9876543210" }, { name: "  anita  jain " }]
    );
    expect(diff.status).toBe("SAME");
    expect(diff.missing).toHaveLength(0);
    expect(diff.extra).toHaveLength(0);
  });

  it("detects missing (fewer) and extra (more) members", () => {
    const diff = computeSetDiff(
      [{ name: "Ramesh" }, { name: "Suresh" }],
      [{ name: "Ramesh" }, { name: "Mahesh" }]
    );
    expect(diff.status).toBe("DIFFERENT");
    expect(diff.missing.map((m) => m.name)).toEqual(["Suresh"]);
    expect(diff.extra.map((m) => m.name)).toEqual(["Mahesh"]);
  });
});

describe("due date kabhi invent nahi hoti", () => {
  const now = new Date("2026-12-04T05:00:00Z");
  const ev = (rawText: string): DeadlineEvent => ({ id: "x", sourceOrigin: "https://www.gst.gov.in", rawText, capturedAt: 0 });

  it("returns null when the notice carries no real date", () => {
    expect(analyzeDeadlineEvent(ev("GST portal will be under maintenance tonight"), "s1", now)).toBeNull();
    expect(analyzeDeadlineEvent(ev("GSTR-3B due on 31/02/2027"), "s1", now)).toBeNull();
  });

  it("keeps different unclassified deadlines on one date apart", () => {
    const a = analyzeDeadlineEvent(ev("GSTR-7 (Nov, 2026) due on Dec 10th, 2026"), "s1", now)!;
    const b = analyzeDeadlineEvent(ev("GSTR-8 (Nov, 2026) due on Dec 10th, 2026"), "s1", now)!;
    expect(a.category).toBe("CUSTOM");
    expect(a.dedupKey).not.toBe(b.dedupKey);
  });

  it("keeps two deadlines of one category in one month apart", () => {
    const a = analyzeDeadlineEvent(ev("TDS deposit due on 07/12/2026"), "s1", now)!;
    const b = analyzeDeadlineEvent(ev("TDS 26Q statement due on 10/12/2026"), "s1", now)!;
    expect(a.dedupKey).not.toBe(b.dedupKey);
  });
});
