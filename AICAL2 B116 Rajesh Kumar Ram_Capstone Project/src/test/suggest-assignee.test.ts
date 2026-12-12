import { describe, expect, it } from "vitest";
import { suggestAssignee } from "@/lib/data";

const team = [
  { id: "fc", job_role: "Financial Controller" },
  { id: "tr", job_role: "Treasury Ops" },
  { id: "tx", job_role: "Tax Specialist" },
];

describe("suggestAssignee", () => {
  it("picks the member whose role owns the category", () => {
    expect(suggestAssignee("Treasury", team)).toBe("tr");
    expect(suggestAssignee("Tax", team)).toBe("tx");
  });
  it("falls back to the next preferred role", () => {
    expect(suggestAssignee("Consolidation", team)).toBe("fc");
  });
  it("returns null when nobody fits", () => {
    expect(suggestAssignee("Costing", team)).toBeNull();
    expect(suggestAssignee("Unknown", team)).toBeNull();
  });
});
