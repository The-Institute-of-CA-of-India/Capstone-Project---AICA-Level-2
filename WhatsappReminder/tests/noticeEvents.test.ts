import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { findDeadlines, parseIncomeTaxNews, parseRssItems, selectFound, type FoundDeadline } from "../src/analyzer/noticeEvents";
import { detectCategory, extractDueDateIso } from "../src/analyzer/complianceAnalyzer";

// Test fixture: 2026-12-05 ko Income Tax site se li gayi asli public rows
const NEWS = readFileSync("tests/fixtures/it-latest-news.html", "utf8");

describe("extension notices (real old Income Tax news)", () => {
  const rows = parseIncomeTaxNews(NEWS);
  const found = rows.flatMap((r) => findDeadlines(r.text).map((d) => ({ ...d, published: r.published })));

  it("reads each row with its publish date", () => {
    expect(rows.map((r) => r.published)).toContain("2026-09-29");
  });

  it("takes the NEW date of an extension, and remembers the old one", () => {
    const extended = found.filter((d) => d.kind === "extended").map((d) => [d.previousIso, d.iso]);
    expect(extended).toContainEqual(["2026-10-31", "2026-11-21"]);
    expect(extended).toContainEqual(["2026-09-30", "2026-10-21"]);
    expect(found.filter((d) => d.kind !== "effective").map((d) => d.iso)).not.toContain("2026-10-31");
  });

  it("keeps the ITR and the audit report extensions apart, each with its own category", () => {
    const byDate = Object.fromEntries(found.filter((d) => d.kind === "extended").map((d) => [d.iso, detectCategory(d.context).category]));
    expect(byDate).toMatchObject({ "2026-11-21": "ITR", "2026-10-21": "TAX_AUDIT" });
  });

  it("does not treat the circular's own date as a deadline", () => {
    expect(found.map((d) => d.iso)).not.toContain("2026-09-28");
  });

  it("uses the new date when such text is pasted by hand", () => {
    expect(extractDueDateIso("Due date for ITR is extended from 31st October 2026 to 21st November 2026")).toBe("2026-11-21");
    expect(extractDueDateIso("The due date has been extended to 15/01/2027")).toBe("2027-01-15");
  });
});

describe("effective dates are not deadlines", () => {
  // Test fixture: live GST news titles/bodies ke jumle
  const wef = "Revision in E-Way Bill Numbering Formats w.e.f. 1 January 2027";

  it("marks w.e.f. dates as effective, and never queues them from pasted text", () => {
    expect(findDeadlines(wef)).toMatchObject([{ iso: "2027-01-01", kind: "effective" }]);
    expect(findDeadlines("This category shall be enabled with effect from 1 December 2026.")[0]?.kind).toBe("effective");
    expect(extractDueDateIso(wef)).toBeNull();
  });

  it("reads plain due-date wording, including month,year without a space", () => {
    expect(findDeadlines("Last date to file is 21st October,2026.")).toMatchObject([{ iso: "2026-10-21", kind: "due" }]);
    expect(findDeadlines("Notification No. 4 dated 26 October 2026 was issued.")).toEqual([]);
  });
});

describe("rss feeds", () => {
  it("reads titles, descriptions and dates", () => {
    // Test fixture: RBI RSS jaisa chhota namoona
    const xml = `<rss><channel><item><title><![CDATA[Return filing]]></title><description>&lt;p&gt;Last date is December 15, 2026.&lt;/p&gt;</description><pubDate>Fri, 04 Dec 2026 17:40:00</pubDate></item></channel></rss>`;
    expect(parseRssItems(xml)).toEqual([{ title: "Return filing", text: "Return filing. Last date is December 15, 2026.", published: "2026-12-04" }]);
  });
});

describe("duration choices", () => {
  const item = (iso: string, published?: string): FoundDeadline => ({
    id: iso, sourceId: "gst", sourceOrigin: "https://www.gst.gov.in", category: "GSTR-3B", iso, kind: "due", context: iso, ...(published ? { published } : {}),
  });
  const now = new Date("2026-12-05T06:00:00Z");
  const all = [item("2026-11-01"), item("2026-12-10"), item("2027-01-20"), item("2026-12-12", "2026-06-01"), item("2026-12-10")];

  it("keeps only the chosen window, newest first by due date, without duplicates", () => {
    expect(selectFound(all, { aheadDays: 7, pastDays: 0, publishedDays: 0 }, now).map((f) => f.iso)).toEqual(["2026-12-10", "2026-12-12"]);
    expect(selectFound(all, { aheadDays: 60, pastDays: 90, publishedDays: 0 }, now).map((f) => f.iso)).toEqual(["2026-11-01", "2026-12-10", "2026-12-12", "2027-01-20"]);
  });

  it("filters by how old the notice is, when the notice has a publish date", () => {
    expect(selectFound(all, { aheadDays: 60, pastDays: 90, publishedDays: 30 }, now).map((f) => f.iso)).not.toContain("2026-12-12");
  });
});
