import { describe, expect, it } from "vitest";
import {
  createVaultHeader,
  exportSessionKey,
  importSessionKey,
  sealJson,
  unlockWithHeader,
  unsealJson,
  validatePassphraseStrength,
} from "../src/crypto/vaultCrypto";

// Test mein fast iterations use karte hain; production default 600,000 hai
const TEST_ITERATIONS = 10_000;

describe("vaultCrypto", () => {
  it("rejects weak passphrases", () => {
    expect(validatePassphraseStrength("12345").ok).toBe(false);
    expect(validatePassphraseStrength("aaaaaaaaaaaa").ok).toBe(false);
    expect(validatePassphraseStrength("correct horse staple").ok).toBe(true);
  });

  it("creates vault, unlocks with right passphrase, rejects wrong passphrase", async () => {
    const { header, key } = await createVaultHeader("tax-vault-passphrase-2026", TEST_ITERATIONS);
    expect(header.salt.length).toBeGreaterThan(10);

    const unlocked = await unlockWithHeader(header, "tax-vault-passphrase-2026");
    const sealed = await sealJson(key, "set:gst-clients", { name: "GST Monthly", count: 5 });
    const opened = await unsealJson<{ name: string; count: number }>(unlocked, sealed, "set:gst-clients");
    expect(opened).toEqual({ name: "GST Monthly", count: 5 });

    await expect(unlockWithHeader(header, "wrong-passphrase-here")).rejects.toThrow();
  });

  it("detects AAD metadata tampering (swapped id or timestamp)", async () => {
    const { key } = await createVaultHeader("another-strong-pass-99", TEST_ITERATIONS);
    const sealed = await sealJson(key, "set:1", { secret: "data" }, 1700000000000);

    // Timestamp badalne par AES-GCM decrypt fail hona chahiye
    await expect(
      unsealJson(key, { ...sealed, ts: 1700000000001 }, "set:1")
    ).rejects.toThrow();

    // ID badalne par bhi fail hona chahiye
    await expect(
      unsealJson(key, { ...sealed, id: "set:2" }, "set:2")
    ).rejects.toThrow();
  });

  it("roundtrips session key via JWK export/import", async () => {
    const { key } = await createVaultHeader("session-jwk-passphrase", TEST_ITERATIONS);
    const sealed = await sealJson(key, "item:1", { hello: "world" });
    const jwk = await exportSessionKey(key);
    const reimported = await importSessionKey(jwk);
    const opened = await unsealJson<{ hello: string }>(reimported, sealed, "item:1");
    expect(opened.hello).toBe("world");
  });
});
