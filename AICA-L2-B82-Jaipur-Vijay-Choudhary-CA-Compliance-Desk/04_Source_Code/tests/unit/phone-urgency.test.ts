import { describe, expect, it } from "vitest";
import { normalisePhone } from "@/lib/phone";
import { urgency } from "@/lib/urgency";

describe("phone numbers", () => {
  // All numbers are invented.
  it.each([
    ["9000000000", "919000000000"],
    ["+91 90000-00000", "919000000000"],
    ["090000 00000", "919000000000"],
    ["0091 9000000000", "919000000000"],
    ["9100000000", "919100000000"],
    ["919000000000", "919000000000"],
  ])("normalises %s", (input, output) => expect(normalisePhone(input)).toBe(output));

  it.each(["", "12345", "1000000000", "+1 555 000 0000", "9000000000 / 9000000001"])(
    "rejects %j",
    (input) => expect(normalisePhone(input)).toBeNull(),
  );
});

describe("urgency labels", () => {
  const today = "2026-12-10";
  it.each([
    ["2026-12-09", "red", "Overdue by 1 day"],
    ["2026-11-10", "red", "Overdue by 30 days"],
    ["2026-12-10", "red", "Due today"],
    ["2026-12-11", "orange", "Due tomorrow"],
    ["2026-12-12", "yellow", "Due in 2 days"],
    ["2026-12-13", "grey", "Due in 3 days"],
  ])("%s is %s", (due, tone, label) => expect(urgency(due, today)).toEqual({ tone, label }));
});
