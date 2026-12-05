/** @fileoverview WhatsApp DOM ke chhote shared helpers: text padhna, naam match, wait. */

export function normalizeChatTitle(raw: string): string {
  return raw.normalize("NFKC").replace(/\s+/g, " ").trim().toLowerCase();
}

const BLOCKS = new Set(["P", "DIV", "LI"]);

/** textContent emoji <img> aur line breaks gira deta hai; yeh dono rakhta hai. */
export function visibleText(node: Node): string {
  if (node.nodeType === 3) return node.textContent ?? "";
  if (node.nodeName === "IMG") return (node as Element).getAttribute("alt") ?? "";
  if (node.nodeName === "BR") return "\n";
  // WhatsApp icons ke andar <title>ic-...</title> hota hai; woh text nahi hai
  if (node.nodeName.toLowerCase() === "svg") return "";
  const kids = [...node.childNodes];
  return kids
    .map((child, i) => visibleText(child) + (BLOCKS.has(child.nodeName) && i < kids.length - 1 ? "\n" : ""))
    .join("");
}

export interface DispatchTiming {
  timeoutMs: number;
  pollMs: number;
}

export const DEFAULT_TIMING: DispatchTiming = { timeoutMs: 5000, pollMs: 100 };

export function pause(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

export async function waitFor<T>(probe: () => T | null, timing: DispatchTiming): Promise<T | null> {
  const deadline = Date.now() + timing.timeoutMs;
  for (;;) {
    const found = probe();
    if (found !== null) return found;
    if (Date.now() >= deadline) return null;
    await pause(timing.pollMs);
  }
}

export function queryFirst(doc: Document, selectors: readonly string[]): HTMLElement | null {
  for (const sel of selectors) {
    const el = doc.querySelector<HTMLElement>(sel);
    if (el) return el;
  }
  return null;
}
