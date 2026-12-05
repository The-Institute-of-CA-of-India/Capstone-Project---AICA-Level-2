import { describe, expect, it } from "vitest";

import { fyBounds, fyLabel, fyOf, fyStartYear, parseFy } from "@/lib/fy";

describe("financial year (1 April to 31 March)", () => {
  it("puts 31 March in the FY that is ending and 1 April in the next", () => {
    expect(fyOf("2025-03-31")).toBe("FY2024-25");
    expect(fyOf("2025-04-01")).toBe("FY2025-26");
    expect(fyOf("2026-03-31")).toBe("FY2025-26");
    expect(fyOf("2026-04-01")).toBe("FY2026-27");
  });

  it("reads timestamps as the calendar date in India", () => {
    // 31 Mar 2026 19:00 UTC is 1 Apr 2026 00:30 IST.
    expect(fyOf("2026-03-31T19:00:00Z")).toBe("FY2026-27");
    // 31 Mar 2026 18:00 UTC is 31 Mar 23:30 IST.
    expect(fyOf("2026-03-31T18:00:00Z")).toBe("FY2025-26");
    expect(fyOf(new Date("2025-03-31T18:29:59Z"))).toBe("FY2024-25");
    expect(fyOf(new Date("2025-03-31T18:30:00Z"))).toBe("FY2025-26");
  });

  it("handles January to March and the century wrap", () => {
    expect(fyStartYear("2025-01-15")).toBe(2024);
    expect(fyStartYear("2024-12-31")).toBe(2024);
    expect(fyLabel(2099)).toBe("FY2099-00");
  });

  it("parses and bounds labels", () => {
    expect(parseFy("FY2024-25")).toBe(2024);
    expect(parseFy("FY2024-26")).toBeNull();
    expect(parseFy("2024-25")).toBeNull();
    expect(fyBounds(2024)).toEqual({ start: "2024-04-01", end: "2025-03-31" });
  });

  it("rejects invalid dates", () => {
    expect(() => fyOf("not a date")).toThrow(RangeError);
  });
});
