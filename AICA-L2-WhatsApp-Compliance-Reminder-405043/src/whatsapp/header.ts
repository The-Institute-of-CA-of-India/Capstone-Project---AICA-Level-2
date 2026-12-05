import { sanitizeText } from "../shared/schemas";
import { normalizeChatTitle, visibleText } from "./dom";
import { WA_SELECTORS } from "./selectors";

/** @fileoverview Open chat ka header padhna aur exact naam match: har send ka safety gate. */

function labelOf(el: Element): string {
  return sanitizeText(el.getAttribute("title") ?? visibleText(el), 200);
}

const SELF_SUFFIX = "(you)";
const SELF_SUBTITLE = "message yourself";

/** "name(You)" aur "name (You)" ek hi self chat hain; baaki matching exact rehti hai. */
export function matchKey(raw: string): string {
  return normalizeChatTitle(raw).replace(/\s*\(you\)$/, ` ${SELF_SUFFIX}`).trim();
}

/**
 * Self chat tabhi maante hain jab header mein "(You)" wala naam AUR "Message yourself" dono hon;
 * sirf "(You)" kisi bhi group ke naam mein ho sakta hai.
 */
function readSelfChatTitle(doc: Document): string | null {
  const texts = [...doc.querySelectorAll('#main header span, #main header [dir="auto"]')].map(labelOf);
  if (!texts.some((t) => normalizeChatTitle(t) === SELF_SUBTITLE)) return null;

  // Naye header mein naam aur "(You)" alag spans hote hain
  const name = doc.querySelector(WA_SELECTORS.chatTitle);
  if (name && doc.querySelector(WA_SELECTORS.youLabel)) return `${labelOf(name)} (You)`;

  return (
    texts.find((t) => {
      const n = normalizeChatTitle(t);
      return n.endsWith(SELF_SUFFIX) && n !== SELF_SUFFIX;
    }) ?? null
  );
}

/** Set mein "You" likhne ka matlab user ka apna self chat. */
export function isSelfAlias(name: string): boolean {
  const n = normalizeChatTitle(name);
  return n === "you" || n === SELF_SUFFIX;
}

export function readActiveChatTitle(doc: Document): string | null {
  const self = readSelfChatTitle(doc);
  if (self) return self;
  const el =
    doc.querySelector(WA_SELECTORS.chatTitle) ??
    WA_SELECTORS.mainHeaderTitle
      .flatMap((sel) => [...doc.querySelectorAll(sel)])
      .find((node) => !node.closest(WA_SELECTORS.chatSubtitle));
  if (!el) return null;
  return labelOf(el) || null;
}

export function verifyHeaderExact(doc: Document, expectedTitle: string): boolean {
  const active = readActiveChatTitle(doc);
  if (!active) return false;
  if (isSelfAlias(expectedTitle)) return readSelfChatTitle(doc) !== null;
  return matchKey(active) === matchKey(expectedTitle);
}
