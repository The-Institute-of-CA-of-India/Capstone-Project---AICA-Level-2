import { describe, expect, it } from "vitest";

import { buildClaimsView, type ClaimRecord, type ClaimsFilters, type PremiumByClass } from "@/lib/claims/compute";

const claim = (claimNo: string, dateOfLoss: string, paid: number, reserve: number, status = "settled", className = "Property"): ClaimRecord => ({
  id: claimNo,
  claimNo,
  className,
  policyNo: "IG/PAR/2025-26/0001",
  dateOfLoss,
  intimationDate: dateOfLoss,
  cause: "Fire",
  location: null,
  status,
  surveyor: null,
  reserve,
  paid,
  closedDate: null,
});
const CR = 10_000_000;
const ALL: ClaimsFilters = { classes: [], from: null, to: null, statuses: [] };

describe("loss ratio = incurred / premium, by FY of the date of loss", () => {
  const claims = [
    claim("A", "2025-03-31", 3 * CR, 3 * CR), // FY2024-25: 3 Cr
    claim("B", "2025-04-01", 2 * CR, 5 * CR, "open"), // FY2025-26: paid 2 + outstanding 3 = 5 Cr
    claim("C", "2026-03-31", 4 * CR, 1 * CR), // FY2025-26: reserve below paid, outstanding 0, incurred 4 Cr
    claim("D", "2025-06-01", 1 * CR, 1 * CR, "repudiated", "Marine"), // other class
  ];
  const premiums: PremiumByClass[] = [
    { fy: "FY2024-25", className: "Property", premium: 10 * CR },
    { fy: "FY2025-26", className: "Property", premium: 20 * CR },
    { fy: "FY2025-26", className: "Marine", premium: 5 * CR },
  ];

  it("uses incurred = paid + max(reserve - paid, 0) and splits at 31 March / 1 April", () => {
    const lr = buildClaimsView(claims, premiums, ALL, "2026-03-31").lossRatio;
    expect(lr).toEqual([
      { fy: "FY2024-25", premium: 10 * CR, incurred: 3 * CR, ratio: 0.3 },
      { fy: "FY2025-26", premium: 25 * CR, incurred: 10 * CR, ratio: 0.4 },
    ]);
  });

  it("counts every status (a ratio needs every claim) but only the selected classes", () => {
    const lr = buildClaimsView(claims, premiums, { ...ALL, classes: ["Property"], statuses: ["settled"] }, "2026-03-31").lossRatio;
    expect(lr.find((r) => r.fy === "FY2025-26")).toEqual({ fy: "FY2025-26", premium: 20 * CR, incurred: 9 * CR, ratio: 0.45 });
  });

  it("leaves out losses after the as-at date and FYs without premium", () => {
    const view = buildClaimsView([...claims, claim("E", "2026-04-02", 9 * CR, 9 * CR)], premiums, ALL, "2026-03-31");
    expect(view.lossRatio.map((r) => r.fy)).toEqual(["FY2024-25", "FY2025-26"]);
    const old = buildClaimsView([claim("F", "2019-05-01", CR, CR)], premiums, ALL, "2026-03-31");
    expect(old.noPremiumFys).toContain("FY2019-20");
    expect(old.lossRatio.every((r) => r.fy !== "FY2019-20")).toBe(true);
  });
});
