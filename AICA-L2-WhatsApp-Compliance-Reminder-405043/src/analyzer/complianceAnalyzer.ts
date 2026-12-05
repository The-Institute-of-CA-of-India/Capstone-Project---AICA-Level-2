import type {
  ComplianceObligation,
  DeadlineEvent,
  DeadlineRule,
  FilingCategory,
  UrgencyLevel,
} from "../shared/types";
import { findDeadlines } from "./dates";

/**
 * @fileoverview Pure deterministic Indian Tax & Compliance Analyzer.
 * Notification text ko parse karke filing category, due date, urgency,
 * aur period-based dedup key nikalta hai (FinAI computeNudges() pattern).
 */

interface CategoryPattern {
  category: FilingCategory;
  regex: RegExp;
}

const CATEGORY_PATTERNS: CategoryPattern[] = [
  { category: "GSTR-3B", regex: /\bGSTR[\s-]?3B\b/i },
  { category: "GSTR-1", regex: /\bGSTR[\s-]?1\b|\bIFF\b/i },
  { category: "CMP-08", regex: /\bCMP[\s-]?08\b/i },
  { category: "GSTR-4", regex: /\bGSTR[\s-]?4\b/i },
  { category: "GSTR-9", regex: /\bGSTR[\s-]?9C?\b/i },
  { category: "TAX_AUDIT", regex: /\b(?:tax\s*audit|audit\s*reports?|form\s*3c[abd])\b/i },
  { category: "ITR", regex: /\b(?:ITR(?:-[1-7])?|income[\s-]*tax\s*returns?)\b/i },
  // Income tax calendar aksar "TDS" ki jagah "tax deducted" likhta hai
  { category: "TDS", regex: /\b(?:TDS|24Q|26Q|27Q|27EQ|challan\s*281|tax\s+deducted|deduction\s+of\s+tax)\b/i },
  { category: "ADVANCE_TAX", regex: /\badvance\s*tax\b/i },
  { category: "ROC", regex: /\b(?:AOC-4|MGT-7A?|DIR-3\s*KYC|MCA|ROC)\b/i },
];

const MONTHS: Record<string, number> = {
  jan: 1, january: 1,
  feb: 2, february: 2,
  mar: 3, march: 3,
  apr: 4, april: 4,
  may: 5,
  jun: 6, june: 6,
  jul: 7, july: 7,
  aug: 8, august: 8,
  sep: 9, sept: 9, september: 9,
  oct: 10, october: 10,
  nov: 11, november: 11,
  dec: 12, december: 12,
};

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

function toIsoDate(year: number, month: number, day: number): string | null {
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  const d = new Date(Date.UTC(year, month - 1, day));
  if (d.getUTCFullYear() !== year || d.getUTCMonth() !== month - 1 || d.getUTCDate() !== day) {
    return null;
  }
  return `${year}-${pad2(month)}-${pad2(day)}`;
}

/** Notice mein likhi asli date hi lautata hai; na mile toh null (date kabhi guess nahi karte). */
export function extractDueDateIso(rawText: string): string | null {
  const phrases = findDeadlines(rawText);
  const extended = phrases.find((p) => p.kind === "extended");
  if (extended) return extended.iso;
  // Sirf "w.e.f." wali date ho toh woh deadline nahi
  if (phrases.length > 0 && phrases.every((p) => p.kind === "effective")) return null;

  // 1. YYYY-MM-DD
  const isoMatch = rawText.match(/\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b/);
  if (isoMatch) {
    const parsed = toIsoDate(Number(isoMatch[1]), Number(isoMatch[2]), Number(isoMatch[3]));
    if (parsed) return parsed;
  }

  // 2. DD/MM/YYYY ya DD-MM-YYYY (Indian format)
  const dmyMatch = rawText.match(/\b(\d{1,2})[-/](\d{1,2})[-/](20\d{2})\b/);
  if (dmyMatch) {
    const parsed = toIsoDate(Number(dmyMatch[3]), Number(dmyMatch[2]), Number(dmyMatch[1]));
    if (parsed) return parsed;
  }

  // 3. DD Mon YYYY / DD Month YYYY
  const textMonthMatch = rawText.match(/\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\s+(20\d{2})\b/);
  if (textMonthMatch) {
    const m = MONTHS[textMonthMatch[2]!.toLowerCase()];
    if (m) {
      const parsed = toIsoDate(Number(textMonthMatch[3]), m, Number(textMonthMatch[1]));
      if (parsed) return parsed;
    }
  }

  // 4. Mon DDth, YYYY (e.g. "Dec 20th, 2026" ya "Jan 22nd, 24th, 2027" from gst.gov.in)
  const monDayMatch = rawText.match(/\b([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?(?:,\s*\d{1,2}(?:st|nd|rd|th)?)?,?\s+(20\d{2})\b/);
  if (monDayMatch) {
    const m = MONTHS[monDayMatch[1]!.toLowerCase()];
    if (m) {
      const parsed = toIsoDate(Number(monDayMatch[3]), m, Number(monDayMatch[2]));
      if (parsed) return parsed;
    }
  }

  return null;
}

export function detectCategory(rawText: string): { category: FilingCategory; matched: boolean } {
  for (const entry of CATEGORY_PATTERNS) {
    if (entry.regex.test(rawText)) {
      return { category: entry.category, matched: true };
    }
  }
  return { category: "CUSTOM", matched: false };
}

const INDIA_OFFSET_MS = 330 * 60_000; // IST = UTC+5:30, India mein DST nahi hota

/** Aisi Date jiske getUTC* fields India ki calendar date dete hain, computer ka timezone kuch bhi ho. */
export function toIndiaCalendar(now: Date): Date {
  return new Date(now.getTime() + INDIA_OFFSET_MS);
}

export function computeDaysRemaining(dueDateIso: string, now = new Date()): number {
  const [y, m, d] = dueDateIso.split("-").map(Number);
  const dueUtc = Date.UTC(y!, (m! - 1), d!);
  const today = toIndiaCalendar(now);
  const todayUtc = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  return Math.round((dueUtc - todayUtc) / 86_400_000);
}

export function classifyUrgency(daysRemaining: number): UrgencyLevel {
  if (daysRemaining < 0) return "OVERDUE";
  if (daysRemaining === 0) return "DUE_TODAY";
  if (daysRemaining <= 3) return "URGENT";
  return "UPCOMING";
}

/** FNV-1a: sirf dedup ke liye chhota stable hash, security ke liye nahi. */
function hashText(text: string): string {
  let h = 0x811c9dc5;
  for (const ch of text.toLowerCase()) h = Math.imul(h ^ ch.codePointAt(0)!, 0x01000193) >>> 0;
  return h.toString(16);
}

export function analyzeDeadlineEvent(
  event: DeadlineEvent,
  targetSetId: string,
  now = new Date()
): ComplianceObligation | null {
  const { category, matched } = detectCategory(event.rawText);
  const iso = extractDueDateIso(event.rawText);
  if (!iso) return null;
  return obligationFor(category, iso, event.rawText, targetSetId, now, matched);
}

/** Date aur category pata ho toh obligation; dedup key har raaste se same banti hai. */
export function obligationFor(
  category: FilingCategory,
  iso: string,
  text: string,
  targetSetId: string,
  now = new Date(),
  matched = category !== "CUSTOM"
): ComplianceObligation {
  const daysRemaining = computeDaysRemaining(iso, now);
  const urgency = classifyUrgency(daysRemaining);
  const periodKey = iso.slice(0, 7); // YYYY-MM
  // CUSTOM mein alag-alag deadlines aati hain, isliye unki key mein text ka hash bhi
  const kind = category === "CUSTOM" ? `${category}-${hashText(text)}` : category;
  const dedupKey = `${kind}:${iso}:${targetSetId}`;

  const confidence: ComplianceObligation["confidence"] = matched ? "HIGH" : "MEDIUM";

  const title = text.slice(0, 120);

  return {
    category,
    title,
    dueDateIso: iso,
    daysRemaining,
    urgency,
    periodKey,
    dedupKey,
    confidence,
  };
}

export function matchRulesForEvent(event: DeadlineEvent, rules: DeadlineRule[]): DeadlineRule[] {
  const { category } = detectCategory(event.rawText);
  const lower = event.rawText.toLowerCase();

  return rules.filter((rule) => {
    const catMatch = rule.categories.includes(category) || rule.categories.includes("CUSTOM");
    if (!catMatch) return false;
    if (rule.keywords.length === 0) return true;
    return rule.keywords.some((kw) => lower.includes(kw.toLowerCase()));
  });
}

export function isWithinUpcomingWeek(
  obligation: ComplianceObligation,
  maxDays = 7
): boolean {
  // Sirf aaj se agle 7 din (0..7) tak ke deadlines allow karte hain; purane skip
  return obligation.daysRemaining >= 0 && obligation.daysRemaining <= maxDays;
}

export function renderReminderMessage(template: string, obligation: ComplianceObligation): string {
  return template
    .replace(/\{\{category\}\}/g, obligation.category)
    .replace(/\{\{dueDate\}\}/g, obligation.dueDateIso)
    .replace(/\{\{daysRemaining\}\}/g, String(obligation.daysRemaining))
    .replace(/\{\{urgency\}\}/g, obligation.urgency)
    .replace(/\{\{title\}\}/g, obligation.title);
}
