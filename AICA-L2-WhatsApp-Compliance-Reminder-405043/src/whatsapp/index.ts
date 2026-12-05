import { getBrowserApi } from "../shared/browser";
import { newTraceId, span } from "../shared/trace";
import { isNonEmptyString } from "../shared/schemas";
import type { ChatResolution } from "../shared/types";
import { describeOpenChat, findChatRows, listCandidates, openCandidate, openChat, readWhatsAppState } from "./chatList";
import { composerRaw } from "./composer";
import {
  captureOpenGroupMembers,
  dispatchMessageInActiveChat,
  hasUserSearch,
  runPreflight,
  testMessageInActiveChat,
  verifyHeaderExact,
} from "./domAdapter";
import { claimPage } from "./once";

/**
 * @fileoverview WhatsApp Web ISOLATED content script entry point.
 * Background worker se validated commands receive karta hai aur DOM adapter chalata hai.
 */

const api = getBrowserApi();

/** Background se aaya resolution bhi check karte hain */
function readResolution(raw: unknown): ChatResolution {
  const r = (raw ?? {}) as Record<string, unknown>;
  const action = r.draftAction;
  return {
    ...(action === "together" || action === "restore" || action === "replace" ? { draftAction: action } : {}),
    ...(isNonEmptyString(r.openChat, 1000) ? { openChat: r.openChat } : {}),
    ...(isNonEmptyString(r.asName, 200) ? { asName: r.asName } : {}),
  };
}

const listener: Parameters<typeof api.runtime.onMessage.addListener>[0] = (message: unknown, sender, sendResponse) => {
  if (sender.id !== api.runtime.id) {
    return false;
  }
  if (!message || typeof message !== "object") return false;
  const msg = message as { type?: string; payload?: Record<string, unknown> };

  if (msg.type === "WA_PREFLIGHT") {
    sendResponse(runPreflight(document));
    return false;
  }

  if (msg.type === "WA_STATE") {
    sendResponse({ state: readWhatsAppState(document) });
    return false;
  }

  if (msg.type === "CAPTURE_OPEN_GROUP") {
    sendResponse(captureOpenGroupMembers(document));
    return false;
  }

  if (msg.type === "WA_PEEK") {
    sendResponse({ chat: describeOpenChat(document), draft: composerRaw(document) });
    return false;
  }

  if (msg.type === "WA_CHECK_CHAT") {
    const chatName = msg.payload?.chatName;
    if (!isNonEmptyString(chatName, 120)) {
      sendResponse({ exists: false, headerMatched: false, error: "INVALID_CHAT_NAME" });
      return false;
    }
    const headerMatched = verifyHeaderExact(document, chatName);
    sendResponse({ exists: headerMatched || findChatRows(document, chatName).length > 0, headerMatched });
    return false;
  }

  if (msg.type === "WA_CANDIDATES" || msg.type === "WA_OPEN_CANDIDATE") {
    const chatName = msg.payload?.chatName;
    const index = msg.payload?.index;
    if (!isNonEmptyString(chatName, 120)) {
      sendResponse({ error: "INVALID_CHAT_NAME" });
      return false;
    }
    const job =
      msg.type === "WA_CANDIDATES"
        ? listCandidates(document, chatName).then((candidates) => ({ candidates }))
        : openCandidate(document, chatName, typeof index === "number" ? index : -1).then((chat) => ({ chat }));
    job.then(sendResponse, () => sendResponse({ error: "ADAPTER_ERROR" }));
    return true;
  }

  // Alag message type: purana loaded script isse pehchanta hi nahi, toh galti se send nahi ho sakta
  if (msg.type === "WA_SEND_TO_CHAT" || msg.type === "WA_TEST_CHAT") {
    const isTest = msg.type === "WA_TEST_CHAT";
    const failStatus = isTest ? "TEST_FAILED" : "ABORTED";
    const chatName = msg.payload?.chatName;
    const messageText = msg.payload?.messageText;
    if (!isNonEmptyString(chatName, 120) || !isNonEmptyString(messageText, 4000)) {
      sendResponse({ status: failStatus, errorCode: "INVALID_PAYLOAD" });
      return false;
    }
    const resolution = readResolution(msg.payload?.resolution);
    if (hasUserSearch(document)) {
      sendResponse({ status: failStatus, errorCode: "SEARCH_IN_USE" });
      return false;
    }

    const run = async (): Promise<{ status: string; errorCode?: string }> => {
      // User ne chat confirm kar di ho toh kuch click nahi karte
      if (resolution.openChat === undefined) {
        const opened = await openChat(document, chatName);
        if (!opened.ok) return { status: failStatus, errorCode: opened.errorCode };
      }
      const act = isTest ? testMessageInActiveChat : dispatchMessageInActiveChat;
      return act(document, chatName, messageText, undefined, resolution);
    };
    span({ trace: newTraceId(), file: "whatsapp/index.ts", fn: isTest ? "test" : "send", touched: ["dom"] }, run).then(
      sendResponse,
      // Beech mein error aaya toh pata nahi message gaya ya nahi
      () => sendResponse({ status: isTest ? "TEST_FAILED" : "VERIFICATION_PENDING", errorCode: "ADAPTER_ERROR" })
    );
    return true;
  }

  return false;
};

// Reload ke baad background dobara inject karta hai; zinda copy ho toh dobara listener nahi lagate
if (claimPage(globalThis, () => Boolean(api.runtime?.id))) api.runtime.onMessage.addListener(listener);
