import { describe, expect, it } from "vitest";

import { ragFor } from "@/lib/dashboard/compute";
import { renewalRag } from "@/lib/renewals/compute";

describe("renewal RAG on /renewals: red <= 30 days, amber <= 60, yellow <= 90, green beyond", () => {
  it.each([
    [-1, "lapsed"],
    [0, "red"],
    [30, "red"],
    [31, "amber"],
    [60, "amber"],
    [61, "yellow"],
    [90, "yellow"],
    [91, "green"],
    [365, "green"],
  ] as const)("%i days left is %s", (days, colour) => {
    expect(renewalRag(days)).toBe(colour);
  });
});

describe("dashboard expiry RAG: red <= 30 days, amber <= 60, green beyond", () => {
  it.each([
    [0, "red"],
    [30, "red"],
    [31, "amber"],
    [60, "amber"],
    [61, "green"],
  ] as const)("%i days left is %s", (days, colour) => {
    expect(ragFor(days)).toBe(colour);
  });
});
