import { randomBytes } from "node:crypto";
import { describe, expect, it } from "vitest";
import { balanceLabel, buildLedger, formatMoney, sumMoney } from "@/lib/ledger";
import { planPayments } from "@/lib/messaging/plan-payments";
import { open, parseKey, seal } from "@/lib/vault/crypto";

describe("vault encryption", () => {
  const key = randomBytes(32);
  const context = { id: "entry-1", client_id: "client-1" };
  const secret = { username: "test-user", password: "invented-पासवर्ड-1" };

  it("round-trips and keeps nothing readable", () => {
    const sealed = seal(secret, context, key);
    expect(open(sealed, context, key)).toEqual(secret);
    expect(Buffer.from(sealed.ciphertext, "base64").toString()).not.toContain("test-user");
  });

  it("uses a fresh IV every time", () => {
    const a = seal(secret, context, key);
    const b = seal(secret, context, key);
    expect(a.iv).not.toBe(b.iv);
    expect(a.ciphertext).not.toBe(b.ciphertext);
  });

  it("will not open with another key, another client, or after tampering", () => {
    const sealed = seal(secret, context, key);
    expect(() => open(sealed, context, randomBytes(32))).toThrow();
    expect(() => open(sealed, { ...context, client_id: "client-2" }, key)).toThrow();
    const bytes = Buffer.from(sealed.ciphertext, "base64");
    bytes[0] ^= 1;
    expect(() => open({ ...sealed, ciphertext: bytes.toString("base64") }, context, key)).toThrow();
    const short = Buffer.from(sealed.auth_tag, "base64").subarray(0, 4).toString("base64");
    expect(() => open({ ...sealed, auth_tag: short }, context, key)).toThrow();
  });

  it("insists on a 32-byte key", () => {
    expect(() => parseKey(undefined)).toThrow();
    expect(() => parseKey("c2hvcnQ=")).toThrow();
    expect(parseKey(key.toString("base64"))).toEqual(key);
  });
});

describe("ledger", () => {
  const bills = [
    { id: "b2", kind: "fee" as const, bill_date: "2026-12-02", amount: 1000.1, description: null },
    { id: "b1", kind: "opening" as const, bill_date: "2026-12-05", amount: 500.2, description: null },
  ];
  const receipts = [
    { id: "r1", received_on: "2026-12-02", amount: 200, mode: "UPI", reference: null },
  ];

  it("puts the opening balance first and keeps a running balance without rounding errors", () => {
    expect(buildLedger(bills, receipts).map((l) => [l.id, l.balance])).toEqual([
      ["b1", 500.2],
      ["b2", 1500.3],
      ["r1", 1300.3],
    ]);
    expect(sumMoney([0.1, 0.2])).toBe(0.3);
  });

  it("formats rupees the Indian way", () => {
    expect(formatMoney(150000)).toBe("1,50,000");
    expect(formatMoney(1500.5)).toBe("1,500.50");
    expect(balanceLabel(-200)).toBe("₹200 advance");
    expect(balanceLabel(0)).toBe("Nothing due");
  });
});

describe("payment reminder planning", () => {
  const debtor = (client_id: string, net_due = 100, mobile: string | null = "919000000000") => ({
    client_id,
    net_due,
    mobile,
    bill_day: 2,
  });
  const ids = (r: ReturnType<typeof planPayments>) => r.queue.map((d) => d.client_id);

  it("waits for the fee day when automatic", () => {
    expect(ids(planPayments([debtor("a")], [], "2026-12-01", { automatic: true }))).toEqual([]);
    expect(ids(planPayments([debtor("a")], [], "2026-12-02", { automatic: true }))).toEqual(["a"]);
    expect(ids(planPayments([debtor("a")], [], "2026-12-01", { automatic: false }))).toEqual(["a"]);
  });

  it("queues once a month, judged by the date in India", () => {
    // 30 Nov 20:00 UTC is already 1 December in India.
    const past = [{ client_id: "a", status: "sent", queued_at: "2026-11-30T20:00:00Z" }];
    expect(ids(planPayments([debtor("a")], past, "2026-12-10", { automatic: true }))).toEqual([]);
    expect(ids(planPayments([debtor("a")], past, "2027-01-02", { automatic: true }))).toEqual(["a"]);
    expect(ids(planPayments([debtor("a")], past, "2026-12-10", { automatic: false }))).toEqual(["a"]);
  });

  it("skips settled clients and counts missing numbers", () => {
    const result = planPayments([debtor("paid", 0), debtor("adv", -5), debtor("x", 5, null)], [], "2026-12-10", {
      automatic: false,
    });
    expect(result).toEqual({ queue: [], withoutMobile: 1 });
  });
});
