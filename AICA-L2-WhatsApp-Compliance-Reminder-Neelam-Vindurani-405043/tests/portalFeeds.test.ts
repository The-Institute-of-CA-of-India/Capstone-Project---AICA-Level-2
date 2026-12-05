import { describe, expect, it } from "vitest";
import { analyzeDeadlineEvent } from "../src/analyzer/complianceAnalyzer";
import {
  parseGstImpDatesJson,
  parseGstNewsUpdatesJson,
  parseIncomeTaxCalendarJson,
} from "../src/analyzer/portalFeeds";

describe("portalFeeds (exact gst.gov.in and incometax.gov.in payloads)", () => {
  const fixedNow = new Date("2026-12-10T00:00:00Z");

  it("parses real gst.gov.in/fomessage/impdts response into accurate obligations", () => {
    const sample = {
      data: [
        { f: "GSTR-3B (Nov, 2026)", d: "Dec 20th, 2026", t: "1" },
        { f: "GSTR-3B (Oct-Dec, 2026)", d: "Jan 22nd, 24th, 2027", t: "1" },
        { f: "GSTR-1 (Nov, 2026)", d: "Dec 11th, 2026", q: "n", t: "1" },
        { f: "CMP-08 (Oct-Dec, 2026)", d: "Jan 18th, 2027", t: "1" },
      ],
    };

    const events = parseGstImpDatesJson(sample, fixedNow.getTime());
    expect(events).toHaveLength(4);

    const gstr3b = analyzeDeadlineEvent(events[0]!, "set-gst", fixedNow)!;
    expect(gstr3b.category).toBe("GSTR-3B");
    expect(gstr3b.dueDateIso).toBe("2026-12-20");
    expect(gstr3b.confidence).toBe("HIGH");

    const qrmp = analyzeDeadlineEvent(events[1]!, "set-gst", fixedNow)!;
    expect(qrmp.category).toBe("GSTR-3B");
    expect(qrmp.dueDateIso).toBe("2027-01-22");

    const gstr1 = analyzeDeadlineEvent(events[2]!, "set-gst", fixedNow)!;
    expect(gstr1.category).toBe("GSTR-1");
    expect(gstr1.dueDateIso).toBe("2026-12-11");
    expect(gstr1.urgency).toBe("URGENT");
  });

  it("parses the live impdts shape, where data is a JSON-encoded string", () => {
    const live = { data: JSON.stringify([{ f: "GSTR-7 (Nov, 2026)", d: "Dec 10th, 2026", t: "2" }]) };
    expect(parseGstImpDatesJson(live, fixedNow.getTime())).toHaveLength(1);
    expect(parseGstImpDatesJson({ data: "not json" }, fixedNow.getTime())).toEqual([]);
  });

  it("parses real gst.gov.in/fomessage/newsupdates response", () => {
    const sample = {
      data: [
        {
          id: 694,
          title: "Advisory on GSTR-3B due date extension",
          date: "01/12/2026",
        },
      ],
    };
    const events = parseGstNewsUpdatesJson(sample, fixedNow.getTime());
    expect(events).toHaveLength(1);
    expect(events[0]!.rawText).toContain("Advisory on GSTR-3B due date extension");
    // Publication date ko due date nahi maanna
    expect(analyzeDeadlineEvent(events[0]!, "set-gst", fixedNow)).toBeNull();
  });

  it("parses real incometax.gov.in/iec/foportal/tax-calendar/ajax response", () => {
    const sample = [
      {
        dueDay: 15,
        dueMonth: 12,
        dueYear: 2026,
        dueDescription: "Third instalment of advance tax for the assessment year 2027-28",
        dueCategory: "Advance Tax",
        formCd: "Challan 280",
      },
    ];
    const events = parseIncomeTaxCalendarJson(sample, fixedNow.getTime());
    expect(events).toHaveLength(1);
    const ob = analyzeDeadlineEvent(events[0]!, "set-it", fixedNow)!;
    expect(ob.category).toBe("ADVANCE_TAX");
    expect(ob.dueDateIso).toBe("2026-12-15");
    expect(ob.confidence).toBe("HIGH");
  });
});
