import { createHash, timingSafeEqual } from "node:crypto";

const digest = (value: string) => createHash("sha256").update(value).digest();

/** Refuses everything if the secret is missing or too short to be safe. */
export function cronAuthorised(header: string | null, secret: string | undefined): boolean {
  if (!secret || secret.length < 32 || !header) return false;
  return timingSafeEqual(digest(header), digest(`Bearer ${secret}`));
}
