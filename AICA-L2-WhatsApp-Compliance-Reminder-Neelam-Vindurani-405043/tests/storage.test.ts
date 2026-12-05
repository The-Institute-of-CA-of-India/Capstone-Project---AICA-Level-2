import { describe, expect, it } from "vitest";
import { EncryptedStore, type StorageBackend } from "../src/storage/encryptedStore";

function createMemoryBackend(): StorageBackend {
  const local = new Map<string, unknown>();
  const session = new Map<string, unknown>();
  return {
    async localGet(keys) {
      const out: Record<string, unknown> = {};
      for (const k of keys) if (local.has(k)) out[k] = local.get(k);
      return out;
    },
    async localSet(items) {
      for (const [k, v] of Object.entries(items)) local.set(k, v);
    },
    async sessionGet(keys) {
      const out: Record<string, unknown> = {};
      for (const k of keys) if (session.has(k)) out[k] = session.get(k);
      return out;
    },
    async sessionSet(items) {
      for (const [k, v] of Object.entries(items)) session.set(k, v);
    },
    async sessionRemove(keys) {
      for (const k of keys) session.delete(k);
    },
  };
}

describe("EncryptedStore", () => {
  it("encrypts data at rest and refuses reads when locked", async () => {
    const backend = createMemoryBackend();
    const store = new EncryptedStore(backend);

    expect(await store.isInitialized()).toBe(false);
    await store.setup("ca-office-vault-2026", 10_000);
    expect(await store.isInitialized()).toBe(true);
    expect(await store.isUnlocked()).toBe(true);

    const data = await store.readData();
    data.dedupKeys.push("GSTR-3B:2026-12:set1");
    await store.writeData(data);

    // Lock hone ke baad read fail hona chahiye
    await store.lock();
    expect(await store.isUnlocked()).toBe(false);
    await expect(store.readData()).rejects.toThrow("Vault locked");

    // Unlock ke baad data intact milna chahiye
    await store.unlock("ca-office-vault-2026");
    const reloaded = await store.readData();
    expect(reloaded.dedupKeys).toEqual(["GSTR-3B:2026-12:set1"]);
  });

  it("does not lose changes when updates overlap", async () => {
    const store = new EncryptedStore(createMemoryBackend());
    await store.setup("ca-office-vault-2026", 10_000);
    await Promise.all(["a", "b", "c"].map((k) => store.update((d) => void d.dedupKeys.push(k))));
    expect((await store.readData()).dedupKeys).toEqual(["a", "b", "c"]);
  });
});
