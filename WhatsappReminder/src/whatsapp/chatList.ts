import { sanitizeText } from "../shared/schemas";
import type { ChatCandidate, OpenChatInfo, WhatsAppState } from "../shared/types";
import { DEFAULT_TIMING, normalizeChatTitle, pause, queryFirst, visibleText, waitFor, type DispatchTiming } from "./dom";
import { isSelfAlias, matchKey, readActiveChatTitle, verifyHeaderExact } from "./header";
import { WA_SELECTORS } from "./selectors";

/**
 * @fileoverview Chat list: ek naam ki saari rows, unki pehchaan, search se kholna aur login state.
 * Preview lines sirf ek hi naam wale candidates ki padhi jaati hain, user ko choose karane ke liye;
 * woh na store hoti hain na log.
 */

export function labelOf(el: Element): string {
  return sanitizeText(el.getAttribute("title") ?? visibleText(el), 200);
}

const ROW = '[data-testid="cell-frame-container"], [role="listitem"], [role="row"]';

/** Row mein naam wala element. Live WhatsApp mein pehla `span[title]` avatar ka icon hota hai. */
export function rowNameElement(row: Element): Element | null {
  return row.querySelector(WA_SELECTORS.rowTitle) ?? row.querySelector("span[title]");
}

/** Is naam ki har alag chat row, jo abhi list mein dikh rahi hai. */
export function findChatRows(doc: Document, chatName: string): HTMLElement[] {
  const target = matchKey(chatName);
  const rows = new Set<HTMLElement>();
  for (const sel of WA_SELECTORS.chatRow) {
    for (const node of doc.querySelectorAll<HTMLElement>(sel)) {
      const row = node.closest<HTMLElement>(ROW) ?? node;
      const title = matchKey(labelOf(rowNameElement(row) ?? row));
      if (title === target || (isSelfAlias(chatName) && title.endsWith("(you)"))) rows.add(row);
    }
  }
  return [...rows];
}

/** Avatar ko page se bahar bheje bina data URL banate hain; na ban paye toh popup initial dikhata hai. */
function avatarOf(scope: Element | null): { src: string; data?: string } {
  // Emoji images ka alt hota hai; photo ka nahi
  const img = [...(scope?.querySelectorAll("img[src]") ?? [])].find((i) => !i.getAttribute("alt")) as HTMLImageElement | undefined;
  const src = img?.getAttribute("src") ?? "";
  if (!img || !img.naturalWidth) return { src };
  try {
    const canvas = img.ownerDocument.createElement("canvas");
    canvas.width = canvas.height = 48;
    canvas.getContext("2d")?.drawImage(img, 0, 0, 48, 48);
    return { src, data: canvas.toDataURL("image/png") };
  } catch {
    return { src };
  }
}

/** FNV-1a: sirf pehchaan compare karne ke liye, security ke liye nahi. */
function shortHash(text: string): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 0x01000193) >>> 0;
  return h.toString(16);
}

function leafTexts(scope: Element, skip: string): string[] {
  const out: string[] = [];
  for (const el of scope.querySelectorAll("span, div")) {
    if ([...el.children].some((c) => c.nodeName !== "IMG")) continue;
    const text = sanitizeText(visibleText(el), 90);
    if (text && normalizeChatTitle(text) !== skip && !out.includes(text)) out.push(text);
  }
  return out.slice(0, 3);
}

function candidateOf(row: HTMLElement, index: number): ChatCandidate {
  const titleEl = rowNameElement(row) ?? row;
  const title = labelOf(titleEl);
  const avatar = avatarOf(row).data;
  return { index, title, lines: leafTexts(row, normalizeChatTitle(title)), ...(avatar ? { avatar } : {}) };
}

/** Abhi khuli chat ki pehchaan. `key` se baad mein confirm hota hai ki chat badli nahi. */
export function describeOpenChat(doc: Document): OpenChatInfo | null {
  const title = readActiveChatTitle(doc);
  if (!title) return null;
  const header = doc.querySelector("#main header");
  const subtitle = sanitizeText(header?.querySelector(WA_SELECTORS.chatSubtitle)?.textContent ?? "", 300);
  const avatar = avatarOf(header?.querySelector('[data-testid="conversation-header-avatar"]') ?? header);
  // Photo sabse stable pehchaan hai; photo na ho toh subtitle (group members). Hash, taaki key chhoti rahe
  const key = `${matchKey(title)}|${shortHash(avatar.src || subtitle)}`;
  // Apna chat screen par hamesha "You"; account ka naam popup ya reminder mein nahi jaata
  const shown = verifyHeaderExact(doc, "You") ? "You" : title;
  return { title: shown, subtitle, key, ...(avatar.data ? { avatar: avatar.data } : {}) };
}

function searchBox(doc: Document): HTMLElement | null {
  return queryFirst(doc, WA_SELECTORS.searchInput);
}

export function searchText(doc: Document): string {
  const box = searchBox(doc);
  if (!box) return "";
  return (box instanceof (doc.defaultView ?? window).HTMLInputElement || "value" in box
    ? String((box as HTMLInputElement).value ?? "")
    : (box.textContent ?? "")
  ).trim();
}

function setSearchSelection(doc: Document, box: HTMLElement): void {
  box.focus();
  const range = doc.createRange();
  range.selectNodeContents(box);
  const selection = doc.defaultView?.getSelection() ?? doc.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
}

function setSearch(doc: Document, box: HTMLElement, text: string): void {
  box.focus();
  if (box.tagName === "INPUT") {
    // React input ko native setter + input event se hi pata chalta hai
    const input = box as HTMLInputElement;
    const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), "value")?.set;
    setter?.call(input, text);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return;
  }
  setSearchSelection(doc, box);
  doc.execCommand(text ? "insertText" : "delete", false, text);
}

/** Apna dala search hatata hai; editor delete command ignore kare toh beforeinput bhejte hain. */
async function clearSearch(doc: Document, box: HTMLElement, own: string, timing: DispatchTiming): Promise<void> {
  if (normalizeChatTitle(searchText(doc)) !== normalizeChatTitle(own)) return;
  setSearch(doc, box, "");
  await pause(timing.pollMs);
  if (!searchText(doc)) return;
  setSearchSelection(doc, box);
  await pause(timing.pollMs);
  box.dispatchEvent(
    new globalThis.InputEvent("beforeinput", { bubbles: true, cancelable: true, inputType: "deleteContentBackward" } as InputEventInit)
  );
}

/**
 * Pehle dikhti list, phir search. `use` ko rows milti hain; apna dala search baad mein hata dete hain.
 * User ka search likha ho toh use haath nahi lagate.
 */
async function withRows<T>(doc: Document, name: string, timing: DispatchTiming, use: (rows: HTMLElement[]) => Promise<T>): Promise<T> {
  const visible = findChatRows(doc, name);
  const box = searchBox(doc);
  if (visible.length > 0 || !box || searchText(doc) || isSelfAlias(name)) return use(visible);
  setSearch(doc, box, name);
  try {
    const found = await waitFor(() => {
      const rows = findChatRows(doc, name);
      return rows.length ? rows : null;
    }, timing);
    return await use(found ?? []);
  } finally {
    await clearSearch(doc, box, name, timing);
  }
}

export function listCandidates(doc: Document, name: string, timing: DispatchTiming = DEFAULT_TIMING): Promise<ChatCandidate[]> {
  return withRows(doc, name, timing, async (rows) => rows.map(candidateOf));
}

/** WhatsApp ki row mousedown par khulti hai, isliye pura mouse sequence bhejte hain. */
function clickRow(row: HTMLElement): void {
  const target = (rowNameElement(row) as HTMLElement | null) ?? row;
  for (const type of ["mousedown", "mouseup"]) {
    target.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, button: 0 }));
  }
  target.click();
}

/** User ne jis candidate ko chuna, use kholta hai aur header ki pehchaan lautata hai. */
export function openCandidate(doc: Document, name: string, index: number, timing: DispatchTiming = DEFAULT_TIMING): Promise<OpenChatInfo | null> {
  return withRows(doc, name, timing, async (rows) => {
    const row = rows[index];
    if (!row) return null;
    const before = describeOpenChat(doc)?.key;
    clickRow(row);
    // Header badalne ka thoda intezaar; badle ya na badle, user ko dikha kar confirm karate hain
    await waitFor(() => (describeOpenChat(doc)?.key !== before ? true : null), { ...timing, timeoutMs: Math.min(timing.timeoutMs, 1500) });
    return describeOpenChat(doc);
  });
}

export function openChat(
  doc: Document,
  name: string,
  timing: DispatchTiming = DEFAULT_TIMING
): Promise<{ ok: true } | { ok: false; errorCode: string }> {
  return withRows(doc, name, timing, async (rows) => {
    // Do same naam: header se farak pata nahi chal sakta, isliye khud kabhi nahi chunte
    if (rows.length > 1) return { ok: false as const, errorCode: "DUPLICATE_CHATS" };
    if (verifyHeaderExact(doc, name)) return { ok: true as const };
    if (!rows[0]) return { ok: false as const, errorCode: "CHAT_NOT_FOUND" };
    clickRow(rows[0]);
    const opened = await waitFor(() => (verifyHeaderExact(doc, name) ? true : null), timing);
    return opened ? { ok: true as const } : { ok: false as const, errorCode: "CONTACT_CONTEXT_UNVERIFIED" };
  });
}

/** Sirf screen dekh kar; session, cookie ya storage kabhi nahi padhte. */
export function readWhatsAppState(doc: Document): WhatsAppState {
  const dialog = doc.querySelector('[role="dialog"]')?.textContent ?? "";
  if (/open in another window|use here/i.test(dialog)) return "other_window";
  if (queryFirst(doc, WA_SELECTORS.chatListRoot)) return "ready";
  if (queryFirst(doc, WA_SELECTORS.loginScreen)) return "logged_out";
  return "loading";
}
