import { obligationFor, renderReminderMessage } from "../analyzer/complianceAnalyzer";
import { computeSetDiff, dispatchModeFor } from "../analyzer/setDiff";
import { PORTAL_SOURCES } from "../shared/portals";
import { sanitizeText } from "../shared/schemas";
import { FILING_CATEGORIES } from "../shared/ruleText";
import type { FilingCategory } from "../shared/types";
import type { VaultData } from "../storage/encryptedStore";

/** @fileoverview User ne scan results mein jo tick kiya, sirf uski waiting reminder banata hai. */

const DEFAULT_TEMPLATE = "Reminder: {{category}} is due on {{dueDate}}. Please share your data.";

export async function addFound(
  store: { update<T>(mutate: (data: VaultData) => T): Promise<T> },
  payload: unknown,
  now = new Date()
): Promise<{ ok: boolean; added: number; duplicates: number; noRule: number }> {
  const p = (payload ?? {}) as { items?: unknown; setId?: unknown };
  const origins = new Set(PORTAL_SOURCES.map((s) => s.origin));
  const items = (Array.isArray(p.items) ? p.items.slice(0, 100) : []).flatMap((raw) => {
    const r = (raw ?? {}) as Record<string, unknown>;
    const ok =
      typeof r.iso === "string" && /^20\d{2}-\d{2}-\d{2}$/.test(r.iso) &&
      typeof r.context === "string" && r.context.trim().length > 0 &&
      typeof r.sourceOrigin === "string" && origins.has(r.sourceOrigin) &&
      FILING_CATEGORIES.includes(r.category as FilingCategory);
    return ok ? [{ iso: r.iso as string, context: sanitizeText(r.context as string, 300), category: r.category as FilingCategory }] : [];
  });

  return store.update((data) => {
    let added = 0;
    let duplicates = 0;
    let noRule = 0;
    for (const item of items) {
      // User ne set chuna ho toh wahi; warna rules batate hain kis set ko
      const targets =
        typeof p.setId === "string" && p.setId
          ? data.sets.filter((s) => s.id === p.setId).map((set) => ({ set, template: DEFAULT_TEMPLATE }))
          : data.rules
              .filter((r) => r.categories.includes(item.category) || r.categories.includes("CUSTOM"))
              .filter((r) => r.keywords.length === 0 || r.keywords.some((k) => item.context.toLowerCase().includes(k.toLowerCase())))
              .flatMap((r) => data.sets.filter((s) => s.id === r.targetSetId).map((set) => ({ set, template: r.messageTemplate })));
      if (targets.length === 0) noRule++;
      for (const { set, template } of targets) {
        const obligation = obligationFor(item.category, item.iso, item.context, set.id, now);
        if (data.dedupKeys.includes(obligation.dedupKey)) {
          duplicates++;
          continue;
        }
        data.dedupKeys.push(obligation.dedupKey);
        const id = `q-${now.getTime()}-${Math.random().toString(36).slice(2, 7)}`;
        data.queue.unshift({
          id,
          dedupKey: obligation.dedupKey,
          obligation,
          targetSetId: set.id,
          targetSetName: set.name,
          dispatchMode: dispatchModeFor(set),
          broadcastExists: false,
          setDiff: computeSetDiff(set.members, null),
          recipients: set.members,
          messageText: renderReminderMessage(template, obligation),
          status: "PENDING_APPROVAL",
          createdAt: now.getTime(),
          updatedAt: now.getTime(),
        });
        data.audit.push({ id: `aud-${id}`, timestamp: now.getTime(), action: "DEADLINE_QUEUED", detail: `${item.category} (${item.iso}) -> ${set.name}` });
        added++;
      }
    }
    return { ok: true, added, duplicates, noRule };
  });
}
