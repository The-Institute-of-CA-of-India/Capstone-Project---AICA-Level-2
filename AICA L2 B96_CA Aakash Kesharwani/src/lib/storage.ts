import { SEED_CLIENT, SEED_POSTS, SEED_USERS } from "@/data/seed";
import { DEFAULT_CATEGORY, WELCOME_BALANCE, getCategory } from "@/config";
import type { BriefCard, Expert, Post, Receipt, Session, User, WalletTxn, TxnType } from "@/types";
import { uid } from "./utils";

// PROTOTYPE ONLY: localStorage persistence. Not secure — do not use real data.
const K = {
  users: "catalk.users", session: "catalk.session", posts: "catalk.posts", txns: "catalk.txns",
  bookmarks: "catalk.bookmarks", briefs: "catalk.briefs", receipts: "catalk.receipts",
  walkthrough: "catalk.walkthrough.v2", seeded: "catalk.seeded.v1", seededV2: "catalk.seeded.v2", lang: "catalk.uilang",
  reset: "catalk.pwreset",
};
// (Storage keys keep their original "catalk." prefix so existing demo data survives the IndianExpert.com rename.)

function read<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch { return fallback; }
}
function write(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* quota / private mode */ }
}
const emit = () => window.dispatchEvent(new Event("catalk:change"));

export function ensureSeed() {
  if (localStorage.getItem(K.seeded)) { migrateV2(); return; }
  write(K.users, [...SEED_USERS, SEED_CLIENT]);
  write(K.posts, SEED_POSTS);
  // Demo Client has ₹500 wallet
  write(K.txns, [{
    id: uid("txn"), userId: SEED_CLIENT.id, type: "credit", amount: WELCOME_BALANCE,
    label: "Welcome balance (demo money)", createdAt: Date.now() - 86_400_000, balanceAfter: WELCOME_BALANCE,
  } satisfies WalletTxn]);
  localStorage.setItem(K.seeded, "1");
  localStorage.setItem(K.seededV2, "1");
}

/** v2 (IndianExpert.com): refresh seed experts/posts with categories & ratings; keep everyone's own data. */
function migrateV2() {
  if (localStorage.getItem(K.seededV2)) return;
  const own = getUsers().filter((u) => !u.isSeed || u.role === "client");
  const ownIds = new Set(own.map((u) => u.id));
  const users = [...own.map((u) => (u.role === "expert" && !u.category ? { ...u, category: DEFAULT_CATEGORY } : u)), ...SEED_USERS.filter((u) => !ownIds.has(u.id))];
  if (!users.some((u) => u.id === SEED_CLIENT.id)) users.push(SEED_CLIENT);
  write(K.users, users);
  const posts = read<Post[]>(K.posts, []);
  const have = new Set(posts.map((p) => p.id));
  write(K.posts, [...posts, ...SEED_POSTS.filter((p) => !have.has(p.id))]);
  localStorage.setItem(K.seededV2, "1");
}

// ---------- users & session
export const getUsers = (): User[] => read<User[]>(K.users, []);
export function saveUser(u: User) {
  const users = getUsers();
  const i = users.findIndex((x) => x.id === u.id);
  if (i >= 0) users[i] = u; else users.push(u);
  write(K.users, users); emit();
}
export const getUser = (id: string) => getUsers().find((u) => u.id === id);
export const getSession = (): Session | null => read<Session | null>(K.session, null);
export function setSession(s: Session | null) {
  if (s) write(K.session, s); else localStorage.removeItem(K.session);
  emit();
}
export function currentUser(): User | null {
  const s = getSession();
  return s ? getUser(s.userId) ?? null : null;
}

// ---------- experts (derived from expert users with completed wizard)
export function userToExpert(u: User): Expert {
  return {
    id: u.id, name: u.name, city: u.city ?? "—", headline: u.headline ?? "", bio: u.bio ?? "",
    badge: u.membershipBadge ?? `DEMO-${getCategory(u.category).badgePrefix}-0000`, specializations: u.specializations ?? [],
    languages: u.languages ?? [], rate: u.rate ?? 20, status: u.status ?? "Online",
    experience: u.experience ?? [], updatedAt: u.createdAt,
    category: u.category ?? DEFAULT_CATEGORY, yearsExp: u.yearsExp ?? 0, rating: u.rating ?? 0, reviews: u.reviews ?? 0, orders: u.orders ?? 0,
    ...(u.isSeed !== undefined ? { isSeed: u.isSeed } : {}),
  };
}
export const getExperts = (): Expert[] =>
  getUsers().filter((u) => u.role === "expert" && u.wizardComplete).map(userToExpert);
export const getExpert = (id: string) => getExperts().find((e) => e.id === id);

// ---------- posts
export const getPosts = (): Post[] => read<Post[]>(K.posts, []).sort((a, b) => b.createdAt - a.createdAt);
export function savePost(p: Post) {
  const posts = read<Post[]>(K.posts, []);
  const i = posts.findIndex((x) => x.id === p.id);
  if (i >= 0) posts[i] = p; else posts.push(p);
  write(K.posts, posts); emit();
}
export function toggleHelpful(postId: string, userId: string) {
  const posts = read<Post[]>(K.posts, []);
  const p = posts.find((x) => x.id === postId);
  if (!p) return;
  p.helpful = p.helpful.includes(userId) ? p.helpful.filter((x) => x !== userId) : [...p.helpful, userId];
  write(K.posts, posts); emit();
}

// ---------- bookmarks
type BM = Record<string, string[]>;
export const getBookmarks = (userId: string): string[] => read<BM>(K.bookmarks, {})[userId] ?? [];
export function toggleBookmark(userId: string, postId: string) {
  const all = read<BM>(K.bookmarks, {});
  const cur = all[userId] ?? [];
  all[userId] = cur.includes(postId) ? cur.filter((x) => x !== postId) : [...cur, postId];
  write(K.bookmarks, all); emit();
}

// ---------- wallet
export const getTxns = (userId: string): WalletTxn[] =>
  read<WalletTxn[]>(K.txns, []).filter((t) => t.userId === userId).sort((a, b) => b.createdAt - a.createdAt);
export function getBalance(userId: string): number {
  const t = getTxns(userId);
  return t[0]?.balanceAfter ?? 0;
}
export function addTxn(userId: string, type: TxnType, amount: number, label: string): WalletTxn {
  const all = read<WalletTxn[]>(K.txns, []);
  const before = getBalance(userId);
  const delta = type === "credit" ? amount : -amount;
  const balanceAfter = Math.max(0, Math.round((before + delta) * 100) / 100); // never negative
  const txn: WalletTxn = { id: uid("txn"), userId, type, amount, label, createdAt: Date.now(), balanceAfter };
  all.push(txn);
  write(K.txns, all); emit();
  return txn;
}
export const creditWelcome = (userId: string) =>
  addTxn(userId, "credit", WELCOME_BALANCE, "Welcome balance (demo money)");

// ---------- briefs (per consultation = per client+expert pair, latest wins)
const briefKey = (clientId: string, expertId: string) => `${clientId}:${expertId}`;
export const getBrief = (clientId: string, expertId: string): BriefCard | null =>
  read<Record<string, BriefCard>>(K.briefs, {})[briefKey(clientId, expertId)] ?? null;
export function saveBrief(clientId: string, expertId: string, brief: BriefCard | null) {
  const all = read<Record<string, BriefCard>>(K.briefs, {});
  if (brief) all[briefKey(clientId, expertId)] = brief; else delete all[briefKey(clientId, expertId)];
  write(K.briefs, all); emit();
}

// ---------- receipts / past consultations
/** Count a finished session towards the expert's order count. */
export function recordOrder(expertId: string) {
  const u = getUser(expertId);
  if (u) saveUser({ ...u, orders: (u.orders ?? 0) + 1 });
}
/** Add (or change) a client's star rating for a session; updates the expert's average. */
export function rateSession(receiptNo: string, stars: number, review: string) {
  const r = getReceipt(receiptNo);
  if (!r) return;
  const u = getUser(r.expertId);
  if (u) {
    const n = u.reviews ?? 0, avg = u.rating ?? 0;
    const [count, total] = r.stars ? [n, avg * n - r.stars + stars] : [n + 1, avg * n + stars];
    saveUser({ ...u, reviews: count, rating: Math.round((total / Math.max(1, count)) * 10) / 10 });
  }
  saveReceipt({ ...r, stars, review: review.trim() });
}
export const getExpertReviews = (expertId: string): Receipt[] =>
  read<Receipt[]>(K.receipts, []).filter((r) => r.expertId === expertId && r.stars).sort((a, b) => b.startedAt - a.startedAt);

export const getReceipts = (clientId: string): Receipt[] =>
  read<Receipt[]>(K.receipts, []).filter((r) => r.clientId === clientId).sort((a, b) => b.startedAt - a.startedAt);
export const getReceipt = (no: string) => read<Receipt[]>(K.receipts, []).find((r) => r.receiptNo === no);
export function saveReceipt(r: Receipt) {
  const all = read<Receipt[]>(K.receipts, []);
  const i = all.findIndex((x) => x.receiptNo === r.receiptNo);
  if (i >= 0) all[i] = r; else all.push(r);
  write(K.receipts, all); emit();
}

// ---------- misc flags
export const walkthroughSeen = () => localStorage.getItem(K.walkthrough) === "1";
export const setWalkthroughSeen = () => localStorage.setItem(K.walkthrough, "1");
export const getUiLang = (): "en" | "hi" => (localStorage.getItem(K.lang) as "en" | "hi") || "en";
export function setUiLang(l: "en" | "hi") { localStorage.setItem(K.lang, l); emit(); }

// ---------- last analysed problem (used by pre-call triage)
import type { RouterResult } from "@/types";
export interface LastProblem { text: string; router: RouterResult; source: string; at: number }
export const getLastProblem = (): LastProblem | null => read<LastProblem | null>("catalk.lastProblem", null);
export const setLastProblem = (p: LastProblem) => write("catalk.lastProblem", p);

// ---------- forgot password (PROTOTYPE: OTP is shown on screen instead of SMS/email)
interface ResetReq { userId: string; otpHash: string; expiresAt: number; tries: number }
async function sha(s: string) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
export async function createResetOtp(userId: string): Promise<string> {
  const otp = String(crypto.getRandomValues(new Uint32Array(1))[0]! % 1_000_000).padStart(6, "0");
  write(K.reset, { userId, otpHash: await sha(`${userId}:${otp}`), expiresAt: Date.now() + 10 * 60_000, tries: 0 } satisfies ResetReq);
  return otp;
}
export async function checkResetOtp(userId: string, otp: string): Promise<"ok" | "wrong" | "expired"> {
  const r = read<ResetReq | null>(K.reset, null);
  if (!r || r.userId !== userId || Date.now() > r.expiresAt || r.tries >= 5) return "expired";
  if ((await sha(`${userId}:${otp.trim()}`)) !== r.otpHash) { write(K.reset, { ...r, tries: r.tries + 1 }); return "wrong"; }
  return "ok";
}
export const clearResetOtp = () => localStorage.removeItem(K.reset);
