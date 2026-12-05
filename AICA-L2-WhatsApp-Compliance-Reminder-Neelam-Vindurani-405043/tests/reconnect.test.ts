import { describe, expect, it } from "vitest";
import { createConnector } from "../src/background/connect";
import { claimPage } from "../src/whatsapp/once";

// Test fixture: fake tab jisme script inject hone ke baad hi jawab aata hai
function tab(connected: boolean, injectionWorks = true) {
  const log = { injected: 0 };
  const connect = createConnector({
    ping: async () => {
      if (!connected) throw new Error("Receiving end does not exist");
    },
    inject: async () => {
      log.injected++;
      await new Promise((r) => setTimeout(r, 5));
      connected = injectionWorks;
    },
  });
  return { connect, log };
}

describe("reconnecting to the WhatsApp tab", () => {
  it("leaves a connected tab alone", async () => {
    const t = tab(true);
    expect(await t.connect(1)).toBe(true);
    expect(t.log.injected).toBe(0);
  });

  it("injects only once even when asked twice at the same time", async () => {
    const t = tab(false);
    expect(await Promise.all([t.connect(1), t.connect(1)])).toEqual([true, true]);
    expect(t.log.injected).toBe(1);
  });

  it("reports failure honestly", async () => {
    expect(await tab(false, false).connect(1)).toBe(false);
  });
});

describe("one live listener per page", () => {
  it("refuses a second copy while the first is alive", () => {
    const page = {};
    expect(claimPage(page, () => true)).toBe(true);
    expect(claimPage(page, () => true)).toBe(false);
  });

  it("lets a new copy take over after the extension was reloaded", () => {
    const page = {};
    let alive = true;
    claimPage(page, () => alive);
    alive = false;
    expect(claimPage(page, () => true)).toBe(true);
  });

  it("treats a throwing old copy as dead", () => {
    const page = {};
    claimPage(page, () => {
      throw new Error("context invalidated");
    });
    expect(claimPage(page, () => true)).toBe(true);
  });
});
