import { describe, it, expect } from "vitest";
import { billedMinutes, canStartSession, maxAffordableMinutes, receipt, sessionLimitMs } from "./billing";

describe("per-minute billing", () => {
  it("₹25/min for exactly 4 min => fee 100, GST 18, total 118", () => {
    const r = receipt(25, 4 * 60_000, 0.18);
    expect(r).toEqual({ billedMinutes: 4, fee: 100, gst: 18, total: 118 });
  });
  it("charges every started minute in full, never per second", () => {
    expect(billedMinutes(1)).toBe(1); // 0:00.001
    expect(billedMinutes(59_000)).toBe(1);
    expect(billedMinutes(60_000)).toBe(1);
    expect(billedMinutes(61_000)).toBe(2); // 1:01 => 2 minutes
    expect(receipt(25, 4 * 60_000 + 1_000, 0.18).fee).toBe(125);
    expect(receipt(25, 30_000, 0.18).fee).toBe(25); // 30 s still costs one full minute
  });
  it("has no upper limit on the rate", () => {
    expect(receipt(5000, 2 * 60_000, 0.18).total).toBe(11800);
  });
  it("needs 5 full minutes (incl. GST) to start", () => {
    expect(canStartSession(147.5, 25, 5, 0.18)).toBe(true);
    expect(canStartSession(147.49, 25, 5, 0.18)).toBe(false);
    expect(maxAffordableMinutes(500, 25, 0.18)).toBe(16);
    expect(sessionLimitMs(500, 25, 0.18)).toBe(16 * 60_000);
  });
});
