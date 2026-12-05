import { PORTAL_SOURCES } from "../shared/portals";
import type { DispatchQueueItem, QueueStatus, RecipientSet } from "../shared/types";
import type { ConfirmSpec } from "./sheet";

/** @fileoverview Popup ke saare shabd: confirmations, status aur error explanations. Pure functions. */

export const PORTALS = PORTAL_SOURCES.map((s) => ({ origin: s.pattern, label: s.label, host: s.host }));

export function exampleNotice(now: Date): string {
  const due = new Date(now.getTime() + 5 * 86_400_000);
  const two = (n: number) => String(n).padStart(2, "0");
  return `GSTR-3B is due on ${two(due.getDate())}/${two(due.getMonth() + 1)}/${due.getFullYear()}`;
}

export function targetsFor(item: DispatchQueueItem): string[] {
  return item.dispatchMode === "BROADCAST_CHAT" ? [item.targetSetName] : item.recipients.map((r) => r.name);
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

export const STATUS_LABEL: Record<QueueStatus, string> = {
  PENDING_APPROVAL: "Waiting for you",
  APPROVED: "In line",
  DISPATCHING: "Sending",
  SENT: "Sent",
  VERIFICATION_PENDING: "Check WhatsApp",
  ABORTED: "Stopped",
  FAILED: "Not sent",
};

const PROBLEMS: Record<string, string> = {
  COMPOSER_NOT_FOUND: "No message box found. Open the chat in WhatsApp Web, then try again.",
  USER_DRAFT_PRESENT: "WhatsApp already has text in the message box or search box. Clear it, then try again.",
  CONTACT_CONTEXT_UNVERIFIED: "The open chat's name does not exactly match. Open the right chat, or fix the name in Recipients.",
  TEXT_NOT_INSERTED: "WhatsApp did not accept the typed text. Reload the WhatsApp tab (F5) and try again.",
  SEND_BUTTON_NOT_FOUND: "The Send button did not appear. Nothing was sent. Reload the WhatsApp tab and try again.",
  TEXT_LEFT_IN_BOX: "Nothing was sent, but the test text is still in the WhatsApp message box. Delete it there before doing anything else.",
  COMPOSER_NOT_CLEARED: "Send was clicked but the box did not clear. Look at the chat before sending anything again.",
  ADAPTER_ERROR: "Something broke on the WhatsApp page. Look at the chat before sending anything again.",
  NO_REPLY_FROM_WHATSAPP_TAB: "The WhatsApp tab did not answer. The message may or may not have gone. Look at the chat.",
  INTERRUPTED: "Sending was interrupted. Look at the chat to see what went out.",
  WHATSAPP_TAB_NOT_OPEN: "Open web.whatsapp.com in a tab, then try again.",
  RELOAD_WHATSAPP_TAB: "Reload the WhatsApp tab (F5), then try again.",
  VAULT_LOCKED: "The vault is locked. Unlock it and try again.",
  NOT_PENDING: "This reminder is no longer waiting for approval.",
  DAILY_CAP_REACHED: "The daily send limit is reached. Nothing more goes out today.",
  INVALID_PAYLOAD: "The message or chat name is empty or too long.",
  DUPLICATE_CHATS: "More than one chat has this name. Choose the right one.",
  CHAT_NOT_FOUND: "No chat with this exact name was found, also not by search. The name may have changed.",
  CHAT_CHANGED: "The open chat is not the one you confirmed. Choose it again.",
  SEARCH_IN_USE: "You have text in the WhatsApp search box. Clear it, then continue.",
  DRAFT_NOT_REMOVED: "Your draft could not be moved safely. Nothing was sent.",
  CHOOSE_TAB: "More than one WhatsApp tab is open. Choose which one to use.",
};

export function explainProblem(code: string): string {
  return PROBLEMS[code] ?? `It did not work (${code}).`;
}

export interface IngestReply {
  ok: boolean;
  queuedCount?: number;
  skipped?: string;
  error?: string;
}

export function explainIngest(res: IngestReply): string {
  if (!res.ok) return explainProblem(res.error ?? "UNKNOWN");
  if (res.queuedCount) return `${plural(res.queuedCount, "reminder")} added. Nothing is sent until you approve it.`;
  switch (res.skipped) {
    case "NO_DUE_DATE":
      return "Nothing added: no due date found. Write one like 10/12/2026.";
    case "NO_RULE":
      return "Nothing added: no rule matches this text. Add one under Rules.";
    case "OUTSIDE_7_DAYS":
      return "Nothing added: the due date is not within the next 7 days.";
    case "ALREADY_QUEUED":
      return "Nothing added: this deadline was already added for that recipient set.";
    default:
      return "Nothing added.";
  }
}

export function memberNameProblem(name: string): string | null {
  if (name.includes("{{") || name.length > 80) {
    return `"${name.slice(0, 40)}…" looks like a message, not a name. The message goes in Rules.`;
  }
  return null;
}

export function approveConfirm(item: DispatchQueueItem): ConfirmSpec {
  const targets = targetsFor(item);
  const broadcast = item.dispatchMode === "BROADCAST_CHAT";
  return {
    title: "Send this reminder?",
    recipients: targets,
    preview: item.messageText,
    effects: [
      broadcast
        ? `One message goes to the group chat "${item.targetSetName}". Everyone in that group sees it, and members can see each other.`
        : "Each chat gets its own message, at least 8.5 seconds apart.",
      "Each chat's header must match the name exactly, or sending stops.",
      "A sent message cannot be recalled from here. If delivery is unclear, it is never retried.",
      "Keep the WhatsApp Web tab open and do not type in it until this finishes.",
    ],
    acknowledge: "I checked the recipients and the message",
    confirmLabel: `Send ${plural(targets.length, "message")}`,
    tone: "go",
  };
}

export function testConfirm(item: DispatchQueueItem): ConfirmSpec {
  const first = targetsFor(item)[0] ?? item.targetSetName;
  return {
    title: "Test without sending?",
    recipients: [first],
    preview: item.messageText,
    effects: [
      "Opens this chat if it is visible in your chat list. Opening a chat marks its unread messages as read.",
      "Types the message, checks that Send appears, then deletes the text.",
      "Send is never clicked.",
      ...(targetsFor(item).length > 1 ? ["Only the first recipient is tested."] : []),
    ],
    confirmLabel: "Run test",
    tone: "go",
  };
}

export function discardConfirm(item: DispatchQueueItem): ConfirmSpec {
  const pending = item.status === "PENDING_APPROVAL";
  return {
    title: pending ? "Reject this reminder?" : "Remove from this list?",
    preview: item.messageText,
    effects: [
      pending ? "It is removed and not sent." : "Only this entry is removed. Messages already sent stay in WhatsApp.",
      "The same deadline will not be added again for this recipient set.",
    ],
    confirmLabel: pending ? "Reject reminder" : "Remove entry",
    tone: "danger",
  };
}

export const sendAgainConfirm = (item: DispatchQueueItem): ConfirmSpec => ({
  title: "Prepare this message again?",
  recipients: targetsFor(item),
  preview: item.messageText,
  effects: [
    "A copy is added as waiting. Nothing is sent until you approve it.",
    item.status === "SENT" ? "These people already got this message once." : "Check the chats first: some may already have it.",
  ],
  confirmLabel: "Make a copy",
  tone: "go",
});

export const SYNC_CONFIRM = (hosts: string[]): ConfirmSpec => ({
  title: "Check the portals now?",
  recipients: hosts,
  effects: [
    "Reads public notices from these sites. No cookies and none of your data are sent.",
    "Deadlines due within 7 days that match a rule are added as reminders.",
    "Nothing is sent on WhatsApp without your approval.",
  ],
  confirmLabel: "Check portals",
  tone: "go",
});

export const analyzeConfirm = (text: string): ConfirmSpec => ({
  title: "Look for a deadline in this text?",
  preview: text,
  effects: [
    "Reads the filing type and due date on this computer.",
    "If a rule matches and the date is within 7 days, a reminder is added for your approval.",
    "Nothing is sent.",
  ],
  confirmLabel: "Find deadline",
  tone: "go",
});

export const CAPTURE_CONFIRM: ConfirmSpec = {
  title: "Read the open group's members?",
  effects: [
    "Reads names, and numbers where shown, from the Group Info panel open in WhatsApp Web.",
    "Messages are not read. Nothing is saved until you save the set.",
  ],
  confirmLabel: "Read members",
  tone: "go",
};

export function saveSetConfirm(set: RecipientSet): ConfirmSpec {
  const group = set.preferBroadcastIfPresent;
  return {
    title: `Save "${set.name}"?`,
    recipients: group ? [set.name] : set.members.map((m) => m.name),
    effects: [
      "Stored encrypted on this computer.",
      group
        ? `Reminders go as one message to the chat named exactly "${set.name}". Everyone in that group sees it.`
        : "Reminders go to each person's own chat.",
    ],
    confirmLabel: "Save set",
    tone: "go",
  };
}

export function deleteSetConfirm(set: RecipientSet, ruleCount: number): ConfirmSpec {
  return {
    title: `Delete "${set.name}"?`,
    effects: [
      "The saved names are removed from this computer. WhatsApp is not changed.",
      ...(ruleCount ? [`${plural(ruleCount, "rule")} using it will stop adding reminders.`] : []),
      "Reminders already in the list stay there.",
    ],
    confirmLabel: "Delete set",
    tone: "danger",
  };
}

export const saveRuleConfirm = (category: string, setName: string, template: string): ConfirmSpec => ({
  title: "Save this rule?",
  recipients: [setName],
  preview: template,
  effects: [
    `When a ${category} deadline is due within 7 days, a reminder is prepared for "${setName}".`,
    "Every reminder still waits for your approval.",
  ],
  confirmLabel: "Save rule",
  tone: "go",
});

export const DELETE_RULE_CONFIRM: ConfirmSpec = {
  title: "Delete this rule?",
  effects: ["No new reminders come from it.", "Reminders already in the list stay there."],
  confirmLabel: "Delete rule",
  tone: "danger",
};

export const allowPortalConfirm = (host: string): ConfirmSpec => ({
  title: "Allow reading this site?",
  recipients: [host],
  effects: [
    "Your browser will ask you to grant access.",
    "Deadline text on this site's pages can be read and turned into reminders for your approval.",
    "While the vault is unlocked, allowed government portals are re-checked every 6 hours.",
  ],
  confirmLabel: "Continue",
  tone: "go",
});

export const LOCK_CONFIRM: ConfirmSpec = {
  title: "Lock the vault?",
  effects: ["You will need your passphrase to open it again.", "No new reminders are added while it is locked."],
  confirmLabel: "Lock now",
  tone: "go",
};

export const CREATE_VAULT_CONFIRM: ConfirmSpec = {
  title: "Create the vault?",
  effects: [
    "Your recipient sets, rules and reminders are encrypted on this computer.",
    "The passphrase is not stored anywhere. If you forget it, the data cannot be recovered.",
  ],
  acknowledge: "I have noted my passphrase",
  confirmLabel: "Create vault",
  tone: "go",
};
