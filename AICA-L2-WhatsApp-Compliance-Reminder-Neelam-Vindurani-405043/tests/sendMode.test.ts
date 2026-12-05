import { describe, expect, it } from "vitest";
import { dispatchModeFor } from "../src/analyzer/setDiff";
import { validateRecipientSet } from "../src/shared/schemas";

// Test fixture: synthetic recipient set
const base = { id: "s1", name: "Sample group", createdAt: 1, updatedAt: 1 };

describe("send mode of a recipient set", () => {
  it("a group set always sends to the one group chat, never falls back to each person", () => {
    expect(dispatchModeFor({ preferBroadcastIfPresent: true })).toBe("BROADCAST_CHAT");
    expect(dispatchModeFor({ preferBroadcastIfPresent: false })).toBe("INDIVIDUAL_SET");
  });

  it("allows a group set without member names", () => {
    expect(validateRecipientSet({ ...base, preferBroadcastIfPresent: true, members: [] })?.members).toEqual([]);
  });

  it("still requires people for an individual set", () => {
    expect(validateRecipientSet({ ...base, preferBroadcastIfPresent: false, members: [] })).toBeNull();
  });
});
