export type Role = "client" | "expert";
export type Status = "Online" | "Busy";

export interface ExperienceEntry { title: string; org: string; period: string }

export interface User {
  id: string;
  role: Role;
  name: string;
  email?: string;
  mobile?: string;
  salt: string;
  passwordHash: string;
  city?: string;
  language?: string; // preferred (client)
  createdAt: number;
  // expert
  category?: string; // CATEGORIES id
  yearsExp?: number;
  rating?: number; // average stars (demo)
  reviews?: number;
  orders?: number; // completed sessions
  credential?: string;
  membershipBadge?: string; // DEMO-<REGULATOR>-xxxx
  verification?: "pending" | "approved";
  wizardComplete?: boolean;
  headline?: string;
  bio?: string;
  specializations?: string[];
  languages?: string[];
  rate?: number;
  experience?: ExperienceEntry[];
  status?: Status;
  isSeed?: boolean;
}

export interface Expert {
  id: string;
  name: string;
  city: string;
  headline: string;
  bio: string;
  badge: string;
  specializations: string[];
  languages: string[];
  rate: number;
  status: Status;
  experience: ExperienceEntry[];
  updatedAt: number;
  category: string;
  yearsExp: number;
  rating: number;
  reviews: number;
  orders: number;
  isSeed?: boolean;
}

export interface Post {
  id: string;
  authorId: string;
  title: string;
  tag: string;
  body: string;
  createdAt: number;
  helpful: string[]; // user ids
  isSeed?: boolean;
}

export type TxnType = "credit" | "debit" | "gst";
export interface WalletTxn {
  id: string;
  userId: string;
  type: TxnType;
  amount: number; // positive number; sign from type
  label: string;
  createdAt: number;
  balanceAfter: number;
}

export interface Session { userId: string }

// ---- AI types
export type Urgency = "low" | "medium" | "high";
export interface RouterResult {
  detected_language: string;
  is_chhattisgarhi_likely: boolean;
  english_translation: string;
  intent_summary: string;
  domain_tags: string[];
  urgency: Urgency;
  suggested_documents: string[];
  confidence: number;
}
export interface AiResult<T> { data: T; source: "gemini" | "demo" | "sarvam" }

export interface PolishResult {
  title: string;
  sections: { heading: string; text: string }[];
  key_takeaway: string;
  verify_line: string;
}

/** A file shared in chat. `url` is an in-memory preview (session only); `thumb` is a small image kept with the receipt. */
export interface Attachment { name: string; type: string; size: number; url?: string; thumb?: string }
export interface TriageTurn { role: "assistant" | "user"; text: string; attachment?: Attachment }
export interface BriefCard {
  clientName: string;
  city: string;
  language: string;
  issueSummary: string;
  domainTags: string[];
  keyFacts: string[];
  documentsAvailable: string[];
  urgency: string;
  questionsForCA: string[];
  documentChecklist: string[];
  skipped: boolean;
  createdAt: number;
}

export interface ChecklistItem { id: string; text: string; done: boolean }

export interface SummaryResult {
  summary: string;
  key_points: string[];
  action_plan: { task: string; owner: "Client" | "Expert"; due_hint: string }[];
  documents_to_arrange: string[];
  follow_up_questions: string[];
  disclaimer: string;
}

export type SessionType = "Chat" | "Call" | "Video";
export interface ChatMsg { id: string; from: "client" | "expert" | "system"; text: string; at: number; source?: "gemini" | "demo"; attachment?: Attachment }

export interface Receipt {
  receiptNo: string;
  expertId: string;
  expertName: string;
  clientId: string;
  callType: SessionType;
  startedAt: number;
  durationSec: number;
  billedMinutes: number;
  rate: number;
  fee: number;
  gst: number;
  total: number;
  balanceBefore: number;
  balanceAfter: number;
  summary?: SummaryResult;
  summarySource?: "gemini" | "demo";
  actionDone?: boolean[];
  brief?: BriefCard | null;
  notes?: string;
  chat?: ChatMsg[];
  stars?: number;
  review?: string;
}
