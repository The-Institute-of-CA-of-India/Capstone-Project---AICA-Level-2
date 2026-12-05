/**
 * @fileoverview Shared domain types aur extension message contracts.
 */

export type FilingCategory =
  | "GSTR-1"
  | "GSTR-3B"
  | "CMP-08"
  | "GSTR-4"
  | "GSTR-9"
  | "ITR"
  | "TAX_AUDIT"
  | "TDS"
  | "ADVANCE_TAX"
  | "ROC"
  | "CUSTOM";

export type UrgencyLevel = "OVERDUE" | "DUE_TODAY" | "URGENT" | "UPCOMING";

export interface RecipientMember {
  /** Normalized display name ya phone label */
  name: string;
  /** Optional E.164/digits phone number agar Group Info se mila */
  phone?: string;
}

export interface RecipientSet {
  id: string;
  name: string;
  sourceGroupName?: string;
  /** true = "One group chat": set ke naam wali ek hi chat ko bhejna hai (naam purane vaults ke liye same rakha) */
  preferBroadcastIfPresent: boolean;
  members: RecipientMember[];
  /** Group se padhte waqt ke members, taaki baad mein farak bata sakein */
  groupSnapshot?: RecipientMember[];
  createdAt: number;
  updatedAt: number;
}

export interface DeadlineRule {
  id: string;
  /** Kaunse filing categories is rule se match honge */
  categories: FilingCategory[];
  /** Optional extra keywords (case-insensitive substring match) */
  keywords: string[];
  targetSetId: string;
  /** Default false: manual Approve & Send gate hamesha ON rehta hai */
  autoSend: boolean;
  messageTemplate: string;
  createdAt: number;
}

/** Portal scan mein mili ek date; user chunta hai ki kis ki reminder banani hai */
export interface FoundDeadline {
  id: string;
  sourceId: string;
  sourceOrigin: string;
  category: FilingCategory;
  iso: string;
  kind: "extended" | "due" | "effective";
  previousIso?: string;
  context: string;
  published?: string;
}

export interface ScanWindow {
  /** Aaj se itne din aage tak */
  aheadDays: number;
  /** Itne din purane (nikal chuke) deadlines bhi */
  pastDays: number;
  /** Notice itne din ke andar chhapa ho; 0 = koi bhi */
  publishedDays: number;
}

export interface DeadlineEvent {
  id: string;
  sourceOrigin: string;
  rawText: string;
  capturedAt: number;
}

export interface ComplianceObligation {
  category: FilingCategory;
  title: string;
  dueDateIso: string; // YYYY-MM-DD
  daysRemaining: number;
  urgency: UrgencyLevel;
  periodKey: string; // e.g. 2026-12 ya FY2025-26
  dedupKey: string; // category[-texthash for CUSTOM]:dueDateIso:setId
  confidence: "HIGH" | "MEDIUM" | "LOW";
}

export interface SetDiffResult {
  status: "SAME" | "DIFFERENT" | "UNVERIFIED";
  expectedCount: number;
  observedCount: number;
  missing: RecipientMember[];
  extra: RecipientMember[];
}

export type QueueStatus =
  | "PENDING_APPROVAL"
  | "APPROVED"
  | "DISPATCHING"
  | "VERIFICATION_PENDING"
  | "SENT"
  | "ABORTED"
  | "FAILED";

export interface DispatchQueueItem {
  id: string;
  dedupKey: string;
  obligation: ComplianceObligation;
  targetSetId: string;
  targetSetName: string;
  /** BROADCAST_CHAT = set ke naam wali ek chat (group); INDIVIDUAL_SET = har member ko alag */
  dispatchMode: "BROADCAST_CHAT" | "INDIVIDUAL_SET";
  broadcastExists: boolean;
  setDiff: SetDiffResult;
  recipients: RecipientMember[];
  messageText: string;
  status: QueueStatus;
  errorCode?: string;
  /** Kitne targets nipat chuke; dobara chalne par yahin se */
  done?: number;
  skipped?: string[];
  /** Sirf ruke hue target ke liye user ka faisla; ek baar use hota hai */
  resolution?: ChatResolution;
  draftBackup?: string;
  /** Bina deadline wala seedha message */
  quick?: boolean;
  createdAt: number;
  updatedAt: number;
}

export type TrashEntry =
  | { id: string; at: number; kind: "set"; value: RecipientSet }
  | { id: string; at: number; kind: "rule"; value: DeadlineRule }
  | { id: string; at: number; kind: "reminder"; value: DispatchQueueItem };

export interface AuditEntry {
  id: string;
  timestamp: number;
  action: "VAULT_UNLOCKED" | "VAULT_LOCKED" | "DEADLINE_QUEUED" | "DISPATCH_APPROVED" | "DISPATCH_SENT" | "DISPATCH_ABORTED" | "SET_SAVED" | "DELETED" | "RESTORED" | "SENT_AGAIN" | "EDITED" | "QUICK_QUEUED";
  detail: string;
}

export type WhatsAppState = "ready" | "logged_out" | "other_window" | "loading";

/** Draft ke saath kya karna hai, user ki choice */
export type DraftAction = "together" | "restore" | "replace";

/** Ruke hue send ke liye user ka faisla */
export interface ChatResolution {
  draftAction?: DraftAction;
  /** User ne khud confirm ki hui open chat ki pehchaan */
  openChat?: string;
  /** Confirm ki hui chat ka naam, agar set ke naam se alag ho */
  asName?: string;
}

export interface SendOutcome {
  status: "SENT" | "ABORTED" | "VERIFICATION_PENDING";
  errorCode?: string;
  /** Hataya gaya draft jo box mein wapas nahi hai */
  draftBackup?: string;
}

/** Ek hi naam wali chats mein farak dikhane ke liye; store ya log nahi hota */
export interface ChatCandidate {
  index: number;
  title: string;
  lines: string[];
  avatar?: string;
}

export interface OpenChatInfo {
  title: string;
  subtitle: string;
  key: string;
  avatar?: string;
}

export interface WhatsAppPreflightResult {
  ok: boolean;
  loggedIn: boolean;
  chatListReady: boolean;
  composerReady: boolean;
  activeChatTitle: string | null;
  reason?: string;
}

export interface ExtensionMessageMap {
  VAULT_STATUS: { req: undefined; res: { initialized: boolean; unlocked: boolean } };
  VAULT_SETUP: { req: { passphrase: string }; res: { ok: boolean; error?: string } };
  VAULT_UNLOCK: { req: { passphrase: string }; res: { ok: boolean; error?: string } };
  VAULT_LOCK: { req: undefined; res: { ok: boolean } };
  GET_STATE: {
    req: undefined;
    res: {
      unlocked: boolean;
      sets: RecipientSet[];
      rules: DeadlineRule[];
      queue: DispatchQueueItem[];
      authorizedOrigins: string[];
    };
  };
  SAVE_SET: { req: RecipientSet; res: { ok: boolean; error?: string } };
  DELETE_SET: { req: { id: string }; res: { ok: boolean } };
  SAVE_RULE: { req: DeadlineRule; res: { ok: boolean; error?: string } };
  DELETE_RULE: { req: { id: string }; res: { ok: boolean } };
  INGEST_DEADLINE: { req: DeadlineEvent; res: { ok: boolean; queuedCount: number; error?: string } };
  APPROVE_QUEUE_ITEM: { req: { id: string }; res: { ok: boolean; error?: string } };
  TEST_QUEUE_ITEM: { req: { id: string }; res: { status: "TEST_OK" | "TEST_FAILED"; errorCode?: string; headerSeen?: string } };
  WA_TEST_CHAT: {
    req: { chatName: string; messageText: string; expectedHeader: string };
    res: { status: "TEST_OK" | "TEST_FAILED"; errorCode?: string; headerSeen?: string };
  };
  REJECT_QUEUE_ITEM: { req: { id: string }; res: { ok: boolean } };
  AUTHORIZE_ORIGIN: { req: { originPattern: string }; res: { ok: boolean; error?: string } };
  CAPTURE_OPEN_GROUP: { req: undefined; res: { ok: boolean; groupName?: string; members?: RecipientMember[]; error?: string } };
  WA_PREFLIGHT: { req: undefined; res: WhatsAppPreflightResult };
  WA_CHECK_CHAT: { req: { chatName: string }; res: { exists: boolean; headerMatched: boolean; error?: string } };
  WA_SEND_TO_CHAT: {
    req: { chatName: string; messageText: string; expectedHeader: string };
    res: { status: "SENT" | "ABORTED" | "VERIFICATION_PENDING"; errorCode?: string };
  };
}
