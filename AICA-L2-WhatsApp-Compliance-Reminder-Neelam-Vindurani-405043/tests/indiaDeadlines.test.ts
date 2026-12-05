import { describe, expect, it } from "vitest";
import { computeDaysRemaining, detectCategory } from "../src/analyzer/complianceAnalyzer";
import { fetchPortalEvents } from "../src/background/portalSync";

describe("TDS wording used by the income tax calendar", () => {
  // Test fixture: 2026-12-05 ko live calendar se li gayi lines
  it("treats a tax deduction deposit as TDS even without the word TDS", () => {
    for (const text of [
      "Statutory Forms Filling Due Date: Due date for deposit of tax deducted/collected for the month of November, 2026",
      "Due date for payment of tax deducted at source for November",
      "Challan-cum-statement of deduction of tax under section 393(1)",
    ]) {
      expect(detectCategory(text).category, text).toBe("TDS");
    }
  });

  it("does not call collection-only notices TDS", () => {
    for (const text of [
      "Securities Transaction Tax - Due date for deposit of tax collected for the month of November, 2026",
      "Gross and Net GST revenue collections for the month of November, 2026",
      "Declaration by a buyer for obtaining goods without collection of tax",
    ]) {
      expect(detectCategory(text).category, text).toBe("CUSTOM");
    }
  });
});

describe("days are counted on the India calendar", () => {
  // 4 Dec 20:00 UTC = 5 Dec 01:30 IST
  const lateNight = new Date("2026-12-04T20:00:00Z");

  it("uses the Indian date between midnight and 05:30", () => {
    expect(computeDaysRemaining("2026-12-05", lateNight)).toBe(0);
    expect(computeDaysRemaining("2026-12-12", lateNight)).toBe(7);
    expect(computeDaysRemaining("2026-12-04", lateNight)).toBe(-1);
  });

  it("keeps the same date just before Indian midnight", () => {
    expect(computeDaysRemaining("2026-12-04", new Date("2026-12-04T18:29:00Z"))).toBe(0);
  });

  it("fetches the calendar month that India is in", async () => {
    const urls: string[] = [];
    // Test fixture: network ki jagah sirf URL record karte hain
    const fetchFn = (async (url: string) => {
      urls.push(url);
      return new Response("[]");
    }) as unknown as typeof fetch;
    await fetchPortalEvents({ gst: false, incomeTax: true, now: new Date("2026-11-30T20:00:00Z"), fetchFn });
    expect(urls).toHaveLength(1);
    expect(urls[0]).toContain("month=12");
  });
});
