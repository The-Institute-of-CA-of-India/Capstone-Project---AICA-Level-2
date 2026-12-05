import {
  createVaultHeader,
  exportSessionKey,
  importSessionKey,
  sealJson,
  unlockWithHeader,
  unsealJson,
  type SealedRecord,
  type VaultHeader,
} from "../crypto/vaultCrypto";
import type { AuditEntry, DeadlineRule, DispatchQueueItem, RecipientSet, TrashEntry } from "../shared/types";

/**
 * @fileoverview Encrypted storage repository over WebExtension `storage.local` & `storage.session`.
 * Derived key sirf `storage.session` mein rehta hai (disk pe kabhi nahi likha jata).
 */

export interface StorageBackend {
  localGet(keys: string[]): Promise<Record<string, unknown>>;
  localSet(items: Record<string, unknown>): Promise<void>;
  sessionGet(keys: string[]): Promise<Record<string, unknown>>;
  sessionSet(items: Record<string, unknown>): Promise<void>;
  sessionRemove(keys: string[]): Promise<void>;
}

export interface VaultData {
  sets: RecipientSet[];
  rules: DeadlineRule[];
  queue: DispatchQueueItem[];
  dedupKeys: string[];
  audit: AuditEntry[];
  /** Hatayi hui cheezein, wapas laane ke liye */
  trash: TrashEntry[];
  /** AI provider ki key; vault ke andar hi encrypted rehti hai */
  aiKey?: string;
  /** Chuna hua AI connection: provider, base URL, model, aur kab verify hua */
  aiProvider?: string;
  aiBaseUrl?: string;
  aiModel?: string;
  /** Pichli baar load hui model list, taaki dobara kholne par dikhe */
  aiModels?: string[];
  aiVerified?: { providerId: string; baseUrl: string; model: string; at: number };
}

const KEY_HEADER = "wcr_vault_header";
const KEY_DATA = "wcr_vault_data";
const KEY_SESSION_JWK = "wcr_session_jwk";

function emptyVaultData(): VaultData {
  return {
    sets: [],
    rules: [],
    queue: [],
    dedupKeys: [],
    audit: [],
    trash: [],
  };
}

export class EncryptedStore {
  private tail: Promise<unknown> = Promise.resolve();

  constructor(private readonly backend: StorageBackend) {}

  async isInitialized(): Promise<boolean> {
    const res = await this.backend.localGet([KEY_HEADER]);
    return Boolean(res[KEY_HEADER]);
  }

  async isUnlocked(): Promise<boolean> {
    const res = await this.backend.sessionGet([KEY_SESSION_JWK]);
    return Boolean(res[KEY_SESSION_JWK]);
  }

  async setup(passphrase: string, iterations?: number): Promise<void> {
    const already = await this.isInitialized();
    if (already) {
      throw new Error("Vault pehle se initialized hai.");
    }
    const { header, key } = await createVaultHeader(passphrase, iterations);
    const sealedData = await sealJson(key, KEY_DATA, emptyVaultData());
    const jwk = await exportSessionKey(key);

    await this.backend.localSet({
      [KEY_HEADER]: header,
      [KEY_DATA]: sealedData,
    });
    await this.backend.sessionSet({ [KEY_SESSION_JWK]: jwk });
  }

  async unlock(passphrase: string): Promise<void> {
    const res = await this.backend.localGet([KEY_HEADER]);
    const header = res[KEY_HEADER] as VaultHeader | undefined;
    if (!header) {
      throw new Error("Vault initialized nahi hai.");
    }
    const key = await unlockWithHeader(header, passphrase);
    const jwk = await exportSessionKey(key);
    await this.backend.sessionSet({ [KEY_SESSION_JWK]: jwk });
  }

  async lock(): Promise<void> {
    await this.backend.sessionRemove([KEY_SESSION_JWK]);
  }

  private async getActiveKey(): Promise<CryptoKey> {
    const res = await this.backend.sessionGet([KEY_SESSION_JWK]);
    const jwk = res[KEY_SESSION_JWK] as JsonWebKey | undefined;
    if (!jwk) {
      throw new Error("Vault locked hai. Pehle unlock karein.");
    }
    return importSessionKey(jwk);
  }

  async readData(): Promise<VaultData> {
    const key = await this.getActiveKey();
    const res = await this.backend.localGet([KEY_DATA]);
    const sealed = res[KEY_DATA] as SealedRecord | undefined;
    if (!sealed) {
      return emptyVaultData();
    }
    const data = await unsealJson<VaultData>(key, sealed, KEY_DATA);
    // Purane vault mein trash field nahi hota
    return { ...data, trash: data.trash ?? [] };
  }

  /** Read-modify-write ek line mein chalte hain taaki ek change doosre ko overwrite na kare. */
  update<T>(mutate: (data: VaultData) => T): Promise<T> {
    const run = this.tail.then(async () => {
      const data = await this.readData();
      const result = mutate(data);
      await this.writeData(data);
      return result;
    });
    this.tail = run.catch(() => undefined);
    return run;
  }

  async writeData(data: VaultData): Promise<void> {
    const key = await this.getActiveKey();
    // Dedup keys aur audit log ko bounded rakhte hain taaki storage quota overflow na ho
    const bounded: VaultData = {
      ...data,
      dedupKeys: data.dedupKeys.slice(-1000),
      audit: data.audit.slice(-200),
      trash: (data.trash ?? []).slice(-50),
    };
    const sealed = await sealJson(key, KEY_DATA, bounded);
    await this.backend.localSet({ [KEY_DATA]: sealed });
  }
}
