import { getBrowserApi } from "../shared/browser";
import { sanitizeText } from "../shared/schemas";

/**
 * @fileoverview User-authorized deadline portal watcher.
 * Sirf unhi origins par run hota hai jinko user ne optional_host_permissions diya hai.
 * Sirf sanitized textContent read karta hai aur compliance keywords milne par background ko bhejta hai.
 */

const api = getBrowserApi();
const COMPLIANCE_HINT = /\b(?:GSTR|GST|ITR|TDS|24Q|26Q|27Q|CMP-08|TAX\s*AUDIT|ADVANCE\s*TAX|DUE\s*DATE|DEADLINE)\b/i;
const ALERT_SELECTORS = '[role="alert"], .alert, .notification, .toast, .due-date, [class*="deadline" i], [class*="reminder" i]';

const recentHashes = new Map<string, number>();
const DEDUP_WINDOW_MS = 60_000;

function scanElement(el: Element): void {
  const raw = sanitizeText(el.textContent ?? "", 1000);
  if (raw.length < 10 || !COMPLIANCE_HINT.test(raw)) return;

  const now = Date.now();
  const lastSeen = recentHashes.get(raw);
  if (lastSeen && now - lastSeen < DEDUP_WINDOW_MS) return;
  recentHashes.set(raw, now);

  // Bounded cache
  if (recentHashes.size > 100) {
    const oldest = recentHashes.keys().next().value;
    if (oldest) recentHashes.delete(oldest);
  }

  void api.runtime.sendMessage({
    type: "INGEST_DEADLINE",
    payload: {
      id: `${now}-${Math.random().toString(36).slice(2, 8)}`,
      sourceOrigin: window.location.origin,
      rawText: raw,
      capturedAt: now,
    },
  });
}

function scanDocument(): void {
  const nodes = document.querySelectorAll(ALERT_SELECTORS);
  for (const n of nodes) {
    scanElement(n);
  }
}

scanDocument();

let timer: ReturnType<typeof setTimeout> | null = null;
const observer = new MutationObserver(() => {
  if (timer) return;
  timer = setTimeout(() => {
    timer = null;
    scanDocument();
  }, 800);
});

if (document.body) {
  observer.observe(document.body, { childList: true, subtree: true });
}
