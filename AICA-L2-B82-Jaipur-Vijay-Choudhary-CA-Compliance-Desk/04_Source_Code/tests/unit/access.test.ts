import { describe, expect, it } from "vitest";
import { navItems } from "@/lib/nav";
import { inviteSchema, newPasswordSchema } from "@/lib/validation";

describe("navigation", () => {
  it("shows five tabs to the owner", () => {
    expect(navItems("owner").map((i) => i.label)).toEqual(["Today", "Clients", "Remind", "Payments", "More"]);
  });
  it("hides Payments from staff", () => {
    expect(navItems("staff").map((i) => i.href)).not.toContain("/payments");
  });
});

describe("form validation", () => {
  it("tidies an invited email address", () => {
    expect(inviteSchema.parse({ email: " A@Example.TEST ", full_name: "A" }).email).toBe("a@example.test");
  });
  it("rejects short or mismatched passwords", () => {
    expect(newPasswordSchema.safeParse({ password: "short", confirm: "short" }).success).toBe(false);
    expect(
      newPasswordSchema.safeParse({ password: "long-enough-1", confirm: "long-enough-2" }).success,
    ).toBe(false);
  });
});
