import { describe, expect, it } from "vitest";
import { cronAuthorised } from "@/lib/cron-auth";

const secret = "invented-test-secret-0123456789abcdef";

describe("daily job authorisation", () => {
  it("accepts only the exact secret", () => {
    expect(cronAuthorised(`Bearer ${secret}`, secret)).toBe(true);
    expect(cronAuthorised(`Bearer ${secret}x`, secret)).toBe(false);
    expect(cronAuthorised(secret, secret)).toBe(false);
    expect(cronAuthorised(null, secret)).toBe(false);
  });
  it("stays closed when no usable secret is configured", () => {
    expect(cronAuthorised("Bearer undefined", undefined)).toBe(false);
    expect(cronAuthorised("Bearer short", "short")).toBe(false);
  });
});
