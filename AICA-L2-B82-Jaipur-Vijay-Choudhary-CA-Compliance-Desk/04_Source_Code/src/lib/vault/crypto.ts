/**
 * AES-256-GCM for portal logins. Username and password are sealed together with
 * a fresh IV. The entry and client ids are authenticated too, so ciphertext
 * copied onto another client will not open.
 */
import { createCipheriv, createDecipheriv, randomBytes } from "node:crypto";

export type Secret = { username: string; password: string };
export type Sealed = { ciphertext: string; iv: string; auth_tag: string; key_version: number };
export type Context = { id: string; client_id: string };

export const KEY_VERSION = 1;

export function parseKey(value: string | undefined): Buffer {
  const key = Buffer.from(value ?? "", "base64");
  if (key.length !== 32) {
    throw new Error("VAULT_KEY must be 32 random bytes in base64. See .env.example.");
  }
  return key;
}

const aad = (context: Context, version: number) =>
  Buffer.from(`${context.id}:${context.client_id}:v${version}`);

export function seal(secret: Secret, context: Context, key: Buffer): Sealed {
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", key, iv);
  cipher.setAAD(aad(context, KEY_VERSION));
  const data = Buffer.concat([cipher.update(JSON.stringify(secret), "utf8"), cipher.final()]);
  return {
    ciphertext: data.toString("base64"),
    iv: iv.toString("base64"),
    auth_tag: cipher.getAuthTag().toString("base64"),
    key_version: KEY_VERSION,
  };
}

/** Throws if the key is wrong or anything has been altered. */
export function open(sealed: Sealed, context: Context, key: Buffer): Secret {
  const tag = Buffer.from(sealed.auth_tag, "base64");
  const decipher = createDecipheriv("aes-256-gcm", key, Buffer.from(sealed.iv, "base64"), {
    authTagLength: 16,
  });
  decipher.setAAD(aad(context, sealed.key_version));
  decipher.setAuthTag(tag);
  const data = Buffer.concat([
    decipher.update(Buffer.from(sealed.ciphertext, "base64")),
    decipher.final(),
  ]);
  return JSON.parse(data.toString("utf8")) as Secret;
}
