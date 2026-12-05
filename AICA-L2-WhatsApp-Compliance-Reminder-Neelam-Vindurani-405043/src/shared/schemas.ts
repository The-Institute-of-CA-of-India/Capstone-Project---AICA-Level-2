import type { DeadlineEvent, DeadlineRule, FilingCategory, RecipientMember, RecipientSet } from "./types";

/**
 * Runtime schema validators: har untrusted message boundary par strict check
 * taaki spoofed ya malformed payload aage na badh sake.
 */

const VALID_CATEGORIES = new Set<FilingCategory>([
  "GSTR-1",
  "GSTR-3B",
  "CMP-08",
  "GSTR-4",
  "GSTR-9",
  "ITR",
  "TAX_AUDIT",
  "TDS",
  "ADVANCE_TAX",
  "ROC",
  "CUSTOM",
]);

export function isNonEmptyString(val: unknown, maxLen = 2000): val is string {
  return typeof val === "string" && val.trim().length > 0 && val.length <= maxLen;
}

export function sanitizeText(raw: string, maxLen = 4000): string {
  // Control characters hatakar whitespace normalize karte hain
  return raw.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, " ").replace(/\s+/g, " ").trim().slice(0, maxLen);
}

/** Message ke liye: control characters hatate hain par line breaks bachate hain. */
export function sanitizeMultiline(raw: string, maxLen = 2000): string {
  return raw
    .replace(/\r\n?/g, "\n")
    .split("\n")
    .map((line) => sanitizeText(line, maxLen))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
    .slice(0, maxLen);
}

export function validateDeadlineEvent(input: unknown): DeadlineEvent | null {
  if (!input || typeof input !== "object") return null;
  const obj = input as Record<string, unknown>;
  if (!isNonEmptyString(obj.id, 128)) return null;
  if (!isNonEmptyString(obj.sourceOrigin, 256)) return null;
  if (!isNonEmptyString(obj.rawText, 4000)) return null;
  if (typeof obj.capturedAt !== "number" || !Number.isFinite(obj.capturedAt)) return null;

  // Sirf https origin allow karein
  let parsedOrigin: URL;
  try {
    parsedOrigin = new URL(obj.sourceOrigin);
  } catch {
    return null;
  }
  if (parsedOrigin.protocol !== "https:") return null;

  return {
    id: obj.id,
    sourceOrigin: parsedOrigin.origin,
    rawText: sanitizeText(obj.rawText, 4000),
    capturedAt: obj.capturedAt,
  };
}

export function validateRecipientMember(input: unknown): RecipientMember | null {
  if (!input || typeof input !== "object") return null;
  const obj = input as Record<string, unknown>;
  if (!isNonEmptyString(obj.name, 120)) return null;
  const phone = obj.phone === undefined ? undefined : isNonEmptyString(obj.phone, 24) ? sanitizeText(obj.phone, 24) : null;
  if (phone === null) return null;
  return {
    name: sanitizeText(obj.name, 120),
    ...(phone ? { phone } : {}),
  };
}

export function validateRecipientSet(input: unknown): RecipientSet | null {
  if (!input || typeof input !== "object") return null;
  const obj = input as Record<string, unknown>;
  if (!isNonEmptyString(obj.id, 128)) return null;
  if (!isNonEmptyString(obj.name, 120)) return null;
  if (typeof obj.preferBroadcastIfPresent !== "boolean") return null;
  if (!Array.isArray(obj.members) || obj.members.length > 500) return null;
  // Group set mein message ek hi chat ko jaata hai, isliye member naam zaroori nahi
  if (obj.members.length === 0 && !obj.preferBroadcastIfPresent) return null;

  const members: RecipientMember[] = [];
  for (const m of obj.members) {
    const valid = validateRecipientMember(m);
    if (!valid) return null;
    members.push(valid);
  }

  return {
    id: obj.id,
    name: sanitizeText(obj.name, 120),
    ...(isNonEmptyString(obj.sourceGroupName, 120) ? { sourceGroupName: sanitizeText(obj.sourceGroupName, 120) } : {}),
    preferBroadcastIfPresent: obj.preferBroadcastIfPresent,
    members,
    ...(Array.isArray(obj.groupSnapshot)
      ? { groupSnapshot: obj.groupSnapshot.slice(0, 500).flatMap((m) => validateRecipientMember(m) ?? []) }
      : {}),
    createdAt: typeof obj.createdAt === "number" ? obj.createdAt : Date.now(),
    updatedAt: typeof obj.updatedAt === "number" ? obj.updatedAt : Date.now(),
  };
}

export function validateDeadlineRule(input: unknown): DeadlineRule | null {
  if (!input || typeof input !== "object") return null;
  const obj = input as Record<string, unknown>;
  if (!isNonEmptyString(obj.id, 128)) return null;
  if (!isNonEmptyString(obj.targetSetId, 128)) return null;
  if (!isNonEmptyString(obj.messageTemplate, 2000)) return null;
  if (typeof obj.autoSend !== "boolean") return null;
  if (!Array.isArray(obj.categories) || obj.categories.length === 0) return null;

  for (const c of obj.categories) {
    if (typeof c !== "string" || !VALID_CATEGORIES.has(c as FilingCategory)) return null;
  }

  const keywords = Array.isArray(obj.keywords)
    ? obj.keywords.filter((k): k is string => isNonEmptyString(k, 80)).map((k) => sanitizeText(k, 80))
    : [];

  return {
    id: obj.id,
    categories: obj.categories as FilingCategory[],
    keywords,
    targetSetId: obj.targetSetId,
    autoSend: obj.autoSend,
    messageTemplate: sanitizeMultiline(obj.messageTemplate, 2000),
    createdAt: typeof obj.createdAt === "number" ? obj.createdAt : Date.now(),
  };
}
