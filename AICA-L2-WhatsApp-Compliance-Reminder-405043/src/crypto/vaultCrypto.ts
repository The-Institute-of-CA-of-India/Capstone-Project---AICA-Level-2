/**
 * @fileoverview Pure WebCrypto AES-256-GCM + PBKDF2-SHA-256 vault cryptography.
 * Zero extension APIs — Node (Vitest) aur browser dono mein isolate test hota hai.
 */

export const PBKDF2_ITERATIONS = 600_000;
export const SALT_BYTES = 16;
export const IV_BYTES = 12;
export const VAULT_FORMAT_VERSION = 1;

export interface SealedRecord {
  v: number;
  id: string;
  ts: number;
  iv: string; // base64
  ct: string; // base64
}

export interface VaultHeader {
  v: number;
  salt: string; // base64 (16 bytes)
  iterations: number;
  /** Verifier record jo sahi passphrase confirm karta hai */
  verifier: SealedRecord;
}

const enc = new TextEncoder();
const dec = new TextDecoder();

function toBase64(bytes: Uint8Array): string {
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]!);
  }
  return btoa(bin);
}

function fromBase64(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    out[i] = bin.charCodeAt(i);
  }
  return out;
}

function buildAad(id: string, ts: number, version: number): Uint8Array {
  // Record metadata ko AAD mein bind karte hain taaki ciphertext swap na ho sake
  return enc.encode(`wcr:v${version}:${id}:${ts}`);
}

export function validatePassphraseStrength(passphrase: string): { ok: boolean; reason?: string } {
  const trimmed = passphrase.trim();
  if (trimmed.length < 10) {
    return { ok: false, reason: "Passphrase kam se kam 10 characters ka hona chahiye." };
  }
  const uniqueChars = new Set(trimmed).size;
  if (uniqueChars < 4) {
    return { ok: false, reason: "Passphrase bahut weak hai; alag characters/words use karein." };
  }
  return { ok: true };
}

export function randomBytes(len: number): Uint8Array {
  const buf = new Uint8Array(len);
  crypto.getRandomValues(buf);
  return buf;
}

export async function deriveAesKey(
  passphrase: string,
  salt: Uint8Array,
  iterations = PBKDF2_ITERATIONS
): Promise<CryptoKey> {
  const keyMaterial = await crypto.subtle.importKey(
    "raw",
    enc.encode(passphrase),
    "PBKDF2",
    false,
    ["deriveKey"]
  );

  return crypto.subtle.deriveKey(
    {
      name: "PBKDF2",
      salt: salt as Uint8Array<ArrayBuffer>,
      iterations,
      hash: "SHA-256",
    },
    keyMaterial,
    { name: "AES-GCM", length: 256 },
    true,
    ["encrypt", "decrypt"]
  );
}

export async function exportSessionKey(key: CryptoKey): Promise<JsonWebKey> {
  return crypto.subtle.exportKey("jwk", key);
}

export async function importSessionKey(jwk: JsonWebKey): Promise<CryptoKey> {
  return crypto.subtle.importKey(
    "jwk",
    jwk,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"]
  );
}

export async function sealJson<T>(
  key: CryptoKey,
  id: string,
  payload: T,
  ts = Date.now()
): Promise<SealedRecord> {
  const iv = randomBytes(IV_BYTES);
  const plaintext = enc.encode(JSON.stringify(payload));
  const aad = buildAad(id, ts, VAULT_FORMAT_VERSION);

  const cipherBuf = await crypto.subtle.encrypt(
    {
      name: "AES-GCM",
      iv: iv as Uint8Array<ArrayBuffer>,
      additionalData: aad as Uint8Array<ArrayBuffer>,
    },
    key,
    plaintext
  );

  return {
    v: VAULT_FORMAT_VERSION,
    id,
    ts,
    iv: toBase64(iv),
    ct: toBase64(new Uint8Array(cipherBuf)),
  };
}

export async function unsealJson<T>(
  key: CryptoKey,
  record: SealedRecord,
  expectedId?: string
): Promise<T> {
  if (expectedId !== undefined && record.id !== expectedId) {
    throw new Error("Tamper detected: record id mismatch");
  }
  const iv = fromBase64(record.iv);
  const ct = fromBase64(record.ct);
  const aad = buildAad(record.id, record.ts, record.v);

  const plainBuf = await crypto.subtle.decrypt(
    {
      name: "AES-GCM",
      iv: iv as Uint8Array<ArrayBuffer>,
      additionalData: aad as Uint8Array<ArrayBuffer>,
    },
    key,
    ct as Uint8Array<ArrayBuffer>
  );

  return JSON.parse(dec.decode(plainBuf)) as T;
}

export async function createVaultHeader(
  passphrase: string,
  iterations = PBKDF2_ITERATIONS
): Promise<{ header: VaultHeader; key: CryptoKey }> {
  const strength = validatePassphraseStrength(passphrase);
  if (!strength.ok) {
    throw new Error(strength.reason);
  }
  const salt = randomBytes(SALT_BYTES);
  const key = await deriveAesKey(passphrase, salt, iterations);
  const verifier = await sealJson(key, "vault:verifier", { check: "WCR_VAULT_OK" });

  return {
    header: {
      v: VAULT_FORMAT_VERSION,
      salt: toBase64(salt),
      iterations,
      verifier,
    },
    key,
  };
}

export async function unlockWithHeader(
  header: VaultHeader,
  passphrase: string
): Promise<CryptoKey> {
  const salt = fromBase64(header.salt);
  const key = await deriveAesKey(passphrase, salt, header.iterations);
  const verified = await unsealJson<{ check: string }>(key, header.verifier, "vault:verifier");
  if (verified.check !== "WCR_VAULT_OK") {
    throw new Error("Invalid vault verifier");
  }
  return key;
}
