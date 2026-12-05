import { newTraceId, rung } from "../shared/trace";
import { normalizeChatTitle, pause, queryFirst, visibleText, type DispatchTiming } from "./dom";
import { WA_SELECTORS } from "./selectors";

/** @fileoverview Message box: padhna, likhna (multi-line) aur sirf apna text hatana. */

export function composerRaw(doc: Document): string {
  const box = queryFirst(doc, WA_SELECTORS.composerInput);
  return box ? visibleText(box).trim() : "";
}

/** Compare ke liye: har line normalize, khali lines hata kar. Line structure bacha rehta hai. */
export function compareKey(text: string): string {
  return text.split("\n").map(normalizeChatTitle).filter(Boolean).join("\n");
}

export function composerKey(doc: Document): string {
  return compareKey(composerRaw(doc));
}

function selectAll(doc: Document, composer: HTMLElement): void {
  composer.focus();
  const range = doc.createRange();
  range.selectNodeContents(composer);
  const selection = doc.defaultView?.getSelection() ?? doc.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
}

/**
 * Live WhatsApp "insertLineBreak" command ignore karta hai, isliye multi-line text paste event se
 * jaata hai (editor khud preventDefault karta hai). Editor paste na sambhale toh editing commands.
 */
function pasteText(composer: HTMLElement, text: string): boolean {
  if (typeof globalThis.DataTransfer !== "function" || typeof globalThis.ClipboardEvent !== "function") return false;
  // Sirf page ke andar ka event; user ka asli clipboard na padha jaata hai na badalta hai
  const data = new globalThis.DataTransfer();
  data.setData("text/plain", text);
  const event = new globalThis.ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: data } as ClipboardEventInit);
  composer.dispatchEvent(event);
  return event.defaultPrevented;
}

/** Enter key kabhi dispatch nahi hota, isliye likhte waqt beech mein send nahi ho sakta. */
export function writeText(doc: Document, composer: HTMLElement, text: string): void {
  selectAll(doc, composer);
  if (text.includes("\n") && pasteText(composer, text)) return;
  text.split("\n").forEach((line, i) => {
    if (i > 0) doc.execCommand("insertLineBreak", false);
    if (line || i === 0) doc.execCommand("insertText", false, line);
  });
}

function deleteSelection(doc: Document, composer: HTMLElement): void {
  doc.execCommand("delete", false);
  if (composerKey(doc) === "") return;
  rung({ trace: newTraceId(), file: "whatsapp/composer.ts", fn: "deleteSelection", rung: "beforeinput", reason: "DELETE_IGNORED" });
  // inputType sirf InputEvent constructor se set hota hai
  composer.dispatchEvent(
    new globalThis.InputEvent("beforeinput", { bubbles: true, cancelable: true, inputType: "deleteContentBackward" } as InputEventInit)
  );
}

/** Editor line breaks gira de tab bhi apna likha text apna hi hai; baaki har character same hona chahiye. */
function isOwn(own: string, current: string): boolean {
  return own.replace(/\n/g, "").startsWith(current.replace(/\n/g, ""));
}

/**
 * Sirf `own` (compareKey) text hatata hai. Editor selection der se sync karta hai,
 * isliye select ke baad rukte hain; har delete se pehle dobara check ki text wahi hai.
 */
export async function removeOwnText(doc: Document, own: string, timing: DispatchTiming): Promise<boolean> {
  const deadline = Date.now() + timing.timeoutMs;
  for (;;) {
    const composer = queryFirst(doc, WA_SELECTORS.composerInput);
    const current = composerKey(doc);
    if (!composer || !current) return !current;
    if (!isOwn(own, current)) return false;
    selectAll(doc, composer);
    await pause(timing.pollMs);
    const afterWait = composerKey(doc);
    if (afterWait && isOwn(own, afterWait)) deleteSelection(doc, composer);
    await pause(timing.pollMs);
    if (Date.now() >= deadline) return composerKey(doc) === "";
  }
}
