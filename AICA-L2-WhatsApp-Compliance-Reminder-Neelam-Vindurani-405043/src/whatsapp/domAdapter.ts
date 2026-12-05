import type { ChatResolution, RecipientMember, SendOutcome, WhatsAppPreflightResult } from "../shared/types";
import { sanitizeText } from "../shared/schemas";
import { describeOpenChat, labelOf, rowNameElement, searchText } from "./chatList";
import { compareKey, composerKey, composerRaw, removeOwnText, writeText } from "./composer";
import { DEFAULT_TIMING, queryFirst, waitFor, type DispatchTiming } from "./dom";
import { readActiveChatTitle, verifyHeaderExact } from "./header";
import { WA_SELECTORS } from "./selectors";

/**
 * @fileoverview Pure ISOLATED-world WhatsApp Web DOM adapter.
 * Chat history read nahi karta; preflight, Group Info member picker, header verification
 * aur safe dispatch. Draft sirf user ki saaf choice par badalta hai.
 */

export { normalizeChatTitle, queryFirst, type DispatchTiming } from "./dom";
export { readActiveChatTitle, verifyHeaderExact } from "./header";

export function runPreflight(doc: Document): WhatsAppPreflightResult {
  const chatList = queryFirst(doc, WA_SELECTORS.chatListRoot);
  if (!chatList) {
    return {
      ok: false,
      loggedIn: false,
      chatListReady: false,
      composerReady: false,
      activeChatTitle: null,
      reason: "WA_NOT_LOGGED_IN_OR_LOADING",
    };
  }

  return {
    ok: true,
    loggedIn: true,
    chatListReady: true,
    composerReady: Boolean(queryFirst(doc, WA_SELECTORS.composerInput)),
    activeChatTitle: readActiveChatTitle(doc),
  };
}

export function hasUserSearch(doc: Document): boolean {
  return searchText(doc).length > 0;
}

const NOT_A_MEMBER = /^(you|add member|add members|invite|invite to group|view all|view past|search)/i;

export function captureOpenGroupMembers(doc: Document): {
  ok: boolean;
  groupName?: string;
  /** Sirf tab jab list ka kuch hissa hi screen par tha */
  total?: number;
  members?: RecipientMember[];
  error?: string;
} {
  const drawer = queryFirst(doc, WA_SELECTORS.groupInfoDrawer);
  if (!drawer) {
    return {
      ok: false,
      error: "WhatsApp Web par Group Info sidebar open karein, phir Capture dabayein.",
    };
  }

  const groupName = readActiveChatTitle(doc) ?? "Selected Group";
  const all = [...drawer.querySelectorAll<HTMLElement>('[data-testid="cell-frame-container"], [role="listitem"]')];
  // Live panel mein member row ka naam cell-frame-title mein hota hai; "Add member" jaisi rows mein nahi
  const named = all.filter((row) => row.querySelector(WA_SELECTORS.rowTitle));
  const rows = named.length ? named : all;
  const seen = new Set<string>();
  const members: RecipientMember[] = [];

  for (const row of rows) {
    const nameEl = rowNameElement(row);
    const rawName = sanitizeText(nameEl ? labelOf(nameEl) : "", 120);
    if (!rawName || NOT_A_MEMBER.test(rawName)) continue;

    // "+" ke bina digits (date, about text) ko phone nahi maante
    const phoneMatch = row.textContent?.match(/\+\d[\d\s-]{7,18}\d/);
    const phone = phoneMatch ? sanitizeText(phoneMatch[0], 24) : undefined;
    const key = (phone ?? rawName).toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);

    members.push({
      name: rawName,
      ...(phone ? { phone } : {}),
    });
  }

  if (members.length === 0) {
    return {
      ok: false,
      error: "Group Info mein koi member rows nahi mile. Members section tak scroll karein.",
    };
  }

  const counted = Number(doc.querySelector(WA_SELECTORS.groupMemberCount)?.textContent?.match(/\d+/)?.[0] ?? 0);
  // Count mein aap khud bhi hote hain
  return { ok: true, groupName, members, ...(counted > members.length + 1 ? { total: counted } : {}) };
}

type Ready =
  | { ok: false; errorCode: string }
  | { ok: true; sendTarget: HTMLElement; clearOwnText: () => Promise<boolean>; draft: string };

/** Send se pehle ke saare steps: checks, text likhna, Send button dhoondhna. Kabhi click nahi karta. */
async function prepareSend(
  doc: Document,
  expectedHeader: string,
  messageText: string,
  timing: DispatchTiming,
  resolution: ChatResolution
): Promise<Ready> {
  const fail = (errorCode: string) => ({ ok: false as const, errorCode });
  const expected = resolution.asName ?? expectedHeader;
  /** Chat wahi hai? User-confirmed chat ho toh uski pehchaan bhi milni chahiye. */
  const chatProblem = (): string | null => {
    if (resolution.openChat !== undefined && describeOpenChat(doc)?.key !== resolution.openChat) return "CHAT_CHANGED";
    return verifyHeaderExact(doc, expected) ? null : "CONTACT_CONTEXT_UNVERIFIED";
  };

  const composer = queryFirst(doc, WA_SELECTORS.composerInput);
  if (!composer) return fail("COMPOSER_NOT_FOUND");
  const wrong = chatProblem();
  if (wrong) return fail(wrong);

  const draft = composerRaw(doc);
  if (draft && !resolution.draftAction) return fail("USER_DRAFT_PRESENT");

  const outgoing = draft && resolution.draftAction === "together" ? `${draft}\n${messageText}` : messageText;
  if (draft && !(await removeOwnText(doc, compareKey(draft), timing))) return fail("DRAFT_NOT_REMOVED");

  const wanted = compareKey(outgoing);
  writeText(doc, composer, outgoing);
  const inserted = await waitFor(() => (composerKey(doc) === wanted ? true : null), timing);

  const clearOwnText = async (): Promise<boolean> => {
    if (!(await removeOwnText(doc, wanted, timing))) return false;
    // User ka draft hataya tha toh wapas likhte hain
    if (draft) writeText(doc, composer, draft);
    return true;
  };
  const abort = async (errorCode: string) => {
    await clearOwnText();
    return fail(errorCode);
  };
  if (!inserted) return abort("TEXT_NOT_INSERTED");

  // Send button der se render hota hai
  const sendTarget = await waitFor(() => queryFirst(doc, WA_SELECTORS.sendButton), timing);
  if (!sendTarget) return abort("SEND_BUTTON_NOT_FOUND");

  // Wait ke dauran chat ya text badla ho sakta hai: dobara check
  const changed = chatProblem();
  if (changed) return abort(changed);
  if (composerKey(doc) !== wanted) return fail("USER_DRAFT_PRESENT");

  return { ok: true, sendTarget, clearOwnText, draft };
}

export async function dispatchMessageInActiveChat(
  doc: Document,
  expectedHeader: string,
  messageText: string,
  timing: DispatchTiming = DEFAULT_TIMING,
  resolution: ChatResolution = {}
): Promise<SendOutcome> {
  const ready = await prepareSend(doc, expectedHeader, messageText, timing, resolution);
  if (!ready.ok) return { status: "ABORTED", errorCode: ready.errorCode };

  ((ready.sendTarget.closest("button") ?? ready.sendTarget) as HTMLElement).click();

  // Composer clear na ho toh VERIFICATION_PENDING (no blind retry!)
  const cleared = await waitFor(() => (composerKey(doc) === "" ? true : null), timing);
  const draft = ready.draft;
  const backup = draft && resolution.draftAction !== "together" ? draft : undefined;
  if (!cleared) return { status: "VERIFICATION_PENDING", errorCode: "COMPOSER_NOT_CLEARED", ...(backup ? { draftBackup: backup } : {}) };
  if (!backup) return { status: "SENT" };
  if (resolution.draftAction === "restore") {
    const composer = queryFirst(doc, WA_SELECTORS.composerInput);
    if (composer) writeText(doc, composer, backup);
    if (await waitFor(() => (composerKey(doc) === compareKey(backup) ? true : null), timing)) return { status: "SENT" };
  }
  // Draft wapas na ja paya ya user ne hatane ko kaha: copy vault mein rehti hai
  return { status: "SENT", draftBackup: backup };
}

/** Test mode: sab kuch real chat par check hota hai, par Send kabhi click nahi hota. */
export async function testMessageInActiveChat(
  doc: Document,
  expectedHeader: string,
  messageText: string,
  timing: DispatchTiming = DEFAULT_TIMING,
  resolution: ChatResolution = {}
): Promise<{ status: "TEST_OK" | "TEST_FAILED"; errorCode?: string; headerSeen?: string }> {
  const ready = await prepareSend(doc, expectedHeader, messageText, timing, resolution);
  const failed = (errorCode: string) => ({
    status: "TEST_FAILED" as const,
    errorCode,
    headerSeen: readActiveChatTitle(doc) ?? "",
  });
  if (!ready.ok) return failed(ready.errorCode);
  return (await ready.clearOwnText()) ? { status: "TEST_OK" } : failed("TEXT_LEFT_IN_BOX");
}
